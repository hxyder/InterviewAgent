from __future__ import annotations

import ctypes
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from shadowtwin_worker.audio.asr import transcribe_samples, warm_model
from shadowtwin_worker.audio.events import is_duplicate_transcript
from shadowtwin_worker.models import (
    AudioCaptureRequest,
    AudioCaptureStatus,
    AudioCaptureStopRequest,
    AudioProbeRequest,
    AudioProbeResponse,
    AudioSource,
    TranscriptEvent,
)
from shadowtwin_worker.session_store import SessionStore

RecordChunk = Callable[[AudioSource, str | None, int, int], np.ndarray]
TranscribeChunk = Callable[[np.ndarray, int, AudioSource, str, float], list[TranscriptEvent]]
EventSink = Callable[[TranscriptEvent], None]


@dataclass
class _CaptureSession:
    request: AudioCaptureRequest
    stop_event: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    started_monotonic: float = field(default_factory=time.monotonic)
    started_at: float = field(default_factory=time.time)
    active: bool = False
    phase: str = "idle"
    events_emitted: int = 0
    last_text: str = ""
    last_error: str = ""
    last_latency_ms: int = 0
    utterance_index: int = 0
    finalized_utterance_index: int = 0
    partial_running: bool = False


class LiveCaptureManager:
    def __init__(
        self,
        *,
        record_chunk: RecordChunk | None = None,
        transcribe_chunk: TranscribeChunk | None = None,
        on_event: EventSink | None = None,
    ) -> None:
        self._record_chunk = record_chunk or _record_default_chunk
        self._transcribe_chunk = transcribe_chunk or transcribe_samples
        self._on_event = on_event or _append_to_default_session
        self._sessions: dict[AudioSource, _CaptureSession] = {}
        self._recent_events: deque[TranscriptEvent] = deque(maxlen=16)
        self._lock = threading.RLock()

    def start(self, request: AudioCaptureRequest) -> AudioCaptureStatus:
        with self._lock:
            existing = self._sessions.get(request.source)
            if existing and existing.active:
                return self._status_for(existing)

            session = _CaptureSession(request=request, active=True)
            session.thread = threading.Thread(
                target=self._run_session,
                args=(session,),
                name=f"shadowtwin-capture-{request.source.value}",
                daemon=True,
            )
            self._sessions[request.source] = session
            session.thread.start()
            if self._transcribe_chunk is transcribe_samples:
                threading.Thread(
                    target=_warm_capture_model,
                    args=(request.model_size,),
                    name=f"shadowtwin-asr-warm-{request.model_size}",
                    daemon=True,
                ).start()
            return self._status_for(session)

    def stop(self, request: AudioCaptureStopRequest) -> AudioCaptureStatus:
        with self._lock:
            session = self._sessions.get(request.source)
            if session is None:
                return _inactive_status(request.source)
            session.stop_event.set()
            thread = session.thread

        if thread:
            thread.join(timeout=20.0)

        with self._lock:
            if thread and thread.is_alive():
                session.last_error = "Stopping after current ASR chunk finishes."
            return self._status_for(session)

    def status(self, source: AudioSource | None = None) -> list[AudioCaptureStatus]:
        with self._lock:
            if source is not None:
                session = self._sessions.get(source)
                return [self._status_for(session) if session else _inactive_status(source)]
            statuses: list[AudioCaptureStatus] = []
            for item in (AudioSource.SYSTEM_OUTPUT, AudioSource.MIC_INPUT):
                session = self._sessions.get(item)
                statuses.append(self._status_for(session) if session else _inactive_status(item))
            return statuses

    def probe(self, request: AudioProbeRequest) -> AudioProbeResponse:
        frames = max(1, int(request.sample_rate * request.duration_seconds))
        com_initialized = _initialize_windows_com()
        try:
            samples = _mono_float32(self._record_chunk(request.source, request.device_name, request.sample_rate, frames))
            rms = _rms(samples)
            peak = float(np.max(np.abs(samples))) if samples.size else 0.0
            return AudioProbeResponse(
                source=request.source,
                device_name=request.device_name,
                sample_rate=request.sample_rate,
                frames=int(samples.size),
                rms=round(rms, 6),
                peak=round(peak, 6),
                has_signal=_has_signal(samples, 0.0004),
            )
        except Exception as exc:
            return AudioProbeResponse(
                source=request.source,
                device_name=request.device_name,
                sample_rate=request.sample_rate,
                frames=0,
                rms=0.0,
                peak=0.0,
                has_signal=False,
                error=str(exc),
            )
        finally:
            if com_initialized:
                _uninitialize_windows_com()

    def _run_session(self, session: _CaptureSession) -> None:
        request = session.request
        com_initialized = _initialize_windows_com()
        try:
            if self._record_chunk is _record_default_chunk:
                with _open_default_reader(request.source, request.device_name, request.sample_rate) as reader:
                    self._run_adaptive_loop(session, reader.read)
            else:
                self._run_adaptive_loop(
                    session,
                    lambda frames: self._record_chunk(request.source, request.device_name, request.sample_rate, frames),
                )
        except Exception as exc:
            with self._lock:
                session.last_error = str(exc)
        finally:
            if com_initialized:
                _uninitialize_windows_com()
            with self._lock:
                session.active = False
                session.phase = "idle"

    def _run_adaptive_loop(self, session: _CaptureSession, read_chunk: Callable[[int], np.ndarray]) -> None:
        request = session.request
        slice_frames = max(1, int(request.sample_rate * request.slice_seconds))
        max_buffer_frames = max(slice_frames, int(request.sample_rate * request.chunk_seconds))
        min_utterance_frames = max(1, int(request.sample_rate * request.min_utterance_seconds))
        silence_frames_to_flush = max(1, int(request.sample_rate * request.silence_seconds))
        partial_interval_frames = max(min_utterance_frames, int(request.sample_rate * request.partial_seconds))
        buffered: list[np.ndarray] = []
        buffered_frames = 0
        voiced_frames = 0
        trailing_silence_frames = 0
        last_partial_at_frames = 0
        utterance_id = 0

        with self._lock:
            session.phase = "listening"

        while not session.stop_event.is_set():
            samples = _mono_float32(read_chunk(slice_frames))
            if samples.size == 0:
                continue

            has_signal = _has_signal(samples, request.energy_threshold)
            if has_signal:
                if not buffered:
                    with self._lock:
                        session.utterance_index += 1
                        utterance_id = session.utterance_index
                    last_partial_at_frames = 0
                buffered.append(samples)
                buffered_frames += int(samples.size)
                voiced_frames += int(samples.size)
                trailing_silence_frames = 0
                with self._lock:
                    session.phase = "speech"
            elif buffered:
                buffered.append(samples)
                buffered_frames += int(samples.size)
                trailing_silence_frames += int(samples.size)
            else:
                with self._lock:
                    session.phase = "listening"
                continue

            reached_silence = trailing_silence_frames >= silence_frames_to_flush and voiced_frames >= min_utterance_frames
            reached_limit = buffered_frames >= max_buffer_frames
            reached_partial = (
                not reached_silence
                and not reached_limit
                and voiced_frames >= min_utterance_frames
                and buffered_frames - last_partial_at_frames >= partial_interval_frames
            )
            if reached_partial:
                snapshot = np.ascontiguousarray(np.concatenate(buffered).astype(np.float32))
                offset = max(0.0, time.monotonic() - session.started_monotonic - (snapshot.size / float(request.sample_rate)))
                self._start_partial_transcription(session, snapshot, offset, utterance_id)
                last_partial_at_frames = buffered_frames

            if reached_silence or reached_limit:
                audio = np.ascontiguousarray(np.concatenate(buffered).astype(np.float32))
                offset = max(0.0, time.monotonic() - session.started_monotonic - (audio.size / float(request.sample_rate)))
                with self._lock:
                    session.finalized_utterance_index = max(session.finalized_utterance_index, utterance_id)
                self._transcribe_and_emit(session, audio, offset, event_id=_utterance_event_id(session, utterance_id), is_final=True)
                buffered = []
                buffered_frames = 0
                voiced_frames = 0
                trailing_silence_frames = 0
                last_partial_at_frames = 0
                with self._lock:
                    session.phase = "listening"

        if buffered and voiced_frames >= min_utterance_frames:
            audio = np.ascontiguousarray(np.concatenate(buffered).astype(np.float32))
            offset = max(0.0, time.monotonic() - session.started_monotonic - (audio.size / float(request.sample_rate)))
            with self._lock:
                session.finalized_utterance_index = max(session.finalized_utterance_index, utterance_id)
            self._transcribe_and_emit(session, audio, offset, event_id=_utterance_event_id(session, utterance_id), is_final=True)

    def _start_partial_transcription(self, session: _CaptureSession, samples: np.ndarray, offset: float, utterance_id: int) -> None:
        with self._lock:
            if session.partial_running or utterance_id <= session.finalized_utterance_index:
                return
            session.partial_running = True
        threading.Thread(
            target=self._transcribe_partial,
            args=(session, samples, offset, utterance_id),
            name=f"shadowtwin-partial-{session.request.source.value}",
            daemon=True,
        ).start()

    def _transcribe_partial(self, session: _CaptureSession, samples: np.ndarray, offset: float, utterance_id: int) -> None:
        try:
            with self._lock:
                if utterance_id <= session.finalized_utterance_index:
                    return
            self._transcribe_and_emit(session, samples, offset, event_id=_utterance_event_id(session, utterance_id), is_final=False)
        finally:
            with self._lock:
                session.partial_running = False

    def _transcribe_and_emit(self, session: _CaptureSession, samples: np.ndarray, offset: float, *, event_id: str, is_final: bool) -> None:
        request = session.request
        started = time.monotonic()
        with self._lock:
            session.phase = "transcribing"
        events = self._transcribe_capture_chunk(session, samples, offset, is_final=is_final)
        latency_ms = int((time.monotonic() - started) * 1000)
        event = _coalesce_transcript_events(events, event_id=event_id, is_final=is_final)
        if event is None:
            return
        if is_final and self._is_duplicate(event):
            return
        if not is_final:
            with self._lock:
                suffix = int(event_id.rsplit("_", 1)[-1])
                if suffix <= session.finalized_utterance_index:
                    return
        self._on_event(event)
        with self._lock:
            if is_final:
                self._recent_events.append(event)
                session.events_emitted += 1
            session.last_text = event.text
            session.last_error = ""
            session.last_latency_ms = latency_ms

    def _is_duplicate(self, event: TranscriptEvent) -> bool:
        with self._lock:
            return any(is_duplicate_transcript(existing, event) for existing in self._recent_events)

    def _transcribe_capture_chunk(self, session: _CaptureSession, samples: np.ndarray, offset: float, *, is_final: bool) -> list[TranscriptEvent]:
        request = session.request
        if self._transcribe_chunk is transcribe_samples:
            return transcribe_samples(
                samples,
                request.sample_rate,
                request.source,
                request.model_size,
                offset,
                beam_size=5 if is_final else 1,
                vad_filter=is_final,
            )
        return self._transcribe_chunk(samples, request.sample_rate, request.source, request.model_size, offset)

    @staticmethod
    def _status_for(session: _CaptureSession | None) -> AudioCaptureStatus:
        if session is None:
            return _inactive_status(AudioSource.SYSTEM_OUTPUT)
        return AudioCaptureStatus(
            source=session.request.source,
            active=session.active,
            started_at=session.started_at if session.active else None,
            model_size=session.request.model_size,
            device_name=session.request.device_name,
            phase=session.phase,
            events_emitted=session.events_emitted,
            last_text=session.last_text,
            last_error=session.last_error,
            last_latency_ms=session.last_latency_ms,
        )


