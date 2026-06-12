from __future__ import annotations

from shadowtwin_worker.jd_store import JdStore
from shadowtwin_worker.llm.deepseek_adapter import DeepSeekAdapter
from shadowtwin_worker.match_engine import MatchEngine
from shadowtwin_worker.models import PracticePlanItem, PracticePlanRequest, PracticePlanResponse
from shadowtwin_worker.profile_store import ProfileStore


class PracticePlanner:
    def __init__(self, llm: DeepSeekAdapter | None = None) -> None:
        self.llm = llm or DeepSeekAdapter()

    def build(self, request: PracticePlanRequest) -> PracticePlanResponse:
        profile = ProfileStore().get()
        jd_record = None
        if request.jd_id:
            try:
                jd_record = JdStore().get(request.jd_id)
            except FileNotFoundError:
                jd_record = None

        if self.llm.is_mock:
            return _fallback_plan(request, jd_record, profile)

        try:
            payload = self.llm.chat_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are an interview practice coach. Return compact JSON only. "
                            "Create a compact practice plan with realistic questions. "
                            "If question_type is coding or include_coding is true with coding as the selected source, "
                            "return only LeetCode-style coding problems. Otherwise return interview practice questions "
                            "and do not include coding problems. Do not invent candidate facts."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Focus modes: {', '.join(request.focus_modes) or 'general'}\n"
                            f"Include coding: {request.include_coding}\n\n"
                            f"Difficulty: {request.difficulty}\n"
                            f"Question type: {request.question_type}\n"
                            f"Sources: {', '.join(request.sources) or 'auto'}\n\n"
                            f"Candidate profile summary:\n{profile.model_dump_json()[:3200]}\n\n"
                            f"Target JD:\n{jd_record.model_dump_json()[:3200] if jd_record else 'No JD selected.'}\n\n"
                            "Return JSON fields: strategy, items. Each item has question, category, goal, constraints, "
                            "examples, hints, starter_code. For non-coding items, constraints/examples/hints/starter_code "
                            "may be empty. Keep 5-7 items."
                        ),
                    },
                ],
                temperature=0.25,
                max_tokens=1200,
            )
            return PracticePlanResponse.model_validate(_normalize_plan(payload, request, jd_record, profile))
        except Exception:
            return _fallback_plan(request, jd_record, profile)


def _fallback_plan(request: PracticePlanRequest, jd_record, profile) -> PracticePlanResponse:
    if _coding_only(request):
        drills = _coding_drills(request)
        return PracticePlanResponse(
            strategy=(
                "Coding practice is isolated from interview Q&A. Work one algorithm prompt at a time, "
                "then review correctness, edge cases, complexity, and explanation quality."
            ),
            items=drills[: request.count],
        )

    jd_questions = []
    match_questions = []
    if jd_record:
        match_response = MatchEngine().match_jd(jd_record)
        for item in match_response.matches:
            if item.match_type == "missing":
                match_questions.append(
                    PracticePlanItem(
                        question=f"Deep-dive this JD gap: {item.requirement}",
                        category="deep-dive",
                        goal=f"Find or create confirmed evidence. Gap: {item.gap}",
                        hints=[item.reasoning, item.gap, "Do not claim direct experience unless the user confirms it."],
                    )
                )
            elif item.match_type == "transferable":
                match_questions.append(
                    PracticePlanItem(
                        question=f"Practice a transferable answer for: {item.requirement}",
                        category="role-drill",
                        goal=f"Use matched evidence while acknowledging the remaining gap. {item.gap}",
                        hints=[*item.matched_evidence[:2], item.reasoning, item.gap],
                    )
                )
            elif item.match_type == "direct":
                match_questions.append(
                    PracticePlanItem(
                        question=f"Tell me about your evidence for: {item.requirement}",
                        category="mock",
                        goal="Turn confirmed evidence into a concise interview answer.",
                        hints=[*item.matched_evidence[:2], item.reasoning],
                    )
                )
        jd_questions.extend(jd_record.jd.likely_questions[:3])
        jd_questions.extend(f"How would you apply {skill} in this role?" for skill in jd_record.jd.required_skills[:2])

    profile_questions = []
    for project in profile.projects[:3]:
        title = project.title or project.problem or "one project"
        profile_questions.append(f"Walk me through {title}. What decision or tradeoff mattered most?")
    for skill in profile.skills[:3]:
        profile_questions.append(f"Give me an example where you used {skill} and explain the impact.")

    behavioral_questions = [
        "Tell me about a time you handled ambiguity or incomplete information.",
        "Describe a time you received feedback and changed your approach.",
        "Tell me about a conflict or disagreement and how you handled it.",
    ]
    role_fit_questions = [
        "Why are you interested in this role, and what evidence from your background supports that fit?",
        "What would you want to learn in the first 90 days?",
    ]
    technical_questions = [
        "Walk me through one difficult technical or research tradeoff you made.",
        "Explain a technical concept from your background to a non-technical stakeholder.",
    ]
    case_questions = [
        "How would you break down an ambiguous business or product problem before choosing a solution?",
    ]
    question_type = (request.question_type or "all").lower()
    technical_drills = _technical_drills_from_jd(jd_record, request) if jd_record else []
    if match_questions and question_type in {"all", "profile", "technical", "case"}:
        selected = match_questions[: request.count]
        if technical_drills and question_type in {"all", "technical"}:
            selected = [*technical_drills[:2], *selected]
        return PracticePlanResponse(
            strategy=(
                "Recommended next session is driven by the JD/Profile Match Matrix. "
                "Start with missing and transferable gaps, then practice direct evidence."
            ),
            items=selected[: request.count],
        )

    questions = []
    if question_type in {"all", "company", "fit"}:
        questions.extend(jd_questions)
        questions.extend(role_fit_questions)
    if question_type in {"all", "profile"} or "profile" in request.sources:
        questions.extend(profile_questions)
    if question_type in {"all", "behavioral"} or "behavioral" in request.sources:
        questions.extend(behavioral_questions)
    if question_type in {"all", "technical"} or "technical" in request.sources:
        questions.extend(technical_questions)
        questions.extend(item.question for item in technical_drills)
    if question_type in {"all", "case"}:
        questions.extend(case_questions)
    unique = []
    seen = set()
    for question in questions:
        key = question.strip().lower()
        if key and key not in seen:
            seen.add(key)
            unique.append(question.strip())

    items = [
        PracticePlanItem(question=_adjust_for_difficulty(question, request.difficulty), category=_category_for(question), goal=_goal_for(question))
        for question in unique[: request.count]
    ]
    return PracticePlanResponse(
        strategy=_strategy_for(request, bool(jd_record), bool(profile.projects or profile.skills)),
        items=items,
    )


