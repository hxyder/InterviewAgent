from __future__ import annotations

import re

from shadowtwin_worker.documents.ingest import read_saved_document
from shadowtwin_worker.llm.deepseek_adapter import DeepSeekAdapter
from shadowtwin_worker.jd_store import JdStore
from shadowtwin_worker.models import AnswerPayload, GenerateAnswerRequest, GenerateAnswerResponse, QuestionType
from shadowtwin_worker.rag.store import RagStore, RetrievedChunk, tokens


class AnswerEngine:
    def __init__(self, rag_store: RagStore | None = None, llm: DeepSeekAdapter | None = None) -> None:
        self.rag_store = rag_store or RagStore()
        self.llm = llm or DeepSeekAdapter()

    def generate(self, request: GenerateAnswerRequest) -> GenerateAnswerResponse:
        if request.question_type == QuestionType.UNKNOWN:
            request.question_type = classify_question(request.question)
        known_coding_answer = _known_coding_answer(request.question)
        if known_coding_answer:
            request.question_type = QuestionType.CODING
            return GenerateAnswerResponse(answer=known_coding_answer, retrieved_context=["Known coding template matched from the problem statement."])
        answer_mode = _answer_expansion_mode(request)
        mode_instruction = "" if request.question_type == QuestionType.CODING else f" {_answer_mode_instruction(answer_mode)}"
        mode_line = "" if request.question_type == QuestionType.CODING else f"Answer expansion mode: {answer_mode}\n"
        if _is_manager_direction_conflict_question(request.question):
            return GenerateAnswerResponse(answer=_manager_direction_conflict_payload(), retrieved_context=[])
        retrieved = self.rag_store.retrieve(request.question, top_k=6)
        jd_context = _jd_context_for_request(request)
        live_context = request.live_context.strip()
        story_request = _is_behavioral_example_request(request)
        live_context_items = [f"Live working context:\n{live_context}"] if live_context and not (story_request and _context_has_target_jd([live_context])) else []
        profile_context = [chunk.text for chunk in _answer_evidence_chunks(retrieved, request)]
        if story_request and not profile_context:
            profile_context = _fallback_profile_story_context(self.rag_store, request)
        evidence_context = profile_context if story_request else [*jd_context, *profile_context]
        context = [*live_context_items, *evidence_context]
        if request.question_type == QuestionType.CODING and not context:
            evidence_context = ["Coding interview prompt; solve from the problem statement. No personal experience evidence is required for code."]
            context = evidence_context
        if story_request and not profile_context:
            return GenerateAnswerResponse(answer=self._generate_no_evidence_answer(request), retrieved_context=[])
        if request.question_type != QuestionType.CODING and (not context or _weak_retrieval_for_question(request, retrieved, jd_context)):
            return GenerateAnswerResponse(answer=self._generate_no_evidence_answer(request), retrieved_context=[])

        try:
            payload = self.llm.chat_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are an interview answer assistant. Return compact JSON only. "
                            "Always give a relevant answer the user can say out loud, even if the user is stuck. "
                            "Write short_answer as a spoken interview script, not an essay: 2-4 short sentences, conversational wording, and 1-2 natural pauses using '...'. "
                            "Do not describe how to answer; give the final candidate answer directly in first person. "
                            "Never mention internal labels such as resume base, JD evidence, confirmed evidence, unsupported claims, answer mode, or without inventing. Resolve those boundaries silently. "
                            "Do not start with filler such as 'That's a great question' or 'Great question'. "
                            "Use retrieved evidence for concrete personal experience. "
                            "Do not invent employers, metrics, projects, tools, publications, or responsibilities. "
                            "You may expand from Target JD evidence into likely role work, business context, risks, tradeoffs, and how the candidate would approach the work, as long as you phrase it as role-informed reasoning rather than past personal experience. "
                            "For behavioral/example questions, Target JD evidence can only choose the competency to emphasize; the actual story, project domain, dataset, tools, action, and result must come from Profile evidence. "
                            "If Profile evidence shows a non-legal project, use that real project instead of converting it into a legal or JD-themed example. "
                            "If the JD is in a domain that Profile evidence does not show, state the transfer honestly: the candidate would apply their real PM, finance, data, or project background to that domain. Never relabel the candidate's major, projects, or work history as the JD domain. "
                            "Separate confirmed personal evidence from role-informed expectations; do not make the user sound like they are reading an audit log. "
                            "For coding questions, solve the algorithm directly, explain the high-level reasoning like a candidate thinking aloud, and keep any personal experience claims out of the answer. "
                            "For manager-conflict or competing-direction questions, do not say 'the interviewer suggested' or 'chain of command'; clarify goals, compare tradeoffs, align with the manager, and commit to the chosen path. "
                            "If evidence is weak, still provide a conservative bridge answer and set risk_warning."
                            f"{mode_instruction}"
                            f" {_answer_language_instruction(request.question)}"
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Question type: {request.question_type.value}\n"
                            f"{mode_line}"
                            f"Question: {request.question}\n\n"
                            + _grounding_context_sections(context)
                            + "\n\nReturn JSON fields: confidence, key_bullets, short_answer, follow_up_prep, risk_warning. Keep lists short."
                        ),
                    },
                ],
                temperature=0.25,
                max_tokens=1200 if request.question_type == QuestionType.CODING else 700,
            )
            answer = AnswerPayload.model_validate(_normalize_answer_payload(payload))
        except Exception as exc:
            answer = self._generate_no_evidence_answer(request)
            answer.risk_warning = f"Real LLM answer returned malformed JSON; using local fallback. {answer.risk_warning or exc}"
        if len(context) < 2 and not answer.risk_warning:
            answer.risk_warning = "Evidence is limited; keep the answer conservative."
            answer.confidence = "medium" if answer.confidence == "high" else answer.confidence
        _shape_spoken_answer(answer, request.question)
        unsupported = _unsupported_generated_claims(answer, context)
        if unsupported:
            answer = _grounded_evidence_answer(request, context, unsupported)
            _shape_spoken_answer(answer, request.question)
        elif request.question_type != QuestionType.CODING and _has_internal_answer_framing(answer.short_answer):
            answer = _grounded_evidence_answer(request, context, ["internal answer framing"])
            _shape_spoken_answer(answer, request.question)
        return GenerateAnswerResponse(answer=answer, retrieved_context=context)

    def _generate_no_evidence_answer(self, request: GenerateAnswerRequest) -> AnswerPayload:
        answer = _local_no_evidence_answer(request.question, request.question_type, _answer_expansion_mode(request))
        _shape_spoken_answer(answer, request.question)
        return answer

    def stream_answer_text(self, request: GenerateAnswerRequest, *, live_context: str = "", answer_language: str = "auto"):
        if request.question_type == QuestionType.UNKNOWN:
            request.question_type = classify_question(request.question)
        known_coding_answer = _known_coding_answer(request.question)
        if known_coding_answer:
            request.question_type = QuestionType.CODING
            for chunk in _chunk_spoken_text(known_coding_answer.short_answer):
                yield chunk
            return
        answer_mode = _answer_expansion_mode(request)
        mode_instruction = "" if request.question_type == QuestionType.CODING else f"{_answer_mode_instruction(answer_mode)} "
        mode_line = "" if request.question_type == QuestionType.CODING else f"Answer expansion mode: {answer_mode}\n"
        if _is_manager_direction_conflict_question(request.question):
            for chunk in _chunk_spoken_text(_manager_direction_conflict_answer()):
                yield chunk
            return
        retrieved = self.rag_store.retrieve(request.question, top_k=6)
        jd_context = _jd_context_for_request(request)
        story_request = _is_behavioral_example_request(request)
        profile_context = [chunk.text for chunk in _answer_evidence_chunks(retrieved, request)]
        if story_request and not profile_context:
            profile_context = _fallback_profile_story_context(self.rag_store, request)
        active_live_context = (live_context or request.live_context).strip()
        live_context_items = [
            f"Live working context:\n{active_live_context}"
        ] if active_live_context and not (story_request and _context_has_target_jd([active_live_context])) else []
        context = profile_context if story_request else [*live_context_items, *jd_context, *profile_context]
        if request.question_type == QuestionType.CODING and not context:
            context = ["Coding interview prompt; solve from the problem statement. No personal experience evidence is required for code."]
        if story_request and not profile_context:
            text = self._generate_no_evidence_answer(request).short_answer
            for chunk in _chunk_spoken_text(text):
                yield chunk
            return
        if request.question_type != QuestionType.CODING and (not context or _weak_retrieval_for_question(request, retrieved, jd_context)):
            text = self._generate_no_evidence_answer(request).short_answer
            for chunk in _chunk_spoken_text(text):
                yield chunk
            return

        try:
            stream = self.llm.chat_text_stream(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a live interview copilot. "
                            "Write only the answer the candidate can say out loud. "
                            "No markdown unless the question explicitly asks for code. "
                            "Use short conversational sentences with 1-2 natural pauses using '...'. "
                            "Do not describe how to answer; give the final candidate answer directly in first person. "
                            "Never mention internal labels such as resume base, JD evidence, confirmed evidence, unsupported claims, answer mode, or without inventing. Resolve those boundaries silently. "
                            "Do not start with filler such as 'That's a great question' or 'Great question'. "
                            "Use only the retrieved evidence for concrete personal experience. "
                            "Do not invent employers, metrics, projects, tools, publications, responsibilities, production usage, or hands-on work. "
                            "For role-fit or JD questions, expand beyond the raw evidence by describing likely work content, stakeholder needs, risks, and the approach the candidate would take. Phrase those as 'I would' or 'this role likely needs', not as unverified past experience. "
                            "For behavioral/example questions, Target JD evidence can only choose the competency to emphasize; the actual story, project domain, dataset, tools, action, and result must come from Profile evidence. "
                            "If Profile evidence shows a non-legal project, use that real project instead of converting it into a legal or JD-themed example. "
                            "If the JD is in a domain that Profile evidence does not show, state the transfer honestly: the candidate would apply their real PM, finance, data, or project background to that domain. Never relabel the candidate's major, projects, or work history as the JD domain. "
                            "If evidence only shows a skill keyword, say the candidate is familiar with it or would approach it; do not claim they used it in a job or project. "
                            "For manager-conflict or competing-direction questions, do not say 'the interviewer suggested' or 'chain of command'; clarify goals, compare tradeoffs, align with the manager, and commit to the chosen path. "
                            "For code questions, use this format: Thinking, Plan, Code, Complexity, Talk track. "
                            "The Thinking section should sound like a real candidate explaining the pattern and design choice in 2-3 natural sentences, not a terse textbook note. "
                            "The Plan should be 3 short bullets: data structure, invariant, and edge cases. "
                            "The Code section must contain exactly one clean fenced code block with the final solution only; do not include alternate implementations, scratch snippets, tests, or a second code fence. "
                            "Format code with normal multi-line indentation; never compress a function, loop, or class into one line, even for short solutions. "
                            "The Talk track should be 2 short spoken sentences the candidate can say while coding. "
                            "If the live context says this is a coding follow-up, keep existing code stable unless the interviewer asks for a change. "
                            f"{mode_instruction}"
                            f"{_answer_language_instruction(request.question, answer_language)}"
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            (f"Live context: {active_live_context}\n" if active_live_context else "")
                            + f"Question type: {request.question_type.value}\n"
                            + mode_line
                            + f"Interviewer turn: {request.question}\n\n"
                            + "Grounding policy:\n"
                            + "- Concrete work/project claims require matching Profile evidence.\n"
                            + "- Skills may be discussed as understanding/familiarity unless evidence proves hands-on use.\n"
                            + "- JD evidence should guide role-specific expansion: likely work content, business risks, stakeholder communication, and how the candidate would approach the work.\n"
                            + "- For behavioral/example answers, do not use JD responsibilities as the story setting. Use only Profile projects/work/coursework as the story source.\n"
                            + "- Keep a clear boundary: Profile evidence is what the candidate has done; JD evidence is what the role likely requires.\n\n"
                            + _grounding_context_sections(context)
                        ),
                    },
                ],
                temperature=0.05 if request.question_type == QuestionType.CODING else 0.15,
                max_tokens=1600 if request.question_type == QuestionType.CODING else 520,
            )
            yield from _guarded_stream(stream, request=request, context=context)
            return
        except Exception:
            text = self._generate_no_evidence_answer(request).short_answer

        unsupported = _unsupported_text_claims(text, context)
        if unsupported:
            text = _grounded_evidence_answer(request, context, unsupported).short_answer
        for chunk in _chunk_spoken_text(text):
            yield chunk


