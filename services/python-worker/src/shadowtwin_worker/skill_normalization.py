from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from typing import Iterable


@lru_cache(maxsize=1)
def _rules() -> dict[str, object]:
    data = resources.files("shadowtwin_worker").joinpath("skill_aliases.json").read_text(encoding="utf-8")
    return json.loads(data)


def canonicalize_skill(value: str) -> str | None:
    cleaned = _clean_skill(value)
    if not cleaned:
        return None
    lower = cleaned.lower()
    if lower in denylisted_skill_values():
        return None
    aliases = skill_aliases()
    if lower in aliases:
        return aliases[lower]
    if len(cleaned) <= 1:
        return None
    if re.fullmatch(r"n/?a|none|null|unknown", lower):
        return None
    return _title_skill(cleaned)


def canonicalize_skill_list(values: Iterable[str], *, split: bool = True) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        parts = split_skill_text(value) if split else [value]
        for part in parts:
            exact_alias = part.lower().strip() in skill_aliases()
            known_inside = [] if exact_alias else extract_known_skills(part)
            if known_inside:
                for canonical in known_inside:
                    key = canonical.lower()
                    if key not in seen:
                        seen.add(key)
                        output.append(canonical)
                continue
            canonical = canonicalize_skill(part)
            if not canonical:
                continue
            key = canonical.lower()
            if key not in seen:
                seen.add(key)
                output.append(canonical)
    return output


def extract_known_skills(text: str) -> list[str]:
    source = text or ""
    found: list[str] = []
    for alias, canonical in sorted(skill_aliases().items(), key=lambda item: len(item[0]), reverse=True):
        pattern = re.escape(alias).replace(r"\ ", r"\s+")
        if re.search(rf"(?<![a-z0-9+#.]){pattern}(?![a-z0-9+#.])", source, flags=re.IGNORECASE):
            found.append(canonical)
    return canonicalize_skill_list(found, split=False)


def split_skill_text(value: str) -> list[str]:
    text = _strip_skill_prefix(value)
    if not text:
        return []
    protected: dict[str, str] = {}
    for index, phrase in enumerate(sorted(do_not_split_skills(), key=len, reverse=True)):
        token = f"__SKILL_{index}__"
        pattern = re.compile(re.escape(phrase), flags=re.IGNORECASE)
        if pattern.search(text):
            text = pattern.sub(token, text)
            protected[token] = phrase
    parts = [
        part.strip(" \t\r\n-•;:.")
        for part in re.split(r"\s*(?:,|/|;|\||\n|\band\b|\bwith\b|\+)\s*", text, flags=re.IGNORECASE)
        if part.strip(" \t\r\n-•;:.")
    ]
    restored: list[str] = []
    for part in parts:
        value = part
        for token, phrase in protected.items():
            value = value.replace(token, phrase)
        restored.append(value)
    return restored


def skill_aliases() -> dict[str, str]:
    raw = _rules().get("aliases", {})
    if not isinstance(raw, dict):
        return {}
    return {str(key).lower().strip(): str(value).strip() for key, value in raw.items() if str(value).strip()}


def do_not_split_skills() -> set[str]:
    raw = _rules().get("do_not_split", [])
    return {str(item).strip() for item in raw if str(item).strip()}


def denylisted_skill_values() -> set[str]:
    raw = _rules().get("denylist", [])
    return {str(item).lower().strip() for item in raw}


def _strip_skill_prefix(value: str) -> str:
    text = " ".join(str(value or "").split()).strip()
    text = re.sub(r"^(?:skills?|tools?|technical skills?|skill cluster)\s*:\s*", "", text, flags=re.IGNORECASE)
    return text


def _clean_skill(value: str) -> str:
    return _strip_skill_prefix(value).strip(" \t\r\n-•;:.")


def _title_skill(value: str) -> str:
    acronyms = {"api", "aws", "bi", "dax", "gpa", "kpi", "nlp", "sap", "sql", "vba"}
    words = re.split(r"(\s+|-)", value)
    titled = "".join(part.upper() if part.lower() in acronyms else part.capitalize() if part.isalpha() else part for part in words)
    return titled.strip()
