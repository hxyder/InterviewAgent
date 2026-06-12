from __future__ import annotations

import re

from shadowtwin_worker.models import CandidateProfile, JobDescription, ProjectProfile
from shadowtwin_worker.skill_normalization import extract_known_skills, skill_aliases


SKILL_HINTS = set(skill_aliases())


def heuristic_profile(text: str, source_name: str = "resume") -> CandidateProfile:
    lines = _clean_lines(text)
    skills = extract_known_skills(text)
    education = _section_lines(lines, {"education"}, stop={"experience", "projects", "skills"})
    work = _section_lines(lines, {"experience", "work experience"}, stop={"education", "projects", "project", "skills"})
    project_lines = _section_lines(lines, {"projects", "project"}, stop={"education", "experience", "skills"})
    publications = _section_lines(lines, {"publications", "publication"}, stop={"education", "experience", "skills", "projects"})
    teaching = _section_lines(lines, {"teaching"}, stop={"education", "experience", "skills", "projects"})
    awards = _section_lines(lines, {"awards", "honors"}, stop={"education", "experience", "skills", "projects"})
    research_focus = _research_focus_lines(lines)

    projects: list[ProjectProfile] = []
    for index, group in enumerate(_project_groups(project_lines), start=1):
        if not group:
            continue
        project_text = " ".join(group)
        projects.append(
            ProjectProfile(
                project_id=f"project_{index:03d}",
                title=group[0][:120],
                problem=" ".join(group[:2])[:300],
                objective=project_text[:300],
                results=_impact_lines(group)[:4],
                impact=next(iter(_impact_lines(group)), ""),
                tools=skills,
                keywords=skills,
                evidence_sources=[source_name],
            )
        )

    return CandidateProfile(
        name=_guess_name(lines),
        education=education[:8],
        skills=skills,
        projects=projects,
        work_experience=work[:10],
        research_focus=research_focus[:8],
        publications=publications[:8],
        teaching=teaching[:6],
        awards=awards[:6],
    )


def heuristic_jd(text: str) -> JobDescription:
    lines = _clean_lines(text)
    all_skill_hints = _skill_hints_in_text(text)
    responsibilities = _section_lines(
        lines,
        {"responsibilities", "what you will do", "role", "duties"},
        stop={"requirements", "qualifications", "preferred qualifications", "skills", "benefits"},
    )
    qualifications = _section_lines(
        lines,
        {"requirements", "qualifications", "required qualifications", "minimum qualifications", "skills"},
        stop={"responsibilities", "preferred qualifications", "benefits", "about"},
    )
    preferred_qualifications = _section_lines(
        lines,
        {"preferred", "preferred qualifications", "nice to have", "nice-to-have"},
        stop={"responsibilities", "requirements", "benefits", "about"},
    )
    company = ""
    title = ""
    for line in lines[:8]:
        if not title and any(token in line.lower() for token in ("engineer", "scientist", "analyst", "developer", "manager")):
            title = line[:120]
        if not company and "company" in line.lower():
            company = line.split(":", 1)[-1].strip()[:120]

    cleaned_responsibilities = _dedupe(
        [line for line in responsibilities if not _looks_like_qualification(line)]
        or [line for line in lines[:8] if _looks_like_responsibility(line)]
    )[:10]
    skill_lines = _dedupe(
        [
            *_skill_hints_in_text("\n".join([*qualifications, *preferred_qualifications])),
            *[line for line in qualifications if _looks_like_skill_requirement(line)],
            *all_skill_hints,
        ]
    )
    qualification_lines = _dedupe(
        [
            *[line for line in qualifications if _looks_like_qualification(line)],
            *preferred_qualifications,
        ]
    )

    return JobDescription(
        company=company,
        job_title=title,
        responsibilities=cleaned_responsibilities,
        required_skills=skill_lines[:12],
        preferred_skills=qualification_lines[:12],
        likely_questions=[
            "Tell me about your most relevant project.",
            "How does your background match this role?",
            "Can you walk me through your experience?",
        ],
        similar_roles=[title] if title else [],
        market_interview_questions=[
            "Which responsibility in this JD maps to your strongest confirmed profile evidence?",
            "What metrics would prove success in the first 90 days for this role?",
        ],
    )


def _looks_like_qualification(line: str) -> bool:
    lower = line.lower()
    return bool(
        re.search(r"\b(?:bachelor|master|degree|gpa|certification|certified|license|authorization|visa)\b", lower)
        or re.search(r"\b\d+\+?\s*(?:-|to)?\s*\d*\s*years?\b", lower)
        or "years of experience" in lower
    )


def _looks_like_skill_requirement(line: str) -> bool:
    if _looks_like_qualification(line):
        return False
    lower = line.lower()
    if _skill_hints_in_text(line):
        return True
    skill_terms = (
        "analysis",
        "analytics",
        "communication",
        "collaboration",
        "stakeholder",
        "terminology",
        "reporting",
        "forecast",
        "modeling",
        "data",
    )
    return any(term in lower for term in skill_terms) and len(line.split()) <= 14


def _looks_like_responsibility(line: str) -> bool:
    lower = line.lower()
    if _looks_like_qualification(line):
        return False
    action_terms = (
        "analyze",
        "build",
        "develop",
        "lead",
        "own",
        "manage",
        "collaborate",
        "support",
        "design",
        "deliver",
        "maintain",
        "create",
        "partner",
        "translate",
        "present",
    )
    return any(re.search(rf"\b{term}\w*\b", lower) for term in action_terms)


def _skill_hints_in_text(text: str) -> list[str]:
    return extract_known_skills(text)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = item.lower().strip()
        if key and key not in seen:
            seen.add(key)
            output.append(item)
    return output


def _clean_lines(text: str) -> list[str]:
    return [line.strip(" \t-*•") for line in text.splitlines() if line.strip(" \t-*•")]


def _guess_name(lines: list[str]) -> str:
    if not lines:
        return ""
    first = re.sub(r"\s+", " ", lines[0]).strip()
    if len(first.split()) <= 5 and "@" not in first:
        return first[:120]
    return ""


def _section_lines(lines: list[str], starts: set[str], stop: set[str]) -> list[str]:
    output: list[str] = []
    active = False
    for line in lines:
        normalized = line.lower().strip(":")
        if any(normalized == marker or normalized.startswith(f"{marker}:") for marker in starts):
            active = True
            continue
        if active and any(normalized == marker or normalized.startswith(f"{marker}:") for marker in stop):
            break
        if active:
            output.append(line)
    return output


def _project_groups(lines: list[str]) -> list[list[str]]:
    groups: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        lower = line.lower()
        looks_title = not line.startswith(("•", "-", "*")) and (
            "\t" in line
            or any(term in lower for term in ("analysis", "dashboard", "model", "forecast", "project", "system"))
        )
        if looks_title and current:
            groups.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        groups.append(current)
    return groups


def _impact_lines(lines: list[str]) -> list[str]:
    terms = ("increased", "reduced", "improved", "optimized", "built", "created", "automated", "%", "hours", "dashboards", "users")
    return [line for line in lines if any(term in line.lower() for term in terms)]


def _research_focus_lines(lines: list[str]) -> list[str]:
    output: list[str] = []
    for line in lines:
        lower = line.lower()
        if any(term in lower for term in ("machine learning", "forecast", "model", "analytics", "data visualization", "portfolio analytics")):
            output.append(line)
    return output
