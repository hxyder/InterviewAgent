from __future__ import annotations

import json
from typing import Any

from openai import OpenAI

from shadowtwin_worker.config import Settings, get_settings


class DeepSeekAdapter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: OpenAI | None = None
        if self.settings.deepseek_api_key and not self.settings.mock_llm:
            self._client = OpenAI(
                api_key=self.settings.deepseek_api_key,
                base_url=self.settings.deepseek_base_url,
            )

    @property
    def is_mock(self) -> bool:
        return self._client is None

    def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 700,
    ) -> dict[str, Any]:
        if self._client is None:
            return self._mock_json(messages)

        response = self._client.chat.completions.create(
            model=model or self.settings.deepseek_model_chat,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        return _loads_json_object(content)

    def chat_text_stream(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.25,
        max_tokens: int = 520,
    ):
        if self._client is None:
            text = self._mock_json(messages).get("short_answer", "")
            for token in _chunk_text(str(text)):
                yield token
            return

        response = self._client.chat.completions.create(
            model=model or self.settings.deepseek_model_chat,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        for event in response:
            delta = event.choices[0].delta.content if event.choices else None
            if delta:
                yield delta

    def _mock_json(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        raw_prompt = "\n".join(message.get("content", "") for message in messages)
        prompt = raw_prompt.lower()
        if "classify" in prompt:
            return {
                "is_question": "?" in prompt or any(word in prompt for word in ("tell me", "describe", "walk me")),
                "needs_answer": True,
                "question_type": "unknown",
                "confidence": 0.55,
                "normalized_question": "",
            }
        if "translate_interviewer_text" in prompt:
            target = "Chinese" if "target language: chinese" in prompt else "English"
            prefix = "[模拟中文翻译]" if target == "Chinese" else "[mock English translation]"
            return {"translated_text": f"{prefix} {raw_prompt.split('Text:', 1)[-1].split('Return fields:', 1)[0].strip()}"}
        if "no retrieved profile/jd evidence is available" in prompt:
            if any("\u4e00" <= char <= "\u9fff" for char in raw_prompt):
                return {
                    "confidence": "low",
                    "key_bullets": [
                        "先给一个安全的高层回答，不要卡住。",
                        "把答案连接到真实经历；没有证据的细节先不要说死。",
                        "面试后把真实例子补进 Profile。",
                    ],
                    "short_answer": "我会谨慎一点回答。...这个问题我现在没有匹配到非常具体的经历证据，但我可以先从思路上讲。我会先澄清目标和约束，再说明我会怎么拆解问题、怎么做取舍。最后，把它连接到我能确认的真实项目或学习经历。",
                    "follow_up_prep": ["确认一个真实例子，再补充项目细节、指标或复盘。"],
                    "risk_warning": "没有找到匹配的 Profile/JD 证据；正式使用前需要确认具体细节。",
                }
            return {
                "confidence": "low",
                    "key_bullets": [
                        "Give a safe high-level answer instead of freezing.",
                        "Bridge to a real example once the user confirms it.",
                        "Avoid unsupported employers, metrics, tools, or project claims.",
                    ],
                    "short_answer": "I want to be careful here. ... I do not want to overstate a specific experience. At a high level, I would start by clarifying the goal, then explain how I would break down the problem. After that, I would connect it to the closest real project or learning experience I can verify.",
                    "follow_up_prep": ["Confirm one real example, then add concrete project details, metrics, or lessons."],
                    "risk_warning": "No matching Profile/JD evidence was found; confirm the details before using this live.",
                }
        if any(term in prompt for term in ("shadowtwin", "fastapi", "svelte", "tauri", "dairyco")):
            return {
                "confidence": "medium",
                "key_bullets": [
                    "Connect the ShadowTwin project to the role's AI tooling and knowledge workflow needs.",
                    "Mention the concrete stack only if it is in your profile evidence: Python, FastAPI, Svelte, and Tauri.",
                    "Close with product sense: making interview support faster, simpler, and easier to use under pressure.",
                ],
                "short_answer": "Yeah, I see a strong fit here. ... My ShadowTwin project is pretty close to this kind of applied AI workflow. I built a local interview copilot with Python, FastAPI, Svelte, and Tauri. So I can speak to the engineering side, but also to the product detail of making the tool simple under pressure.",
                "follow_up_prep": ["Be ready to explain the architecture, source separation, and how you reduced the UI to the core workflow."],
                "risk_warning": "",
            }
        return {
            "confidence": "medium",
            "key_bullets": [
                "Use the strongest matching evidence from the uploaded profile and JD.",
                "Keep the answer concise and spoken, with one concrete example.",
                "Avoid adding numbers or claims that are not in the retrieved context.",
            ],
            "short_answer": "Yeah, I would connect this to the most relevant project in my background. ... I would keep it simple: what the problem was, what method I used, and what result maps back to this role.",
            "follow_up_prep": ["Prepare one specific detail about methods, tradeoffs, and outcome."],
            "risk_warning": "",
        }


def _loads_json_object(content: str) -> dict[str, Any]:
    try:
        value = json.loads(content)
    except json.JSONDecodeError:
        start = content.find("{")
        end = content.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        value = json.loads(content[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object from LLM")
    return value


def _chunk_text(text: str, size: int = 16):
    for index in range(0, len(text), size):
        yield text[index : index + size]
