from __future__ import annotations

import re

from shadowtwin_worker.answer_engine import AnswerEngine, _grounded_evidence_answer, _normalize_answer_payload, classify_question
from shadowtwin_worker.interview_review import InterviewReviewEngine
from shadowtwin_worker.models import GenerateAnswerRequest, InterviewAnswerReviewRequest, PracticePlanRequest, QuestionType
from shadowtwin_worker.practice_planner import PracticePlanner
from shadowtwin_worker.rag.store import RagStore


INTERNAL_ANSWER_FRAMING = (
    "i would position myself",
    "resume base",
    "work centered on",
    "without inventing",
    "confirmed evidence",
    "profile evidence",
    "answer mode",
    "unsupported claim",
)


class MalformedJsonLlm:
    is_mock = False

    def chat_json(self, *_args, **_kwargs):
        raise ValueError("Malformed JSON from model")


class HallucinatedClaimLlm:
    is_mock = False

    def chat_json(self, *_args, **_kwargs):
        return {
            "confidence": "high",
            "key_bullets": ["Claim a 30% latency reduction with vector search at a previous company."],
            "short_answer": (
                "At my previous company, I built vector search for real-time model inference, "
                "deployed a FastAPI feature store in production, and reduced latency by 30%."
            ),
            "follow_up_prep": [],
            "risk_warning": "",
        }

    def chat_text_stream(self, *_args, **_kwargs):
        yield "I built vector search for real-time model inference and reduced latency by 30%."


class SkillInflationLlm:
    is_mock = False

    def chat_json(self, *_args, **_kwargs):
        return {
            "confidence": "high",
            "key_bullets": ["Overstate a skill keyword as work experience."],
            "short_answer": "In my previous role, I used Power BI to build executive dashboards for finance leaders.",
            "follow_up_prep": [],
            "risk_warning": "",
        }

    def chat_text_stream(self, *_args, **_kwargs):
        yield "In my previous role, I used Power BI to build executive dashboards for finance leaders. "
        yield "That helped me communicate metrics clearly."


class WorkedWithSkillInflationLlm:
    is_mock = False

    def chat_json(self, *_args, **_kwargs):
        return {
            "confidence": "high",
            "key_bullets": ["Overstate familiarity as hands-on work."],
            "short_answer": "I\u2019ve worked with Power BI to build dashboards and reports for stakeholders.",
            "follow_up_prep": [],
            "risk_warning": "",
        }

    def chat_text_stream(self, *_args, **_kwargs):
        yield "I\u2019ve worked with Power BI to build dashboards and reports for stakeholders. "
        yield "I would connect it to Excel and SQL for analysis."


class LegalStoryHallucinationLlm:
    is_mock = False

    def chat_json(self, *_args, **_kwargs):
        return {
            "confidence": "high",
            "key_bullets": ["Invent a legal data project."],
            "short_answer": (
                "During a group project in my data analytics coursework, we were analyzing a public legal dataset to identify patterns in case outcomes. "
                "I noticed our initial approach was missing jurisdictional differences, so I built an additional filter in SQL by court type. "
                "That extra step changed our final recommendation."
            ),
            "follow_up_prep": [],
            "risk_warning": "",
        }

    def chat_text_stream(self, *_args, **_kwargs):
        yield (
            "During a group project in my data analytics coursework, we were analyzing a public legal dataset to identify patterns in case outcomes. "
            "I noticed our initial approach was missing jurisdictional differences, so I built an additional filter in SQL by court type. "
            "That extra step changed our final recommendation."
        )


class MetaAnswerLlm:
    is_mock = False

    def chat_json(self, *_args, **_kwargs):
        return {
            "confidence": "medium",
            "key_bullets": [],
            "short_answer": (
                "I would position myself as a flexible candidate across research, analysis, and communication. "
                "My resume base is Utilize analytics tools to extract, manipulate, and analyze large sets of legal data. "
                "For work centered on Analyze and interpret legal data, I can explain how I would handle the work end to end without inventing production metrics."
            ),
            "follow_up_prep": [],
            "risk_warning": "",
        }

    def chat_text_stream(self, *_args, **_kwargs):
        yield (
            "I would position myself as a flexible candidate across research, analysis, and communication. "
            "My resume base is Utilize analytics tools to extract, manipulate, and analyze large sets of legal data. "
            "For work centered on Analyze and interpret legal data, I can explain how I would handle the work end to end without inventing production metrics."
        )


