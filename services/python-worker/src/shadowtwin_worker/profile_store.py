from __future__ import annotations

import json
import re

from shadowtwin_worker.config import get_settings
from shadowtwin_worker.documents.extractors import heuristic_profile
from shadowtwin_worker.models import CandidateProfile, ProfileItemDeleteRequest, ProfileItemRequest, ProfileItemUpdateRequest
from shadowtwin_worker.profile_evidence_store import ProfileEvidenceStore
from shadowtwin_worker.rag.store import RagStore
from shadowtwin_worker.skill_normalization import canonicalize_skill_list


class ProfileStore:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.path = self.settings.data_dir / "profiles" / "profile.json"

    def get(self) -> CandidateProfile:
        if not self.path.exists():
            return CandidateProfile()
        return CandidateProfile.model_validate(json.loads(self.path.read_text(encoding="utf-8")))

    def save(self, profile: CandidateProfile) -> CandidateProfile:
        profile = _normalize_profile_for_save(profile)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        RagStore().index_document("profile-default", profile.model_dump_json())
        return profile

    def merge_resume_text(self, text: str, source_name: str) -> CandidateProfile:
        current = self.get()
        extracted = heuristic_profile(text, source_name)
        merged = current.model_copy(
            update={
                "name": current.name or extracted.name,
                "education": _merge(current.education, extracted.education),
                "skills": _merge(current.skills, extracted.skills),
                "projects": current.projects + extracted.projects,
                "work_experience": _merge(current.work_experience, extracted.work_experience),
            }
        )
        return self.save(merged)

    def add_notes(self, notes: str) -> CandidateProfile:
        current = self.get()
        lines = [line.strip(" -") for line in notes.splitlines() if line.strip(" -")]
        update = {
            "interview_insights": _merge(current.interview_insights, lines or [notes.strip()]),
            "summary_notes": "\n".join(part for part in [current.summary_notes, notes.strip()] if part).strip(),
        }
        return self.save(current.model_copy(update=update))

    def add_item(self, payload: ProfileItemRequest) -> CandidateProfile:
        current = self.get()
        values = list(getattr(current, payload.category))
        candidates = canonicalize_skill_list([payload.value]) if payload.category == "skills" else [payload.value.strip()]
        values = _merge_profile_values(values, candidates, payload.category)
        saved = self.save(current.model_copy(update={payload.category: values}))
        for candidate in candidates:
            ProfileEvidenceStore().add_confirmed_item(category=payload.category, value=candidate)
        return saved

    def delete_item(self, payload: ProfileItemDeleteRequest) -> CandidateProfile:
        current = self.get()
        target = payload.value.strip().lower()
        values = [item for item in getattr(current, payload.category) if item.strip().lower() != target]
        return self.save(current.model_copy(update={payload.category: values}))

    def update_item(self, payload: ProfileItemUpdateRequest) -> CandidateProfile:
        current = self.get()
        original = payload.original_value.strip().lower()
        original_values = [item for item in getattr(current, payload.original_category) if item.strip().lower() != original]
        update = {payload.original_category: original_values}

        next_value = payload.value.strip()
        if next_value:
            target_values = list(original_values if payload.category == payload.original_category else getattr(current, payload.category))
            candidates = canonicalize_skill_list([next_value]) if payload.category == "skills" else [next_value]
            update[payload.category] = _merge_profile_values(target_values, candidates, payload.category)
            for candidate in candidates:
                ProfileEvidenceStore().add_confirmed_item(category=payload.category, value=candidate)

        return self.save(current.model_copy(update=update))


def _normalize_profile_for_save(profile: CandidateProfile) -> CandidateProfile:
    projects = [
        project.model_copy(
            update={
                "tools": canonicalize_skill_list(project.tools),
                "keywords": canonicalize_skill_list(project.keywords),
            }
        )
        for project in profile.projects
    ]
    return profile.model_copy(
        update={
            "skills": canonicalize_skill_list(profile.skills),
            "projects": projects,
        }
    )