def _record_default_chunk(source: AudioSource, device_name: str | None, sample_rate: int, frames: int) -> np.ndarray:
    if source == AudioSource.MIC_INPUT:
        return _record_microphone(device_name, sample_rate, frames)
    if source == AudioSource.SYSTEM_OUTPUT:
        return _record_system_output(device_name, sample_rate, frames)
    raise RuntimeError(f"Unsupported live capture source: {source.value}")


def _open_default_reader(source: AudioSource, device_name: str | None, sample_rate: int):
    if source == AudioSource.MIC_INPUT:
        return _SounddeviceMicReader(device_name, sample_rate)
    if source == AudioSource.SYSTEM_OUTPUT:
        return _SoundcardLoopbackReader(device_name, sample_rate)
    raise RuntimeError(f"Unsupported live capture source: {source.value}")


class _SoundcardLoopbackReader:
    def __init__(self, device_name: str | None, sample_rate: int) -> None:
        self.device_name = device_name
        self.sample_rate = sample_rate
        self._manager = None
        self._recorder = None

    def __enter__(self):
        microphone = _soundcard_loopback_microphone(self.device_name)
        self._manager = microphone.recorder(samplerate=self.sample_rate, channels=1)
        self._recorder = self._manager.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._manager is not None:
            self._manager.__exit__(exc_type, exc, tb)

    def read(self, frames: int) -> np.ndarray:
        if self._recorder is None:
            raise RuntimeError("System output recorder is not open")
        return np.asarray(self._recorder.record(numframes=frames), dtype=np.float32)