def classify_question(text: str) -> QuestionType:
    lower = text.lower()
    if any(phrase in lower for phrase in ("tell me about yourself", "introduce yourself", "自我介绍", "介绍一下自己")):
        return QuestionType.SELF_INTRO
    if any(phrase in lower for phrase in ("walk me through", "resume", "简历")):
        return QuestionType.RESUME_WALKTHROUGH
    if _is_manager_direction_conflict_question(text):
        return QuestionType.BEHAVIORAL
    if any(phrase in lower for phrase in ("time when", "conflict", "challenge", "leadership", "冲突", "挑战", "领导", "失败", "困难")):
        return QuestionType.BEHAVIORAL
    if any(phrase in lower for phrase in ("give me an example", "tell me about a time", "describe a time", "situation where", "went beyond", "above and beyond", "group project", "team project")):
        return QuestionType.BEHAVIORAL
    if any(phrase in lower for phrase in ("code", "algorithm", "complexity", "leetcode", "代码", "算法", "复杂度")):
        return QuestionType.CODING
    if any(
        phrase in lower
        for phrase in (
            "technical",
            "kubernetes",
            "production incident",
            "incident response",
            "system design",
            "database",
            "api",
            "cloud",
            "deployment",
            "debug",
            "architecture",
            "原理",
            "概念",
            "系统设计",
            "数据库",
            "接口",
            "部署",
            "排查",
            "架构",
        )
    ):
        return QuestionType.TECHNICAL_CONCEPT
    if any(phrase in lower for phrase in ("project", "research", "built", "implemented", "项目", "研究", "实现")):
        return QuestionType.PROJECT_DEEP_DIVE
    if "?" in text or lower.startswith(("what", "why", "how", "can you", "could you", "describe")):
        return QuestionType.UNKNOWN
    return QuestionType.SMALL_TALK


def _is_behavioral_example_request(request: GenerateAnswerRequest) -> bool:
    lower = request.question.lower()
    if request.question_type in {QuestionType.BEHAVIORAL, QuestionType.PROJECT_DEEP_DIVE}:
        return True
    return any(
        phrase in lower
        for phrase in (
            "give me an example",
            "tell me about a time",
            "describe a time",
            "situation where",
            "example of",
            "went beyond",
            "above and beyond",
            "group project",
            "team project",
            "challenge you faced",
            "something you built",
            "project you worked on",
        )
    )


def _known_coding_answer(question: str) -> AnswerPayload | None:
    if _looks_like_latest_day_to_cross(question):
        return _latest_day_to_cross_answer()
    if _looks_like_magic_squares(question):
        return _magic_squares_answer()
    if _looks_like_maximum_level_sum(question):
        return _maximum_level_sum_answer()
    return None


def _looks_like_latest_day_to_cross(text: str) -> bool:
    lower = text.lower()
    compact = re.sub(r"[^a-z0-9]+", "", lower)
    return (
        "last day where you can still cross" in lower
        or "latestdaytocross" in compact
        or "1atestdaytocross" in compact
        or ("1-based binary matrix" in lower and "top to the bottom" in lower and "water" in lower and "land" in lower)
    )


def _latest_day_to_cross_answer() -> AnswerPayload:
    code = """class Solution(object):
    def latestDayToCross(self, row, col, cells):
        parent = list(range(row * col + 2))
        rank = [0] * (row * col + 2)
        top = row * col
        bottom = row * col + 1
        land = [[False] * col for _ in range(row)]

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra == rb:
                return
            if rank[ra] < rank[rb]:
                parent[ra] = rb
            elif rank[ra] > rank[rb]:
                parent[rb] = ra
            else:
                parent[rb] = ra
                rank[ra] += 1

        directions = ((1, 0), (-1, 0), (0, 1), (0, -1))

        for day in range(len(cells) - 1, -1, -1):
            r, c = cells[day]
            r -= 1
            c -= 1
            land[r][c] = True
            idx = r * col + c

            if r == 0:
                union(idx, top)
            if r == row - 1:
                union(idx, bottom)

            for dr, dc in directions:
                nr, nc = r + dr, c + dc
                if 0 <= nr < row and 0 <= nc < col and land[nr][nc]:
                    union(idx, nr * col + nc)

            if find(top) == find(bottom):
                return day

        return 0"""
    return AnswerPayload(
        confidence="high",
        key_bullets=[
            "Use reverse union-find: add land back from the last day to the first day.",
            "The first reverse day where virtual top and bottom connect is the latest crossing day.",
            "Return a full LeetCode class with latestDayToCross(self, row, col, cells).",
        ],
        short_answer=(
            "**Thinking**\n"
            "I would solve this in reverse because removing water is easier than simulating flooding forward. "
            "Starting from the fully flooded grid, I add cells back as land from the last day toward day 0. "
            "The first moment the top row connects to the bottom row is exactly the latest day we could still cross.\n\n"
            "**Plan**\n"
            "- Data structure: union-find with two virtual nodes for the top and bottom rows.\n"
            "- Key invariant: active cells are land in the reverse simulation, and connected land components are unioned.\n"
            "- Edge cases: return day 0 if the connection only exists before any flooding.\n\n"
            "**Code**\n"
            f"```python\n{code}\n```\n\n"
            "**Complexity**\n"
            "Time: O(row * col * alpha(row * col)); Space: O(row * col).\n\n"
            "**Talk track**\n"
            "I am reversing the process so each step adds one land cell instead of deleting connectivity. "
            "Once top and bottom connect in reverse, that index is the latest valid day in the original timeline."
        ),
        follow_up_prep=[
            "If LeetCode reports a signature error, paste the complete class block and keep self, row, col, cells in the method signature."
        ],
        risk_warning="",
    )