class LegalRolePackagingLlm:
    is_mock = False

    def chat_json(self, *_args, **_kwargs):
        return {
            "confidence": "high",
            "key_bullets": ["Package JD-only legal context as candidate experience."],
            "short_answer": (
                "My background includes legal data analysis, and I worked on legal datasets to identify case outcomes. "
                "That experience makes me a strong fit for a legal analyst role."
            ),
            "follow_up_prep": [],
            "risk_warning": "",
        }

    def chat_text_stream(self, *_args, **_kwargs):
        yield (
            "My background includes legal data analysis, and I worked on legal datasets to identify case outcomes. "
            "That experience makes me a strong fit for a legal analyst role."
        )


class CodingSolutionLlm:
    is_mock = False

    def chat_json(self, *_args, **_kwargs):
        return {
            "confidence": "high",
            "key_bullets": ["Use a hash map."],
            "short_answer": "Use a hash map.\n```python\ndef two_sum(nums, target):\n    seen = {}\n    for i, num in enumerate(nums):\n        need = target - num\n        if need in seen:\n            return [seen[need], i]\n        seen[num] = i\n    return []\n```",
            "follow_up_prep": [],
            "risk_warning": "",
        }

    def chat_text_stream(self, *_args, **_kwargs):
        yield "Use a hash map.\n```python\n"
        yield "def two_sum(nums, target):\n    seen = {}\n"
        yield "    for i, num in enumerate(nums):\n        need = target - num\n        if need in seen:\n            return [seen[need], i]\n        seen[num] = i\n    return []\n```"


def test_rag_retrieves_matching_project_context():
    store = RagStore()
    store.index_document(
        "resume-1",
        "Projects: Built a FastAPI and Svelte interview assistant with document ingestion, local retrieval, and DeepSeek prompts.",
    )

    results = store.retrieve("Tell me about your most relevant project and document ingestion.", top_k=3)

    assert results
    assert "FastAPI" in results[0].text


def test_rag_strips_terminal_punctuation():
    store = RagStore()
    store.index_document("resume-2", "Projects: Built a Tauri desktop copilot.")

    results = store.retrieve("Tell me about your project.", top_k=3)

    assert results
    assert "Tauri" in results[0].text


def test_answer_engine_gives_relevant_answer_when_no_evidence():
    answer = AnswerEngine().generate(GenerateAnswerRequest(question="Tell me about Kubernetes production incidents."))

    assert answer.answer.confidence == "low"
    assert answer.answer.key_bullets
    assert answer.answer.short_answer
    assert "..." in answer.answer.short_answer
    assert answer.answer.risk_warning
    assert answer.retrieved_context == []
    assert "prepared example" in answer.answer.short_answer.lower()
    assert "dairyco" not in answer.answer.short_answer.lower()


def test_answer_engine_no_evidence_matches_chinese_question_language():
    answer = AnswerEngine().generate(GenerateAnswerRequest(question="如果我不知道怎么回答项目挑战怎么办？"))

    assert answer.answer.confidence == "low"
    assert answer.answer.short_answer
    assert "..." in answer.answer.short_answer
    assert "我" in answer.answer.short_answer
    assert answer.answer.risk_warning


def test_classify_question_handles_chinese_interview_terms():
    assert classify_question("请讲一下你的项目") == QuestionType.PROJECT_DEEP_DIVE
    assert classify_question("讲一个你遇到冲突的经历") == QuestionType.BEHAVIORAL
    assert classify_question("怎么处理 Kubernetes production incident?") == QuestionType.TECHNICAL_CONCEPT
    assert classify_question("Let's say your manager tells you to do something, but I tell you to do it a different way. What do you do?") == QuestionType.BEHAVIORAL


def test_manager_direction_conflict_answer_avoids_bad_live_framing():
    question = "Let's say your manager tells you to do something, but I tell you to do it a different way. What do you do?"

    answer = AnswerEngine().generate(GenerateAnswerRequest(question=question))
    text = answer.answer.short_answer.lower()

    assert not text.startswith("that's a great question")
    assert "interviewer suggested" not in text
    assert "chain of command" not in text
    assert "manager" in text
    assert "tradeoffs" in text


def test_manager_direction_conflict_stream_uses_same_safe_answer():
    question = "Let's say your manager tells you to do something, but I tell you to do it a different way. What do you do?"

    text = "".join(AnswerEngine().stream_answer_text(GenerateAnswerRequest(question=question))).lower()

    assert text
    assert "interviewer suggested" not in text
    assert "chain of command" not in text
    assert "tradeoffs" in text


