from __future__ import annotations

import time

import numpy as np
from fastapi.testclient import TestClient

from shadowtwin_worker.api import app
from shadowtwin_worker.audio.events import is_duplicate_transcript
from shadowtwin_worker.audio.live_capture import LiveCaptureManager
from shadowtwin_worker.config import get_settings
from shadowtwin_worker.models import AudioCaptureRequest, AudioCaptureStopRequest, AudioProbeRequest, AudioSource, TranscriptEvent


def test_text_ingest_indexes_resume_and_returns_profile():
    client = TestClient(app)
    response = client.post(
        "/documents/text",
        json={
            "name": "resume.md",
            "document_type": "resume",
            "text": "Jane Doe\nSkills: Python, SQL, Svelte\nProjects\nBuilt a local interview copilot.",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document_id"]
    assert body["chunks_indexed"] == 1
    assert "Python" in body["profile"]["skills"]
    listed = client.get("/documents")
    assert listed.status_code == 200
    assert any(item["document_id"] == body["document_id"] for item in listed.json())

    detail = client.get(f"/documents/{body['document_id']}")
    assert detail.status_code == 200
    assert "Jane Doe" in detail.json()["text"]

    patched = client.patch(
        f"/documents/{body['document_id']}",
        json={"name": "resume-updated.md", "document_type": "notes", "text": "Updated Profile note with Python evidence."},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "resume-updated.md"
    assert patched.json()["document_type"] == "notes"

    deleted = client.delete(f"/documents/{body['document_id']}")
    assert deleted.status_code == 200
    assert all(item["document_id"] != body["document_id"] for item in client.get("/documents").json())


def test_profile_intake_file_returns_diagnostics_without_merging_profile():
    client = TestClient(app)
    resume_text = "\n".join(
        [
            "XIAOYU HAN",
            "EDUCATION",
            "Washington University in St. Louis",
            "SKILLS",
            "Tools: Power BI, Power Query, Excel VBA, Python, MySQL, SQL, Tableau",
            "EXPERIENCE",
            "Danovo Energy Solutions",
            "Built Power BI dashboards used by 60+ stakeholders and automated reporting workflows.",
            "PROJECT",
            "E-commerce User Behavior Analysis",
            "Found the highest user conversion path by analyzing user behavior.",
        ]
    )
    path = get_settings().data_dir / "resume.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(resume_text, encoding="utf-8")

    response = client.post("/profile/intake", json={"content": str(path), "source_type": "auto"})

    assert response.status_code == 200
    body = response.json()
    assert body["source_type"] == "file"
    assert body["document_type"] == "resume"
    assert body["chunks_indexed"] > 0
    assert body["word_count"] > 10
    assert body["section_count"] >= 4
    assert any(item.startswith("Skills:") for item in body["review"]["profile_updates"])
    assert client.get("/profile").json()["skills"] == []


def test_profile_intake_auto_detects_text_like_file_types():
    client = TestClient(app)
    csv_path = get_settings().data_dir / "profile-evidence.csv"
    html_path = get_settings().data_dir / "profile-evidence.html"
    csv_path.write_text("section,value\nskills,Python and SQL\nproject,Built evidence workflows", encoding="utf-8")
    html_path.write_text("<h1>Project Evidence</h1><p>Built analytics dashboards and documented impact.</p>", encoding="utf-8")

    csv_response = client.post("/profile/intake", json={"content": str(csv_path), "source_type": "auto"})
    html_response = client.post("/profile/intake", json={"content": str(html_path), "source_type": "auto"})

    assert csv_response.status_code == 200
    assert csv_response.json()["source_type"] == "file"
    assert html_response.status_code == 200
    assert html_response.json()["source_type"] == "file"


def test_url_ingest_uses_visible_text(monkeypatch):
    def fake_fetch_visible_text(url: str) -> tuple[str, str]:
        assert url == "https://example.com/profile"
        return "profile-page", "Jane Doe\nSkills: Python, FastAPI\nProjects\nBuilt a desktop assistant."

    monkeypatch.setattr("shadowtwin_worker.api.fetch_visible_text", fake_fetch_visible_text)
    client = TestClient(app)
    response = client.post(
        "/documents/url",
        json={"url": "https://example.com/profile", "document_type": "resume"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document_id"]
    assert "Python" in body["profile"]["skills"]


def test_url_ingest_blocked_link_is_saved_as_notes(monkeypatch):
    def blocked_fetch_visible_text(url: str) -> tuple[str, str]:
        assert url == "https://www.linkedin.com/in/example"
        raise RuntimeError("Invalid status code '999 <none>'")

    monkeypatch.setattr("shadowtwin_worker.api.fetch_visible_text", blocked_fetch_visible_text)
    client = TestClient(app)
    response = client.post(
        "/documents/url",
        json={"url": "https://www.linkedin.com/in/example", "document_type": "resume"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document_id"]
    assert body["profile"] is None
    document = client.get(f"/documents/{body['document_id']}").json()
    assert document["document_type"] == "notes"
    assert "could not read this link" in document["text"]


def test_transcript_event_endpoint_preserves_source():
    client = TestClient(app)
    response = client.post(
        "/transcripts/events",
        json={
            "id": "tr_1",
            "timestamp": 2.0,
            "source": "system_output",
            "speaker": "interviewer",
            "text": "Can you walk me through your resume?",
            "is_final": True,
            "confidence": 0.9,
        },
    )

    assert response.status_code == 200
    assert response.json()["source"] == "system_output"


def test_audio_capture_start_accepts_tauri_cors_preflight():
    client = TestClient(app)
    response = client.options(
        "/audio/capture/start",
        headers={
            "Origin": "http://tauri.localhost",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://tauri.localhost"


def test_partial_transcript_is_replaced_by_final_event():
    client = TestClient(app)
    partial = {
        "id": "cap_system_1",
        "timestamp": 1.0,
        "source": "system_output",
        "speaker": "interviewer",
        "text": "Tell me",
        "is_final": False,
        "confidence": 0.55,
    }
    final = {**partial, "text": "Tell me about your project.", "is_final": True, "confidence": 0.8}

    assert client.post("/transcripts/events", json=partial).status_code == 200
    assert client.post("/transcripts/events", json=final).status_code == 200
    session = client.get("/sessions/default").json()

    matching = [item for item in session["transcripts"] if item["id"] == "cap_system_1"]
    assert len(matching) == 1
    assert matching[0]["is_final"]
    assert matching[0]["text"] == "Tell me about your project."


def test_final_transcript_does_not_downgrade_longer_partial():
    client = TestClient(app)
    partial = {
        "id": "cap_system_downgrade",
        "timestamp": 15.0,
        "source": "system_output",
        "speaker": "interviewer",
        "text": "I use methods such as dynamic foam analysis and rheology to understand the mechanisms behind foam formation and foam stability.",
        "is_final": False,
        "confidence": 0.55,
    }
    final = {
        **partial,
        "text": "understand the mechanisms behind foam formation and foam stability.",
        "is_final": True,
        "confidence": 0.8,
    }

    assert client.post("/transcripts/events", json=partial).status_code == 200
    assert client.post("/transcripts/events", json=final).status_code == 200
    session = client.get("/sessions/default").json()

    matching = [item for item in session["transcripts"] if item["id"] == "cap_system_downgrade"]
    assert len(matching) == 1
    assert matching[0]["is_final"]
    assert matching[0]["text"] == partial["text"]


def test_transcript_translate_endpoint_returns_bilingual_helper(monkeypatch):
    class FakeAdapter:
        is_mock = True

    monkeypatch.setattr("shadowtwin_worker.translation.DeepSeekAdapter", lambda: FakeAdapter())
    client = TestClient(app)
    response = client.post(
        "/transcripts/translate",
        json={"text": "Can you explain your foam stability research?", "target_language": "Chinese"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_language"] == "English"
    assert body["target_language"] == "Chinese"
    assert body["translated_text"]


def test_echo_duplicate_detection_requires_different_sources_and_close_time():
    system_event = TranscriptEvent(
        id="sys",
        timestamp=10.0,
        source="system_output",
        speaker="interviewer",
        text="Tell me about your project.",
        is_final=True,
        confidence=0.9,
    )
    mic_event = TranscriptEvent(
        id="mic",
        timestamp=11.0,
        source="mic_input",
        speaker="candidate",
        text="Tell me about your project",
        is_final=True,
        confidence=0.7,
    )

    assert is_duplicate_transcript(system_event, mic_event)


def test_live_capture_manager_emits_transcript_without_saving_audio():
    captured: list[TranscriptEvent] = []

    def record_chunk(source: AudioSource, device_name: str | None, sample_rate: int, frames: int) -> np.ndarray:
        time.sleep(0.01)
        return np.full(min(frames, 1600), 0.05, dtype=np.float32)

    def transcribe_chunk(
        samples: np.ndarray,
        sample_rate: int,
        source: AudioSource,
        model_size: str,
        offset_seconds: float,
    ) -> list[TranscriptEvent]:
        return [
            TranscriptEvent(
                id="live_1",
                timestamp=offset_seconds,
                source=source,
                speaker="interviewer",
                text="Can you walk me through your most relevant project?",
                is_final=True,
                confidence=0.8,
            )
        ]

    manager = LiveCaptureManager(record_chunk=record_chunk, transcribe_chunk=transcribe_chunk, on_event=captured.append)
    started = manager.start(AudioCaptureRequest(source=AudioSource.SYSTEM_OUTPUT, chunk_seconds=1, energy_threshold=0.001))
    assert started.active

    deadline = time.time() + 1.0
    while not captured and time.time() < deadline:
        time.sleep(0.02)

    stopped = manager.stop(AudioCaptureStopRequest(source=AudioSource.SYSTEM_OUTPUT))
    assert captured
    assert captured[0].source == AudioSource.SYSTEM_OUTPUT
    assert stopped.events_emitted >= 1


def test_live_capture_probe_reports_signal_without_transcription():
    def record_chunk(source: AudioSource, device_name: str | None, sample_rate: int, frames: int) -> np.ndarray:
        return np.full(frames, 0.02, dtype=np.float32)

    manager = LiveCaptureManager(record_chunk=record_chunk, transcribe_chunk=lambda *args: [], on_event=lambda event: None)
    result = manager.probe(AudioProbeRequest(source=AudioSource.MIC_INPUT, duration_seconds=0.25))

    assert result.source == AudioSource.MIC_INPUT
    assert result.has_signal
    assert result.frames > 0


def test_audio_status_reports_asr_runtime():
    client = TestClient(app)
    response = client.get("/audio/status")

    assert response.status_code == 200
    stack = response.json()["stack"]
    assert stack["asr_preferred_device"] in {"auto", "cuda", "cpu"}
    assert "asr_active_device" in stack
    assert "asr_cuda_ready" in stack
