from __future__ import annotations

import hashlib
import re

from shadowtwin_worker.models import JDRequirement, JdMatchResponse, JdRecord, MatchResult, ProfileEvidence
from shadowtwin_worker.profile_evidence_store import ProfileEvidenceStore
from shadowtwin_worker.profile_store import ProfileStore
from shadowtwin_worker.skill_normalization import canonicalize_skill_list, extract_known_skills


TRANSFERABLE_SKILL_GROUPS: dict[str, set[str]] = {
    "Data Analysis": {
        "Analytics",
        "BI Reporting",
        "KPI Reporting",
        "Power BI",
        "Tableau",
        "Excel",
        "SQL",
        "MySQL",
        "Forecasting",
        "Reporting",
        "Variance Analysis",
        "Data Visualization",
    },
    "Legal Data Analysis": {
        "Data Analysis",
        "Analytics",
        "BI Reporting",
        "KPI Reporting",
        "Power BI",
        "Tableau",
        "Excel",
        "SQL",
        "Reporting",
    },
    "Stakeholder Communication": {"Communication", "Cross-functional Collaboration", "Stakeholder Communication"},
    "Cross-functional Collaboration": {"Stakeholder Communication", "Communication", "Cross-functional Collaboration"},
    "KPI Reporting": {"Power BI", "Tableau", "BI Reporting", "Reporting", "Excel", "SQL"},
    "BI Reporting": {"Power BI", "Tableau", "KPI Reporting", "Reporting", "Excel", "SQL"},
}


class MatchEngine:
    def __init__(self, evidence_store: ProfileEvidenceStore | None = None) -> None:
        self.evidence_store = evidence_store or ProfileEvidenceStore()

    def match_jd(self, record: JdRecord) -> JdMatchResponse:
        requirements = requirements_from_jd(record)
        evidence = self._confirmed_evidence()
        matches = [match_requirement(requirement, evidence) for requirement in requirements]
        summary = {
            "direct": sum(1 for item in matches if item.match_type == "direct"),
            "transferable": sum(1 for item in matches if item.match_type == "transferable"),
            "weak": sum(1 for item in matches if item.match_type == "weak"),
            "missing": sum(1 for item in matches if item.match_type == "missing"),
            "unsupported": sum(1 for item in matches if item.match_type == "unsupported"),
        }
        return JdMatchResponse(jd_id=record.jd_id, requirements=requirements, matches=matches, summary=summary)

    def _confirmed_evidence(self) -> list[ProfileEvidence]:
        stored = self.evidence_store.confirmed()
        if stored:
            return stored
        return _legacy_profile_evidence()


def requirements_from_jd(record: JdRecord) -> list[JDRequirement]:
    items: list[tuple[str, str]] = []
    items.extend(("responsibility", item) for item in record.jd.responsibilities if item.strip())
    items.extend(("skill", item) for item in record.jd.required_skills if item.strip())
    items.extend(("qualification", item) for item in record.jd.preferred_skills if item.strip())
    items.extend(("hidden_signal", item) for item in [*record.jd.culture_signals, *record.research_notes[:4]] if item.strip())
    requirements: list[JDRequirement] = []
    seen: set[str] = set()
    for category, raw_text in items:
        key = f"{category}:{raw_text.lower().strip()}"
        if key in seen:
            continue
        seen.add(key)
        requirements.append(_requirement(category, raw_text, len(requirements) + 1))
    return requirements


def match_requirement(requirement: JDRequirement, evidence_items: list[ProfileEvidence]) -> MatchResult:
    direct = []
    transferable = []
    weak = []
    for evidence in evidence_items:
        score = _direct_score(requirement, evidence)
        if score >= 0.72:
            direct.append((score, evidence))
        elif _is_transferable(requirement, evidence):
            transferable.append((_transferable_score(requirement, evidence), evidence))
        elif score >= 0.28:
            weak.append((score, evidence))

    if direct:
        return _result(requirement, "direct", direct, "strong" if direct[0][0] >= 0.86 else "medium")
    if transferable:
        return _result(requirement, "transferable", transferable, "medium", gap=_domain_gap(requirement))
    if weak:
        return _result(requirement, "weak", weak, "thin", gap="Evidence is related but lacks direct wording, metric, or domain context.")
    return MatchResult(
        requirement_id=requirement.id,
        requirement=requirement.raw_text,
        category=requirement.category,
        match_type="missing",
        strength="missing",
        reasoning="No confirmed Profile evidence supports this requirement yet.",
        gap=_missing_gap(requirement),
        recommended_action="add_evidence" if requirement.category in {"skill", "qualification"} else "deep_dive",
    )