def test_answer_engine_uses_retrieved_evidence():
    store = RagStore()
    store.index_document(
        "resume-1",
        "Project: ShadowTwin. Built a Svelte and Tauri desktop app with a Python FastAPI worker and local RAG.",
    )
    answer = AnswerEngine(rag_store=store).generate(GenerateAnswerRequest(question="Tell me about your Tauri project."))

    assert answer.retrieved_context
    assert answer.answer.key_bullets


def test_answer_engine_replaces_unsupported_llm_claims_with_grounded_fallback():
    store = RagStore()
    store.index_document(
        "profile-1",
        "Project: ShadowTwin. Built a Svelte and FastAPI interview copilot connecting document evidence to generated answers.",
    )

    answer = AnswerEngine(rag_store=store, llm=HallucinatedClaimLlm()).generate(
        GenerateAnswerRequest(question="Tell me about your FastAPI project.")
    )

    assert "30%" not in answer.answer.short_answer
    assert "vector search" not in answer.answer.short_answer.lower()
    assert "real-time model inference" not in answer.answer.short_answer.lower()
    assert "previous company" not in answer.answer.short_answer.lower()
    assert "feature store" not in answer.answer.short_answer.lower()
    assert "unsupported detail" in answer.answer.risk_warning
    assert answer.retrieved_context


def test_stream_answer_replaces_unsupported_llm_claims_with_grounded_fallback():
    store = RagStore()
    store.index_document(
        "profile-2",
        "Project: ShadowTwin. Built a Svelte and FastAPI interview copilot connecting document evidence to generated answers.",
    )

    text = "".join(
        AnswerEngine(rag_store=store, llm=HallucinatedClaimLlm()).stream_answer_text(
            GenerateAnswerRequest(question="Tell me about your FastAPI project.")
        )
    )

    assert text
    assert "30%" not in text
    assert "vector search" not in text.lower()
    assert "previous company" not in text.lower()
    assert "feature store" not in text.lower()
    assert "document evidence" in text.lower() or "confirmed evidence" in text.lower()


def test_answer_engine_does_not_turn_skill_keyword_into_work_experience():
    store = RagStore()
    store.index_document("profile-skills", "Skills: Power BI, Excel, SQL")

    answer = AnswerEngine(rag_store=store, llm=SkillInflationLlm()).generate(
        GenerateAnswerRequest(question="Tell me about your Power BI work experience.")
    )

    assert "previous role" not in answer.answer.short_answer.lower()
    assert "executive dashboards" not in answer.answer.short_answer.lower()
    assert "unsupported detail" in answer.answer.risk_warning


def test_stream_answer_does_not_turn_skill_keyword_into_work_experience():
    store = RagStore()
    store.index_document("profile-skills", "Skills: Power BI, Excel, SQL")

    text = "".join(
        AnswerEngine(rag_store=store, llm=SkillInflationLlm()).stream_answer_text(
            GenerateAnswerRequest(question="Tell me about your Power BI work experience.")
        )
    )

    assert "previous role" not in text.lower()
    assert "executive dashboards" not in text.lower()
    assert "confirmed evidence" in text.lower() or "familiar" in text.lower() or "skill" in text.lower()


def test_stream_answer_blocks_worked_with_skill_inflation():
    store = RagStore()
    store.index_document("profile-skills", "Skills: Power BI, Excel, SQL")

    text = "".join(
        AnswerEngine(rag_store=store, llm=WorkedWithSkillInflationLlm()).stream_answer_text(
            GenerateAnswerRequest(question="Tell me about your Power BI work experience.")
        )
    )

    assert "worked with power bi" not in text.lower()
    assert "build dashboards" not in text.lower()
    assert "confirmed evidence" in text.lower() or "familiar" in text.lower() or "skill" in text.lower()


