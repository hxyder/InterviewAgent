from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
import hashlib
from urllib.parse import urlparse

from shadowtwin_worker.config import get_settings
from shadowtwin_worker.documents.extractors import heuristic_jd
from shadowtwin_worker.documents.ingest import document_id_for, save_document
from shadowtwin_worker.llm.deepseek_adapter import DeepSeekAdapter
from shadowtwin_worker.models import InterviewerBrief, JdRecord, JdUpdateRequest, JobDescription, PublicSource
from shadowtwin_worker.rag.store import RagStore
from shadowtwin_worker.research.public_info import research_company_role, research_interviewers
from shadowtwin_worker.skill_normalization import canonicalize_skill, canonicalize_skill_list, extract_known_skills


class JdStore:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.root = self.settings.data_dir / "jds"
        self.root.mkdir(parents=True, exist_ok=True)

    def create_from_text(self, *, name: str, text: str, source_url: str = "") -> JdRecord:
        document_id = save_document(name, "jd", text)
        chunks = RagStore().index_document(document_id, _indexable_text(text, None, [], []))
        jd = _enrich_jd_with_research(_extract_jd(text, source_url=source_url), text, source_url, public_search=False)
        notes, focus = research_from_jd(jd, text, source_url)
        public_sources = public_sources_from_jd(jd, text=text, source_url=source_url, notes=notes)
        record = JdRecord(
            jd_id=document_id,
            document_id=document_id,
            source_url=source_url,
            source_name=name,
            jd=jd,
            raw_text=text,
            research_notes=notes,
            interview_focus=focus,
            public_sources=public_sources,
            status="ready" if chunks and _jd_has_signal(jd, text) else "needs_review",
            updated_at=_now(),
        )
        self.save(record)
        self._reindex(record)
        return record

    def list(self) -> list[JdRecord]:
        records: list[JdRecord] = []
        for path in self.root.glob("*.json"):
            try:
                records.append(self._read(path))
            except Exception:
                continue
        return sorted(records, key=lambda item: item.updated_at, reverse=True)

    def get(self, jd_id: str) -> JdRecord:
        path = self._path(jd_id)
        if not path.exists():
            raise FileNotFoundError(jd_id)
        return self._read(path)

    def update(self, jd_id: str, payload: JdUpdateRequest) -> JdRecord:
        record = self.get(jd_id)
        if payload.source_name is not None:
            record.source_name = payload.source_name
        if payload.source_url is not None:
            record.source_url = payload.source_url
        if payload.raw_text is not None:
            record.raw_text = payload.raw_text
            record.jd = _enrich_jd_with_research(_extract_jd(payload.raw_text, source_url=record.source_url), record.raw_text, record.source_url, public_search=False)
            record.research_notes, record.interview_focus = research_from_jd(record.jd, record.raw_text, record.source_url)
            record.public_sources = public_sources_from_jd(record.jd, text=record.raw_text, source_url=record.source_url, notes=record.research_notes)
            record.status = "ready" if record.raw_text.strip() and _jd_has_signal(record.jd, record.raw_text) else "needs_review"
        if payload.jd:
            record.jd = record.jd.model_copy(update=payload.jd)
            record.jd = _enrich_jd_with_research(record.jd, record.raw_text, record.source_url, public_search=False)
            record.research_notes, record.interview_focus = research_from_jd(record.jd, record.raw_text, record.source_url)
            record.public_sources = public_sources_from_jd(record.jd, text=record.raw_text, source_url=record.source_url, notes=record.research_notes)
            record.status = "ready" if record.raw_text.strip() and _jd_has_signal(record.jd, record.raw_text) else "needs_review"
        if payload.research_notes is not None:
            record.research_notes = payload.research_notes
        if payload.interview_focus is not None:
            record.interview_focus = payload.interview_focus
        if payload.status is not None:
            record.status = payload.status
        record.updated_at = _now()
        self.save(record)
        self._reindex(record)
        return record

    def research(self, jd_id: str) -> JdRecord:
        record = self.get(jd_id)
        record.jd = _enrich_jd_with_research(record.jd, record.raw_text, record.source_url, public_search=True)
        notes, focus = research_from_jd(record.jd, record.raw_text, record.source_url)
        record.research_notes = notes
        record.interview_focus = focus
        record.public_sources = public_sources_from_jd(record.jd, text=record.raw_text, source_url=record.source_url, notes=notes)
        record.status = "ready" if record.raw_text.strip() else "needs_review"
        record.updated_at = _now()
        self.save(record)
        self._reindex(record)
        return record

    def research_interviewers(self, jd_id: str, names: list[str]) -> tuple[JdRecord, list[InterviewerBrief]]:
        record = self.get(jd_id)
        briefs = research_interviewers(names, company=record.jd.company, role=record.jd.job_title)
        existing = {item.name.lower(): item for item in record.interviewer_research}
        for brief in briefs:
            existing[brief.name.lower()] = brief
        record.interviewer_research = list(existing.values())
        for brief in briefs:
            note = f"Interviewer prep: {brief.name} - {brief.role_guess}. {' '.join(brief.interview_angles[:2])}"
            if note not in record.research_notes:
                record.research_notes.append(note)
        record.research_notes = record.research_notes[:16]
        record.updated_at = _now()
        self.save(record)
        self._reindex(record)
        return record, briefs

    def delete(self, jd_id: str) -> None:
        path = self._path(jd_id)
        if path.exists():
            path.unlink()

    def save(self, record: JdRecord) -> None:
        record = _normalize_jd_record_for_save(record)
        self._path(record.jd_id).write_text(record.model_dump_json(indent=2), encoding="utf-8")

    def _path(self, jd_id: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in jd_id)
        return self.root / f"{safe}.json"

    def _read(self, path: Path) -> JdRecord:
        return JdRecord.model_validate(json.loads(path.read_text(encoding="utf-8")))

    def _reindex(self, record: JdRecord) -> None:
        RagStore().index_document(
            record.document_id,
            _indexable_text(record.raw_text, record.jd, record.research_notes, record.interview_focus),
        )


