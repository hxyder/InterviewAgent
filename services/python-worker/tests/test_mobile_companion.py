from __future__ import annotations

from fastapi.testclient import TestClient

import shadowtwin_worker.api as api_module
from shadowtwin_worker.config import get_settings
from shadowtwin_worker.api import app


def test_mobile_companion_state_and_actions_round_trip():
    client = TestClient(app)

    info = client.get("/mobile/info")
    assert info.status_code == 200
    assert info.json()["token"]
    assert "/mobile#token=" in info.json()["local_url"]

    page = client.get("/mobile")
    assert page.status_code == 200
    assert "Hide PC" in page.text
    assert "Code" in page.text
    assert "Protect" in page.text
    assert "Live sync" in page.text

    state = client.post(
        "/mobile/state",
        json={
            "status": "Generating answer",
            "question": "Reverse a string",
            "answer": "Use two pointers.",
            "answer_streaming": True,
            "mode": "code",
            "code_status": "Code answer ready",
            "code_blocks": [{"language": "python", "code": "def reverseString(self, s):\n    s.reverse()"}],
            "messages": [
                {"role": "user", "kind": "question", "text": "Reverse a string"},
                {"role": "assistant", "kind": "answer", "text": "Use two pointers."},
            ],
        },
    )
    assert state.status_code == 200
    assert state.json()["question"] == "Reverse a string"
    assert state.json()["code_blocks"][0]["language"] == "python"
    assert state.json()["sync_version"] > 0

    fetched = client.get("/mobile/state")
    assert fetched.status_code == 200
    assert fetched.json()["answer_streaming"] is True

    assert client.get("/mobile/actions").json()["actions"] == []
    action = client.post("/mobile/actions", json={"type": "send_prompt", "text": "Now solve it"})
    assert action.status_code == 200
    assert action.json()["action"]["text"] == "Now solve it"

    drained = client.get("/mobile/actions")
    assert drained.status_code == 200
    assert drained.json()["actions"][0]["action"]["type"] == "send_prompt"
    assert client.get("/mobile/actions").json()["actions"] == []


def test_mobile_merge_and_privacy_actions_update_state_optimistically():
    client = TestClient(app)
    client.get("/mobile/actions")

    merge = client.post("/mobile/actions", json={"type": "set_merge", "value": True})
    assert merge.status_code == 200
    assert client.get("/mobile/state").json()["merged"] is True

    hide = client.post("/mobile/actions", json={"type": "hide_desktop"})
    assert hide.status_code == 200
    assert client.get("/mobile/state").json()["local_hidden"] is True

    show = client.post("/mobile/actions", json={"type": "show_desktop"})
    assert show.status_code == 200
    assert client.get("/mobile/state").json()["local_hidden"] is False

    hide_overlay = client.post("/mobile/actions", json={"type": "hide_overlay"})
    assert hide_overlay.status_code == 200
    hidden_state = client.get("/mobile/state").json()
    assert hidden_state["local_hidden"] is True
    assert hidden_state["desktop_visible"] is False

    show_overlay = client.post("/mobile/actions", json={"type": "show_overlay"})
    assert show_overlay.status_code == 200
    visible_state = client.get("/mobile/state").json()
    assert visible_state["local_hidden"] is False
    assert visible_state["desktop_visible"] is True

    protect = client.post("/mobile/actions", json={"type": "enable_capture_exclusion"})
    assert protect.status_code == 200
    assert client.get("/mobile/state").json()["capture_exclusion"] is True

    unprotect = client.post("/mobile/actions", json={"type": "disable_capture_exclusion"})
    assert unprotect.status_code == 200
    assert client.get("/mobile/state").json()["capture_exclusion"] is False

    click_through = client.post("/mobile/actions", json={"type": "toggle_click_through", "value": True})
    assert click_through.status_code == 200
    assert client.get("/mobile/state").json()["click_through"] is True
    client.get("/mobile/actions")


def test_lan_client_is_limited_to_token_paired_mobile_endpoints():
    local = TestClient(app)
    token = local.get("/mobile/info").json()["token"]
    assert token

    remote = TestClient(app, client=("192.168.1.23", 50000))
    blocked = remote.get("/documents")
    assert blocked.status_code == 403

    remote_info = remote.get("/mobile/info")
    assert remote_info.status_code == 200
    body = remote_info.json()
    assert body["token"] is None
    assert "#token=" not in body["local_url"]
    assert all("#token=" not in url for url in body["lan_urls"])

    unauthorized = remote.get("/mobile/state")
    assert unauthorized.status_code == 401

    authorized = remote.get("/mobile/state", headers={"Authorization": f"Bearer {token}"})
    assert authorized.status_code == 200


def test_mobile_info_only_lists_reachable_lan_urls(monkeypatch):
    monkeypatch.setattr(api_module, "_lan_ipv4_addresses", lambda: ["192.168.1.10", "192.168.1.11"])
    monkeypatch.setattr(api_module, "_can_connect_to_mobile_host", lambda host, port: host.endswith(".10"))

    client = TestClient(app)
    body = client.get("/mobile/info").json()

    assert body["lan_urls"] == [f"http://192.168.1.10:8765/mobile#token={body['token']}"]


def test_local_settings_store_user_api_key_and_gpu_preference(monkeypatch, tmp_path):
    monkeypatch.setenv("SHADOWTWIN_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    monkeypatch.delenv("SHADOWTWIN_MOCK_LLM", raising=False)
    get_settings.cache_clear()

    client = TestClient(app)
    initial = client.get("/settings")
    assert initial.status_code == 200
    assert initial.json()["has_deepseek_api_key"] is False

    updated = client.post(
        "/settings",
        json={
            "deepseek_api_key": "test-user-owned-key",
            "asr_device": "cuda",
            "asr_allow_cpu_fallback": True,
        },
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["has_deepseek_api_key"] is True
    assert body["asr_device"] == "cuda"
    assert client.get("/health").json()["mock_llm"] is False

    cleared = client.post("/settings", json={"clear_deepseek_api_key": True, "asr_device": "cpu"})
    assert cleared.status_code == 200
    assert cleared.json()["has_deepseek_api_key"] is False
    assert cleared.json()["asr_device"] == "cpu"
    get_settings.cache_clear()