def test_grounded_fallback_expands_from_jd_without_audit_log_style():
    context = [
        "\n".join(
            [
                "Target JD evidence:",
                "Company: Truist Financial",
                "Role: Legal Data Analyst",
                "Responsibilities: Conduct in-depth research on legal issues and provide insights and recommendations",
                "Skills: Excel; SQL; Tableau",
            ]
        ),
        "Work experience: Conducted in-depth research on legal issues and summarized recommendations for reviewers.",
    ]

    answer = _grounded_evidence_answer(
        GenerateAnswerRequest(question="Why are you a good fit for this Truist legal analyst role?"),
        context,
        ["30%"],
    )
    text = answer.short_answer.lower()

    assert "confirmed overlap is" not in text
    assert "role emphasizes truist financial" not in text
    assert "legal" in text
    assert "recommendation" in text
    assert "risk" in text or "stakeholder" in text or "documentation" in text
    assert "30%" not in text


def test_grounded_fallback_respects_answer_expansion_modes():
    context = [
        "\n".join(
            [
                "Target JD evidence:",
                "Company: Truist Financial",
                "Role: Legal Data Analyst",
                "Responsibilities: Analyze and interpret legal data to support legal strategies and initiatives",
                "Skills: Excel; SQL; Tableau",
            ]
        ),
        "Work experience: Conducted in-depth research on legal issues and summarized recommendations for reviewers.",
    ]

    conservative = _grounded_evidence_answer(
        GenerateAnswerRequest(
            question="Why are you a good fit for this legal data analyst role?",
            answer_mode="conservative",
        ),
        context,
        ["25%"],
    ).short_answer.lower()
    expanded = _grounded_evidence_answer(
        GenerateAnswerRequest(
            question="Why are you a good fit for this legal data analyst role?",
            answer_mode="resume_expand",
        ),
        context,
        ["25%"],
    ).short_answer.lower()
    all_round = _grounded_evidence_answer(
        GenerateAnswerRequest(
            question="Why are you a good fit for this legal data analyst role?",
            answer_mode="all_round",
        ),
        context,
        ["25%"],
    ).short_answer.lower()

    assert "strong part of my background" in conservative
    assert "workflow" in expanded
    assert "research, analysis" in all_round
    assert "25%" not in conservative + expanded + all_round
    assert not any(phrase in conservative + expanded + all_round for phrase in INTERNAL_ANSWER_FRAMING)


def test_role_fit_does_not_wrap_finance_profile_as_legal_experience():
    store = RagStore()
    store.index_document(
        "profile-finance-pm-data",
        "Work experience: PM and finance analytics work using data dashboards, market research, Excel, SQL, and stakeholder summaries.",
    )

    answer = AnswerEngine(rag_store=store, llm=LegalRolePackagingLlm()).generate(
        GenerateAnswerRequest(
            question="Why are you a good fit for this legal data analyst role?",
            live_context=(
                "Target JD evidence:\n"
                "Role: Legal Data Analyst\n"
                "Responsibilities: Analyze and interpret legal data to support legal strategies and initiatives"
            ),
            answer_mode="all_round",
        )
    )
    text = answer.answer.short_answer.lower()

    assert "legal dataset" not in text
    assert "case outcomes" not in text
    assert "worked on legal" not in text
    assert "my background includes legal" not in text
    assert "finance" in text or "pm" in text or "data" in text
    assert "not legal work" in text
    assert "transferable" in text or "apply that structure" in text


def test_stream_role_fit_does_not_wrap_finance_profile_as_legal_experience():
    store = RagStore()
    store.index_document(
        "profile-finance-pm-data",
        "Project: Finance PM dashboard. Built a data summary workflow for market research, stakeholder updates, and decision tracking.",
    )

    text = "".join(
        AnswerEngine(rag_store=store, llm=LegalRolePackagingLlm()).stream_answer_text(
            GenerateAnswerRequest(
                question="Why are you a good fit for this legal data analyst role?",
                live_context=(
                    "Target JD evidence:\n"
                    "Role: Legal Data Analyst\n"
                    "Responsibilities: Analyze and interpret legal data to support legal strategies and initiatives"
                ),
                answer_mode="all_round",
            )
        )
    ).lower()

    assert "legal dataset" not in text
    assert "case outcomes" not in text
    assert "worked on legal" not in text
    assert "my background includes legal" not in text
    assert "finance" in text or "pm" in text or "data" in text
    assert "not legal work" in text