def _looks_like_magic_squares(text: str) -> bool:
    lower = text.lower()
    compact = re.sub(r"[^a-z0-9]+", "", lower)
    return "nummagicsquaresinside" in compact or ("magic square" in lower and ("3 x 3" in lower or "3x3" in lower))


def _looks_like_maximum_level_sum(text: str) -> bool:
    lower = text.lower()
    compact = re.sub(r"[^a-z0-9]+", "", lower)
    return (
        "maximum level sum of a binary tree" in lower
        or "maxlevelsum" in compact
        or ("smallest level" in lower and "maximum sum" in lower and "binary tree" in lower)
    )


def _maximum_level_sum_answer() -> AnswerPayload:
    code = """# Definition for a binary tree node.
# class TreeNode(object):
#     def __init__(self, val=0, left=None, right=None):
#         self.val = val
#         self.left = left
#         self.right = right
class Solution(object):
    def maxLevelSum(self, root):
        from collections import deque

        queue = deque([root])
        level = 1
        best_level = 1
        best_sum = float("-inf")

        while queue:
            level_sum = 0
            for _ in range(len(queue)):
                node = queue.popleft()
                level_sum += node.val
                if node.left:
                    queue.append(node.left)
                if node.right:
                    queue.append(node.right)

            if level_sum > best_sum:
                best_sum = level_sum
                best_level = level
            level += 1

        return best_level"""
    return AnswerPayload(
        confidence="high",
        key_bullets=[
            "Use BFS to process the tree one level at a time.",
            "Track the level sum and update only on a strictly larger sum.",
            "Returning only on strict improvement preserves the smallest level for ties.",
        ],
        short_answer=(
            "**Thinking**\n"
            "I would use level-order traversal because the problem asks for a comparison across levels. "
            "At each BFS layer, I calculate the sum for that level and compare it with the best sum so far. "
            "I only update the answer when the new sum is strictly larger, which keeps the smallest level in a tie.\n\n"
            "**Plan**\n"
            "- Data structure: queue for BFS by level.\n"
            "- Key invariant: after each layer, best_level stores the smallest level with the largest sum seen so far.\n"
            "- Edge cases: a single node, negative values, and ties between levels.\n\n"
            "**Code**\n"
            f"```python\n{code}\n```\n\n"
            "**Complexity**\n"
            "Time: O(n), where n is the number of nodes; Space: O(w), where w is the maximum tree width.\n\n"
            "**Talk track**\n"
            "I am using BFS so each level is handled as one group. "
            "The strict greater-than comparison is what preserves the smallest level when sums tie."
        ),
        follow_up_prep=["Keep LeetCode's exact method signature: maxLevelSum(self, root)."],
        risk_warning="",
    )


def _magic_squares_answer() -> AnswerPayload:
    code = """class Solution(object):
    def numMagicSquaresInside(self, grid):
        rows, cols = len(grid), len(grid[0])
        if rows < 3 or cols < 3:
            return 0

        def is_magic(r, c):
            seen = set()
            for i in range(3):
                for j in range(3):
                    value = grid[r + i][c + j]
                    if value < 1 or value > 9 or value in seen:
                        return False
                    seen.add(value)

            lines = [
                grid[r][c] + grid[r][c + 1] + grid[r][c + 2],
                grid[r + 1][c] + grid[r + 1][c + 1] + grid[r + 1][c + 2],
                grid[r + 2][c] + grid[r + 2][c + 1] + grid[r + 2][c + 2],
                grid[r][c] + grid[r + 1][c] + grid[r + 2][c],
                grid[r][c + 1] + grid[r + 1][c + 1] + grid[r + 2][c + 1],
                grid[r][c + 2] + grid[r + 1][c + 2] + grid[r + 2][c + 2],
                grid[r][c] + grid[r + 1][c + 1] + grid[r + 2][c + 2],
                grid[r][c + 2] + grid[r + 1][c + 1] + grid[r + 2][c],
            ]
            return all(total == 15 for total in lines)

        answer = 0
        for r in range(rows - 2):
            for c in range(cols - 2):
                if is_magic(r, c):
                    answer += 1
        return answer"""
    return AnswerPayload(
        confidence="high",
        key_bullets=["Check every 3x3 window.", "Validate digits 1-9 and all eight line sums.", "Use LeetCode's exact method signature."],
        short_answer=(
            "**Thinking**\n"
            "I would scan every possible 3x3 window and validate the magic-square rules directly. "
            "Because the window size is fixed, each check is constant time.\n\n"
            "**Plan**\n"
            "- Data structure: a small set for the nine values.\n"
            "- Key invariant: values must be exactly distinct numbers from 1 to 9, and every row, column, and diagonal sums to 15.\n"
            "- Edge cases: grids smaller than 3x3 return 0.\n\n"
            "**Code**\n"
            f"```python\n{code}\n```\n\n"
            "**Complexity**\n"
            "Time: O(m * n); Space: O(1).\n\n"
            "**Talk track**\n"
            "I am checking each fixed-size subgrid, so the validation cost does not grow with input size. "
            "The distinct-number check catches invalid windows before the sum checks matter."
        ),
        follow_up_prep=[],
        risk_warning="",
    )


def _normalize_answer_payload(payload: dict) -> dict:
    normalized = dict(payload)
    confidence = normalized.get("confidence", "low")
    if confidence not in {"high", "medium", "low"}:
        normalized["confidence"] = "low"
    for key in ("key_bullets", "follow_up_prep"):
        value = normalized.get(key, [])
        if isinstance(value, str):
            normalized[key] = [item.strip(" -") for item in value.splitlines() if item.strip(" -")] or [value]
        elif value is None:
            normalized[key] = []
    for key in ("short_answer", "risk_warning"):
        value = normalized.get(key, "")
        if isinstance(value, list):
            normalized[key] = " ".join(str(item) for item in value)
        elif value is None:
            normalized[key] = ""
    return normalized


def _local_no_evidence_answer(question: str, question_type: QuestionType, answer_mode: str = "resume_expand") -> AnswerPayload:
    if _looks_chinese(question):
        return _local_no_evidence_answer_zh(question, question_type, answer_mode)
    return _local_no_evidence_answer_en(question, question_type, answer_mode)


def _local_no_evidence_answer_en(question: str, question_type: QuestionType, answer_mode: str = "resume_expand") -> AnswerPayload:
    if question_type in {QuestionType.TECHNICAL_CONCEPT, QuestionType.CODING}:
        topic = _question_topic_en(question)
        short_answer = (
            f"I want to be transparent here. ... I do not have a prepared example for {topic}. "
            "But I can still reason through it. I would start from the fundamentals, clarify the constraints, talk through the tradeoffs, "
            "and then connect it to the closest real project or coursework example I can verify."
        )
        bullets = [
            "Be honest about the boundary of your hands-on experience.",
            "Explain the concept or approach from fundamentals instead of pretending depth.",
            "Offer to connect it to the closest real project once you choose the example.",
        ]
    elif question_type == QuestionType.BEHAVIORAL:
        if _is_manager_direction_conflict_question(question):
            short_answer = (
                "I would first clarify the goal behind both directions. ... I would ask the other person for their reasoning, then bring that context back to my manager with the tradeoffs and ask which path best supports the team goal. "
                "Once we decide, I would commit to that direction and keep the communication clear so nobody feels ignored."
            )
            bullets = [
                "Clarify intent before choosing a side.",
                "Compare tradeoffs with the manager instead of escalating emotionally.",
                "Commit after the decision and keep communication clear.",
            ]
        else:
            short_answer = (
                "I need to choose a verified project from my background before I give the specific story. ... I do not want to make up the project details, but the answer should focus on what I personally noticed, the extra step I took, and what changed because of it."
            )
            bullets = [
                "Use a real STAR example; do not invent the story.",
                "Keep the action focused on what you personally did.",
                "Close with a lesson that maps back to the role.",
            ]
    else:
        if answer_mode == "all_round":
            short_answer = (
                "I can approach similar work through projects, study, and practice. ... I start by clarifying the goal, learning the missing context quickly, structuring the information, and turning it into a recommendation. "
                "That lets me show both analytical depth and communication without getting stuck on one narrow example."
            )
        elif answer_mode == "conservative":
            short_answer = (
                "I would keep this careful and concise. ... I would give the closest relevant answer first, then explain the method I use: clarify the goal, organize the information, check the tradeoffs, and make the next step clear."
            )
        else:
            short_answer = (
                "I would start with the practical workflow. ... I clarify the objective, organize the information, look for patterns or risks, and turn the result into a clear recommendation. "
                "That is the same approach I would use when the problem is unfamiliar but still analytical."
            )
        bullets = [
            "Give a direct high-level answer instead of freezing.",
            "Bridge to the closest real profile/JD evidence once available.",
            "Avoid unsupported metrics, employers, tools, or project claims.",
        ]
    return AnswerPayload(
        confidence="low",
        key_bullets=bullets,
        short_answer=short_answer,
        follow_up_prep=["Add the real example, metric, or project detail to Profile after the interview."],
        risk_warning="No matching Profile/JD evidence was found; confirm the details before using this live.",
    )


