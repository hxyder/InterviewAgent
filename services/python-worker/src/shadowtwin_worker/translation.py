from __future__ import annotations

from shadowtwin_worker.llm.deepseek_adapter import DeepSeekAdapter
from shadowtwin_worker.models import TranscriptTranslateResponse


def translate_transcript_text(
    text: str,
    *,
    target_language: str = "auto",
    llm: DeepSeekAdapter | None = None,
) -> TranscriptTranslateResponse:
    source_language = detect_language(text)
    target = _target_language(source_language, target_language)
    adapter = llm or DeepSeekAdapter()

    if adapter.is_mock:
        translated = _mock_translation(text, target)
    else:
        payload = adapter.chat_json(
            [
                {
                    "role": "system",
                    "content": (
                        "Translate interviewer transcript text for a bilingual interview UI. "
                        "Return JSON only. Preserve names, companies, technical terms, units, and code. "
                        "Do not add explanations."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Task: translate_interviewer_text\n"
                        f"Source language: {source_language}\n"
                        f"Target language: {target}\n"
                        f"Text: {text}\n\n"
                        "Return fields: translated_text. Keep the translation direct and concise."
                    ),
                },
            ],
            temperature=0.0,
            max_tokens=180,
        )
        translated = str(payload.get("translated_text") or "").strip()

    return TranscriptTranslateResponse(
        source_language=source_language,
        target_language=target,
        translated_text=translated or text,
    )


def detect_language(text: str) -> str:
    cjk = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    letters = sum(1 for char in text if ("a" <= char.lower() <= "z"))
    if cjk and letters:
        return "Mixed"
    if cjk:
        return "Chinese"
    return "English"


def _target_language(source_language: str, target_language: str) -> str:
    if target_language in {"English", "Chinese"}:
        return target_language
    return "English" if source_language == "Chinese" else "Chinese"


def _mock_translation(text: str, target_language: str) -> str:
    if target_language == "Chinese":
        return f"[模拟中文翻译] {text}"
    return f"[mock English translation] {text}"