class _SounddeviceMicReader:
    def __init__(self, device_name: str | None, sample_rate: int) -> None:
        self.device_name = device_name
        self.sample_rate = sample_rate

    def __enter__(self):
        try:
            __import__("sounddevice")
        except Exception as exc:
            raise RuntimeError("sounddevice is required for microphone capture") from exc
        _sounddevice_input_candidates(self.device_name, self.sample_rate)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def read(self, frames: int) -> np.ndarray:
        return _record_microphone(self.device_name, self.sample_rate, frames)


def _record_microphone(device_name: str | None, sample_rate: int, frames: int) -> np.ndarray:
    try:
        import sounddevice as sd
    except Exception as exc:
        raise RuntimeError("sounddevice is required for microphone capture") from exc

    duration = frames / float(sample_rate)
    errors: list[str] = []
    for device, actual_sample_rate, name in _sounddevice_input_candidates(device_name, sample_rate):
        try:
            actual_frames = max(1, int(duration * actual_sample_rate))
            audio = sd.rec(actual_frames, samplerate=actual_sample_rate, channels=1, dtype="float32", device=device)
            sd.wait()
            audio = np.asarray(audio)
            if actual_sample_rate != sample_rate:
                return _resample(audio, actual_sample_rate, sample_rate, frames)
            return audio
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    raise RuntimeError("No microphone input device could be recorded. " + " | ".join(errors[:4]))