def research_from_jd(jd: JobDescription, text: str, source_url: str = "") -> tuple[list[str], list[str]]:
    company = jd.company or _company_from_url(source_url)
    title = jd.job_title or "target role"
    required = ", ".join(jd.required_skills[:6] or jd.preferred_skills[:6])
    responsibilities = "; ".join(jd.responsibilities[:4])
    notes = []
    if company:
        notes.append(f"Target company signal: {company}.")
    if title:
        notes.append(f"Target role signal: {title}.")
    if source_url:
        notes.append(f"Source link captured for later company research: {source_url}.")
    if required:
        notes.append(f"Skills to prepare against: {required}.")
    if responsibilities:
        notes.append(f"Role responsibilities to map stories to: {responsibilities}.")
    if jd.company_overview:
        notes.append(f"Company overview: {jd.company_overview}")
    if jd.public_research:
        notes.extend(jd.public_research[:3])
    if jd.similar_roles:
        notes.append(f"Similar role patterns to prepare against: {', '.join(jd.similar_roles[:4])}.")
    if not notes:
        notes.append("JD needs review: company, role, and skill signals were not clearly detected.")

    focus = [
        "Prepare one concise project story that maps directly to the top required skills.",
        "Prepare one behavioral story about ambiguity, ownership, or collaboration.",
        "Prepare questions about the team, success metrics, and the first 90 days.",
    ]
    if jd.likely_questions:
        focus.extend(jd.likely_questions[:3])
    if jd.market_interview_questions:
        focus.extend(jd.market_interview_questions[:4])
    if "research" in text.lower():
        focus.append("Prepare a short explanation of research methods, evidence, and impact.")
    if "customer" in text.lower() or "stakeholder" in text.lower():
        focus.append("Prepare an example of working with stakeholders or translating technical work.")
    return notes[:8], focus[:8]


def public_sources_from_jd(jd: JobDescription, *, text: str, source_url: str, notes: list[str]) -> list[PublicSource]:
    now = _now()
    sources: list[PublicSource] = []
    if source_url:
        sources.append(
            PublicSource(
                id=_source_id(source_url, "job"),
                url=source_url,
                title="Original job posting",
                domain=urlparse(source_url).netloc.lower().removeprefix("www."),
                source_type="official_job" if _looks_like_company_domain(source_url, jd.company) else "database",
                confidence=0.86 if _looks_like_company_domain(source_url, jd.company) else 0.58,
                retrieved_at=now,
                used_for=["JD parsing", "requirement extraction"],
                excerpt=" ".join(text.split())[:280],
            )
        )
    if jd.company:
        sources.append(
            PublicSource(
                id=_source_id(jd.company, "company"),
                title=f"{jd.company} company signal",
                domain=_company_domain_hint(jd.company, source_url),
                source_type="official_company" if _looks_like_company_domain(source_url, jd.company) else "background",
                confidence=0.72 if _looks_like_company_domain(source_url, jd.company) else 0.46,
                retrieved_at=now,
                used_for=["company context", "interview prep"],
                excerpt=jd.company_overview or next((note for note in notes if "company" in note.lower()), ""),
            )
        )
    for index, note in enumerate(notes):
        lower = note.lower()
        source_type = "background"
        confidence = 0.44
        if "official" in lower:
            source_type = "official_company"
            confidence = 0.78
        elif "public search failed" in lower or "needs verification" in lower:
            source_type = "unknown"
            confidence = 0.25
        sources.append(
            PublicSource(
                id=_source_id(note, str(index)),
                title="Research note",
                source_type=source_type,  # type: ignore[arg-type]
                confidence=confidence,
                retrieved_at=now,
                used_for=["market signal", "prep note"],
                excerpt=note[:280],
            )
        )
    deduped: dict[str, PublicSource] = {}
    for source in sources:
        deduped[source.id] = source
    return list(deduped.values())[:12]


