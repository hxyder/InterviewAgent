from __future__ import annotations

import html
import re
from urllib.parse import quote_plus

import httpx

from shadowtwin_worker.models import InterviewerBrief, JobDescription


def research_interviewers(names: list[str], *, company: str = "", role: str = "") -> list[InterviewerBrief]:
    briefs: list[InterviewerBrief] = []
    for raw_name in names:
        name = " ".join(raw_name.strip().split())
        if not name:
            continue
        signals = _search_public_signals(name, company=company)
        briefs.append(_brief_from_signals(name, signals, company=company, role=role))
    return briefs


def research_company_role(jd: JobDescription, *, source_url: str = "", text: str = "", public_search: bool = False) -> dict[str, object]:
    company = " ".join((jd.company or "").split())
    title = " ".join((jd.job_title or "").split())
    skills = [skill for skill in [*jd.required_skills, *jd.preferred_skills] if skill][:6]
    responsibilities = [item for item in jd.responsibilities if item][:5]
    third_party = _looks_like_third_party(company, source_url, text)

    company_overview = ""
    public_research: list[str] = []
    if company and not third_party:
        overview_signals = _search_query_signals(f"{company} company overview official about", anchors=[company]) if public_search else []
        clean_signals = [item for item in overview_signals if not item.startswith(("No confident", "Public search failed"))]
        if clean_signals:
            company_overview = _compact_signal(clean_signals[0], limit=260)
            public_research.extend(f"Company public signal: {_compact_signal(item)}" for item in clean_signals[:3])
        elif not public_search:
            public_research.append(f"Company overview queued for public research: {company}.")
        else:
            public_research.append(f"Company overview needs verification for {company}; public search did not return a confident snippet.")
    elif third_party:
        public_research.append("Direct employer appears hidden or represented by a third-party recruiter; keep company overview blank until confirmed.")
    else:
        public_research.append("Company overview needs the direct employer name before public research can be trusted.")

    role_query_parts = [company if company and not third_party else "", title or "similar role", "interview questions responsibilities"]
    role_signals = (
        _search_query_signals(" ".join(part for part in role_query_parts if part), anchors=[part for part in [company, title, "interview"] if part])
        if public_search
        else []
    )
    useful_role_signals = [item for item in role_signals if not item.startswith(("No confident", "Public search failed"))]
    public_research.extend(f"Role market signal: {_compact_signal(item)}" for item in useful_role_signals[:3])

    similar_roles = _similar_roles_from_jd(title, skills, responsibilities)
    market_questions = _market_questions_from_jd(title, company if not third_party else "", skills, responsibilities)
    for signal in useful_role_signals[:2]:
        candidate = _question_from_signal(signal)
        if candidate:
            market_questions.append(candidate)

    return {
        "company_overview": company_overview,
        "public_research": _dedupe(public_research)[:8],
        "similar_roles": _dedupe(similar_roles)[:8],
        "market_interview_questions": _dedupe(market_questions)[:8],
    }


def _search_public_signals(name: str, *, company: str) -> list[str]:
    query = " ".join(part for part in [f'"{name}"', company, "interview LinkedIn profile engineering"] if part)
    return _search_query_signals(query, anchors=[name, company])


def _search_query_signals(query: str, *, anchors: list[str]) -> list[str]:
    url = f"https://duckduckgo.com/html/?q={quote_plus(query)}"
    try:
        response = httpx.get(url, timeout=8.0, follow_redirects=True, headers={"User-Agent": "ShadowTwin/0.1"})
        response.raise_for_status()
    except Exception as exc:
        return [f"Public search failed: {exc.__class__.__name__}."]

    text = html.unescape(re.sub(r"<[^>]+>", " ", response.text))
    text = re.sub(r"\s+", " ", text)
    candidates = []
    anchor_values = [anchor.lower() for anchor in anchors if anchor]
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        clean = sentence.strip()
        lowered = clean.lower()
        if len(clean) < 240 and (not anchor_values or any(anchor in lowered for anchor in anchor_values)):
            candidates.append(clean)
        if len(candidates) >= 4:
            break
    return candidates or ["No confident public result was found. Verify manually before using this in an interview."]