def _result(requirement: JDRequirement, match_type: str, scored: list[tuple[float, ProfileEvidence]], strength: str, gap: str = "") -> MatchResult:
    scored = sorted(scored, key=lambda item: item[0], reverse=True)
    evidence = [item for _score, item in scored[:3]]
    score = min(1.0, max(value for value, _item in scored))
    if match_type == "direct":
        reasoning = "Confirmed Profile evidence directly mentions the required skill, tool, action, or domain."
        action = "practice"
    elif match_type == "transferable":
        reasoning = "Confirmed Profile evidence is transferable: it supports the underlying analytics, reporting, communication, or workflow capability, but not every target-domain detail."
        action = "deep_dive"
    else:
        reasoning = "Confirmed Profile evidence is adjacent but too thin for a strong claim."
        action = "deep_dive"
    return MatchResult(
        requirement_id=requirement.id,
        requirement=requirement.raw_text,
        category=requirement.category,
        match_type=match_type,  # type: ignore[arg-type]
        strength=strength,  # type: ignore[arg-type]
        matched_evidence_ids=[item.id for item in evidence],
        matched_evidence=[_evidence_label(item) for item in evidence],
        reasoning=reasoning,
        gap=gap or _strength_gap(evidence[0]),
        recommended_action=action,  # type: ignore[arg-type]
        evidence_quality_score=round(score, 2),
    )


def _requirement(category: str, raw_text: str, index: int) -> JDRequirement:
    skills = canonicalize_skill_list([raw_text])
    known = extract_known_skills(raw_text)
    normalized = canonicalize_skill_list([*skills, *known])
    lower = raw_text.lower()
    return JDRequirement(
        id=f"req_{index:03d}_{hashlib.sha1(raw_text.lower().encode('utf-8')).hexdigest()[:8]}",
        raw_text=" ".join(raw_text.split()).strip(),
        category=category,  # type: ignore[arg-type]
        importance="must_have" if category in {"skill", "qualification"} else "important",
        normalized_skills=normalized,
        normalized_domains=_domains(lower),
        tools=[skill for skill in normalized if skill in {"SQL", "MySQL", "Excel", "Tableau", "Power BI", "Power Query", "Python"}],
        years_required=_first_match(raw_text, r"\b\d+\+?\s*(?:-|to)?\s*\d*\s*years?\b"),
        degree_required=_first_match(raw_text, r"\b(?:Bachelor|Master|PhD|degree)[^.,;]*", flags=re.IGNORECASE),
        evidence_needed=_evidence_needed(raw_text, normalized),
        transferable_evidence_allowed=category != "qualification",
        interview_question_seeds=_question_seeds(raw_text, normalized),
    )


def _direct_score(requirement: JDRequirement, evidence: ProfileEvidence) -> float:
    req_terms = _terms(requirement.raw_text, [*requirement.normalized_skills, *requirement.normalized_domains])
    ev_terms = _terms(evidence.content, [*evidence.skills, *evidence.tools, *evidence.domains, evidence.title])
    if not req_terms or not ev_terms:
        return 0
    overlap = len(req_terms & ev_terms) / max(1, len(req_terms))
    if set(requirement.normalized_skills) & set([*evidence.skills, *evidence.tools]):
        overlap += 0.45
    if set(requirement.normalized_domains) & set(evidence.domains):
        overlap += 0.18
    if evidence.strength == "strong":
        overlap += 0.08
    return min(1.0, overlap)


def _is_transferable(requirement: JDRequirement, evidence: ProfileEvidence) -> bool:
    if not requirement.transferable_evidence_allowed:
        return False
    ev_skills = set([*evidence.skills, *evidence.tools, *evidence.domains])
    req_skills = set(requirement.normalized_skills or extract_known_skills(requirement.raw_text))
    lower = requirement.raw_text.lower()
    if "legal terminology" in lower or "legal process" in lower or "legal processes" in lower:
        return False
    if "data" in lower and ev_skills & TRANSFERABLE_SKILL_GROUPS["Data Analysis"]:
        return True
    for skill in req_skills:
        if ev_skills & TRANSFERABLE_SKILL_GROUPS.get(skill, set()):
            return True
    if "legal" in lower and ev_skills & TRANSFERABLE_SKILL_GROUPS["Legal Data Analysis"]:
        return True
    return False


