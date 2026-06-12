from __future__ import annotations

import os
import site
import sys
import threading
from pathlib import Path
from uuid import uuid4

import numpy as np

from shadowtwin_worker.config import get_settings
from shadowtwin_worker.models import AudioSource, TranscriptEvent

_MODEL_CACHE = {}
_MODEL_LOCK = threading.Lock()
_FAILED_MODEL_LOADS: set[tuple[str, str, str]] = set()
_CUDA_DLL_DIRS: list[str] = []
_CUDA_DLL_DIR_HANDLES: list[object] = []
_RUNTIME_STATUS: dict[str, bool | str | int] = {
    "preferred_device": "auto",
    "active_device": "not_loaded",
    "compute_type": "",
    "model_size": "",
    "cuda_ready": False,
    "cuda_dll_dirs": 0,
    "last_error": "",
}
TARGET_SAMPLE_RATE = 16000


def transcribe_file(path: str, *, source: AudioSource, model_size: str = "medium") -> list[TranscriptEvent]:
    audio_path = Path(path)
    if not audio_path.exists():
        raise FileNotFoundError(path)
    model = _get_model(model_size)
    with _MODEL_LOCK:
        segments, _info = model.transcribe(
            str(audio_path),
            vad_filter=True,
            beam_size=5,
            temperature=0.0,
            condition_on_previous_text=False,
            multilingual=True,
            hallucination_silence_threshold=1.0,
        )
        return _events_from_segments(segments, source=source, id_prefix="asr_file")


def transcribe_samples(
    samples: np.ndarray,
    sample_rate: int,
    source: AudioSource,
    model_size: str = "medium",
    offset_seconds: float = 0.0,
    *,
    beam_size: int = 5,
    vad_filter: bool = True,
) -> list[TranscriptEvent]:
    model = _get_model(model_size)
    audio = _prepare_audio(samples, sample_rate)
    with _MODEL_LOCK:
        segments, _info = model.transcribe(
            audio,
            vad_filter=vad_filter,
            beam_size=beam_size,
            temperature=0.0,
            condition_on_previous_text=False,
            multilingual=True,
            hallucination_silence_threshold=1.0,
        )
        return _events_from_segments(segments, source=source, id_prefix=f"asr_live_{uuid4().hex[:8]}", offset_seconds=offset_seconds)


def asr_runtime_status() -> dict[str, bool | str | int]:
    _ensure_model_cache_env()
    _prepare_cuda_runtime()
    with _MODEL_LOCK:
        status = dict(_RUNTIME_STATUS)
    status["preferred_device"] = _preferred_device()
    status["cuda_ready"] = _cuda_available()
    status["cuda_dll_dirs"] = len(_CUDA_DLL_DIRS)
    status["cpu_fallback"] = _allow_cpu_fallback()
    return status


def warm_model(model_size: str = "medium") -> None:
    _get_model(model_size)


def _get_model(model_size: str):
    _ensure_model_cache_env()
    _prepare_cuda_runtime()
    try:
        from faster_whisper import WhisperModel
    except Exception as exc:
        raise RuntimeError("faster-whisper is not installed or cannot be imported") from exc

    errors: list[str] = []
    with _MODEL_LOCK:
        for device, compute_type in _model_candidates():
            cache_key = (device, compute_type, model_size)
            if cache_key in _MODEL_CACHE:
                _set_runtime_status(device=device, compute_type=compute_type, model_size=model_size, last_error="")
                return _MODEL_CACHE[cache_key]
            if cache_key in _FAILED_MODEL_LOADS:
                continue

            try:
                model = WhisperModel(model_size, device=device, compute_type=compute_type)
                _MODEL_CACHE[cache_key] = model
                _set_runtime_status(device=device, compute_type=compute_type, model_size=model_size, last_error="")
                return model
            except Exception as exc:
                message = f"{device}/{compute_type}: {exc}"
                errors.append(message)
                _FAILED_MODEL_LOADS.add(cache_key)
                _set_runtime_status(device=device, compute_type=compute_type, model_size=model_size, last_error=message)

    details = " | ".join(errors) if errors else "No ASR runtime candidate was available."
    raise RuntimeError(f"Could not load faster-whisper model '{model_size}'. {details}")


