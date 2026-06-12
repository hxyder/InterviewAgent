from __future__ import annotations

from shadowtwin_worker.llm.deepseek_adapter import DeepSeekAdapter
from shadowtwin_worker.models import InterviewAnswerReviewRequest, InterviewAnswerReviewResponse
from shadowtwin_worker.rag.store import RagStore


class InterviewReviewEngine:
    def __init__(self, rag_store: RagStore | None = None, llm: DeepSeekAdapter | None = None) -> None:
        self.rag_store = rag_store or RagStore()
        self.llm = llm or DeepSeekAdapter()

    def review(self, request: InterviewAnswerReviewRequest) -> InterviewAnswerReviewResponse:
        retrieved = self.rag_store.retrieve(f"{request.question}\n{request.answer}", top_k=5)
        context = [chunk.text for chunk in retrieved]
        context_refs = [
            f"{chunk.document_id} · {chunk.chunk_id.split(':')[-1]} · relevance {chunk.score:.2f}"
            for chunk in retrieved
        ]
        if self.llm.is_mock:
            return _mock_review(request, context_refs)

        try:
            payload = self.llm.chat_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "You review interview practice answers. Return compact JSON only. "
                            "Do not invent candidate experience. Suggested profile updates must be facts from the user's answer."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Question: {request.question}\n"
                            f"User answer: {request.answer}\n\n"
                            "Existing profile/JD evidence:\n"
                            + "\n---\n".join(context[:5])
                            + "\n\nReturn JSON fields: score, strengths, gaps, follow_up_questions, profile_updates, suggested_rewrite, risk_warning, unsupported_claims. Keep each list to 3 items."
                        ),
                    },
                ],
                max_tokens=1200,
            )
            normalized = _normalize_review(payload)
            normalized["context_refs"] = context_refs
            return InterviewAnswerReviewResponse.model_validate(normalized)
        except Exception as exc:
            fallback = _mock_review(request, context_refs)
            fallback.risk_warning = "Real LLM review returned malformed JSON; using local structured fallback. " + (fallback.risk_warning or str(exc))
            return fallback


def _mock_review(request: InterviewAnswerReviewRequest, context_refs: list[str]) -> InterviewAnswerReviewResponse:
    answer_words = request.answer.split()
    score = 3
    if len(answer_words) >= 55:
        score += 1
    if any(term in request.answer.lower() for term in ("impact", "result", "metric", "learned", "tradeoff")):
        score += 1
    score = min(score, 5)
    profile_update = request.answer.strip()
    if len(profile_update) > 260:
        profile_update = profile_update[:257].rstrip() + "..."
    return InterviewAnswerReviewResponse(
        score=score,
        strengths=[
            "The answer gives usable material that can be turned into a profile memory.",
            "It can be improved by making the situation, action, and result easier to scan.",
        ],
        gaps=[
            "Add one concrete metric, tool, or decision only if it is true.",
            "Close with the lesson or role relevance so the interviewer knows why it matters.",
        ],
        follow_up_questions=[
            "What was the hardest tradeoff in this example?",
            "How did you know the result was successful?",
            "What would you do differently next time?",
        ],
        profile_updates=[profile_update] if profile_update else [],
        suggested_rewrite=(
            "I would answer this with a short setup, one concrete action I took, and the result. "
            "Then I would connect the example back to the role so it feels intentional rather than generic."
        ),
        risk_warning="" if context_refs else "No matching profile/JD evidence was found; confirm this answer before saving it to Profile.",
        context_refs=context_refs,
        unsupported_claims=[] if context_refs else ["No matching Profile/JD/source evidence was retrieved for this answer."],
    )


def _normalize_review(payload: dict) -> dict:
    normalized = dict(payload)
    try:
        normalized["score"] = max(1, min(5, int(normalized.get("score", 3))))
    except (TypeError, ValueError):
        normalized["score"] = 3
    for key in ("strengths", "gaps", "follow_up_questions", "profile_updates", "context_refs", "unsupported_claims"):
        value = normalized.get(key, [])
        if isinstance(value, str):
            normalized[key] = [line.strip(" -") for line in value.splitlines() if line.strip(" -")] or [value]
        elif value is None:
            normalized[key] = []
    for key in ("suggested_rewrite", "risk_warning"):
        value = normalized.get(key, "")
        if isinstance(value, list):
            normalized[key] = " ".join(str(item) for item in value)
        elif value is None:
            normalized[key] = ""
    return normalized