def _transferable_score(requirement: JDRequirement, evidence: ProfileEvidence) -> float:
    score = 0.52
    if evidence.strength == "strong":
        score += 0.16
    if evidence.metrics:
        score += 0.08
    if requirement.normalized_skills and set(requirement.normalized_skills) & set(evidence.skills):
        score += 0.08
    return min(score, 0.82)


def _legacy_profile_evidence() -> list[ProfileEvidence]:
    profile = ProfileStore().get()
    output: list[ProfileEvidence] = []
    from shadowtwin_worker.profile_evidence_store import evidence_from_candidate
    from shadowtwin_worker.models import ProfileCandidateUpdate

    for category, values in (
        ("skills", profile.skills),
        ("work_experience", profile.work_experience),
        ("research_focus", profile.research_focus),
        ("behavioral_stories", profile.behavioral_stories),
    ):
        for value in values:
            candidate = ProfileCandidateUpdate(
                id=f"legacy_{hashlib.sha1((category + value).encode('utf-8')).hexdigest()[:10]}",
                category=category,  # type: ignore[arg-type]
                title=value[:80],
                content=value,
                optimized_content=value,
                confidence="high",
                source_name="Legacy Profile",
            )
            output.append(evidence_from_candidate(candidate, source_ids=["legacy-profile"], status="confirmed"))
    return output


def _terms(text: str, extras: list[str]) -> set[str]:
    raw = " ".join([text, *extras]).lower()
    tokens = set(re.findall(r"[a-z0-9+#.]{3,}", raw))
    tokens -= {"and", "the", "with", "for", "you", "your", "will", "role", "years", "experience", "strong"}
    for skill in extract_known_skills(raw):
        tokens.add(skill.lower())
    return tokens


def _domains(lower: str) -> list[str]:
    domains = []
    for needle, label in (
        ("legal", "Legal"),
        ("analytics", "Analytics"),
        ("data", "Data"),
        ("stakeholder", "Stakeholder"),
        ("compliance", "Compliance"),
        ("research", "Research"),
        ("finance", "Finance"),
    ):
        if needle in lower:
            domains.append(label)
    return domains


def _evidence_needed(raw_text: str, skills: list[str]) -> list[str]:
    needed = []
    lower = raw_text.lower()
    if skills:
        needed.append(f"Confirmed example using {', '.join(skills[:3])}")
    if "legal" in lower:
        needed.append("Legal domain context or transferable analytics with legal gap acknowledged")
    if "communication" in lower or "collaborat" in lower:
        needed.append("Stakeholder/cross-functional story")
    if not needed:
        needed.append("Specific project, action, and result")
    return needed


def _question_seeds(raw_text: str, skills: list[str]) -> list[str]:
    if skills:
        return [f"Tell me about a time you used {skills[0]} in a real project."]
    return [f"How does your background support this requirement: {raw_text[:90]}?"]


def _domain_gap(requirement: JDRequirement) -> str:
    lower = requirement.raw_text.lower()
    if "legal" in lower:
        return "Transferable analytics evidence exists, but legal terminology/process context is still missing."
    return "Evidence is transferable; add target-domain context or a metric to make it stronger."


def _missing_gap(requirement: JDRequirement) -> str:
    lower = requirement.raw_text.lower()
    if "legal terminology" in lower or ("legal" in lower and "terminology" in lower):
        return "No confirmed evidence for legal terminology or legal process exposure."
    if requirement.normalized_skills:
        return f"No confirmed evidence for {', '.join(requirement.normalized_skills[:3])}."
    return "No confirmed Profile fact currently supports this JD requirement."


def _strength_gap(evidence: ProfileEvidence) -> str:
    if evidence.strength == "thin":
        return "Matched evidence is thin; add metric, stakeholder, or business impact."
    if evidence.missing_details:
        return f"Needs: {', '.join(evidence.missing_details[:3])}."
    return ""


def _evidence_label(evidence: ProfileEvidence) -> str:
    source = evidence.source_ids[0] if evidence.source_ids else "confirmed Profile"
    return f"{evidence.title}: {evidence.content[:180]} · Source: {source}"


def _first_match(text: str, pattern: str, flags: int = 0) -> str:
    match = re.search(pattern, text, flags=flags)
    return match.group(0).strip() if match else ""
