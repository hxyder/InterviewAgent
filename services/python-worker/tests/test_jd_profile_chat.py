from __future__ import annotations

import base64
import json

from fastapi.testclient import TestClient

from shadowtwin_worker.api import app
from shadowtwin_worker.models import AnswerPayload, GenerateAnswerResponse, InterviewerBrief


def test_jd_text_crud_and_research_flow(monkeypatch):
    def fake_interviewer_research(names, *, company="", role=""):
        return [
            InterviewerBrief(
                name=names[0],
                role_guess="Technical interviewer",
                public_signals=["Public signal"],
                interview_angles=["Prepare technical tradeoffs."],
            )
        ]

    def fake_company_research(jd, *, source_url="", text="", public_search=False):
        return {
            "company_overview": f"{jd.company or 'Target company'} overview",
            "public_research": ["Company public signal: reliable source"],
            "similar_roles": [jd.job_title or "Analyst"],
            "market_interview_questions": ["How would you prepare for this market role?"],
        }

    monkeypatch.setattr("shadowtwin_worker.jd_store.research_interviewers", fake_interviewer_research)
    monkeypatch.setattr("shadowtwin_worker.jd_store.research_company_role", fake_company_research)
    client = TestClient(app)
    created = client.post(
        "/jds/text",
        json={
            "name": "food-rd-jd.txt",
            "text": "Company: DairyCo\nFood Scientist\nResponsibilities\nDevelop dairy prototypes\nRequirements\nPython SQL research",
        },
    )
    assert created.status_code == 200
    record = created.json()
    assert record["jd_id"]
    assert record["status"] == "ready"
    assert record["interview_focus"]
    assert record["jd"]["similar_roles"]
    assert record["jd"]["market_interview_questions"]
    assert record["public_sources"]
    assert all("confidence" in item and "source_type" in item for item in record["public_sources"])

    listed = client.get("/jds")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    updated = client.patch(
        f"/jds/{record['jd_id']}",
        json={
            "source_name": "updated-jd.txt",
            "raw_text": "Company: AppWorks\nProduct Engineer\nResponsibilities\nBuild Svelte interfaces\nRequirements\nSvelte FastAPI",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["source_name"] == "updated-jd.txt"
    assert updated.json()["status"] == "ready"
    assert "Svelte" in updated.json()["jd"]["required_skills"]
    assert updated.json()["interview_focus"]

    refreshed = client.post(f"/jds/{record['jd_id']}/research", json={})
    assert refreshed.status_code == 200
    assert refreshed.json()["interview_focus"]

    interviewers = client.post(f"/jds/{record['jd_id']}/interviewers", json={"names": ["Sam Lee"]})
    assert interviewers.status_code == 200
    assert interviewers.json()["interviewers"][0]["name"] == "Sam Lee"

    deleted = client.delete(f"/jds/{record['jd_id']}")
    assert deleted.status_code == 200
    assert client.get("/jds").json() == []


def test_jd_list_ignores_canonical_sidecar_files():
    client = TestClient(app)
    created = client.post(
        "/jds/text",
        json={"name": "analyst-jd.txt", "text": "Company: NovaData\nAnalyst\nResponsibilities\nAnalyze data\nRequirements\nSQL"},
    )
    assert created.status_code == 200

    from shadowtwin_worker.config import get_settings

    sidecar = get_settings().data_dir / "jds" / "jd_signals.json"
    sidecar.write_text('{"schema_version":1,"items":[]}', encoding="utf-8")

    listed = client.get("/jds")

    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["jd_id"] == created.json()["jd_id"]


def test_jd_file_ingestion(tmp_path):
    client = TestClient(app)
    jd_path = tmp_path / "target-jd.txt"
    jd_path.write_text(
        "Company: NovaData\nBusiness Analyst\nResponsibilities\nLead analytics delivery\nRequirements\nSQL stakeholder management",
        encoding="utf-8",
    )

    response = client.post("/jds/file", json={"path": str(jd_path)})

    assert response.status_code == 200
    body = response.json()
    assert body["source_name"] == "target-jd.txt"
    assert body["jd"]["company"] == "NovaData"


def test_jd_skill_extraction_does_not_match_skill_inside_words():
    client = TestClient(app)

    response = client.post(
        "/jds/text",
        json={
            "name": "trust-safety-jd.txt",
            "text": "Company: TrustCo\nLegal Data Analyst\nResponsibilities\nReview trust and safety data\nRequirements\nSQL Excel",
        },
    )

    assert response.status_code == 200
    skills = response.json()["jd"]["required_skills"]
    assert "SQL" in skills
    assert "Excel" in skills
    assert "Rust" not in skills


def test_jd_requirements_split_skills_from_qualifications():
    client = TestClient(app)

    response = client.post(
        "/jds/text",
        json={
            "name": "legal-analyst-jd.txt",
            "text": "\n".join(
                [
                    "Company: LegalCo",
                    "Legal Data Analyst",
                    "Responsibilities",
                    "Analyze and interpret legal data to support legal strategies and initiatives.",
                    "Requirements",
                    "Bachelor's Degree in Law, Business, or Analytics",
                    "2-3 years experience in legal data analysis or similar role",
                    "Strong understanding of legal terminology and processes",
                    "Proficiency in Excel, SQL, and Tableau",
                    "Excellent communication skills",
                ]
            ),
        },
    )

    assert response.status_code == 200
    body = response.json()["jd"]
    skills = " ".join(body["required_skills"]).lower()
    qualifications = " ".join(body["preferred_skills"]).lower()
    assert "bachelor" not in skills
    assert "2-3 years" not in skills
    assert "excel" in skills
    assert "sql" in skills
    assert "tableau" in skills
    assert "bachelor" in qualifications
    assert "2-3 years" in qualifications


def test_jd_skill_normalization_preserves_protected_tools():
    client = TestClient(app)

    response = client.post(
        "/jds/text",
        json={
            "name": "bi-jd.txt",
            "text": "\n".join(
                [
                    "Company: DataCo",
                    "BI Analyst",
                    "Responsibilities",
                    "Build reporting views for legal operations.",
                    "Requirements",
                    "PowerBI, Power Query, Excel, SQL, N/A, none, unknown",
                ]
            ),
        },
    )

    assert response.status_code == 200
    skills = response.json()["jd"]["required_skills"]
    assert "Power BI" in skills
    assert "Power Query" in skills
    assert "Excel" in skills
    assert "SQL" in skills
    assert "PowerBI" not in skills
    assert "Power" not in skills
    assert "BI" not in skills
    assert "N/A" not in skills
    assert "none" not in [item.lower() for item in skills]
    assert "unknown" not in [item.lower() for item in skills]


def test_jd_url_blocked_link_creates_needs_review_shell(monkeypatch):
    def blocked_fetch(_url: str) -> tuple[str, str]:
        raise RuntimeError("Invalid status code '999 <none>'")

    monkeypatch.setattr("shadowtwin_worker.api.fetch_visible_text", blocked_fetch)
    client = TestClient(app)

    response = client.post("/jds/url", json={"url": "https://www.linkedin.com/jobs/view/123"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_review"
    assert body["source_url"] == "https://www.linkedin.com/jobs/view/123"
    assert "could not read this job posting directly" in body["raw_text"]


def test_jd_url_login_page_creates_needs_review_shell(monkeypatch):
    def login_fetch(_url: str) -> tuple[str, str]:
        return (
            "LinkedIn job",
            "Sign in Join now Forgot password Login to view this job. Enable JavaScript to continue.",
        )

    monkeypatch.setattr("shadowtwin_worker.api.fetch_visible_text", login_fetch)
    client = TestClient(app)

    response = client.post("/jds/url", json={"url": "https://www.linkedin.com/jobs/view/456"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_review"
    assert "could not read this job posting directly" in body["raw_text"]


def test_jd_text_uses_structured_ai_when_available(monkeypatch):
    class FakeAdapter:
        is_mock = False

        def chat_json(self, _messages, **_kwargs):
            return {
                "company": "GeminiFoods",
                "job_title": "AI Product Analyst",
                "domain": "AI workflow automation",
                "responsibilities": ["Analyze interview workflow data", "Build dashboards for product decisions"],
                "required_skills": ["SQL", "Python", "stakeholder communication"],
                "preferred_skills": ["Svelte"],
                "culture_signals": ["customer empathy"],
                "likely_questions": ["Tell me about a product analytics project."],
                "matching_projects": ["ShadowTwin interview copilot"],
            }

    monkeypatch.setattr("shadowtwin_worker.jd_store.DeepSeekAdapter", lambda: FakeAdapter())
    client = TestClient(app)

    response = client.post(
        "/jds/text",
        json={"name": "ai-product-analyst.txt", "text": "Responsibilities\nAnalyze workflow data\nRequirements\nSQL Python"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["jd"]["company"] == "GeminiFoods"
    assert body["jd"]["job_title"] == "AI Product Analyst"
    assert "Stakeholder Communication" in body["jd"]["required_skills"]


def test_profile_notes_and_chat_endpoint():
    client = TestClient(app)
    profile = client.post("/profile/notes", json={"notes": "Past interviews liked concise STAR stories."})
    assert profile.status_code == 200
    assert "concise STAR" in profile.json()["summary_notes"]

    chat = client.post("/chat", json={"message": "How should I answer a fit question?"})
    assert chat.status_code == 200
    body = chat.json()
    assert body["message"]
    assert body["answer"]["key_bullets"]

    with client.stream("POST", "/chat/stream", json={"message": "How should I answer a fit question?"}) as stream:
        assert stream.status_code == 200
        lines = [json.loads(line) for line in stream.iter_lines() if line]

    assert lines[0]["type"] == "start"
    assert any(item["type"] == "chunk" and item["text"] for item in lines)
    assert lines[-1]["type"] == "done"


def test_chat_stream_respects_explicit_coding_question_type(monkeypatch):
    captured = {}

    class FakeEngine:
        def stream_answer_text(self, payload, *, live_context="", answer_language="auto"):
            captured["question_type"] = payload.question_type.value
            yield "```python\nprint('ok')\n```"

    monkeypatch.setattr("shadowtwin_worker.api.AnswerEngine", FakeEngine)
    client = TestClient(app)

    with client.stream(
        "POST",
        "/chat/stream",
        json={"message": "Given an array of integers and a target, return two indices.", "question_type": "coding"},
    ) as stream:
        assert stream.status_code == 200
        lines = [json.loads(line) for line in stream.iter_lines() if line]

    assert captured["question_type"] == "coding"
    assert "print('ok')" in lines[-1]["text"]


def test_chat_stream_passes_answer_mode(monkeypatch):
    captured = {}

    class FakeEngine:
        def stream_answer_text(self, payload, *, live_context="", answer_language="auto"):
            captured["answer_mode"] = payload.answer_mode
            captured["live_context"] = live_context
            yield "mode-aware answer"

    monkeypatch.setattr("shadowtwin_worker.api.AnswerEngine", FakeEngine)
    client = TestClient(app)

    with client.stream(
        "POST",
        "/chat/stream",
        json={
            "message": "Why are you a fit for this role?",
            "live_context": "Current JD: legal data analyst",
            "answer_mode": "all_round",
            "save_session": False,
        },
    ) as stream:
        assert stream.status_code == 200
        lines = [json.loads(line) for line in stream.iter_lines() if line]

    assert captured["answer_mode"] == "all_round"
    assert "Current JD" in captured["live_context"]
    assert "mode-aware answer" in lines[-1]["text"]


def test_chat_uses_selected_jd_context():
    client = TestClient(app)
    created = client.post(
        "/jds/text",
        json={
            "name": "novadata-jd.txt",
            "text": "Company: NovaData\nML Platform Engineer\nResponsibilities\nBuild FastAPI services and retrieval workflows\nRequirements\nPython FastAPI Svelte SQL",
        },
    )
    assert created.status_code == 200
    jd_id = created.json()["jd_id"]

    chat = client.post(
        "/chat",
        json={"message": "How should I answer why this role?", "jd_id": jd_id, "save_session": False},
    )

    assert chat.status_code == 200
    body = chat.json()
    assert body["message"]
    assert any("Target JD evidence" in item and "NovaData" in item for item in body["retrieved_context"])
    assert client.get("/sessions/default/summary").json()["answer_count"] == 0


def test_unselected_jd_is_not_used_as_profile_answer_evidence():
    client = TestClient(app)
    created = client.post(
        "/jds/text",
        json={
            "name": "platform-jd.txt",
            "text": "Company: CloudCo\nResponsibilities\nOwn Kubernetes production incidents\nRequirements\nKubernetes FastAPI",
        },
    )
    assert created.status_code == 200

    chat = client.post(
        "/chat",
        json={"message": "Tell me about your Kubernetes production incidents.", "save_session": False},
    )

    assert chat.status_code == 200
    body = chat.json()
    assert body["retrieved_context"] == []
    assert "cloudco" not in body["message"].lower()


def test_chat_passes_live_context_and_history(monkeypatch):
    captured = {}

    class FakeEngine:
        def generate(self, payload):
            captured["live_context"] = payload.live_context
            captured["answer_mode"] = payload.answer_mode
            return GenerateAnswerResponse(
                answer=AnswerPayload(
                    confidence="medium",
                    key_bullets=["Use the visible card context."],
                    short_answer="I can modify the current card using the visible context.",
                    follow_up_prep=[],
                    risk_warning="",
                ),
                retrieved_context=[payload.live_context],
            )

    monkeypatch.setattr("shadowtwin_worker.api.AnswerEngine", lambda: FakeEngine())
    client = TestClient(app)

    response = client.post(
        "/chat",
        json={
            "message": "help me modify it",
            "live_context": "Current confirmation card: School: Washburn University",
            "history": [{"role": "assistant", "content": "Prior profile suggestion"}],
            "answer_mode": "all_round",
            "save_session": False,
        },
    )

    assert response.status_code == 200
    assert "Current confirmation card" in captured["live_context"]
    assert "Prior profile suggestion" in captured["live_context"]
    assert captured["answer_mode"] == "all_round"
    assert "modify" in response.json()["message"]


def test_profile_intake_auto_detects_text_and_returns_review():
    client = TestClient(app)
    source_text = "\n".join(
        [
            "Project notes",
            "I led a recommendation-ranking experiment for a content platform.",
            "The work compared lexical and embedding retrieval baselines.",
            "I designed the evaluation with offline precision and user engagement checks.",
            "The strongest result was a clearer tradeoff between recall and response latency.",
            "I learned to keep interview examples grounded in metrics and decisions.",
            "These notes should be evidence first, not automatically saved as profile memory.",
        ]
    )

    response = client.post("/profile/intake", json={"content": source_text, "source_type": "auto"})

    assert response.status_code == 200
    body = response.json()
    assert body["source_type"] == "text"
    assert body["document_id"]
    assert "Summary:" in body["summary"]
    assert body["review"]["follow_up_questions"]
    assert body["document_type"] == "project"
    assert client.get("/documents").json()[0]["document_type"] == "project"


def test_profile_intake_routes_jd_to_target_jd_not_profile_sources():
    client = TestClient(app)
    source_text = """
    Job Description
    Responsibilities
    You will analyze legal workflow data and present insights to stakeholders.
    Requirements
    2-3 years of analytics experience, SQL, Tableau, and excellent communication skills.
    Preferred Qualifications
    Experience with legal terminology.
    """

    response = client.post("/profile/intake", json={"content": source_text, "source_type": "text"})

    assert response.status_code == 200
    body = response.json()
    assert body["document_type"] == "jd"
    assert body["profile_candidates"] == []
    assert "Target JD" in body["summary"]
    assert client.get("/documents?scope=profile").json() == []
    target_docs = client.get("/documents?scope=target_jd").json()
    assert len(target_docs) == 1
    assert target_docs[0]["document_type"] == "jd"
    assert target_docs[0]["document_scope"] == "target_jd"
    assert client.get("/jds").json()[0]["document_id"] == body["document_id"]


def test_profile_intake_work_experience_returns_candidate_cards():
    client = TestClient(app)
    source_text = "\n".join(
        [
            "Experience",
            "Data Analyst Intern, NovaData",
            "Built Python and SQL dashboards for weekly operations reporting.",
            "Improved reporting turnaround by 30% through automated data checks.",
            "Education",
            "MS Analytics",
            "Skills",
            "Python, SQL, Tableau",
        ]
    )

    response = client.post("/profile/intake", json={"content": source_text, "source_type": "text"})

    assert response.status_code == 200
    body = response.json()
    categories = [item["category"] for item in body["profile_candidates"]]
    assert "work_experience" in categories
    work_candidate = next(item for item in body["profile_candidates"] if item["category"] == "work_experience")
    assert "Role:" in work_candidate["optimized_content"]
    assert "Impact:" in work_candidate["optimized_content"]
    assert any("Work Experience:" in item for item in body["review"]["profile_updates"])
    assert body["follow_up_questions"]
    evidence_items = client.get("/profile/evidence?status=candidate").json()["items"]
    assert evidence_items
    assert all(item["status"] == "candidate" for item in evidence_items)
    assert all(item["source_ids"] for item in evidence_items)


def test_profile_intake_resume_company_location_header_is_not_role_candidate():
    client = TestClient(app)
    source_text = "\n".join(
        [
            "Demo Candidate",
            "EXPERIENCE",
            "Example Energy Solutions Raleigh, NC",
            "Principle PM Analyst Mar. 2026 - Present",
            "Lead recurring BI and operations reporting across project delivery and finance, maintaining 2 Power BI reports and 4 dashboards used by 60+ leaders.",
            "Own Power BI models, DAX measures, RLS, scheduled refreshes, workspace/report management, and dashboard QA.",
            "Senior PM Analyst Mar. 2025 - Mar. 2026",
            "Automated document, spreadsheet, and project-record refresh workflows with Python, Power Query, Excel, and MySQL, reducing recurring manual reporting effort by approximately 10 hours per week.",
            "Project Management Analyst Apr. 2023 - Mar. 2025",
            "Built foundational reporting infrastructure with Excel, VBA, Power Query, and Power BI for weekly project reviews.",
            "SKILLS",
            "Power BI, Python, SQL",
        ]
    )

    response = client.post("/profile/intake", json={"content": source_text, "source_type": "text"})

    assert response.status_code == 200
    body = response.json()
    work_candidates = [item for item in body["profile_candidates"] if item["category"] == "work_experience"]
    assert len(work_candidates) >= 3
    combined = "\n\n".join(item["optimized_content"] for item in work_candidates)
    assert "Role: Example Energy Solutions Raleigh, NC" not in combined
    assert "Company/Context: Example Energy Solutions" in combined
    assert "Location: Raleigh, NC" in combined
    assert "Role: Principle PM Analyst" in combined
    assert "Role: Senior PM Analyst" in combined
    assert "Role: Project Management Analyst" in combined


def test_profile_intake_upload_resume_company_location_header_is_not_role_candidate():
    client = TestClient(app)
    source_text = "\n".join(
        [
            "EXPERIENCE",
            "Danovo Energy Solutions Raleigh, NC",
            "Senior PM Analyst Mar. 2025 - Mar. 2026",
            "Automated reporting workflows with Python and Power BI, reducing recurring manual reporting effort by 10 hours per week.",
        ]
    )

    response = client.post(
        "/profile/intake/upload",
        json={
            "name": "danovo-resume.txt",
            "content_base64": base64.b64encode(source_text.encode("utf-8")).decode("ascii"),
        },
    )

    assert response.status_code == 200
    body = response.json()
    combined = "\n\n".join(item["optimized_content"] for item in body["profile_candidates"])
    assert "Role: Danovo Energy Solutions Raleigh, NC" not in combined
    assert "Role: Senior PM Analyst" in combined
    assert "Company/Context: Danovo Energy Solutions" in combined


def test_profile_intake_project_section_is_grouped_as_one_project_card():
    client = TestClient(app)
    source_text = "\n".join(
        [
            "PROJECT",
            "E-commerce User Behavior Analysis (MySQL and Tableau) Jun 2022 - Aug. 2022",
            "Preprocessed 1M Taobao data with MySQL and created tables, views, indexes, and queries.",
            "Found the highest user conversion path (44%) by analyzing user behavior from 4 dimensions.",
            "Optimized ad placement and recommended content by analyzing user activity time.",
        ]
    )

    response = client.post("/profile/intake", json={"content": source_text, "source_type": "text"})

    assert response.status_code == 200
    body = response.json()
    combined = "\n\n".join(item["optimized_content"] for item in body["profile_candidates"])
    assert "Role: Project - E-commerce User Behavior Analysis" in combined
    assert "Role: Found the highest user conversion path" not in combined
    assert "Role: Optimized ad placement" not in combined
    assert "Tools: SQL, MySQL, Tableau" in combined


def test_profile_intake_dedupes_existing_profile_items():
    client = TestClient(app)
    existing = "\n".join(
        [
            "Role: Data Analyst Intern",
            "Company/Context: NovaData",
            "Actions: Built Python and SQL dashboards for weekly operations reporting.",
            "Tools: Python, SQL",
            "Impact: Improved reporting turnaround by 30% through automated data checks.",
        ]
    )
    saved = client.post("/profile/items", json={"category": "work_experience", "value": existing})
    assert saved.status_code == 200

    response = client.post(
        "/profile/intake",
        json={
            "content": "Experience\nData Analyst Intern, NovaData\nBuilt Python and SQL dashboards for weekly operations reporting.\nImproved reporting turnaround by 30% through automated data checks.",
            "source_type": "text",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert not any(item["category"] == "work_experience" and "Data Analyst" in item["title"] for item in body["profile_candidates"])


def test_profile_intake_updates_existing_education_gpa_without_duplicates():
    client = TestClient(app)
    bachelor = "\n".join(
        [
            "School: Washburn University",
            "Degree: Bachelor of Science in Business Administration (Finance)",
            "Location: Topeka, KS",
            "Dates: Aug. 2018 - May 2021",
            "Details: N/A",
        ]
    )
    master = "\n".join(
        [
            "School: Washington University in St. Louis",
            "Degree: Master of Science in Quantitative Finance",
            "Location: St. Louis, MO",
            "Dates: Aug. 2021 - Dec. 2022",
        ]
    )
    assert client.post("/profile/items", json={"category": "education", "value": bachelor}).status_code == 200
    assert client.post("/profile/items", json={"category": "education", "value": master}).status_code == 200

    response = client.post(
        "/profile/intake",
        json={"content": "GPA is 3.93 for my Bachelor and 3.5 for master, help me udpate it", "source_type": "auto"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_type"] == "memory"
    education_updates = [item for item in body["profile_candidates"] if item["category"] == "education"]
    assert len(education_updates) == 2
    assert any("Washburn University" in item["optimized_content"] and "GPA: 3.93" in item["optimized_content"] for item in education_updates)
    assert any("Washington University in St. Louis" in item["optimized_content"] and "GPA: 3.5" in item["optimized_content"] for item in education_updates)

    for item in education_updates:
        saved = client.post("/profile/items", json={"category": "education", "value": item["optimized_content"]})
        assert saved.status_code == 200

    profile = client.get("/profile").json()
    assert len(profile["education"]) == 2
    assert any("Bachelor of Science" in item and "GPA: 3.93" in item and "Details: N/A" not in item for item in profile["education"])
    assert any("Master of Science" in item and "GPA: 3.5" in item for item in profile["education"])


def test_profile_item_save_merges_similar_skill_values():
    client = TestClient(app)
    first = client.post("/profile/items", json={"category": "skills", "value": "FastAPI"})
    assert first.status_code == 200
    merged = client.post("/profile/items", json={"category": "skills", "value": "Skills: FastAPI, API design"})
    assert merged.status_code == 200
    assert len([item for item in merged.json()["skills"] if "FastAPI" in item]) == 1
    assert "API Design" in merged.json()["skills"]


def test_profile_item_skill_normalization_blocks_fragments_and_denylist():
    client = TestClient(app)

    response = client.post(
        "/profile/items",
        json={"category": "skills", "value": "Power BI, Power Query, Excel, SQL, N/A, none, unknown, Power, BI"},
    )

    assert response.status_code == 200
    skills = response.json()["skills"]
    assert "Power BI" in skills
    assert "Power Query" in skills
    assert "Excel" in skills
    assert "SQL" in skills
    assert "Power" not in skills
    assert "BI" not in skills
    assert "N/A" not in skills
    assert "none" not in [item.lower() for item in skills]
    assert "unknown" not in [item.lower() for item in skills]
    confirmed = client.get("/profile/evidence?status=confirmed")
    assert confirmed.status_code == 200
    confirmed_items = confirmed.json()["items"]
    assert any(item["canonical_name"] == "Power BI" and item["source_ids"] for item in confirmed_items)


def test_profile_evidence_state_machine_confirm_requires_transition():
    client = TestClient(app)
    intake = client.post(
        "/profile/intake",
        json={
            "content": "I built Power BI dashboards for weekly KPI reporting, but I still need to confirm the exact stakeholder and metric.",
            "source_type": "text",
        },
    )
    assert intake.status_code == 200
    candidate = intake.json()["profile_candidates"][0]
    assert candidate["status"] == "candidate"
    assert candidate["evidence_id"]

    evidence_before = client.get("/profile/evidence?status=confirmed").json()["items"]
    assert not any(item["id"] == candidate["evidence_id"] for item in evidence_before)

    clarified = client.post(
        f"/profile/evidence/{candidate['evidence_id']}/transition",
        json={"status": "needs_clarification", "note": "Needs stakeholder."},
    )
    assert clarified.status_code == 200
    assert clarified.json()["status"] == "needs_clarification"

    rejected_bad_transition = client.post(
        f"/profile/evidence/{candidate['evidence_id']}/transition",
        json={"status": "archived"},
    )
    assert rejected_bad_transition.status_code == 400

    confirmed = client.post(
        f"/profile/evidence/{candidate['evidence_id']}/transition",
        json={
            "status": "confirmed",
            "content": "Built Power BI dashboards for weekly KPI reporting used by project stakeholders.",
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["source_ids"]
    profile = client.get("/profile").json()
    assert "Power BI" in profile["skills"] or any("Power BI dashboards" in item for item in profile["work_experience"] + profile["interview_insights"])


def test_jd_match_engine_distinguishes_transferable_and_missing():
    client = TestClient(app)
    saved = client.post(
        "/profile/items",
        json={
            "category": "work_experience",
            "value": "\n".join(
                [
                    "Role: PM Analyst",
                    "Company/Context: Danovo Energy Solutions",
                    "Actions: Built BI reporting and KPI dashboards with Power BI and SQL for project reviews.",
                    "Tools: Power BI, SQL",
                    "Impact: Improved weekly review consistency for 60 leaders.",
                ]
            ),
        },
    )
    assert saved.status_code == 200
    jd = client.post(
        "/jds/text",
        json={
            "name": "legal-data-jd.txt",
            "text": "\n".join(
                [
                    "Company: LegalCo",
                    "Legal Data Analyst",
                    "Responsibilities",
                    "Analyze and interpret legal data to support legal strategies and initiatives.",
                    "Requirements",
                    "Strong understanding of legal terminology and processes",
                    "Proficiency in Excel, SQL, and Tableau",
                ]
            ),
        },
    )
    assert jd.status_code == 200
    matched = client.get(f"/jds/{jd.json()['jd_id']}/match")
    assert matched.status_code == 200
    matches = matched.json()["matches"]
    legal_data = next(item for item in matches if "Analyze and interpret legal data" in item["requirement"])
    assert legal_data["match_type"] == "transferable"
    assert "legal" in legal_data["gap"].lower()
    legal_terms = next(item for item in matches if "Legal Terminology" in item["requirement"] or "legal terminology" in item["requirement"].lower())
    assert legal_terms["match_type"] == "missing"
    assert legal_terms["recommended_action"] == "add_evidence"


def test_profile_intake_upload_accepts_files_and_returns_candidates():
    client = TestClient(app)
    source_text = "\n".join(
        [
            "Demo Candidate",
            "Experience",
            "Research Assistant",
            "Designed machine learning experiments and analyzed user behavior data.",
            "Education",
            "MS Food Science",
            "Skills",
            "Python, SQL, Power BI",
        ]
    )

    response = client.post(
        "/profile/intake/upload",
        json={
            "name": "resume.txt",
            "content_base64": base64.b64encode(source_text.encode("utf-8")).decode("ascii"),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_type"] == "file"
    assert body["document_id"]
    assert body["profile_candidates"]
    assert any(item["category"] == "work_experience" for item in body["profile_candidates"])


def test_profile_intake_blocked_link_is_saved_as_evidence(monkeypatch):
    def blocked_fetch(_url: str) -> tuple[str, str]:
        raise RuntimeError("Invalid status code '999 <none>'")

    monkeypatch.setattr("shadowtwin_worker.api.fetch_visible_text", blocked_fetch)
    client = TestClient(app)

    response = client.post("/profile/intake", json={"content": "https://www.linkedin.com/in/example-profile", "source_type": "auto"})

    assert response.status_code == 200
    body = response.json()
    assert body["source_type"] == "link"
    assert body["document_id"]
    assert "blocked direct reading" in body["summary"]
    documents = client.get("/documents").json()
    assert documents[0]["document_type"] == "notes"
    assert "could not read this link" in documents[0]["preview"]


def test_profile_intake_login_page_is_not_treated_as_profile(monkeypatch):
    def login_fetch(_url: str) -> tuple[str, str]:
        return (
            "LinkedIn profile",
            "LinkedIn Skip to main content Join now Sign in Forgot password "
            "Sign in to view this demo profile. People also viewed. "
            "Join now Sign in " * 18,
        )

    monkeypatch.setattr("shadowtwin_worker.api.fetch_visible_text", login_fetch)
    client = TestClient(app)

    response = client.post("/profile/intake", json={"content": "https://www.linkedin.com/in/example-profile", "source_type": "auto"})

    assert response.status_code == 200
    body = response.json()
    assert body["source_type"] == "link"
    assert "blocked direct reading" in body["summary"]
    documents = client.get("/documents").json()
    assert "could not read this link" in documents[0]["preview"]


def test_chat_stream_can_skip_session_save_for_speculative_answers():
    client = TestClient(app)

    with client.stream("POST", "/chat/stream", json={"message": "Tell me about your strongest project", "save_session": False}) as stream:
        assert stream.status_code == 200
        lines = [json.loads(line) for line in stream.iter_lines() if line]

    assert lines[-1]["type"] == "done"
    assert client.get("/sessions/default/summary").json()["answer_count"] == 0


def test_practice_question_store_persists_saved_questions():
    client = TestClient(app)

    saved = client.post(
        "/practice/questions",
        json={
            "text": "Tell me about a project where you improved retrieval quality.",
            "source": "manual",
            "type": "behavioral",
            "difficulty": "medium",
            "goal": "Practice evidence-backed STAR answer.",
        },
    )

    assert saved.status_code == 200
    question = saved.json()["question"]
    assert question["id"].startswith("question_")
    assert question["type"] == "behavioral"

    listed = client.get("/practice/questions")
    assert listed.status_code == 200
    assert listed.json()[0]["text"] == "Tell me about a project where you improved retrieval quality."

    updated = client.patch(
        f"/practice/questions/{question['id']}",
        json={"text": "Tell me about a project where you improved search quality.", "type": "technical", "goal": "Practice tradeoffs."},
    )
    assert updated.status_code == 200
    assert updated.json()["question"]["type"] == "technical"
    assert "search quality" in updated.json()["question"]["text"]

    deleted = client.delete(f"/practice/questions/{question['id']}")
    assert deleted.status_code == 200
    assert client.get("/practice/questions").json() == []


def test_profile_items_practice_review_and_session_summary():
    client = TestClient(app)
    added = client.post("/profile/items", json={"category": "skills", "value": "FastAPI"})
    assert added.status_code == 200
    assert "FastAPI" in added.json()["skills"]

    updated = client.patch(
        "/profile/items",
        json={
            "original_category": "skills",
            "original_value": "FastAPI",
            "category": "skills",
            "value": "FastAPI and API design",
        },
    )
    assert updated.status_code == 200
    assert "FastAPI" in updated.json()["skills"]
    assert "API Design" in updated.json()["skills"]

    removed = client.post("/profile/items/delete", json={"category": "skills", "value": "FastAPI and API design"})
    assert removed.status_code == 200
    assert "API Design" in removed.json()["skills"]

    review = client.post(
        "/interview/review-answer",
        json={
            "question": "Tell me about a project.",
            "answer": "I built a local interview copilot and learned to simplify the UI around the core user workflow.",
            "source": "practice",
            "save_session": True,
        },
    )
    assert review.status_code == 200
    assert review.json()["follow_up_questions"]
    assert "context_refs" in review.json()

    session_after_review = client.get("/sessions/default").json()
    assert len(session_after_review["reviews"]) == 1
    assert session_after_review["reviews"][0]["review"]["score"] == review.json()["score"]

    client.post(
        "/transcripts/events",
        json={
            "id": "sys_summary",
            "timestamp": 1,
            "source": "system_output",
            "speaker": "interviewer",
            "text": "Tell me about your strongest project.",
            "is_final": True,
            "confidence": 0.9,
        },
    )
    summary = client.get("/sessions/default/summary")
    assert summary.status_code == 200
    assert summary.json()["interviewer_questions"]
    assert summary.json()["review_count"] == 1
    assert summary.json()["follow_up_prep"]

    deleted_review = client.delete("/sessions/default/reviews/0")
    assert deleted_review.status_code == 200
    assert deleted_review.json()["ok"]
    assert client.get("/sessions/default/summary").json()["review_count"] == 0

    deleted_event = client.delete("/sessions/default/transcripts/sys_summary")
    assert deleted_event.status_code == 200
    assert deleted_event.json()["ok"]

    cleared = client.delete("/sessions/default")
    assert cleared.status_code == 200
    assert client.get("/sessions/default/summary").json()["transcript_count"] == 0


def test_review_profile_updates_are_staged_not_confirmed():
    client = TestClient(app)
    before_confirmed = client.get("/profile/evidence?status=confirmed").json()["items"]

    review = client.post(
        "/interview/review-answer",
        json={
            "question": "Tell me about a dashboard project.",
            "answer": "I built a Power BI dashboard that reduced recurring manual reporting effort by about 10 hours per week.",
            "source": "practice",
            "save_session": True,
        },
    )

    assert review.status_code == 200
    candidates = client.get("/profile/evidence?status=candidate").json()["items"]
    assert any("10 hours per week" in item["content"] for item in candidates)
    after_confirmed = client.get("/profile/evidence?status=confirmed").json()["items"]
    assert len(after_confirmed) == len(before_confirmed)


def test_practice_plan_returns_questions():
    client = TestClient(app)
    response = client.post("/practice/plan", json={"focus_modes": ["mock_interview", "coding"], "include_coding": True})

    assert response.status_code == 200
    body = response.json()
    assert body["strategy"]
    assert body["items"]
    assert all(item["question"] for item in body["items"])


def test_coding_practice_plan_is_separate_and_structured():
    client = TestClient(app)

    response = client.post(
        "/practice/plan",
        json={"question_type": "coding", "include_coding": True, "sources": ["coding"], "difficulty": "medium"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["items"]
    assert all(item["category"] == "coding" for item in body["items"])
    assert all(item["constraints"] for item in body["items"])
    assert all(item["examples"] for item in body["items"])
    assert all(item["hints"] for item in body["items"])
    assert all(item["starter_code"] for item in body["items"])


def test_practice_plan_uses_match_gaps_and_technical_drills():
    client = TestClient(app)
    assert client.post(
        "/profile/items",
        json={
            "category": "work_experience",
            "value": "Role: BI Analyst\nActions: Built Power BI KPI reporting with SQL.\nImpact: Improved weekly reviews for 60 leaders.",
        },
    ).status_code == 200
    jd = client.post(
        "/jds/text",
        json={
            "name": "legal-analytics.txt",
            "text": "Company: LegalCo\nLegal Data Analyst\nResponsibilities\nAnalyze legal data\nRequirements\nSQL Tableau legal terminology",
        },
    )
    assert jd.status_code == 200

    response = client.post(
        "/practice/plan",
        json={"jd_id": jd.json()["jd_id"], "question_type": "technical", "include_coding": False, "sources": ["technical"], "count": 5},
    )

    assert response.status_code == 200
    body = response.json()
    questions = "\n".join(item["question"] for item in body["items"])
    assert "SQL drill" in questions or "Dashboard critique" in questions
    assert any(item["category"] in {"technical-drill", "deep-dive", "role-drill"} for item in body["items"])
    assert not any(item["category"] == "coding" for item in body["items"])