def _local_no_evidence_answer_zh(question: str, question_type: QuestionType, answer_mode: str = "resume_expand") -> AnswerPayload:
    if question_type in {QuestionType.TECHNICAL_CONCEPT, QuestionType.CODING}:
        short_answer = (
            "我会先诚实说，这个点我没有准备到特别具体的项目证据。..."
            "但我可以从基本原理开始讲。先澄清目标和约束，再说我会怎么拆解问题、怎么比较取舍，"
            "最后接到一个我能确认的项目、课程或者实践经历。"
        )
        bullets = [
            "先说明边界，不假装有很深的实战经验。",
            "从原理、约束、取舍和验证方式来回答。",
            "再接到一个真实、可确认的项目或学习经历。",
        ]
    elif question_type == QuestionType.BEHAVIORAL:
        short_answer = (
            "我会用一个真实例子来回答。..."
            "如果一时想不到，我会先说，我想选一个最相关的例子。然后讲清楚当时的情况、我具体做了什么、结果是什么，"
            "以及这件事让我以后怎么做得更好。"
        )
        bullets = [
            "用真实 STAR 例子，不临场编故事。",
            "重点说自己具体做了什么。",
            "最后落到学习和岗位相关性。",
        ]
    else:
        if answer_mode == "all_round":
            short_answer = (
                "我会把能力面展示得更宽，但边界要诚实。..."
                "我可以用项目、学习或练习经验来讲类似工作的处理方式：先澄清目标，快速补齐上下文，整理证据，再把结论变成建议。"
                "但公司、指标、生产环境职责这些内容，必须等 Profile 里有证据再说。"
            )
        elif answer_mode == "conservative":
            short_answer = (
                "我会回答得稳一点。...这个问题我不硬编具体经历。"
                "我会先给最接近、能支持的回答，只做轻度岗位延申，然后说明哪些细节需要后续确认。"
            )
        else:
            short_answer = (
                "我会谨慎一点。...这个问题我先不硬编。"
                "我可以先给一个简洁的高层回答，再连接到我背景里最接近、能确认的经历，"
                "然后延申到我会如何处理这个岗位里的类似工作。"
            )
        bullets = [
            "先给直接的高层回答，避免卡住。",
            "再桥接到最接近的真实经历或 JD 要求。",
            "不要编造公司、指标、工具或项目细节。",
        ]
    return AnswerPayload(
        confidence="low",
        key_bullets=bullets,
        short_answer=short_answer,
        follow_up_prep=["面试后把真实例子、指标或项目细节补进 Profile。"],
        risk_warning="没有找到匹配的 Profile/JD 证据；正式使用前需要确认具体细节。",
    )


def _looks_chinese(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in text)


def _is_manager_direction_conflict_question(text: str) -> bool:
    lower = text.lower()
    return (
        "manager" in lower
        and any(phrase in lower for phrase in ("different way", "another way", "different approach", "disagree", "tells you to do something"))
        and any(phrase in lower for phrase in ("what do you do", "how would you", "what would you", "怎么办", "怎么处理"))
    )


def _answer_language_instruction(question: str, preference: str = "auto") -> str:
    if preference in {"English", "Chinese"}:
        return f"Answer in {preference}; preserve technical terms as spoken."
    if _looks_chinese(question):
        return "Answer in Chinese because the interviewer turn is Chinese or Chinese-dominant; preserve English technical terms."
    return "Answer in English because the interviewer turn is English or English-dominant; preserve Chinese names or terms when needed."


def _answer_expansion_mode(request: GenerateAnswerRequest) -> str:
    explicit = getattr(request, "answer_mode", "resume_expand")
    if explicit in {"conservative", "all_round"}:
        return explicit
    lower_context = request.live_context.lower()
    mode_match = re.search(r"answer expansion mode:\s*(conservative|resume_expand|all_round)\b", lower_context)
    if mode_match:
        return mode_match.group(1)
    if "保守" in request.live_context:
        return "conservative"
    if "全能" in request.live_context:
        return "all_round"
    if "延申" in request.live_context or "延伸" in request.live_context:
        return "resume_expand"
    if explicit in {"conservative", "resume_expand", "all_round"}:
        return explicit
    return "resume_expand"


def _answer_mode_instruction(mode: str) -> str:
    if mode == "conservative":
        return (
            "Answer mode is conservative: make the answer believable and evidence-based. "
            "Use confirmed Profile evidence first, then only light role-informed extension from the JD and the nature of the candidate's prior roles."
        )
    if mode == "all_round":
        return (
            "Answer mode is all-round: present the candidate as broadly capable across research, analysis, communication, projects, learning, and practice. "
            "You may describe project/study/practice exposure only when Profile evidence provides a real basis. For behavioral examples, do not invent a JD-themed project; use the user's actual project domain and only let the JD guide which competency to emphasize. "
            "Do not claim real employers, production work, metrics, or hands-on tool usage unless Profile evidence confirms it."
        )
    return (
        "Answer mode is resume-expand: start from confirmed resume/Profile evidence, then extend into likely role work, workflow details, stakeholder needs, risks, and how the candidate would operate."
    )


def _jd_context_for_request(request: GenerateAnswerRequest) -> list[str]:
    if not request.jd_id:
        return []
    try:
        record = JdStore().get(request.jd_id)
    except FileNotFoundError:
        return []
    jd = record.jd
    parts = [
        "Target JD evidence:",
        f"Company: {jd.company or 'Unknown'}",
        f"Role: {jd.job_title or record.source_name or 'Unknown'}",
        f"Domain: {jd.domain or 'Unknown'}",
    ]
    if jd.responsibilities:
        parts.append("Responsibilities: " + "; ".join(jd.responsibilities[:6]))
    skills = [*jd.required_skills, *jd.preferred_skills]
    if skills:
        parts.append("Skills: " + "; ".join(skills[:10]))
    if jd.culture_signals:
        parts.append("Culture signals: " + "; ".join(jd.culture_signals[:5]))
    if record.interview_focus:
        parts.append("Interview focus: " + "; ".join(record.interview_focus[:5]))
    return ["\n".join(parts)]


def _answer_evidence_chunks(retrieved: list[RetrievedChunk], request: GenerateAnswerRequest) -> list[RetrievedChunk]:
    output: list[RetrievedChunk] = []
    for chunk in retrieved:
        if _chunk_is_target_jd(chunk) and chunk.document_id != request.jd_id:
            continue
        if _chunk_is_target_jd(chunk):
            continue
        output.append(chunk)
    return output


def _fallback_profile_story_context(rag_store: RagStore, request: GenerateAnswerRequest) -> list[str]:
    queries = [
        "Project work experience coursework research built implemented created designed analyzed improved delivered challenge ownership result",
        "real project example personal action result impact team project coursework analytics software data",
        "FastAPI Svelte Tauri Python SQL analytics dashboard report research project",
    ]
    chunks: list[RetrievedChunk] = []
    seen: set[tuple[str, str]] = set()
    for query in queries:
        for chunk in rag_store.retrieve(query, top_k=8):
            key = (chunk.document_id, chunk.text)
            if key in seen or _chunk_is_target_jd(chunk):
                continue
            seen.add(key)
            chunks.append(chunk)
    evidence = _answer_evidence_chunks(chunks, request)
    return [chunk.text for chunk in evidence[:6]]


def _chunk_is_target_jd(chunk: RetrievedChunk) -> bool:
    try:
        document = read_saved_document(chunk.document_id)
    except Exception:
        return chunk.document_id.startswith("jd_") or "target jd evidence:" in chunk.text.lower()
    return document.document_scope == "target_jd" or document.document_type == "jd"


def _weak_retrieval_for_question(request: GenerateAnswerRequest, retrieved: list[RetrievedChunk], extra_context: list[str] | None = None) -> bool:
    if request.question_type not in {QuestionType.TECHNICAL_CONCEPT, QuestionType.CODING}:
        return False
    required_terms = _specific_terms(request.question)
    if not required_terms:
        return False
    context_terms: set[str] = set()
    for chunk in retrieved:
        context_terms.update(tokens(chunk.text))
    for text in extra_context or []:
        context_terms.update(tokens(text))
    return required_terms.isdisjoint(context_terms)


def _specific_terms(question: str) -> set[str]:
    stopwords = {
        "tell",
        "about",
        "your",
        "you",
        "how",
        "what",
        "why",
        "would",
        "could",
        "can",
        "please",
        "describe",
        "explain",
        "experience",
        "经历",
        "怎么",
        "如何",
        "什么",
    }
    known_specific = {
        "kubernetes",
        "docker",
        "fastapi",
        "svelte",
        "tauri",
        "react",
        "python",
        "rust",
        "sql",
        "postgres",
        "mongodb",
        "redis",
        "aws",
        "azure",
        "gcp",
        "cuda",
        "whisper",
    }
    query_terms = {token for token in tokens(question) if token not in stopwords}
    known = query_terms & known_specific
    if known:
        return known
    return {token for token in query_terms if len(token) >= 8}