def _normalize_plan(payload: dict, request: PracticePlanRequest, jd_record, profile) -> dict:
    strategy = str(payload.get("strategy") or "").strip()
    raw_items = payload.get("items") or []
    items = []
    if isinstance(raw_items, list):
        for item in raw_items:
            if isinstance(item, str):
                items.append({"question": item, "category": _category_for(item), "goal": _goal_for(item)})
            elif isinstance(item, dict) and item.get("question"):
                items.append(
                    {
                        "question": str(item.get("question", "")).strip(),
                        "category": str(item.get("category") or _category_for(str(item.get("question", "")))).strip(),
                        "goal": str(item.get("goal") or _goal_for(str(item.get("question", "")))).strip(),
                        "constraints": _string_list(item.get("constraints")),
                        "examples": _string_list(item.get("examples")),
                        "hints": _string_list(item.get("hints")),
                        "starter_code": str(item.get("starter_code") or "").strip(),
                    }
                )
    if _coding_only(request):
        items = [item for item in items if _category_for(item["question"]) == "coding" or item.get("category", "").lower() == "coding"]
    else:
        items = [item for item in items if _category_for(item["question"]) != "coding" and item.get("category", "").lower() != "coding"]
    if not items:
        return _fallback_plan(request, jd_record, profile).model_dump()
    return {"strategy": strategy or _strategy_for(request, bool(jd_record), bool(profile.projects or profile.skills)), "items": items[: request.count]}


def _strategy_for(request: PracticePlanRequest, has_jd: bool, has_profile: bool) -> str:
    anchors = []
    if has_jd:
        anchors.append("Target JD")
    if has_profile:
        anchors.append("Profile evidence")
    if request.include_coding:
        anchors.append("code clarity")
    base = ", ".join(anchors) or "your next interview goal"
    return f"Practice from {base}. Difficulty is {request.difficulty}; save only verified, specific facts back to Profile."


def _coding_only(request: PracticePlanRequest) -> bool:
    question_type = (request.question_type or "").lower()
    sources = {item.lower() for item in request.sources}
    return question_type == "coding" or (request.include_coding and sources == {"coding"})


