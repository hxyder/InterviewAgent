from __future__ import annotations

from difflib import SequenceMatcher

from shadowtwin_worker.models import TranscriptEvent


def is_duplicate_transcript(a: TranscriptEvent, b: TranscriptEvent, *, window_seconds: float = 2.0, threshold: float = 0.85) -> bool:
    if a.source == b.source:
        return False
    if abs(a.timestamp - b.timestamp) > window_seconds:
        return False
    return SequenceMatcher(None, a.text.lower(), b.text.lower()).ratio() >= threshold


def role_guess_for_source(event: TranscriptEvent) -> str:
    if event.source.value == "system_output":
        return "interviewer"
    if event.source.value == "mic_input":
        return "candidate"
    return "unknown"