def _ensure_model_cache_env() -> None:
    cache_root = get_settings().data_dir.parent / ".cache"
    cache_dir = cache_root / "huggingface"
    os.environ.setdefault("HF_HOME", str(cache_dir))
    os.environ.setdefault("HF_HUB_CACHE", str(cache_dir / "hub"))
    os.environ.setdefault("XDG_CACHE_HOME", str(cache_root))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def _prepare_cuda_runtime() -> None:
    if _CUDA_DLL_DIRS:
        return

    for cuda_dir in _cuda_dll_candidates():
        if not cuda_dir.exists():
            continue
        path = str(cuda_dir)
        if path in _CUDA_DLL_DIRS:
            continue
        _CUDA_DLL_DIRS.append(path)
        os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")
        if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
            try:
                _CUDA_DLL_DIR_HANDLES.append(os.add_dll_directory(path))
            except OSError:
                continue


def _cuda_dll_candidates() -> list[Path]:
    roots: list[Path] = []
    for raw in [*site.getsitepackages(), site.getusersitepackages()]:
        if raw:
            roots.append(Path(raw) / "nvidia")
    roots.append(Path(sys.prefix) / "Lib" / "site-packages" / "nvidia")
    roots.append(Path(sys.prefix) / "lib" / "site-packages" / "nvidia")

    relative_dirs = (
        Path("cuda_runtime") / "bin",
        Path("cublas") / "bin",
        Path("cuda_nvrtc") / "bin",
        Path("cudnn") / "bin",
        Path("cuda_runtime") / "lib",
        Path("cublas") / "lib",
        Path("cuda_nvrtc") / "lib",
        Path("cudnn") / "lib",
    )
    candidates: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        for relative in relative_dirs:
            candidate = root / relative
            normalized = candidate.resolve() if candidate.exists() else candidate
            if normalized not in seen:
                candidates.append(candidate)
                seen.add(normalized)
    return candidates


def _preferred_device() -> str:
    value = get_settings().asr_device.strip().lower()
    return value if value in {"auto", "cuda", "cpu"} else "auto"


def _allow_cpu_fallback() -> bool:
    return get_settings().asr_allow_cpu_fallback


def _model_candidates() -> list[tuple[str, str]]:
    preferred = _preferred_device()
    settings = get_settings()
    cuda_compute = settings.asr_compute_type.strip() or "float16"
    cpu_compute = settings.asr_cpu_compute_type.strip() or "int8"
    cuda_available = _cuda_available()

    if preferred == "cpu":
        return [("cpu", cpu_compute)]
    if preferred == "cuda":
        candidates = [("cuda", cuda_compute)]
        if _allow_cpu_fallback():
            candidates.append(("cpu", cpu_compute))
        return candidates
    if cuda_available:
        return [("cuda", cuda_compute), ("cpu", cpu_compute)]
    return [("cpu", cpu_compute)]


def _cuda_available() -> bool:
    if _CUDA_DLL_DIRS:
        return True
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _set_runtime_status(*, device: str, compute_type: str, model_size: str, last_error: str) -> None:
    _RUNTIME_STATUS.update(
        {
            "preferred_device": _preferred_device(),
            "active_device": device,
            "compute_type": compute_type,
            "model_size": model_size,
            "cuda_ready": _cuda_available(),
            "cuda_dll_dirs": len(_CUDA_DLL_DIRS),
            "last_error": last_error,
        }
    )


def _prepare_audio(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    audio = np.asarray(samples, dtype=np.float32)
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    audio = audio.reshape(-1)
    if sample_rate == TARGET_SAMPLE_RATE or audio.size == 0:
        return _normalize_for_asr(audio)

    duration = audio.size / float(sample_rate)
    target_count = max(1, int(duration * TARGET_SAMPLE_RATE))
    old_positions = np.linspace(0.0, duration, num=audio.size, endpoint=False)
    new_positions = np.linspace(0.0, duration, num=target_count, endpoint=False)
    return _normalize_for_asr(np.interp(new_positions, old_positions, audio).astype(np.float32))


def _normalize_for_asr(audio: np.ndarray) -> np.ndarray:
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    if audio.size == 0:
        return np.ascontiguousarray(audio)
    peak = float(np.max(np.abs(audio)))
    if 0.00001 < peak < 0.08:
        audio = audio * min(0.22 / peak, 30.0)
    return np.ascontiguousarray(np.clip(audio, -1.0, 1.0))


def _events_from_segments(segments, *, source: AudioSource, id_prefix: str, offset_seconds: float = 0.0) -> list[TranscriptEvent]:
    events: list[TranscriptEvent] = []
    for idx, segment in enumerate(segments):
        text = " ".join(segment.text.split())
        if not text:
            continue
        events.append(
            TranscriptEvent(
                id=f"{id_prefix}_{idx}",
                timestamp=round(offset_seconds + float(segment.start), 3),
                source=source,
                speaker="interviewer" if source == AudioSource.SYSTEM_OUTPUT else "candidate",
                text=text,
                is_final=True,
                confidence=0.8,
            )
        )
    return events