def _coding_drills(request: PracticePlanRequest) -> list[PracticePlanItem]:
    difficulty = request.difficulty or "medium"
    base = [
        {
            "question": "Two Sum: Given an array of integers nums and an integer target, return the indices of the two numbers that add up to target.",
            "constraints": ["2 <= nums.length <= 10^4", "Each input has exactly one solution", "Return indices, not values"],
            "examples": ["nums = [2,7,11,15], target = 9 -> [0,1]", "nums = [3,2,4], target = 6 -> [1,2]"],
            "hints": ["A hash map can remember values you have already seen.", "For each number, look up target - number before storing the current index."],
            "starter_code": "def two_sum(nums: list[int], target: int) -> list[int]:\n    pass",
        },
        {
            "question": "Merge Intervals: Given a list of intervals, merge all overlapping intervals and return the non-overlapping result.",
            "constraints": ["1 <= intervals.length <= 10^4", "intervals[i].length == 2", "Return intervals sorted by start time"],
            "examples": ["[[1,3],[2,6],[8,10],[15,18]] -> [[1,6],[8,10],[15,18]]"],
            "hints": ["Sort by start time first.", "Compare each interval to the end of the last merged interval."],
            "starter_code": "def merge(intervals: list[list[int]]) -> list[list[int]]:\n    pass",
        },
        {
            "question": "Group Anagrams: Given an array of strings, group words that are anagrams of each other.",
            "constraints": ["1 <= strs.length <= 10^4", "0 <= strs[i].length <= 100", "All strings contain lowercase English letters"],
            "examples": ['["eat","tea","tan","ate","nat","bat"] -> [["eat","tea","ate"],["tan","nat"],["bat"]]'],
            "hints": ["An anagram group can use a sorted string or letter counts as its key.", "Use a dictionary from key to list of words."],
            "starter_code": "def group_anagrams(strs: list[str]) -> list[list[str]]:\n    pass",
        },
        {
            "question": "Longest Substring Without Repeating Characters: Return the length of the longest substring without duplicate characters.",
            "constraints": ["0 <= s.length <= 5 * 10^4", "s may contain letters, digits, symbols, and spaces"],
            "examples": ['s = "abcabcbb" -> 3', 's = "bbbbb" -> 1'],
            "hints": ["Use a sliding window.", "Move the left pointer past the last seen duplicate."],
            "starter_code": "def length_of_longest_substring(s: str) -> int:\n    pass",
        },
        {
            "question": "Top K Frequent Elements: Given an integer array and k, return the k most frequent elements.",
            "constraints": ["1 <= nums.length <= 10^5", "1 <= k <= number of unique elements", "The answer is unique"],
            "examples": ["nums = [1,1,1,2,2,3], k = 2 -> [1,2]"],
            "hints": ["Count frequencies first.", "Use a heap or bucket sort depending on your target complexity."],
            "starter_code": "def top_k_frequent(nums: list[int], k: int) -> list[int]:\n    pass",
        },
    ]
    if difficulty == "easy":
        selected = base[:3]
    elif difficulty == "hard":
        selected = [*base[1:], base[0]]
    else:
        selected = base
    return [
        PracticePlanItem(
            question=item["question"],
            category="coding",
            goal="Solve with clear assumptions, code, tests, time complexity, and space complexity.",
            constraints=item["constraints"],
            examples=item["examples"],
            hints=item["hints"],
            starter_code=item["starter_code"],
        )
        for item in selected
    ]


def _technical_drills_from_jd(jd_record, request: PracticePlanRequest) -> list[PracticePlanItem]:
    skills = {skill.lower() for skill in jd_record.jd.required_skills}
    drills: list[PracticePlanItem] = []
    if "sql" in skills or "mysql" in skills:
        drills.append(
            PracticePlanItem(
                question="SQL drill: Given a legal operations table, filter records by date/status, group by matter type, and explain the insight.",
                category="technical-drill",
                goal="Practice SQL reasoning, aggregation, and business interpretation without opening the Python coding editor.",
                constraints=["State assumptions", "Write query outline", "Explain the decision impact"],
                hints=["Use WHERE, GROUP BY, COUNT/SUM, and an interpretation sentence."],
            )
        )
    if "power bi" in skills or "tableau" in skills:
        drills.append(
            PracticePlanItem(
                question="Dashboard critique: Explain how you would design a KPI dashboard for this role and what stakeholder decision it supports.",
                category="technical-drill",
                goal="Show BI thinking: audience, metric definitions, data quality, refresh cadence, and actionability.",
                constraints=["Name the audience", "Define 3 KPIs", "Mention a data quality risk"],
                hints=["Connect Power BI/Tableau evidence to the target role as transferable unless direct domain evidence exists."],
            )
        )
    if any("data analysis" in skill or "analytics" in skill for skill in skills):
        drills.append(
            PracticePlanItem(
                question="Analytics case: You receive messy legal workflow data. How do you clean it, validate it, and produce a reliable insight?",
                category="technical-drill",
                goal="Practice structured analytics thinking for the target JD.",
                constraints=["Clarify fields", "Check quality", "Choose a metric", "Explain caveats"],
                hints=["Use a calm case structure: clarify, inspect, clean, analyze, communicate."],
            )
        )
    return drills[: request.count]


def _adjust_for_difficulty(question: str, difficulty: str) -> str:
    if difficulty == "easy":
        return question
    if difficulty == "hard":
        return f"{question} Add constraints, tradeoffs, and a follow-up challenge."
    return f"{question} Include concrete evidence and one measurable result if true."


def _string_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _category_for(question: str) -> str:
    lower = question.lower()
    if any(term in lower for term in ("code", "algorithm", "complexity", "edge case", "array", "substring", "interval", "anagram", "heap", "tree", "graph")):
        return "coding"
    if any(term in lower for term in ("project", "research", "technical", "tradeoff")):
        return "deep-dive"
    if any(term in lower for term in ("why", "company", "role", "fit")):
        return "fit"
    return "behavioral"


def _goal_for(question: str) -> str:
    category = _category_for(question)
    if category == "coding":
        return "Check correctness, edge cases, communication, and complexity."
    if category == "deep-dive":
        return "Extract concrete evidence, decisions, tradeoffs, and measurable outcomes."
    if category == "fit":
        return "Connect real background to the target role without generic claims."
    return "Build a concise STAR answer with a real lesson."