def test_behavioral_example_uses_profile_project_not_jd_story():
    store = RagStore()
    store.index_document(
        "profile-fastapi-project",
        "Project: Built a FastAPI retrieval assistant with Svelte. Actions: implemented document ingestion, retrieval UI, and answer review workflow.",
    )

    answer = AnswerEngine(rag_store=store, llm=LegalStoryHallucinationLlm()).generate(
        GenerateAnswerRequest(
            question="Tell me about a time you went beyond your assigned part.",
            question_type=QuestionType.BEHAVIORAL,
            live_context=(
                "Target JD evidence:\n"
                "Role: Legal Data Analyst\n"
                "Responsibilities: Analyze and interpret legal data to support legal strategies and initiatives"
            ),
            answer_mode="all_round",
        )
    )
    text = answer.answer.short_answer.lower()

    assert "legal dataset" not in text
    assert "court type" not in text
    assert "jurisdictional" not in text
    assert "fastapi" in text or "retrieval" in text or "svelte" in text


def test_generic_behavioral_example_broad_retrieves_profile_project():
    store = RagStore()
    store.index_document(
        "profile-shadowtwin-project",
        "Project: Built ShadowTwin interview assistant with Tauri, Svelte, FastAPI, OCR screen capture, and live answer review workflow.",
    )

    text = "".join(
        AnswerEngine(rag_store=store, llm=LegalStoryHallucinationLlm()).stream_answer_text(
            GenerateAnswerRequest(
                question="Give me an example of going above and beyond.",
                question_type=QuestionType.BEHAVIORAL,
                live_context=(
                    "Target JD evidence:\n"
                    "Role: Legal Data Analyst\n"
                    "Responsibilities: Analyze legal data"
                ),
                answer_mode="all_round",
            )
        )
    ).lower()

    assert "i would use a real example" not in text
    assert "legal dataset" not in text
    assert "shadowtwin" in text or "tauri" in text or "fastapi" in text or "svelte" in text


def test_behavioral_example_with_only_jd_does_not_invent_legal_project():
    text = "".join(
        AnswerEngine(rag_store=RagStore(), llm=LegalStoryHallucinationLlm()).stream_answer_text(
            GenerateAnswerRequest(
                question="Give me an example of going above and beyond.",
                question_type=QuestionType.BEHAVIORAL,
                live_context=(
                    "Target JD evidence:\n"
                    "Role: Legal Data Analyst\n"
                    "Responsibilities: Analyze legal data"
                ),
                answer_mode="all_round",
            )
        )
    ).lower()

    assert "legal dataset" not in text
    assert "court type" not in text
    assert "i would use a real example" not in text
    assert "verified project" in text or "project i can verify" in text


def test_grounded_fallback_returns_spoken_answer_not_internal_framing():
    context = [
        "\n".join(
            [
                "Target JD evidence:",
                "Role: Legal Data Analyst",
                "Responsibilities: Analyze and interpret legal data to support legal strategies and initiatives",
            ]
        ),
        "Work experience: Utilize analytics tools to extract, manipulate, and analyze large sets of legal data.",
    ]

    answer = _grounded_evidence_answer(
        GenerateAnswerRequest(question="tell me how do you use python in your daily work", answer_mode="all_round"),
        context,
        ["internal answer framing"],
    ).short_answer.lower()

    assert "python specifically" in answer
    assert "clean datasets" in answer
    assert "stakeholders" in answer
    assert not any(phrase in answer for phrase in INTERNAL_ANSWER_FRAMING)


def test_stream_replaces_meta_answer_with_candidate_spoken_answer():
    store = RagStore()
    store.index_document(
        "profile-legal-data",
        "Work experience: Utilize analytics tools to extract, manipulate, and analyze large sets of legal data.",
    )

    text = "".join(
        AnswerEngine(rag_store=store, llm=MetaAnswerLlm()).stream_answer_text(
            GenerateAnswerRequest(
                question="tell me how do you use python in your daily work",
                live_context=(
                    "Answer expansion mode: all_round\n"
                    "Target JD evidence:\n"
                    "Responsibilities: Analyze and interpret legal data to support legal strategies and initiatives"
                ),
            )
        )
    ).lower()

    assert "python specifically" in text
    assert "clean datasets" in text
    assert not any(phrase in text for phrase in INTERNAL_ANSWER_FRAMING)


def test_coding_stream_does_not_require_profile_evidence():
    text = "".join(
        AnswerEngine(rag_store=RagStore(), llm=CodingSolutionLlm()).stream_answer_text(
            GenerateAnswerRequest(question="Solve LeetCode Two Sum in Python.", question_type=QuestionType.CODING)
        )
    )

    assert "def two_sum" in text
    assert "```" in text


