from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from shadowtwin_worker.config import get_settings
from shadowtwin_worker.models import PracticeQuestionRecord, PracticeQuestionSaveRequest, PracticeQuestionUpdateRequest


class PracticeQuestionStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_settings().data_dir / "practice" / "questions.json"

    def list(self) -> list[PracticeQuestionRecord]:
        return [PracticeQuestionRecord.model_validate(item) for item in self._read_items()]

    def save(self, payload: PracticeQuestionSaveRequest) -> PracticeQuestionRecord:
        items = self._read_items()
        now = datetime.now(timezone.utc).isoformat()
        question_id = _question_id(payload.text, payload.jd_id)
        record = PracticeQuestionRecord(
            id=question_id,
            jd_id=payload.jd_id,
            source=payload.source,
            type=payload.type,
            difficulty=payload.difficulty,
            text=" ".join(payload.text.strip().split()),
            goal=payload.goal.strip(),
            created_at=now,
        )
        items = [item for item in items if item.get("id") != question_id]
        items.append(record.model_dump())
        self._write_items(items)
        return record

    def update(self, question_id: str, payload: PracticeQuestionUpdateRequest) -> PracticeQuestionRecord:
        items = self._read_items()
        index = next((idx for idx, item in enumerate(items) if item.get("id") == question_id), -1)
        if index == -1:
            raise FileNotFoundError(question_id)

        current = PracticeQuestionRecord.model_validate(items[index])
        update = {}
        fields = payload.model_fields_set
        if "text" in fields and payload.text is not None:
            update["text"] = " ".join(payload.text.strip().split())
        if "jd_id" in fields:
            update["jd_id"] = payload.jd_id
        if "source" in fields and payload.source is not None:
            update["source"] = payload.source.strip() or current.source
        if "type" in fields and payload.type is not None:
            update["type"] = payload.type.strip() or current.type
        if "difficulty" in fields and payload.difficulty is not None:
            update["difficulty"] = payload.difficulty
        if "goal" in fields and payload.goal is not None:
            update["goal"] = payload.goal.strip()

        record = current.model_copy(update=update)
        items[index] = record.model_dump()
        self._write_items(items)
        return record

    def delete(self, question_id: str) -> bool:
        items = self._read_items()
        next_items = [item for item in items if item.get("id") != question_id]
        self._write_items(next_items)
        return len(next_items) != len(items)

    def _read_items(self) -> list[dict]:
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data["items"]
        return []

    def _write_items(self, items: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "items": items,
        }
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _question_id(text: str, jd_id: str | None) -> str:
    digest = hashlib.sha1(f"{jd_id or 'global'}:{text.strip().lower()}".encode("utf-8")).hexdigest()[:14]
    return f"question_{digest}"