def _enrich_jd_with_research(jd: JobDescription, text: str, source_url: str, *, public_search: bool) -> JobDescription:
    research = research_company_role(jd, source_url=source_url, text=text, public_search=public_search)
    return jd.model_copy(
        update={
            "company_overview": jd.company_overview or str(research.get("company_overview") or ""),
            "public_research": _merge_strings(jd.public_research, list(research.get("public_research") or []), limit=10),
            "similar_roles": _merge_strings(jd.similar_roles, list(research.get("similar_roles") or []), limit=10),
            "market_interview_questions": _merge_strings(
                jd.market_interview_questions,
                list(research.get("market_interview_questions") or []),
                limit=10,
            ),
        }
    )


def _extract_jd(text: str, source_url: str = "") -> JobDescription:
    fallback = heuristic_jd(text)
    llm = DeepSeekAdapter()
    if llm.is_mock:
        return fallback

    clipped = " ".join(text.split())
    if len(clipped) > 6500:
        clipped = clipped[:6500].rstrip() + "..."
    try:
        payload = llm.chat_json(
            [
                {
                    "role": "system",
                    "content": (
                        "You extract structured job description data for interview preparation. "
                        "Use only evidence present in the provided text. Do not invent company, title, skills, "
                        "benefits, responsibilities, or interviewer details. Categorize strictly: "
                        "responsibilities are duties/actions; required_skills are concrete tools, methods, or "
                        "capabilities; preferred_skills holds qualifications, education, years of experience, "
                        "eligibility, or nice-to-have requirements. Split mixed requirement sentences instead "
                        "of copying them into multiple categories."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Analyze this job description and return compact JSON with fields: company, job_title, "
                        "domain, company_overview, responsibilities, required_skills, preferred_skills, culture_signals, "
                        "likely_questions, matching_projects, public_research, similar_roles, market_interview_questions. "
                        "Company overview and public_research must only use text present in the JD, not outside knowledge. "
                        "Responsibilities, skills, qualifications, and questions must not be mixed. "
                        "Do not put degrees, years of experience, or employment eligibility in required_skills; put them "
                        "in preferred_skills for this legacy schema. Responsibilities and skills should be specific, "
                        "deduplicated, and useful for matching profile evidence. If the text is a blocked/login page, "
                        "leave uncertain fields empty and add a likely_questions item asking the user to paste the full JD.\n"
                        f"Source URL: {source_url}\nJob description text:\n{clipped}"
                    ),
                },
            ],
            temperature=0.1,
            max_tokens=1200,
        )
    except Exception:
        return fallback

    data = payload.get("jd") if isinstance(payload.get("jd"), dict) else payload
    if not isinstance(data, dict):
        return fallback
    jd = JobDescription(
        company=_clean_scalar(data.get("company")) or fallback.company,
        job_title=_clean_scalar(data.get("job_title")) or fallback.job_title,
        domain=_clean_scalar(data.get("domain")) or fallback.domain,
        company_overview=_clean_scalar(data.get("company_overview")) or fallback.company_overview,
        responsibilities=_merge_strings(data.get("responsibilities"), fallback.responsibilities, limit=10),
        required_skills=_merge_strings(data.get("required_skills"), fallback.required_skills, limit=12),
        preferred_skills=_merge_strings(data.get("preferred_skills"), fallback.preferred_skills, limit=12),
        culture_signals=_merge_strings(data.get("culture_signals"), fallback.culture_signals, limit=8),
        likely_questions=_merge_strings(data.get("likely_questions"), fallback.likely_questions, limit=8),
        matching_projects=_merge_strings(data.get("matching_projects"), fallback.matching_projects, limit=8),
        public_research=_merge_strings(data.get("public_research"), fallback.public_research, limit=8),
        similar_roles=_merge_strings(data.get("similar_roles"), fallback.similar_roles, limit=8),
        market_interview_questions=_merge_strings(data.get("market_interview_questions"), fallback.market_interview_questions, limit=8),
    )
    jd = _normalize_jd_sections(jd)
    return jd if _jd_has_signal(jd, text) else fallback


