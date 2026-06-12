from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from shadowtwin_worker.config import get_settings
from shadowtwin_worker.models import AnswerPayload, InterviewAnswerReviewRequest, InterviewAnswerReviewResponse, SessionSummaryResponse, TranscriptEvent


class SessionStore:
    def __init__(self, session_id: str = "default") -> None:
        self.settings = get_settings()
        self.session_id = session_id
        self.path = self.settings.data_dir / "sessions" / f"{session_id}.json"

    def append_transcript(self, event: TranscriptEvent) -> None:
        if not self.settings.store_transcript:
            return
        data = self._load()
        transcripts = data.setdefault("transcripts", [])
        existing = next((item for item in transcripts if item.get("id") == event.id), None)
        event = _merge_transcript_replacement(existing, event)
        transcripts[:] = [item for item in transcripts if item.get("id") != event.id]
        transcripts.append(event.model_dump(mode="json"))
        self._save(data)

    def append_answer(self, question: str, answer: AnswerPayload) -> None:
        data = self._load()
        data.setdefault("answers", []).append({"question": question, "answer": answer.model_dump(mode="json")})
        self._save(data)

    def append_review(self, request: InterviewAnswerReviewRequest, review: InterviewAnswerReviewResponse) -> None:
        data = self._load()
        data.setdefault("reviews", []).append(
            {
                "question": request.question,
                "answer": request.answer,
                "jd_id": request.jd_id,
                "source": request.source,
                "review": review.model_dump(mode="json"),
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        self._save(data)

    def delete_transcript(self, event_id: str) -> bool:
        data = self._load()
        transcripts = data.setdefault("transcripts", [])
        next_transcripts = [item for item in transcripts if item.get("id") != event_id]
        data["transcripts"] = next_transcripts
        self._save(data)
        return len(next_transcripts) != len(transcripts)

    def delete_answer(self, index: int) -> bool:
        data = self._load()
        answers = data.setdefault("answers", [])
        if index < 0 or index >= len(answers):
            return False
        del answers[index]
        self._save(data)
        return True

    def delete_review(self, index: int) -> bool:
        data = self._load()
        reviews = data.setdefault("reviews", [])
        if index < 0 or index >= len(reviews):
            return False
        del reviews[index]
        self._save(data)
        return True

    def clear(self) -> None:
        self._save({"session_id": self.session_id, "transcripts": [], "answers": [], "reviews": []})

    def read(self) -> dict:
        return self._load()

    def summary(self) -> SessionSummaryResponse:
        data = self._load()
        transcripts = data.get("transcripts", [])
        answers = data.get("answers", [])
        reviews = data.get("reviews", [])
        interviewer_questions = [
            item.get("text", "")
            for item in transcripts
            if item.get("source") == "system_output" and item.get("text") and item.get("is_final", True)
        ][-10:]
        candidate_notes = [
            item.get("text", "")
            for item in transcripts
            if item.get("source") == "mic_input" and item.get("text") and item.get("is_final", True)
        ][-10:]
        follow_up_prep = []
        for answer in answers[-5:]:
            payload = answer.get("answer", {})
            follow_up_prep.extend(payload.get("follow_up_prep", [])[:3])
        for review in reviews[-5:]:
            payload = review.get("review", {})
            follow_up_prep.extend(payload.get("follow_up_questions", [])[:3])
        suggested_profile_updates = []
        for note in candidate_notes[-5:]:
            if len(note.split()) >= 6:
                suggested_profile_updates.append(note)
        for review in reviews[-5:]:
            payload = review.get("review", {})
            suggested_profile_updates.extend(payload.get("profile_updates", [])[:2])
        return SessionSummaryResponse(
            session_id=self.session_id,
            transcript_count=len(transcripts),
            answer_count=len(answers),
            review_count=len(reviews),
            interviewer_questions=interviewer_questions,
            candidate_notes=candidate_notes,
            suggested_profile_updates=suggested_profile_updates[:8],
            follow_up_prep=follow_up_prep[:8],
        )

    def _load(self) -> dict:
        if not self.path.exists():
            return {"session_id": self.session_id, "transcripts": [], "answers": [], "reviews": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        data.setdefault("session_id", self.session_id)
        data.setdefault("transcripts", [])
        data.setdefault("answers", [])
        data.setdefault("reviews", [])
        return data

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _merge_transcript_replacement(existing: dict | None, incoming: TranscriptEvent) -> TranscriptEvent:
    if not existing:
        return incoming

    previous = TranscriptEvent.model_validate(existing)
    if previous.is_final and not incoming.is_final:
        return previous

    previous_text = " ".join(previous.text.split())
    incoming_text = " ".join(incoming.text.split())
    if not previous_text or not incoming_text:
        return incoming if incoming_text else previous.model_copy(update={"is_final": incoming.is_final or previous.is_final})

    if incoming.is_final:
        merged_text = _best_transcript_text(previous_text, incoming_text)
        confidence = max(previous.confidence, incoming.confidence)
        return incoming.model_copy(update={"text": merged_text, "confidence": confidence})

    if len(previous_text) > len(incoming_text) and _contains_text(previous_text, incoming_text):
        return previous
    return incoming


def _best_transcript_text(previous: str, incoming: str) -> str:
    if _contains_text(incoming, previous):
        return incoming
    if _contains_text(previous, incoming):
        return previous

    previous_words = previous.split()
    incoming_words = incoming.split()
    max_overlap = min(len(previous_words), len(incoming_words), 16)
    for size in range(max_overlap, 1, -1):
        if _normalize_words(previous_words[-size:]) == _normalize_words(incoming_words[:size]):
            return " ".join([*previous_words, *incoming_words[size:]])

    if len(incoming_words) < max(5, int(len(previous_words) * 0.55)):
        return previous
    return incoming


def _contains_text(container: str, fragment: str) -> bool:
    return _normalize_text(fragment) in _normalize_text(container)


def _normalize_words(words: list[str]) -> list[str]:
    return [_normalize_text(word) for word in words]


def _normalize_text(text: str) -> str:
    return "".join(char.lower() for char in text if char.isalnum() or "\u4e00" <= char <= "\u9fff")