def _question_topic_en(question: str) -> str:
    topic = question.strip().strip(" ?.!:")
    lower = topic.lower()
    for prefix in (
        "tell me about",
        "can you tell me about",
        "could you tell me about",
        "describe",
        "explain",
        "what is",
        "what are",
        "how would you handle",
        "how do you handle",
    ):
        if lower.startswith(prefix):
            topic = topic[len(prefix) :].strip(" ?.!:")
            break
    if not topic or len(topic) > 80 or _looks_chinese(topic):
        return "that exact topic"
    return topic


def _shape_spoken_answer(answer: AnswerPayload, question: str = "") -> None:
    text = _polish_answer_style(" ".join(answer.short_answer.split()), question)
    if not text:
        return
    if "..." not in text:
        text = _insert_pause(text)
    answer.short_answer = text


def _polish_answer_style(text: str, question: str = "") -> str:
    cleaned = " ".join(text.split())
    cleaned = _strip_leading_filler(cleaned)
    if _is_manager_direction_conflict_question(question) and _has_manager_conflict_style_issue(cleaned):
        return _manager_direction_conflict_answer()
    cleaned = re.sub(r"\bthe interviewer suggested\b", "the other person suggested", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\brespecting the chain of command\b", "keeping the decision process clear", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bchain of command\b", "team alignment", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


_INTERNAL_ANSWER_FRAMING_PHRASES = (
    "i would answer",
    "i would position myself",
    "i would build the answer",
    "i would keep this grounded",
    "resume base",
    "my base is",
    "the base is",
    "supported base",
    "confirmed base",
    "confirmed evidence",
    "profile evidence",
    "jd evidence",
    "from the jd",
    "role emphasizes",
    "without inventing",
    "unsupported claim",
    "unsupported claims",
    "answer mode",
    "not a work-experience claim",
    "my profile supports",
    "current profile is missing",
    "evidence is still thin",
)


def _has_internal_answer_framing(text: str) -> bool:
    lower = text.lower()
    return any(phrase in lower for phrase in _INTERNAL_ANSWER_FRAMING_PHRASES)


def _strip_leading_filler(text: str) -> str:
    patterns = (
        r"^\s*(?:that(?:'|’)s|that is|it(?:'|’)s)?\s*(?:a\s+)?(?:really\s+|very\s+)?(?:great|good|important|classic)\s+question[.!?。！？…\s]*(?:\.\.\.\s*)?",
        r"^\s*(?:great|good)\s+question[.!?。！？…\s]*(?:\.\.\.\s*)?",
    )
    cleaned = text
    for pattern in patterns:
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned or text


def _has_manager_conflict_style_issue(text: str) -> bool:
    lower = text.lower()
    return "interviewer suggested" in lower or "chain of command" in lower


def _manager_direction_conflict_answer() -> str:
    return (
        "I would first clarify the goal behind both directions. ... I would ask the other person for their reasoning, then bring that context back to my manager with the tradeoffs and ask which path best supports the team goal. "
        "Once we decide, I would commit to that direction and keep the communication clear so nobody feels ignored."
    )


def _manager_direction_conflict_payload() -> AnswerPayload:
    return AnswerPayload(
        confidence="medium",
        key_bullets=[
            "Clarify the goal and reasoning behind both directions.",
            "Bring the tradeoffs back to the manager instead of framing it as a power conflict.",
            "Commit to the agreed path and keep communication clear.",
        ],
        short_answer=_manager_direction_conflict_answer(),
        follow_up_prep=["Prepare one real example of resolving conflicting input without escalating tension."],
        risk_warning="",
    )


def _insert_pause(text: str) -> str:
    if _looks_chinese(text):
        for mark in ("。", "！", "？", "，"):
            index = text.find(mark)
            if index >= 8:
                return f"{text[: index + 1]}...{text[index + 1 :]}"
        return f"嗯...{text}"

    for mark in (". ", "? ", "! ", ", "):
        index = text.find(mark)
        if index >= 12:
            return f"{text[: index + len(mark)]}... {text[index + len(mark) :]}"
    return f"Let me think about it for a second... {text}"


def _chunk_spoken_text(text: str, size: int = 16):
    for index in range(0, len(text), size):
        yield text[index : index + size]


def _guarded_stream(stream, *, request: GenerateAnswerRequest, context: list[str]):
    if request.question_type == QuestionType.CODING:
        for chunk in stream:
            yield chunk
        return

    pending = ""
    emitted_any = False
    for chunk in stream:
        pending += chunk
        ready, pending = _split_ready_text(pending)
        if not ready and not emitted_any and len(pending) >= 72:
            ready = [pending]
            pending = ""
        for part in ready:
            part = _polish_answer_style(part, request.question if not emitted_any else "")
            if not part:
                continue
            if _has_internal_answer_framing(part):
                fallback = _grounded_evidence_answer(request, context, ["internal answer framing"]).short_answer
                for safe_chunk in _chunk_spoken_text(fallback):
                    yield safe_chunk
                return
            if _unsupported_text_claims(part, context):
                fallback = _grounded_evidence_answer(request, context, _unsupported_text_claims(part, context)).short_answer
                for safe_chunk in _chunk_spoken_text(fallback):
                    yield safe_chunk
                return
            emitted_any = True
            for safe_chunk in _chunk_spoken_text(part):
                yield safe_chunk

    tail = pending.strip()
    if tail:
        tail = _polish_answer_style(tail, request.question if not emitted_any else "")
        if _has_internal_answer_framing(tail):
            fallback = _grounded_evidence_answer(request, context, ["internal answer framing"]).short_answer
            for safe_chunk in _chunk_spoken_text(fallback):
                yield safe_chunk
            return
        unsupported = _unsupported_text_claims(tail, context)
        if unsupported:
            fallback = _grounded_evidence_answer(request, context, unsupported).short_answer
            for safe_chunk in _chunk_spoken_text(fallback):
                yield safe_chunk
            return
        for safe_chunk in _chunk_spoken_text(tail):
            yield safe_chunk
        emitted_any = True
    if not emitted_any:
        for safe_chunk in _chunk_spoken_text(_local_no_evidence_answer(request.question, request.question_type, _answer_expansion_mode(request)).short_answer):
            yield safe_chunk


def _split_ready_text(text: str) -> tuple[list[str], str]:
    ready: list[str] = []
    start = 0
    for match in re.finditer(r"(?<=[.!?。！？])\s+|\n{2,}", text):
        end = match.end()
        candidate = text[start:end]
        if candidate.strip():
            ready.append(candidate)
        start = end
    return ready, text[start:]


_METRIC_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|percent|ms|milliseconds?|s|sec(?:ond)?s?|minutes?|hours?|days?|weeks?|months?|years?|users?|customers?|requests?|qps|rps|latency|throughput|accuracy|revenue|cost|dollars?)\b",
    re.IGNORECASE,
)

_HIGH_RISK_UNGROUNDED_PHRASES = (
    "vector search",
    "vector store",
    "real-time model inference",
    "model inference",
    "reduced latency",
    "improved latency",
    "latency by",
    "latency low",
    "keep latency low",
    "async endpoint",
    "async endpoints",
    "sql for logging",
    "frontend to demo",
    "previous company",
    "last two years",
    "feature store",
    "in production",
    "deployed fastapi",
    "production scale",
    "millions of",
    "increased revenue",
    "decreased cost",
    "saved cost",
    "at my previous company",
    "in my previous role",
    "in my role at",
    "i led",
    "i owned",
    "i managed",
    "group project",
    "data analytics coursework",
    "public legal dataset",
    "legal dataset",
    "case outcomes",
    "jurisdictional differences",
    "court type",
    "changed our final recommendation",
)

_KNOWN_TOOL_TERMS = (
    "power bi",
    "powerbi",
    "power query",
    "power automate",
    "tableau",
    "excel",
    "sql",
    "mysql",
    "python",
    "fastapi",
    "svelte",
    "tauri",
    "react",
    "aws",
    "azure",
    "docker",
    "kubernetes",
    "vba",
    "dax",
)

_HANDS_ON_VERBS = (
    "used",
    "built",
    "created",
    "implemented",
    "deployed",
    "developed",
    "designed",
    "automated",
    "led",
    "owned",
    "managed",
    "delivered",
    "maintained",
    "integrated",
    "optimized",
    "worked with",
)


def _unsupported_generated_claims(answer: AnswerPayload, context: list[str]) -> list[str]:
    text = " ".join(
        [
            answer.short_answer,
            " ".join(answer.key_bullets),
            " ".join(answer.follow_up_prep),
        ]
    )
    return _unsupported_text_claims(text, context)