def _normalize_jd_sections(jd: JobDescription) -> JobDescription:
    responsibilities = _merge_strings(
        [item for item in jd.responsibilities if not _looks_like_qualification(item)],
        [],
        limit=10,
    )
    skill_candidates: list[str] = []
    qualification_candidates: list[str] = []
    for item in [*jd.required_skills, *jd.preferred_skills]:
        if _looks_like_qualification(item):
            qualification_candidates.append(item)
            skill_candidates.extend(_skill_terms_from_requirement(item))
        else:
            terms = _skill_terms_from_requirement(item)
            skill_candidates.extend(terms or [item])
    return jd.model_copy(
        update={
            "responsibilities": responsibilities,
            "required_skills": canonicalize_skill_list(skill_candidates)[:12],
            "preferred_skills": _merge_strings(qualification_candidates, [], limit=12),
            "likely_questions": _merge_strings(jd.likely_questions, [], limit=8),
            "culture_signals": _merge_strings(jd.culture_signals, [], limit=8),
        }
    )


def _normalize_jd_record_for_save(record: JdRecord) -> JdRecord:
    return record.model_copy(
        update={
            "jd": record.jd.model_copy(
                update={
                    "required_skills": canonicalize_skill_list(record.jd.required_skills)[:12],
                }
            )
        }
    )


def _looks_like_qualification(value: str) -> bool:
    lower = value.lower()
    return bool(
        any(term in lower for term in ("bachelor", "master", "degree", "gpa", "certification", "license", "authorized", "visa"))
        or "years of experience" in lower
        or "year experience" in lower
        or re.search(r"\b\d+\+?\s*(?:-|to)?\s*\d*\s*years?\b", lower)
    )


def _skill_terms_from_requirement(value: str) -> list[str]:
    known = extract_known_skills(value)
    if known:
        return known
    lower = value.lower()
    if len(value.split()) <= 4 and "," not in value and not _looks_like_qualification(value):
        canonical = canonicalize_skill(value)
        return [canonical] if canonical else []
    labels = {
        "excel": "Excel",
        "sql": "SQL",
        "tableau": "Tableau",
        "power bi": "Power BI",
        "python": "Python",
        "legal data analysis": "Legal data analysis",
        "data analysis": "Data analysis",
        "legal terminology": "Legal terminology",
        "communication": "Communication",
        "collaborat": "Cross-functional collaboration",
        "stakeholder": "Stakeholder communication",
        "reporting": "Reporting",
        "kpi": "KPI reporting",
        "forecast": "Forecasting",
    }
    found = [label for token, label in labels.items() if token in lower]
    if found:
        return _merge_strings(found, [], limit=8)
    if len(value.split()) <= 5 and not _looks_like_qualification(value):
        return [value]
    return []


def _clean_scalar(value: object) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip()[:160]


def _merge_strings(primary: object, fallback: list[str], *, limit: int) -> list[str]:
    values: list[str] = []
    if isinstance(primary, list):
        values.extend(str(item).strip() for item in primary)
    elif isinstance(primary, str) and primary.strip():
        values.append(primary.strip())
    values.extend(fallback)

    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        cleaned = " ".join(value.split()).strip()
        key = cleaned.lower()
        if not cleaned or key in seen:
            continue
        seen.add(key)
        output.append(cleaned[:240])
        if len(output) >= limit:
            break
    return output


def _jd_has_signal(jd: JobDescription, text: str) -> bool:
    lower = text.lower()
    return bool(
        jd.job_title
        or jd.company
        or jd.required_skills
        or jd.responsibilities
        or any(marker in lower for marker in ("requirements", "qualifications", "responsibilities", "what you will do"))
    )


def _indexable_text(text: str, jd: JobDescription | None, notes: list[str], focus: list[str]) -> str:
    parts = [text]
    if jd is not None:
        parts.append(jd.model_dump_json())
    parts.extend(notes)
    parts.extend(focus)
    return "\n".join(part for part in parts if part)


def _company_from_url(source_url: str) -> str:
    if not source_url:
        return ""
    host = urlparse(source_url).netloc.lower().removeprefix("www.")
    return host.split(".")[0].replace("-", " ").title()


def _source_id(value: str, salt: str) -> str:
    return f"source_{hashlib.sha1(f'{salt}|{value}'.encode('utf-8')).hexdigest()[:12]}"


def _looks_like_company_domain(source_url: str, company: str) -> bool:
    if not source_url or not company:
        return False
    host = urlparse(source_url).netloc.lower().removeprefix("www.")
    company_key = re.sub(r"[^a-z0-9]+", "", company.lower())
    host_key = re.sub(r"[^a-z0-9]+", "", host.split(".")[0])
    return bool(company_key and (host_key in company_key or company_key in host_key))


def _company_domain_hint(company: str, source_url: str) -> str:
    if _looks_like_company_domain(source_url, company):
        return urlparse(source_url).netloc.lower().removeprefix("www.")
    return ""


def _now() -> str:
    return datetime.now(UTC).isoformat()