def _looks_like_third_party(company: str, source_url: str, text: str) -> bool:
    lower = f"{company} {source_url} {text[:1200]}".lower()
    markers = (
        "staffing",
        "recruiting agency",
        "recruitment agency",
        "third party",
        "third-party",
        "talent solutions",
        "robert half",
        "insight global",
        "cybercoders",
        "dice",
        "motion recruitment",
        "kforce",
        "tek systems",
        "teksystems",
        "randstad",
        "apex systems",
    )
    return any(marker in lower for marker in markers)


def _similar_roles_from_jd(title: str, skills: list[str], responsibilities: list[str]) -> list[str]:
    lower = " ".join([title, *skills, *responsibilities]).lower()
    roles: list[str] = []
    if "legal" in lower and "data" in lower:
        roles.extend(["Legal Data Analyst", "Legal Operations Analyst", "eDiscovery Analytics Analyst"])
    if "business" in lower or "stakeholder" in lower:
        roles.extend(["Business Analyst", "Product Analyst", "Analytics Consultant"])
    if "power bi" in lower or "tableau" in lower or "dashboard" in lower:
        roles.extend(["BI Analyst", "Reporting Analyst", "Data Visualization Analyst"])
    if "machine learning" in lower or "forecast" in lower or "model" in lower:
        roles.extend(["Data Scientist", "Forecasting Analyst", "Machine Learning Analyst"])
    if "engineer" in lower or "api" in lower or "svelte" in lower or "fastapi" in lower:
        roles.extend(["Full-stack Engineer", "Product Engineer", "AI Application Engineer"])
    if title:
        roles.insert(0, title)
    return roles or ["Role-adjacent analyst position", "Similar cross-functional role"]


def _market_questions_from_jd(title: str, company: str, skills: list[str], responsibilities: list[str]) -> list[str]:
    questions: list[str] = []
    for responsibility in responsibilities[:3]:
        questions.append(f"How have you handled this responsibility before: {responsibility}?")
    for skill in skills[:3]:
        questions.append(f"Tell me about a project where you used {skill} to create a measurable outcome.")
    if company:
        questions.append(f"Why {company}, and how would your background help this team in the first 90 days?")
    elif title:
        questions.append(f"What makes you a strong fit for this {title} role compared with similar candidates?")
    return questions


def _question_from_signal(signal: str) -> str:
    lower = signal.lower()
    if "interview" not in lower and "question" not in lower:
        return ""
    clean = _compact_signal(signal, limit=180)
    if clean.endswith("?"):
        return clean
    return f"What should I prepare from this public interview signal: {clean}?"


def _compact_signal(value: str, *, limit: int = 220) -> str:
    clean = re.sub(r"\s+", " ", value).strip(" -|")
    return clean[:limit].rstrip()


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = item.lower().strip()
        if key and key not in seen:
            seen.add(key)
            output.append(item)
    return output


def _brief_from_signals(name: str, signals: list[str], *, company: str, role: str) -> InterviewerBrief:
    joined = " ".join(signals).lower()
    if any(term in joined for term in ("recruiter", "talent", "people partner")):
        role_guess = "Recruiting or people team"
        angles = ["Prepare concise motivation, availability, compensation, and role-fit answers."]
    elif any(term in joined for term in ("engineer", "scientist", "research", "ml", "ai", "data")):
        role_guess = "Technical interviewer"
        angles = ["Prepare project architecture, technical tradeoffs, metrics, and failure modes."]
    elif any(term in joined for term in ("manager", "director", "lead", "head")):
        role_guess = "Hiring manager or team lead"
        angles = ["Prepare team fit, ownership, stakeholder work, and first-90-days questions."]
    else:
        role_guess = "Unknown"
        angles = ["Prepare a balanced intro, project story, and questions about team goals."]

    if company:
        angles.append(f"Connect answers to {company} and the target role without overstating private knowledge.")
    if role:
        angles.append(f"Map one strong story to the {role} requirements.")

    risk = "" if signals and not signals[0].startswith(("No confident", "Public search failed")) else "Public information is weak; treat this as preparation only."
    return InterviewerBrief(
        name=name,
        role_guess=role_guess,
        public_signals=signals[:4],
        interview_angles=angles[:4],
        risk_warning=risk,
    )