def _record_system_output(device_name: str | None, sample_rate: int, frames: int) -> np.ndarray:
    try:
        import soundcard as sc
    except Exception as exc:
        raise RuntimeError("soundcard is required for system output capture") from exc

    microphone = _soundcard_loopback_microphone(device_name)
    with microphone.recorder(samplerate=sample_rate, channels=1) as recorder:
        return np.asarray(recorder.record(numframes=frames), dtype=np.float32)


def _sounddevice_input_candidates(device_name: str | None, sample_rate: int) -> list[tuple[int, int, str]]:
    import sounddevice as sd

    devices = list(sd.query_devices())
    candidates: list[int] = []
    if not device_name:
        default_input = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else -1
        if isinstance(default_input, int) and 0 <= default_input < len(devices):
            default_device = devices[default_input]
            if int(default_device.get("max_input_channels", 0)) > 0:
                candidates.append(default_input)
        candidates.extend(index for index, device in enumerate(devices) if int(device.get("max_input_channels", 0)) > 0 and index not in candidates)
    else:
        candidates.extend(
            index
            for index, device in enumerate(devices)
            if int(device.get("max_input_channels", 0)) > 0 and str(device.get("name", "")) == device_name
        )

    if not candidates:
        raise RuntimeError(f"Microphone device not found: {device_name}" if device_name else "No microphone input device is available")

    selections: list[tuple[int, int, str]] = []
    reasons: list[str] = []
    for index in candidates:
        device = devices[index]
        name = str(device.get("name", index))
        default_rate = int(device.get("default_samplerate") or sample_rate)
        for rate in (sample_rate, default_rate):
            try:
                sd.check_input_settings(device=index, channels=1, samplerate=rate)
                selection = (index, rate, name)
                if selection not in selections:
                    selections.append(selection)
            except Exception as exc:
                reasons.append(f"{name} at {rate}Hz: {exc}")
    if selections:
        return selections
    raise RuntimeError("No microphone input device could be opened. " + " | ".join(reasons[:3]))


