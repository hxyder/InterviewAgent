from __future__ import annotations

import pytest
from pydantic import ValidationError

from shadowtwin_worker.models import AudioSource, TranscriptEvent


def test_transcript_event_accepts_required_sources():
    event = TranscriptEvent(
        id="tr_1",
        timestamp=1.2,
        source=AudioSource.SYSTEM_OUTPUT,
        speaker="interviewer",
        text="  Tell me about your project.  ",
        is_final=True,
        confidence=0.91,
    )

    assert event.source == AudioSource.SYSTEM_OUTPUT
    assert event.text == "Tell me about your project."


def test_transcript_event_rejects_bad_confidence():
    with pytest.raises(ValidationError):
        TranscriptEvent(
            id="tr_1",
            timestamp=1.2,
            source="mic_input",
            speaker="candidate",
            text="hello",
            is_final=True,
            confidence=1.2,
        )

