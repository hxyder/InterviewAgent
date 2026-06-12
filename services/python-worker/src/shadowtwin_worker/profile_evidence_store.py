from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime

from shadowtwin_worker.config import get_settings
from shadowtwin_worker.models import ProfileCandidateUpdate, ProfileCategory, ProfileEvidence, SourceRecord
from shadowtwin_worker.skill_normalization import canonicalize_skill_list, extract_known_skills


_CATEGORY_TYPE: dict[str, str] = {
    "education": "education",
    "skills": "skill",
    "research_focus": "research",
    "publications": "publication",
    "work_experience": "work_project",
    "teaching": "teaching",
    "awards": "award",
    "behavioral_stories": "story",
    "interview_insights": "insight",
}


class ProfileEvidenceStore:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.root = self.settings.data_dir / "profile_evidence"
        self.path = self.root / "evidence.json"
        self.sources_path = self.root / "sources.json"
        self.root.mkdir(parents=True, exist_ok=True)

    def list(self, *, status: str | None = None) -> list[ProfileEvidence]:
        items = [ProfileEvidence.model_validate(item) for item in self._read_items()]
        if status:
            items = [item for item in items if item.status == status]
        return sorted(items, key=lambda item: item.updated_at, reverse=True)

    def confirmed(self) -> list[ProfileEvidence]:
        return self.list(status="confirmed")

    def stage_candidates(
        self,
        candidates: list[ProfileCandidateUpdate],
        *,
        source_id: str,
        source_name: str,
        source_type: str,
        raw_text: str = "",
    ) -> list[ProfileCandidateUpdate]:
        if not candidates:
            return []
        self.upsert_source(source_id=source_id, title=source_name, source_type=source_type, raw_text=raw_text, trust_level="ai_extracted")
        evidence_items = self._read_items()
        by_id = {str(item.get("id", "")): item for item in evidence_items}
        output: list[ProfileCandidateUpdate] = []
        for candidate in candidates:
            evidence = evidence_from_candidate(candidate, source_ids=[source_id], status="candidate")
            if evidence.id in by_id:
                previous = ProfileEvidence.model_validate(by_id[evidence.id])
                evidence = evidence.model_copy(
                    update={
                        "created_at": previous.created_at,
                        "status": previous.status,
                        "source_ids": _dedupe([*previous.source_ids, *evidence.source_ids]),
                    }
                )
            by_id[evidence.id] = evidence.model_dump(mode="json")
            output.append(
                candidate.model_copy(
                    update={
                        "id": candidate.id,
                        "evidence_id": evidence.id,
                        "status": evidence.status,
                        "source_ids": evidence.source_ids,
                        "extracted_fields": evidence_fields(evidence),
                        "missing_details": evidence.missing_details,
                        "recommended_action": "ask_follow_up" if evidence.missing_details else "confirm",
                    }
                )
            )
        self._write_items(list(by_id.values()))
        return output

    def add_confirmed_item(self, *, category: ProfileCategory, value: str, source_id: str = "manual-profile-item") -> ProfileEvidence:
        self.upsert_source(source_id=source_id, title="Manual Profile item", source_type="manual", raw_text=value, trust_level="user_confirmed")
        candidate = ProfileCandidateUpdate(
            id=_stable_id("profile_candidate", category, value),
            category=category,
            title=_title_for_value(category, value),
            content=value,
            optimized_content=value,
            confidence="high",
            source_name="Manual Profile item",
            follow_up_questions=[],
        )
        evidence = evidence_from_candidate(candidate, source_ids=[source_id], status="confirmed")
        evidence = evidence.model_copy(update={"confidence": 1.0, "strength": _strength_for_content(value), "missing_details": []})
        self.upsert(evidence)
        return evidence

    def upsert_source(self, *, source_id: str, title: str, source_type: str, raw_text: str, trust_level: str) -> SourceRecord:
        sources = self._read_sources()
        now = _now()
        source = SourceRecord(
            id=source_id or _stable_id("source", title, raw_text),
            source_type=_source_type(source_type),
            title=title or "Profile source",
            raw_text=raw_text,
            trust_level=_trust_level(trust_level),
            created_at=sources.get(source_id, {}).get("created_at", now) if source_id else now,
            extracted_at=now,
        )
        sources[source.id] = source.model_dump(mode="json")
        self._write_sources(sources)
        return source

    def upsert(self, evidence: ProfileEvidence) -> ProfileEvidence:
        items = self._read_items()
        by_id = {str(item.get("id", "")): item for item in items}
        by_id[evidence.id] = evidence.model_dump(mode="json")
        self._write_items(list(by_id.values()))
        return evidence

    def transition(self, evidence_id: str, status: str, *, content: str | None = None) -> ProfileEvidence:
        items = self._read_items()
        for index, raw in enumerate(items):
            evidence = ProfileEvidence.model_validate(raw)
            if evidence.id != evidence_id:
                continue
            if status not in _allowed_next_statuses(evidence.status):
                raise ValueError(f"Invalid evidence transition: {evidence.status} -> {status}")
            updates: dict[str, object] = {"status": status, "updated_at": _now()}
            if content is not None and content.strip():
                updates["content"] = content.strip()
                updates["strength"] = _strength_for_content(content)
                updates["missing_details"] = missing_details_for_content(evidence.category, content)
            if status == "confirmed":
                updates["confidence"] = max(evidence.confidence, 0.92)
                updates["missing_details"] = []
            items[index] = evidence.model_copy(update=updates).model_dump(mode="json")
            self._write_items(items)
            return ProfileEvidence.model_validate(items[index])
        raise FileNotFoundError(evidence_id)

    def _read_items(self) -> list[dict]:
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("items", [])

    def _write_items(self, items: list[dict]) -> None:
        self.path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    def _read_sources(self) -> dict[str, dict]:
        if not self.sources_path.exists():
            return {}
        data = json.loads(self.sources_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "items" in data:
            return {str(item.get("id")): item for item in data.get("items", []) if item.get("id")}
        return data if isinstance(data, dict) else {}

    def _write_sources(self, sources: dict[str, dict]) -> None:
        self.sources_path.write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")


def evidence_from_candidate(candidate: ProfileCandidateUpdate, *, source_ids: list[str], status: str = "candidate") -> ProfileEvidence:
    value = (candidate.optimized_content or candidate.content).strip()
    tools = extract_known_skills(value)
    skills = canonicalize_skill_list([value]) if candidate.category == "skills" else tools
    fields = _field_map(value)
    now = _now()
    return ProfileEvidence(
        id=_stable_id("evidence", candidate.category, candidate.title, value, *source_ids),
        type=_CATEGORY_TYPE.get(candidate.category, "insight"),  # type: ignore[arg-type]
        status=status,  # type: ignore[arg-type]
        title=candidate.title or _title_for_value(candidate.category, value),
        canonical_name=skills[0] if candidate.category == "skills" and skills else "",
        category=candidate.category,
        source_ids=source_ids,
        confidence={"high": 0.84, "medium": 0.62, "low": 0.42}.get(candidate.confidence, 0.55),
        strength=_strength_for_content(value),
        tools=tools,
        skills=skills,
        domains=_domains_for_text(value),
        actions=_actions_for_text(value),
        metrics=_metrics_for_text(value),
        impact=fields.get("impact", ""),
        context=fields.get("company/context", "") or fields.get("details", ""),
        dates=fields.get("dates", ""),
        company=fields.get("company/context", ""),
        role=fields.get("role", ""),
        location=fields.get("location", ""),
        interview_use_cases=_interview_use_cases(value, skills or tools),
        content=value,
        missing_details=missing_details_for_content(candidate.category, value),
        follow_up_questions=candidate.follow_up_questions,
        created_at=now,
        updated_at=now,
    )


def evidence_fields(evidence: ProfileEvidence) -> list[str]:
    fields = []
    if evidence.role:
        fields.append(f"Role: {evidence.role}")
    if evidence.company:
        fields.append(f"Context: {evidence.company}")
    if evidence.tools:
        fields.append(f"Tools: {', '.join(evidence.tools[:6])}")
    if evidence.metrics:
        fields.append(f"Metrics: {', '.join(evidence.metrics[:3])}")
    if evidence.impact:
        fields.append(f"Impact: {evidence.impact}")
    return fields or [evidence.title]


def missing_details_for_content(category: str, value: str) -> list[str]:
    lower = value.lower()
    missing: list[str] = []
    if category in {"work_experience", "behavioral_stories"}:
        if not any(token in lower for token in ("impact:", "result", "reduced", "improved", "increased", "%", "hours", "users", "leaders")):
            missing.append("metric or business impact")
        if not any(token in lower for token in ("stakeholder", "leader", "team", "client", "user", "customer", "audience")):
            missing.append("audience or stakeholder")
        if "role:" not in lower and category == "work_experience":
            missing.append("role/context")
    if category == "skills" and not any(token in lower for token in ("evidence", "used", "built", "created", "analyzed", "tools:")):
        missing.append("confirmed usage evidence")
    return missing[:4]


def _allowed_next_statuses(status: str) -> set[str]:
    if status == "candidate":
        return {"confirmed", "needs_clarification", "rejected"}
    if status == "needs_clarification":
        return {"confirmed", "rejected", "updated"}
    if status == "confirmed":
        return {"archived", "updated"}
    if status == "updated":
        return {"confirmed", "archived"}
    return set()


def _stable_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha1("|".join(part.strip().lower() for part in parts if part).encode("utf-8")).hexdigest()[:14]
    return f"{prefix}_{digest}"


def _title_for_value(category: str, value: str) -> str:
    fields = _field_map(value)
    if category == "skills":
        skills = canonicalize_skill_list([value])
        return skills[0] if skills else "Technical skill"
    if fields.get("role"):
        return fields["role"]
    first = " ".join(value.split()).split(".", 1)[0].strip()
    return (first or category.replace("_", " ").title())[:100]


def _field_map(value: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in value.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip().lower()
        if key and len(key) <= 40:
            fields[key] = val.strip()
    return fields


def _strength_for_content(value: str) -> str:
    lower = value.lower()
    has_metric = bool(_metrics_for_text(value))
    has_action = bool(_actions_for_text(value))
    has_context = any(token in lower for token in ("role:", "company/context:", "stakeholder", "leader", "client", "team", "user"))
    if has_metric and has_action and has_context:
        return "strong"
    if has_action and (has_metric or has_context):
        return "medium"
    return "thin"


def _actions_for_text(value: str) -> list[str]:
    actions = []
    for term in ("built", "created", "analyzed", "led", "owned", "managed", "automated", "designed", "improved", "reduced", "presented", "collaborated"):
        if re.search(rf"\b{term}\b", value, flags=re.IGNORECASE):
            actions.append(term)
    return actions[:8]


def _metrics_for_text(value: str) -> list[str]:
    metrics = re.findall(r"\b\d+(?:\.\d+)?\s*(?:%|hours?|users?|leaders?|dashboards?|reports?|weeks?|months?)\b", value, flags=re.IGNORECASE)
    metrics.extend(re.findall(r"\b\d+(?:\.\d+)?%", value))
    return _dedupe(metrics)[:6]


def _domains_for_text(value: str) -> list[str]:
    lower = value.lower()
    domains = []
    for needle, label in (
        ("legal", "Legal"),
        ("finance", "Finance"),
        ("project management", "Project Management"),
        ("analytics", "Analytics"),
        ("research", "Research"),
        ("dashboard", "Business Intelligence"),
    ):
        if needle in lower:
            domains.append(label)
    return _dedupe(domains)


def _interview_use_cases(value: str, skills: list[str]) -> list[str]:
    use_cases = []
    if any(skill in {"Power BI", "Tableau", "BI Reporting", "KPI Reporting"} for skill in skills):
        use_cases.append("dashboard or reporting story")
    if "stakeholder" in value.lower():
        use_cases.append("stakeholder communication")
    if _metrics_for_text(value):
        use_cases.append("impact or metric answer")
    return use_cases[:4]


def _source_type(value: str) -> str:
    if value in {"user_note", "resume", "file", "link", "image", "interview_transcript", "practice_answer", "manual", "jd"}:
        return value
    if value == "text":
        return "user_note"
    return "file" if value else "user_note"


def _trust_level(value: str) -> str:
    return value if value in {"user_confirmed", "ai_extracted", "external_public", "unverified"} else "unverified"


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = item.lower().strip()
        if key and key not in seen:
            seen.add(key)
            output.append(item.strip())
    return output


def _now() -> str:
    return datetime.now(UTC).isoformat()
