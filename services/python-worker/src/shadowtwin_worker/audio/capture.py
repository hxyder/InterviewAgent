from __future__ import annotations

from dataclasses import dataclass

from shadowtwin_worker.audio.asr import asr_runtime_status


@dataclass(frozen=True)
class AudioDeviceInfo:
    name: str
    source: str
    is_default: bool = False


def list_audio_devices() -> list[AudioDeviceInfo]:
    try:
        import sounddevice as sd
    except Exception:
        return []

    devices = sd.query_devices()
    default_input, default_output = sd.default.device
    results: list[AudioDeviceInfo] = []
    for index, device in enumerate(devices):
        max_input = int(device.get("max_input_channels", 0))
        max_output = int(device.get("max_output_channels", 0))
        if max_input > 0:
            results.append(
                AudioDeviceInfo(
                    name=str(device.get("name", f"input-{index}")),
                    source="mic_input",
                    is_default=index == default_input,
                )
            )
        if max_output > 0:
            results.append(
                AudioDeviceInfo(
                    name=str(device.get("name", f"output-{index}")),
                    source="system_output",
                    is_default=index == default_output,
                )
            )
    return results


def audio_stack_status() -> dict[str, bool | str | int]:
    status: dict[str, bool | str | int] = {}
    for module in ("sounddevice", "soundcard", "faster_whisper"):
        try:
            __import__(module)
            status[module] = True
        except Exception as exc:
            status[module] = False
            status[f"{module}_reason"] = exc.__class__.__name__
    for key, value in asr_runtime_status().items():
        status[f"asr_{key}"] = value
    return status