def test_latest_day_to_cross_template_prefers_current_problem_and_passes_examples():
    mixed_prompt = """
    Coding interview problem detected from the screen.
    Previous visible text: magic square is a 3 x 3 grid. def numMagicSquaresInside(self, grid)
    Current tab: 1970. Last Day Where You Can Still Cross Hard
    There is a 1-based binary matrix where 0 represents land and 1 represents water.
    You are given integers row and col and a 1-based 2D array cells.
    Return the last day where it is possible to walk from the top to the bottom by only walking on land cells.
    AttributeError: 'Solution' object has no attribute 'latestDayToCross'
    """

    text = "".join(
        AnswerEngine(rag_store=RagStore()).stream_answer_text(
            GenerateAnswerRequest(question=mixed_prompt, question_type=QuestionType.CODING)
        )
    )
    code = _first_python_code_block(text)

    assert "def latestDayToCross(self, row, col, cells):" in code
    assert "numMagicSquaresInside" not in code
    ns: dict[str, object] = {}
    exec(code, ns)
    solution = ns["Solution"]()
    assert solution.latestDayToCross(2, 2, [[1, 1], [2, 1], [1, 2], [2, 2]]) == 2
    assert solution.latestDayToCross(2, 2, [[1, 1], [1, 2], [2, 1], [2, 2]]) == 1
    assert solution.latestDayToCross(3, 3, [[1, 2], [2, 1], [3, 3], [2, 2], [1, 1], [1, 3], [2, 3], [3, 2], [3, 1]]) == 3


def test_latest_day_signature_error_returns_full_leetcode_class():
    text = "".join(
        AnswerEngine(rag_store=RagStore()).stream_answer_text(
            GenerateAnswerRequest(
                question=(
                    "TypeError: latestDayToCross() takes exactly 3 arguments (4 given) "
                    "ret = Solution().latestDayToCross(param_1, param_2, param_3)"
                ),
                question_type=QuestionType.CODING,
            )
        )
    )
    code = _first_python_code_block(text)

    assert code.startswith("class Solution")
    assert "def latestDayToCross(self, row, col, cells):" in code
    assert "def latestDayToCross(row, col, cells):" not in code


def test_maximum_level_sum_template_returns_code_block():
    prompt = """
    1161. Maximum Level Sum of a Binary Tree
    Given the root of a binary tree, the level of its root is 1, the level of its children is 2, and so on.
    Return the smallest level x such that the sum of all the values of nodes at level x is maximal.
    def maxLevelSum(self, root):
    """
    text = "".join(
        AnswerEngine(rag_store=RagStore()).stream_answer_text(
            GenerateAnswerRequest(question=prompt, question_type=QuestionType.CODING)
        )
    )
    code = _first_python_code_block(text)

    assert "class Solution" in code
    assert "def maxLevelSum(self, root):" in code
    assert "deque" in code


def _first_python_code_block(text: str) -> str:
    match = re.search(r"```(?:python)?\s*(.*?)```", text, re.DOTALL)
    assert match, text
    return match.group(1).strip()


def test_answer_payload_normalizes_real_llm_shape_drift():
    normalized = _normalize_answer_payload(
        {
            "confidence": "medium",
            "key_bullets": "- one\n- two",
            "short_answer": ["short", "answer"],
            "follow_up_prep": "Prepare evidence.",
            "risk_warning": None,
        }
    )

    assert normalized["key_bullets"] == ["one", "two"]
    assert normalized["short_answer"] == "short answer"
    assert normalized["follow_up_prep"] == ["Prepare evidence."]
    assert normalized["risk_warning"] == ""


def test_real_llm_malformed_json_falls_back_without_500():
    store = RagStore()
    store.index_document("profile-1", "Project: Built a FastAPI retrieval assistant with Svelte.")

    answer = AnswerEngine(rag_store=store, llm=MalformedJsonLlm()).generate(
        GenerateAnswerRequest(question="Tell me about your FastAPI project.")
    )
    review = InterviewReviewEngine(rag_store=store, llm=MalformedJsonLlm()).review(
        InterviewAnswerReviewRequest(question="Tell me about a project.", answer="I built a FastAPI retrieval assistant with Svelte.")
    )
    plan = PracticePlanner(llm=MalformedJsonLlm()).build(PracticePlanRequest(include_coding=True))

    assert answer.answer.short_answer
    assert "malformed JSON" in answer.answer.risk_warning
    assert review.score >= 1
    assert "malformed JSON" in review.risk_warning
    assert plan.items
