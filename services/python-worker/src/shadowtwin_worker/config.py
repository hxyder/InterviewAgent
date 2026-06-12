from __future__ import annotations

import os
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel


class Settings(BaseModel):
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model_chat: str = "deepseek-chat"
    deepseek_model_reasoner: str = "deepseek-reasoner"
    data_dir: Path
    store_transcript: bool = True
    store_audio: bool = False
    mask_sensitive_info: bool = False
    mock_llm: bool = True
    asr_device: str = "auto"
    asr_allow_cpu_fallback: bool = True
    asr_compute_type: str = "float16"
    asr_cpu_compute_type: str = "int8"


_USER_CONFIG_FILE = "settings.json"
_CONFIG_KEY_TO_ENV = {
    "deepseek_api_key": "DEEPSEEK_API_KEY",
    "deepseek_base_url": "DEEPSEEK_BASE_URL",
    "deepseek_model_chat": "DEEPSEEK_MODEL_CHAT",
    "deepseek_model_reasoner": "DEEPSEEK_MODEL_REASONER",
    "data_dir": "SHADOWTWIN_DATA_DIR",
    "store_transcript": "SHADOWTWIN_STORE_TRANSCRIPT",
    "store_audio": "SHADOWTWIN_STORE_AUDIO",
    "mask_sensitive_info": "SHADOWTWIN_MASK_SENSITIVE_INFO",
    "mock_llm": "SHADOWTWIN_MOCK_LLM",
    "asr_device": "SHADOWTWIN_ASR_DEVICE",
    "asr_allow_cpu_fallback": "SHADOWTWIN_ASR_ALLOW_CPU_FALLBACK",
    "asr_compute_type": "SHADOWTWIN_ASR_COMPUTE_TYPE",
    "asr_cpu_compute_type": "SHADOWTWIN_ASR_CPU_COMPUTE_TYPE",
}
_ENV_TO_CONFIG_KEY = {value: key for key, value in _CONFIG_KEY_TO_ENV.items()}


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _repo_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "package.json").exists() and (parent / "services").exists():
            return parent
    return Path.cwd()


def user_config_dir() -> Path:
    raw = os.getenv("SHADOWTWIN_CONFIG_DIR")
    if raw:
        return Path(raw).expanduser().resolve()
    if os.name == "nt":
        appdata = os.getenv("APPDATA") or os.getenv("LOCALAPPDATA")
        if appdata:
            return Path(appdata) / "ShadowTwin"
    xdg = os.getenv("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "shadowtwin"
    return Path.home() / ".shadowtwin"


def user_config_path() -> Path:
    return user_config_dir() / _USER_CONFIG_FILE


def _read_user_config() -> dict[str, Any]:
    path = user_config_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def update_user_config(updates: dict[str, Any]) -> dict[str, Any]:
    path = user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    current = _read_user_config()
    for key, value in updates.items():
        config_key = _ENV_TO_CONFIG_KEY.get(key, key)
        if value is None:
            current.pop(config_key, None)
        elif isinstance(value, str):
            current[config_key] = value.strip()
        else:
            current[config_key] = value
    path.write_text(json.dumps(current, indent=2, sort_keys=True), encoding="utf-8")
    get_settings.cache_clear()
    return current


def _config_value(config: dict[str, Any], key: str, default: str = "") -> str:
    env_name = _CONFIG_KEY_TO_ENV[key]
    env_value = os.getenv(env_name)
    if env_value is not None and env_value.strip():
        return env_value
    value = config.get(key)
    if value is None:
        return default
    return str(value)


def _config_bool(config: dict[str, Any], key: str, default: bool) -> bool:
    env_name = _CONFIG_KEY_TO_ENV[key]
    if os.getenv(env_name) is not None and os.getenv(env_name, "").strip():
        return _bool_env(env_name, default)
    value = config.get(key)
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _default_data_dir(config: dict[str, Any]) -> Path:
    raw = _config_value(config, "data_dir", "")
    if raw:
        return Path(raw)
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "ShadowTwin" / "data"
    return user_config_dir() / "data"


@lru_cache
def get_settings() -> Settings:
    load_dotenv(_repo_root() / ".env")
    config = _read_user_config()
    data_dir = _default_data_dir(config)
    if not data_dir.is_absolute():
        data_dir = (_repo_root() / data_dir).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    for child in ("documents", "profiles", "sessions", "embeddings", "jds"):
        (data_dir / child).mkdir(parents=True, exist_ok=True)

    api_key = _config_value(config, "deepseek_api_key", "")
    return Settings(
        deepseek_api_key=api_key,
        deepseek_base_url=_config_value(config, "deepseek_base_url", "https://api.deepseek.com"),
        deepseek_model_chat=_config_value(config, "deepseek_model_chat", "deepseek-chat"),
        deepseek_model_reasoner=_config_value(config, "deepseek_model_reasoner", "deepseek-reasoner"),
        data_dir=data_dir,
        store_transcript=_config_bool(config, "store_transcript", True),
        store_audio=_config_bool(config, "store_audio", False),
        mask_sensitive_info=_config_bool(config, "mask_sensitive_info", False),
        mock_llm=_config_bool(config, "mock_llm", not bool(api_key)),
        asr_device=_config_value(config, "asr_device", "auto"),
        asr_allow_cpu_fallback=_config_bool(config, "asr_allow_cpu_fallback", True),
        asr_compute_type=_config_value(config, "asr_compute_type", "float16"),
        asr_cpu_compute_type=_config_value(config, "asr_cpu_compute_type", "int8"),
    )