def _soundcard_loopback_microphone(device_name: str | None):
    import soundcard as sc

    if not device_name:
        speaker = sc.default_speaker()
        return sc.get_microphone(speaker.id, include_loopback=True)
    for microphone in sc.all_microphones(include_loopback=True):
        if microphone.name == device_name:
            return microphone
    raise RuntimeError(f"System output device not found: {device_name}")


def _mono_float32(samples: np.ndarray) -> np.ndarray:
    audio = np.asarray(samples, dtype=np.float32)
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    return np.ascontiguousarray(audio.reshape(-1))


def _utterance_event_id(session: _CaptureSession, utterance_id: int) -> str:
    return f"cap_{session.request.source.value}_{int(session.started_at * 1000)}_{utterance_id}"


def _coalesce_transcript_events(events: list[TranscriptEvent], *, event_id: str, is_final: bool) -> TranscriptEvent | None:
    clean_events = [event for event in events if event.text.strip()]
    if not clean_events:
        return None
    base = clean_events[0]
    text = " ".join(event.text for event in clean_events).strip()
    return base.model_copy(update={"id": event_id, "text": text, "is_final": is_final, "confidence": 0.8 if is_final else 0.55})


def _resample(samples: np.ndarray, source_rate: int, target_rate: int, target_frames: int) -> np.ndarray:
    audio = _mono_float32(samples)
    if audio.size == 0 or source_rate == target_rate:
        return audio
    duration = audio.size / float(source_rate)
    old_positions = np.linspace(0.0, duration, num=audio.size, endpoint=False)
    new_positions = np.linspace(0.0, duration, num=target_frames, endpoint=False)
    return np.ascontiguousarray(np.interp(new_positions, old_positions, audio).astype(np.float32)).reshape(-1, 1)


def _rms(samples: np.ndarray) -> float:
    if samples.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(samples, dtype=np.float32))))


def _has_signal(samples: np.ndarray, rms_threshold: float) -> bool:
    if samples.size == 0:
        return False
    rms = _rms(samples)
    peak = float(np.max(np.abs(samples)))
    return rms >= rms_threshold or peak >= max(0.004, rms_threshold * 8)


def _initialize_windows_com() -> bool:
    if not hasattr(ctypes, "windll"):
        return False
    ole32 = ctypes.windll.ole32
    coinit_apartmentthreaded = 0x2
    result = ole32.CoInitializeEx(None, coinit_apartmentthreaded)
    if result in (0, 1):
        return True
    # RPC_E_CHANGED_MODE means COM is already initialized with another model.
    if result in (-2147417850, 0x80010106):
        return False
    return False


def _uninitialize_windows_com() -> None:
    ctypes.windll.ole32.CoUninitialize()


def _inactive_status(source: AudioSource) -> AudioCaptureStatus:
    return AudioCaptureStatus(source=source, active=False, model_size=AudioCaptureRequest().model_size)


def _append_to_default_session(event: TranscriptEvent) -> None:
    SessionStore().append_transcript(event)


def _warm_capture_model(model_size: str) -> None:
    try:
        warm_model(model_size)
    except Exception:
        pass


capture_manager = LiveCaptureManager()