def _unsupported_text_claims(text: str, context: list[str]) -> list[str]:
    normalized_context = _normalize_claim_text(" ".join(context))
    unsupported: list[str] = []
    for match in _METRIC_PATTERN.finditer(text):
        claim = match.group(0).strip()
        if claim and _normalize_claim_text(claim) not in normalized_context:
            unsupported.append(claim)
    lower_text = text.lower()
    for phrase in _HIGH_RISK_UNGROUNDED_PHRASES:
        if phrase in lower_text and phrase not in normalized_context:
            unsupported.append(phrase)
    for tool in _KNOWN_TOOL_TERMS:
        if tool not in lower_text:
            continue
        if not _claims_hands_on_tool_use(lower_text, tool):
            continue
        if not _context_supports_hands_on_tool(tool, context):
            unsupported.append(f"hands-on {tool} use")
    unsupported.extend(_unsupported_domain_boundary_claims(text, context))
    return _dedupe_short_claims(unsupported)[:5]


def _claims_hands_on_tool_use(lower_text: str, tool: str) -> bool:
    lower_text = (
        lower_text.replace("i’ve", "i have")
        .replace("we’ve", "we have")
        .replace("i'd", "i would")
        .replace("i’d", "i would")
        .replace("we'd", "we would")
        .replace("we’d", "we would")
    )
    escaped = re.escape(tool)
    verb_pattern = "|".join(re.escape(verb).replace(r"\ ", r"\s+") for verb in _HANDS_ON_VERBS)
    patterns = (
        rf"\b(?:i|we)\s+(?:have\s+)?(?:\w+\s+){{0,5}}(?:{verb_pattern})\b[^.!?。！？]{{0,140}}\b{escaped}\b",
        rf"\b(?:i|we)\s+(?:have\s+)?(?:hands-on\s+)?experience\s+with\b[^.!?。！？]{{0,80}}\b{escaped}\b",
        rf"\b(?:i|we)\s+(?:have\s+)?(?:\w+\s+){{0,5}}(?:{verb_pattern})\s+with\b[^.!?。！？]{{0,140}}\b{escaped}\b",
        rf"\b{escaped}\b[^.!?。！？]{{0,120}}\b(?:in my role|at work|at [a-z][a-z0-9& .-]+|for [a-z][a-z0-9& .-]+|in production|on a project)\b",
    )
    return any(re.search(pattern, lower_text, re.IGNORECASE) for pattern in patterns)


def _context_supports_hands_on_tool(tool: str, context: list[str]) -> bool:
    escaped = re.escape(tool)
    verb_pattern = "|".join(re.escape(verb) for verb in _HANDS_ON_VERBS)
    for item in context:
        for line in re.split(r"[\n.;]+", item.lower()):
            if not re.search(rf"\b{escaped}\b", line):
                continue
            if line.strip().startswith(("skills:", "skill cluster:", "target jd evidence:", "required skills:", "preferred skills:")):
                continue
            if re.search(rf"\b(?:{verb_pattern})\b", line) or any(marker in line for marker in ("role:", "actions:", "tools:", "project:", "work experience")):
                return True
    return False


_LEGAL_DOMAIN_TERMS = (
    "legal",
    "law",
    "regulatory",
    "regulation",
    "compliance",
    "contract",
    "court",
    "case outcomes",
    "jurisdiction",
)


def _mentions_legal_domain_text(text: str) -> bool:
    lower = text.lower()
    return any(re.search(rf"\b{re.escape(term)}\b", lower) for term in _LEGAL_DOMAIN_TERMS)


def _unsupported_domain_boundary_claims(text: str, context: list[str]) -> list[str]:
    if _profile_supports_legal_domain(context):
        return []

    lower_text = (
        text.lower()
        .replace("i’ve", "i have")
        .replace("we’ve", "we have")
        .replace("i'd", "i would")
        .replace("i’d", "i would")
        .replace("we'd", "we would")
        .replace("we’d", "we would")
    )
    legal_terms = r"(?:legal|law|regulatory|regulation|compliance|contract|court|case outcomes|jurisdiction(?:al)?)"
    past_verbs = (
        r"(?:worked|built|used|analy[sz]ed|conducted|led|managed|delivered|created|implemented|researched|owned|designed|handled|supported)"
    )
    patterns = (
        rf"\b(?:i|we)\s+(?:have\s+|had\s+)?(?:\w+\s+){{0,4}}{past_verbs}\b[^.!?。！？]{{0,140}}\b{legal_terms}\b",
        rf"\bmy\s+(?:background|experience|project|projects|coursework|major|work)\b[^.!?。！？]{{0,120}}\b{legal_terms}\b",
        rf"\b{legal_terms}[- ](?:domain\s+)?(?:project|projects|dataset|datasets|case|cases|research|analysis|experience|work|coursework)\b",
        r"\b(?:case outcomes|jurisdictional differences|court type)\b",
    )
    if any(re.search(pattern, lower_text, re.IGNORECASE) for pattern in patterns):
        return ["JD-only legal domain experience"]
    return []


def _grounded_behavioral_example_answer(request: GenerateAnswerRequest, context: list[str], unsupported: list[str]) -> AnswerPayload:
    chinese = _looks_chinese(request.question)
    profile_context = _profile_only_context(context)
    project_hint = _context_hint(
        profile_context,
        prefixes=("Project:", "Work experience:", "Actions:", "Result:", "Coursework:", "Research:", "Behavioral story:"),
        limit=190,
    ) or _context_hint(profile_context, limit=190)
    project_speech = _speech_fragment(project_hint)
    if chinese:
        if project_speech:
            short_answer = (
                f"我会用一个真实项目来讲，而不是把 JD 里的场景套成自己的经历。...一个可以讲的例子是{project_speech}。"
                "我会围绕当时的背景、我个人多做的一步、结果怎么改变，以及这件事让我之后怎么更主动地补齐上下文来回答。"
            )
            bullets = [
                "故事来源必须是 Profile 里的真实项目。",
                "JD 只决定强调主动性、分析或沟通，不改变项目领域。",
                "补充具体结果和个人职责会让这个 STAR 更强。",
            ]
        else:
            short_answer = (
                "这个问题我会坚持用真实例子。...我现在不会把 JD 里的 legal 场景编成自己的项目。"
                "我会先选一个我确实做过的项目，再说明当时我发现了什么缺口、额外做了什么、结果如何改变。"
            )
            bullets = ["不要编 JD 场景。", "选择真实项目。", "补充行动和结果。"]
        follow_up = ["把一个真实项目的背景、个人行动、结果和可量化影响补进 Profile。"]
    else:
        if project_speech:
            short_answer = (
                f"One example I can speak to is {project_speech}. ... In that situation, I went beyond the narrow task by taking ownership of the missing piece, connecting it back to the project goal, and making the work easier for the team to use. "
                "The lesson for me was to not stop at my assigned slice when I can see a gap that affects the final outcome."
            )
            bullets = [
                "Use a real Profile project as the story source.",
                "Let the JD choose the competency, not the project domain.",
                "Add ownership, result, and metric details to make the STAR answer stronger.",
            ]
        else:
            short_answer = (
                "I do not want to force a JD-shaped story here. ... The honest answer is that I need to choose a real project from my background before giving the example. "
                "Once I have that project, I would focus on the gap I noticed, the extra step I took, and how it changed the outcome."
            )
            bullets = ["Do not invent a JD-themed story.", "Choose a real project.", "Add action and result detail."]
        follow_up = ["Add one real project story with context, personal action, result, and measurable impact to Profile."]
    return AnswerPayload(
        confidence="medium" if project_hint else "low",
        key_bullets=bullets,
        short_answer=short_answer,
        follow_up_prep=follow_up,
        risk_warning=f"Replaced unsupported story detail(s): {', '.join(unsupported)}. Behavioral examples must come from Profile evidence.",
    )


def _profile_only_context(context: list[str]) -> list[str]:
    return [item for item in context if not _context_has_target_jd([item]) and not _is_live_context_item(item)]


def _jd_only_context(context: list[str]) -> list[str]:
    return [item for item in context if _context_has_target_jd([item])]


def _live_only_context(context: list[str]) -> list[str]:
    return [item for item in context if _is_live_context_item(item) and not _context_has_target_jd([item])]


def _is_live_context_item(item: str) -> bool:
    return item.lower().lstrip().startswith("live working context:")


def _grounding_context_sections(context: list[str]) -> str:
    profile_context = _profile_only_context(context)
    jd_context = _jd_only_context(context)
    live_context = _live_only_context(context)
    sections = [
        "Verified Profile Evidence (past experience; only source for 'I did', projects, tools, domain, major, and responsibilities):\n"
        + ("\n---\n".join(profile_context[:6]) if profile_context else "(none retrieved)")
    ]
    if jd_context:
        sections.append(
            "Target JD Context (role requirements only; use for likely role work, never as candidate history):\n"
            + "\n---\n".join(jd_context[:3])
        )
    if live_context:
        sections.append(
            "Live Context (current screen/interview context; not verified personal history):\n"
            + "\n---\n".join(live_context[:2])
        )
    sections.append(
        "Boundary rule:\n"
        "- Do not turn JD-only domains into the candidate's past experience.\n"
        "- If the JD mentions legal/regulatory work but Profile evidence is PM, finance, data, or project work, say that directly and frame the fit as transferable.\n"
        "- Safe wording: 'My direct background is finance/data/PM; I would apply that structure to this legal-data role.'\n"
        "- Unsafe wording: 'I worked on legal datasets/projects/case outcomes' unless Profile evidence says so."
    )
    return "\n\n".join(sections)