def _merge(left: list[str], right: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in [*left, *right]:
        key = item.lower().strip()
        if key and key not in seen:
            seen.add(key)
            output.append(item)
    return output


def _merge_profile_values(left: list[str], right: list[str], category: str) -> list[str]:
    output = [item.strip() for item in left if item.strip()]
    for item in right:
        candidate = item.strip()
        if not candidate:
            continue
        duplicate_index = _similar_profile_index(output, candidate, category)
        if duplicate_index >= 0:
            output[duplicate_index] = _prefer_profile_value(output[duplicate_index], candidate)
        else:
            output.append(candidate)
    return output


def _similar_profile_index(items: list[str], candidate: str, category: str) -> int:
    candidate_key = _profile_identity_key(candidate, category)
    candidate_tokens = _profile_tokens(candidate)
    for index, item in enumerate(items):
        item_key = _profile_identity_key(item, category)
        if item_key and item_key == candidate_key:
            return index
        if category == "skills":
            continue
        if category in {"skills", "education"} and candidate_key and item_key and (candidate_key in item_key or item_key in candidate_key):
            return index
        overlap = _token_overlap(candidate_tokens, _profile_tokens(item))
        if overlap >= (0.62 if category == "work_experience" else 0.72):
            return index
    return -1


def _profile_identity_key(value: str, category: str) -> str:
    text = " ".join(value.lower().split())
    for prefix in ("role:", "actions:", "tools:", "impact:", "degree:", "school:", "field:", "dates:", "skills:"):
        text = text.replace(prefix, " ")
    if category == "education":
        text = text.split("|", 1)[0].split(",", 1)[0].split(" - ", 1)[0]
    elif category == "skills":
        text = text.replace("skills", " ").replace("tools", " ")
    elif category == "work_experience":
        parts = [part.strip() for part in re_split_profile(text) if part.strip()]
        text = " ".join(parts[:2]) if parts else text[:120]
    return "".join(ch for ch in text if ch.isalnum() or ch.isspace()).strip()[:140]


def re_split_profile(text: str) -> list[str]:
    import re

    return re.split(r"\s*(?:\||;|\n|, role:|, actions:|, tools:|, impact:)\s*", text)


def _profile_tokens(value: str) -> set[str]:
    import re

    stop = {"and", "the", "with", "for", "from", "role", "actions", "tools", "impact", "skills", "education", "work", "experience"}
    return {token for token in re.findall(r"[a-z0-9+#.]{3,}", value.lower()) if token not in stop}


def _token_overlap(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / max(1, min(len(left), len(right)))


def _prefer_profile_value(existing: str, candidate: str) -> str:
    if _profile_value_adds_detail(existing, candidate):
        return candidate
    if len(candidate) <= len(existing):
        return existing
    if any(marker in candidate.lower() for marker in ("impact:", "tools:", "dates:", "gpa", "%", "confirmed")):
        return candidate
    return candidate if len(candidate.split()) > len(existing.split()) + 4 else existing


def _profile_value_adds_detail(existing: str, candidate: str) -> bool:
    existing_fields = _profile_field_map(existing)
    candidate_fields = _profile_field_map(candidate)
    if not candidate_fields:
        return False
    for key, value in candidate_fields.items():
        if not _usable_profile_detail(value):
            continue
        current = existing_fields.get(key, "")
        if not _usable_profile_detail(current):
            return True
        if key == "gpa" and _normalize_gpa_detail(value) != _normalize_gpa_detail(current):
            return True
    return False


def _profile_field_map(value: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in value.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip().lower()
        if key and len(key) <= 32:
            fields[key] = val.strip()
    return fields


def _usable_profile_detail(value: str) -> bool:
    cleaned = " ".join(value.split()).strip().lower()
    return bool(cleaned and cleaned not in {"n/a", "na", "none", "null", "unknown", "not applicable", "not specified"})


def _normalize_gpa_detail(value: str) -> str:
    match = re.search(r"[0-4](?:\.\d{1,3})?", value)
    return f"{float(match.group(0)):g}" if match else " ".join(value.lower().split())