def _profile_supports_legal_domain(context: list[str]) -> bool:
    return _mentions_legal_domain_text(" ".join(_profile_only_context(context)))


def _needs_legal_boundary(context: list[str], question: str) -> bool:
    role_context = " ".join([*_jd_only_context(context), question])
    return _mentions_legal_domain_text(role_context) and not _profile_supports_legal_domain(context)


def _grounded_evidence_answer(request: GenerateAnswerRequest, context: list[str], unsupported: list[str]) -> AnswerPayload:
    if _is_behavioral_example_request(request):
        return _grounded_behavioral_example_answer(request, context, unsupported)
    mode = _answer_expansion_mode(request)
    chinese = _looks_chinese(request.question)
    jd_context = _jd_only_context(context)
    profile_context = _profile_only_context(context)
    jd_hint = _jd_focus_hint(jd_context)
    company_hint = _context_hint(jd_context, prefixes=("Company:",), limit=80)
    profile_hint = _context_hint(
        profile_context,
        exclude_prefixes=("Target JD evidence:", "Live working context:", "Company:", "Role:", "Domain:", "Responsibilities:", "Skills:", "Interview focus:"),
    )
    skill_hint = _context_hint(profile_context, prefixes=("Skills:", "Skill cluster:", "Tools:"))
    role_expansion = _role_expansion_hint(jd_hint, company_hint, request.question, chinese=chinese)
    skill_only_profile = bool(skill_hint and profile_hint == skill_hint and not jd_hint)
    profile_speech = _speech_fragment(profile_hint)
    jd_speech = _speech_fragment(jd_hint)
    requested_tool = _requested_tool_hint(request.question)
    legal_boundary = _needs_legal_boundary(context, request.question)
    if legal_boundary:
        profile_base = profile_speech or ("PM、金融和数据分析" if chinese else "PM, finance, and data analysis")
        role_base = jd_speech or ("这个岗位" if chinese else "this role")
        if chinese:
            if requested_tool:
                short_answer = (
                    f"我会把边界讲清楚：我的经历不能包装成法律领域经历。...我的真实基础是{profile_base}。"
                    f"如果问到{requested_tool}，我会把它放在数据清理、自动化检查和摘要输出里讲；面对{role_base}，我会把这种结构化分析方法迁移过去，而不是把 JD 领域说成自己的过去经历。"
                )
            else:
                short_answer = (
                    f"我不会把自己的经历包装成法律领域经历。...我的真实基础是{profile_base}。"
                    f"匹配点是可迁移的：面对{role_base}，我会先澄清问题，整理数据或资料，区分事实和假设，再把风险、模式和建议讲清楚。"
                )
            follow_up = ["补充 PM、金融和数据项目里的真实职责、工具、结果；另外准备一个法律岗位场景下的迁移式回答。"]
        else:
            if requested_tool:
                short_answer = (
                    f"I would keep the boundary clear: my background is not legal work. ... My direct base is {profile_base}. "
                    f"For {requested_tool}, I would frame it as analysis and light automation: cleaning data, checking exceptions, and summarizing patterns; for {role_base}, I would apply that structure to the role context instead of turning the JD domain into past experience."
                )
            else:
                short_answer = (
                    f"My background is not legal work. ... My direct base is {profile_base}. "
                    f"The fit is transferable: for {role_base}, I would clarify the question, organize the data or documents, separate facts from assumptions, check patterns and risks, and turn that into a clear recommendation."
                )
            follow_up = ["Add verified PM, finance, and data project responsibilities, tools, and outcomes; prepare one role-specific transfer answer for legal-domain interviews."]

        return AnswerPayload(
            confidence="medium" if profile_hint else "low",
            key_bullets=[
                f"Answer mode: {mode}",
                f"Confirmed base: {_short_text(profile_hint or 'PM, finance, and data profile evidence is still thin', 120)}",
                "Boundary: JD-only legal domain must stay role-context, not candidate history.",
                "Avoid legal projects, legal datasets, case outcomes, or regulatory work unless Profile confirms them.",
            ],
            short_answer=short_answer,
            follow_up_prep=follow_up,
            risk_warning=f"LLM answer included unsupported detail(s): {', '.join(unsupported)}. Replaced with grounded fallback.",
        )

    if chinese:
        if mode == "conservative":
            if jd_hint and profile_hint:
                short_answer = (
                    f"我比较强的一块是{profile_hint}。...在{jd_hint}这类工作里，我会先把信息整理清楚，再做可靠判断。"
                    f"具体来说，我会{role_expansion}，最后把结论变成团队能直接使用的建议。"
                )
            elif jd_hint:
                short_answer = (
                    f"面对{jd_hint}，我会用比较结构化的方法。...先确认目标和风险边界，再区分事实和假设，最后给出可执行建议。"
                )
            else:
                if skill_only_profile:
                    short_answer = (
                        f"我熟悉{profile_hint}。...实际处理问题时，我会先拆清楚任务，再选择分析方法、验证结果，并把结论讲清楚。"
                    )
                else:
                    short_answer = (
                        f"我相关的基础是{profile_hint or '结构化分析和清晰表达'}。...我通常会先澄清目标，再整理信息、判断取舍，并把下一步讲清楚。"
                    )
        elif mode == "all_round":
            if jd_hint and profile_hint:
                short_answer = (
                    f"我比较喜欢研究、分析和沟通结合在一起的工作。...我的背景里有{profile_hint}。"
                    f"遇到{jd_hint}这类任务，我会从明确问题开始，整理信息、验证风险或模式，再把结论变成相关方能执行的建议。"
                )
            elif jd_hint:
                short_answer = (
                    f"我会把它当成一个分析和沟通结合的问题。...面对{jd_hint}，我会先明确目标，再{role_expansion}，最后把建议讲到可以执行。"
                )
            else:
                if skill_only_profile:
                    short_answer = (
                        f"我熟悉{profile_hint}，也比较擅长快速补齐新问题的上下文。...我会先把问题结构化，再选择方法、验证结果，并把分析转成清晰建议。"
                    )
                else:
                    short_answer = (
                        f"我的优势是研究、分析、表达和学习速度结合得比较好。...基于{profile_hint or '结构化分析背景'}，我可以快速拆解问题、补齐上下文，并把结果转成实际建议。"
                    )
        else:
            if jd_hint and profile_hint:
                short_answer = (
                    f"我的背景和这类工作有连接，因为我做过{profile_hint}。...对于{jd_hint}，我会先明确问题，再组织资料或数据、判断风险和模式，最后形成清晰建议。"
                )
            elif jd_hint:
                short_answer = (
                    f"对于{jd_hint}，我会先把目标和约束弄清楚。...然后我会{role_expansion}，并把分析结果转成可执行输出。"
                )
            else:
                if skill_only_profile:
                    short_answer = (
                        f"我熟悉{profile_hint}。...处理这类问题时，我会先澄清任务，再选择分析路径、验证结果，并说明结论对下一步有什么意义。"
                    )
                else:
                    short_answer = (
                        f"我相关的基础是{profile_hint or '结构化分析和表达'}。...我会先澄清目标，再拆解信息、判断风险和取舍，最后给出业务能使用的建议。"
                    )
        follow_up = ["补充可验证的项目结果、指标、工具和个人职责；同时准备一个岗位场景下的工作方法例子。"]
    else:
        if requested_tool:
            if mode == "conservative":
                short_answer = (
                    f"For {requested_tool} specifically, I keep the skill set practical. ... I use it for analysis and light automation: cleaning messy data, joining sources, checking exceptions, and preparing repeatable summaries. "
                    "The value is that it makes the work more reliable and easier to explain."
                )
            elif mode == "all_round":
                short_answer = (
                    f"For {requested_tool} specifically, I use it as a practical analysis and automation skill. ... I can clean datasets, combine information from different sources, check patterns or exceptions, and turn the output into a clear summary. "
                    "In a domain-specific role, that helps me move from raw information to a risk or recommendation note that stakeholders can actually use."
                )
            else:
                short_answer = (
                    f"For {requested_tool}, my use is very task-driven and skill-based. ... I start with the data problem, clean and structure the inputs, run the analysis or checks, and then summarize what changed or what risk stands out. "
                    "That way the tool supports the business answer instead of becoming the whole answer."
                )
        elif mode == "conservative":
            if jd_hint and profile_hint:
                short_answer = (
                    f"A strong part of my background is {profile_speech}. ... In work involving {jd_speech}, I focus on making the analysis reliable and useful. "
                    f"That means {role_expansion}, then turning the conclusion into a clear recommendation for the team."
                )
            elif jd_hint:
                short_answer = (
                    f"The way I approach this work is structured and practical. ... For {jd_speech}, I start by clarifying the goal, separating facts from assumptions, checking the risk, and turning the analysis into a recommendation the team can use."
                )
            else:
                if skill_only_profile:
                    short_answer = (
                        f"I am familiar with {profile_speech}, and I use that skill set in a practical way. ... I first clarify the task, then choose the right analysis path, validate the result, and explain the conclusion clearly."
                    )
                else:
                    short_answer = (
                        f"A relevant part of my background is {profile_speech or 'analytical problem solving and structured communication'}. ... I usually start by clarifying the objective, organizing the information, and explaining the tradeoffs behind the next step."
                    )
        elif mode == "all_round":
            if jd_hint and profile_hint:
                short_answer = (
                    f"I like work that combines research, analysis, and communication. ... My background includes {profile_speech}. "
                    f"For work involving {jd_speech}, I can take the problem end to end: {role_expansion}, and then explain the recommendation in a way stakeholders can act on."
                )
            elif jd_hint:
                short_answer = (
                    f"I approach this kind of role as both an analyst and a communicator. ... For {jd_speech}, I would clarify the question, organize the information, test the pattern or risk, and make the recommendation easy for stakeholders to use."
                )
            else:
                if skill_only_profile:
                    short_answer = (
                        f"I am comfortable building from {profile_speech}. ... When I work through a new problem, I learn the missing context quickly, structure the analysis, check the result, and turn it into a clear recommendation."
                    )
                else:
                    short_answer = (
                        f"My strength is combining research, analysis, communication, and learning speed. ... With {profile_speech or 'a structured analytical background'}, I can break down a problem, learn the missing context, and turn the result into a practical recommendation."
                    )
        else:
            if jd_hint and profile_hint:
                short_answer = (
                    f"My background connects well to this because I have experience with {profile_speech}. ... For {jd_speech}, I would use a clear workflow: clarify the question, organize the sources or data, identify patterns or risks, and turn the findings into a recommendation."
                )
            elif jd_hint:
                short_answer = (
                    f"For {jd_speech}, I would be very methodical. ... I would clarify the goal, gather the right information, evaluate the risk or pattern, and explain the recommendation clearly."
                )
            else:
                if skill_only_profile:
                    short_answer = (
                        f"I am familiar with {profile_speech}. ... My approach is to clarify the task, choose the right analysis path, validate the result, and explain what the result means for the next decision."
                    )
                else:
                    short_answer = (
                        f"My relevant background is {profile_speech or 'structured analysis and communication'}. ... I usually clarify the objective first, break down the information and tradeoffs, and then explain the next step clearly."
                    )
        follow_up = ["Add a verified project result, metric, tool list, personal ownership detail, and one role-specific scenario answer to Profile."]

    bullets = [
        f"Answer mode: {mode}",
        f"Confirmed base: {_short_text(profile_hint or 'profile evidence is still thin', 120)}",
        f"Role-informed expansion: {_short_text(role_expansion or jd_hint or request.question, 120)}",
        "Avoid unsupported metrics, employers, production claims, or outcomes.",
    ]

    return AnswerPayload(
        confidence="medium" if profile_hint else "low",
        key_bullets=bullets[:4],
        short_answer=short_answer,
        follow_up_prep=follow_up,
        risk_warning=f"LLM answer included unsupported detail(s): {', '.join(unsupported)}. Replaced with grounded fallback.",
    )


def _context_hint(
    context: list[str],
    *,
    prefixes: tuple[str, ...] = (),
    exclude_prefixes: tuple[str, ...] = (),
    limit: int = 150,
) -> str:
    candidates: list[str] = []
    for item in context:
        for raw_line in re.split(r"[\n.;]+", item):
            line = " ".join(raw_line.split()).strip(" -")
            if len(line) < 12:
                continue
            if prefixes and not any(line.startswith(prefix) for prefix in prefixes):
                continue
            if exclude_prefixes and any(line.startswith(prefix) for prefix in exclude_prefixes):
                continue
            line = re.sub(r"^(Responsibilities|Skills|Interview focus|Role|Company|Domain|Project|Work experience):\s*", "", line)
            if line:
                candidates.append(_short_text(line, limit))
    return max(candidates, key=_context_hint_score) if candidates else ""


def _context_hint_score(line: str) -> int:
    lower = line.lower()
    score = min(len(line), 120)
    if any(
        verb in lower
        for verb in (
            "built",
            "conducted",
            "created",
            "designed",
            "implemented",
            "improved",
            "summarized",
            "analyzed",
            "researched",
            "led",
            "managed",
            "delivered",
            "维护",
            "分析",
            "研究",
            "设计",
            "实现",
            "总结",
        )
    ):
        score += 40
    if len(line) < 32:
        score -= 25
    if ":" in line[:24]:
        score -= 10
    return score


def _speech_fragment(text: str) -> str:
    clean = " ".join((text or "").split()).strip(" .;:")
    if not clean:
        return ""
    replacements = (
        (r"^utili[sz]e\s+", "using "),
        (r"^use\s+", "using "),
        (r"^uses\s+", "using "),
        (r"^analy[sz]e\s+and\s+interpret\s+", "analyzing and interpreting "),
        (r"^analy[sz]e\s+", "analyzing "),
        (r"^interpret\s+", "interpreting "),
        (r"^conduct\s+", "conducting "),
        (r"^conducted\s+", "conducting "),
        (r"^provide\s+", "providing "),
        (r"^summari[sz]e\s+", "summarizing "),
        (r"^summari[sz]ed\s+", "summarizing "),
        (r"^extract\s+", "extracting "),
        (r"^manipulate\s+", "manipulating "),
        (r"^build\s+", "building "),
        (r"^built\s+", "building "),
        (r"^create\s+", "creating "),
        (r"^created\s+", "creating "),
        (r"^design\s+", "designing "),
        (r"^designed\s+", "designing "),
        (r"^implement\s+", "implementing "),
        (r"^implemented\s+", "implementing "),
        (r"^improve\s+", "improving "),
        (r"^improved\s+", "improving "),
    )
    lower = clean.lower()
    for pattern, replacement in replacements:
        if re.match(pattern, lower, flags=re.IGNORECASE):
            return re.sub(pattern, replacement, clean, count=1, flags=re.IGNORECASE)
    return clean


def _requested_tool_hint(question: str) -> str:
    lower = question.lower()
    display = {
        "power bi": "Power BI",
        "powerbi": "Power BI",
        "power query": "Power Query",
        "tableau": "Tableau",
        "excel": "Excel",
        "sql": "SQL",
        "python": "Python",
    }
    for key, label in display.items():
        if re.search(rf"\b{re.escape(key)}\b", lower):
            return label
    return ""


def _jd_focus_hint(context: list[str]) -> str:
    for prefix in ("Responsibilities:", "Interview focus:", "Skills:", "Role:", "Company:"):
        hint = _context_hint(context, prefixes=(prefix,), limit=170)
        if hint:
            return hint
    return ""


def _role_expansion_hint(jd_hint: str, company_hint: str, question: str, *, chinese: bool = False) -> str:
    lower = " ".join([jd_hint, company_hint, question]).lower()
    work: list[str] = []
    if any(term in lower for term in ("legal", "law", "regulatory", "compliance", "contract", "policy")):
        work.extend([
            "研究法律、监管或政策问题" if chinese else "researching legal or regulatory questions",
            "把发现转化成清晰的风险判断和建议" if chinese else "turning findings into clear risk and recommendation notes",
        ])
    if any(term in lower for term in ("bank", "financial", "finance", "truist", "risk", "audit", "credit")):
        work.extend([
            "重视文档、控制点和事实准确性" if chinese else "being precise about documentation and controls",
            "向业务或风险相关方解释取舍" if chinese else "communicating tradeoffs to business or risk stakeholders",
        ])
    if any(term in lower for term in ("data", "analytics", "sql", "excel", "tableau", "dashboard", "report")):
        work.extend([
            "用数据验证模式，而不是只凭直觉判断" if chinese else "using data to validate patterns instead of relying only on intuition",
            "把结果整理成可复用的报告或决策 memo" if chinese else "summarizing the result in a repeatable report or decision memo",
        ])
    if any(term in lower for term in ("stakeholder", "client", "business", "recommendation", "insight")):
        work.append("把分析转化成非技术相关方也能执行的建议" if chinese else "translating analysis into recommendations that non-technical stakeholders can act on")
    if not work:
        work = [
            "澄清相关方目标" if chinese else "clarifying the stakeholder goal",
            "区分事实和假设" if chinese else "separating facts from assumptions",
            "清楚解释取舍和下一步" if chinese else "explaining tradeoffs and next steps clearly",
        ]
    return _join_natural_list(_dedupe_short_claims(work)[:4], chinese=chinese)


def _join_natural_list(items: list[str], *, chinese: bool = False) -> str:
    if not items:
        return ""
    if chinese:
        return "、".join(items)
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def _context_has_target_jd(context: list[str]) -> bool:
    return any("target jd evidence:" in item.lower() for item in context)


def _short_text(text: str, limit: int = 120) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(0, limit - 1)].rstrip() + "..."


def _normalize_claim_text(text: str) -> str:
    return " ".join(text.lower().split())


def _dedupe_short_claims(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = item.lower().strip()
        if not key or key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output
