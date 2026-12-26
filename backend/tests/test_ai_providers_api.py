"""Settings -> AI Providers API and LLMService routing.

Provider HTTP calls are mocked; nothing here contacts a real provider.
"""

import logging

import pytest
from fastapi.testclient import TestClient

import assistant.db as db_module
from assistant.db import init_db
from assistant.models import AIProviderConfig
from services import ai_providers as ap
from services import provider_config
from services.ai_providers import ProviderError

KEY = "sk-test-SECRET-1234567890abcd"
KEY2 = "sk-test-NEWSECRET-9876543210wxyz"
H = {"X-User-Id": "dev-user"}


class FakeResp:
    def __init__(self, status=200, payload=None, lines=None):
        self.status_code = status
        self._payload = payload
        self._lines = lines or []

    def json(self):
        return self._payload

    def iter_lines(self, decode_unicode=True):
        return iter(self._lines)

    def close(self):
        pass


@pytest.fixture
def fresh_db(monkeypatch, tmp_path):
    db_module._engine = None
    db_module._SessionLocal = None
    monkeypatch.setattr(db_module.settings, "ASSISTANT_DB_PATH", str(tmp_path / "assistant.sqlite"))
    monkeypatch.setattr(db_module.settings, "SECRETS_KEY", "")
    provider_config._box_cache.clear()
    init_db()
    yield tmp_path
    db_module.get_engine().dispose()
    db_module._engine = None
    db_module._SessionLocal = None
    provider_config._box_cache.clear()


@pytest.fixture
def client(fresh_db):
    from api.app import app

    return TestClient(app)


@pytest.fixture
def provider_http(monkeypatch):
    """Route every provider HTTP call through a recorder with queued responses."""
    calls, queue = [], []

    def fake(method, url, **kwargs):
        calls.append({"method": method, "url": url, **kwargs})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(ap, "_request", fake)
    fake.calls, fake.queue = calls, queue
    return fake


def _provider(body, pid):
    return next(p for p in body["providers"] if p["id"] == pid)


def _db_row(provider):
    with db_module.get_session_local()() as db:
        row = db.get(AIProviderConfig, provider)
        return None if row is None else (row.encrypted_key, row.key_hint, row.selected_model, row.is_default)


# ------------------------------------------------------------------ listing

def test_lists_four_supported_providers_with_ollama_ready_without_key(client):
    body = client.get("/api/ai-providers", headers=H).json()
    assert [p["id"] for p in body["providers"]] == ["ollama", "openai", "anthropic", "gemini"]
    assert body["default_provider"] == "ollama"
    ollama = _provider(body, "ollama")
    assert ollama["requires_key"] is False and ollama["configured"] is True and ollama["is_default"] is True
    for pid in ("openai", "anthropic", "gemini"):
        p = _provider(body, pid)
        assert p["requires_key"] is True and p["configured"] is False and p["key_hint"] is None


# ---------------------------------------------------- save / mask / encrypt

def test_save_key_masks_encrypts_and_never_returns_it(client, caplog):
    with caplog.at_level(logging.DEBUG):
        res = client.put("/api/ai-providers/openai", headers=H,
                         json={"api_key": KEY, "selected_model": "gpt-4o"})
        listing = client.get("/api/ai-providers", headers=H)
    assert res.status_code == 200
    for text in (res.text, listing.text):
        assert KEY not in text
    p = _provider(res.json(), "openai")
    assert p["configured"] is True and p["key_hint"].endswith(KEY[-4:]) and p["selected_model"] == "gpt-4o"
    encrypted, hint, model, _ = _db_row("openai")
    assert encrypted and KEY not in encrypted and hint.endswith(KEY[-4:])
    assert all(KEY not in r.getMessage() for r in caplog.records)


def test_invalid_keys_are_rejected_without_echoing(client):
    for bad in ["short", "has space in it 12345", "x" * 600, "line\nbreak12345"]:
        res = client.put("/api/ai-providers/openai", headers=H, json={"api_key": bad})
        assert res.status_code == 400
        assert bad not in res.text


def test_ollama_rejects_api_key_and_unknown_provider_is_400(client):
    assert client.put("/api/ai-providers/ollama", headers=H, json={"api_key": KEY}).status_code == 400
    assert client.put("/api/ai-providers/mystery", headers=H, json={"api_key": KEY}).status_code == 400
    assert client.post("/api/ai-providers/mystery/test", headers=H, json={}).status_code == 400


# -------------------------------------------------------- test connection

def test_connection_success_with_candidate_key_does_not_save_it(client, provider_http):
    provider_http.queue.append(FakeResp(payload={"data": [{"id": "gpt-4o"}, {"id": "gpt-4o-mini"}]}))
    res = client.post("/api/ai-providers/openai/test", headers=H, json={"api_key": KEY})
    body = res.json()
    assert res.status_code == 200 and body["ok"] is True
    assert body["models"] == ["gpt-4o", "gpt-4o-mini"] and KEY not in res.text
    assert provider_http.calls[0]["headers"]["Authorization"] == f"Bearer {KEY}"
    assert _db_row("openai") is None  # testing alone saves nothing


def test_connection_failure_is_actionable_and_leaks_nothing(client, provider_http):
    provider_http.queue.append(FakeResp(status=401, payload={"error": KEY}))
    body = client.post("/api/ai-providers/anthropic/test", headers=H, json={"api_key": KEY}).json()
    assert body["ok"] is False and "rejected the API key" in body["message"]
    assert KEY not in str(body)


def test_connection_test_uses_saved_key_when_none_supplied(client, provider_http):
    client.put("/api/ai-providers/gemini", headers=H, json={"api_key": KEY})
    provider_http.queue.append(FakeResp(payload={"models": [
        {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]}]}))
    body = client.post("/api/ai-providers/gemini/test", headers=H, json={}).json()
    assert body["ok"] is True and body["models"] == ["gemini-2.5-pro"]
    assert provider_http.calls[0]["headers"]["x-goog-api-key"] == KEY


def test_connection_test_without_any_key_asks_for_one(client, provider_http):
    body = client.post("/api/ai-providers/openai/test", headers=H, json={}).json()
    assert body["ok"] is False and "Enter an API key" in body["message"]
    assert provider_http.calls == []


def test_ollama_connection_test_needs_no_key(client, provider_http):
    provider_http.queue.append(FakeResp(payload={"models": [{"name": "qwen3:8b"}]}))
    body = client.post("/api/ai-providers/ollama/test", headers=H, json={}).json()
    assert body["ok"] is True and body["models"] == ["qwen3:8b"]
    assert "headers" not in provider_http.calls[0]


def test_ollama_down_reports_how_to_fix_it(client, provider_http):
    import requests

    provider_http.queue.append(requests.ConnectionError("refused"))
    body = client.post("/api/ai-providers/ollama/test", headers=H, json={}).json()
    assert body["ok"] is False and "running" in body["message"]


# ---------------------------------------------------- default / model choice

def test_default_requires_a_saved_key_and_a_model(client):
    res = client.put("/api/ai-providers/default", headers=H, json={"provider": "openai", "model": "gpt-4o"})
    assert res.status_code == 400 and "API key" in res.json()["detail"]
    client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY})
    res = client.put("/api/ai-providers/default", headers=H, json={"provider": "openai"})
    assert res.status_code == 400 and "model" in res.json()["detail"]


def test_choose_default_provider_and_model_then_switch_back(client):
    client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY})
    body = client.put("/api/ai-providers/default", headers=H,
                      json={"provider": "openai", "model": "gpt-4o"}).json()
    assert body["default_provider"] == "openai"
    assert _provider(body, "openai")["selected_model"] == "gpt-4o"
    assert _provider(body, "ollama")["is_default"] is False
    body = client.put("/api/ai-providers/default", headers=H, json={"provider": "ollama"}).json()
    assert body["default_provider"] == "ollama"


def test_ollama_default_without_key_uses_configured_default_model(client):
    from config.settings import settings

    body = client.put("/api/ai-providers/default", headers=H, json={"provider": "ollama"}).json()
    assert _provider(body, "ollama")["selected_model"] == settings.DEFAULT_MODEL


def test_invalid_model_name_rejected(client):
    client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY})
    res = client.put("/api/ai-providers/openai", headers=H, json={"selected_model": "../../x"})
    assert res.status_code == 400


# ------------------------------------------------------ replace / remove key

def test_replace_key(client):
    client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY})
    first = _db_row("openai")
    body = client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY2}).json()
    second = _db_row("openai")
    assert second[0] != first[0] and second[1].endswith(KEY2[-4:])
    assert KEY2 not in str(body) and KEY not in str(body)
    assert provider_config._decrypt(AIProviderConfig(encrypted_key=second[0])) == KEY2


def test_remove_key_resets_default_to_ollama(client):
    client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY})
    client.put("/api/ai-providers/default", headers=H, json={"provider": "openai", "model": "gpt-4o"})
    body = client.delete("/api/ai-providers/openai/key", headers=H).json()
    assert body["default_reset"] is True and body["default_provider"] == "ollama"
    p = _provider(body, "openai")
    assert p["configured"] is False and p["key_hint"] is None
    assert _db_row("openai")[0] is None


def test_remove_key_errors(client):
    assert client.delete("/api/ai-providers/openai/key", headers=H).status_code == 400
    assert client.delete("/api/ai-providers/ollama/key", headers=H).status_code == 400


def test_endpoints_require_authentication_when_enforced(client, monkeypatch):
    from assistant import security

    monkeypatch.setattr(security.settings, "AUTH_REQUIRED", True)
    monkeypatch.setattr(security.settings, "JWT_SECRET", "x" * 32)
    assert client.get("/api/ai-providers").status_code in (401, 403)


# --------------------------------------------------- LLMService integration

@pytest.fixture
def llm(fresh_db):
    from services.llm_service import LLMService

    svc = LLMService()
    seen = []

    class FakeOllama:
        def chat(self, **kwargs):
            seen.append(kwargs)
            if kwargs.get("stream"):
                return iter([{"message": {"content": "a"}}, {"message": {"content": "b"}}])
            return {"message": {"content": "ollama-reply"}}

    svc.client = FakeOllama()
    svc.seen = seen
    return svc


def test_chat_uses_ollama_defaults_when_nothing_configured(llm):
    from config.settings import settings

    assert llm.generate("s", "q") == "ollama-reply"
    assert llm.seen[0]["model"] == settings.DEFAULT_MODEL
    assert "think" not in llm.seen[0]


def test_per_agent_ollama_model_is_preserved_when_ollama_model_selected(client, llm):
    client.put("/api/ai-providers/ollama", headers=H, json={"selected_model": "llama3.2"})
    client.put("/api/ai-providers/default", headers=H, json={"provider": "ollama"})
    llm.generate("s", "q")                          # default-model call follows the selection
    llm.generate("s", "q", model="qwen2.5-coder:7b")  # explicit per-agent model untouched
    assert [c["model"] for c in llm.seen] == ["llama3.2", "qwen2.5-coder:7b"]


def test_chat_routes_to_selected_cloud_provider_and_model(client, llm, provider_http):
    client.put("/api/ai-providers/anthropic", headers=H, json={"api_key": KEY})
    client.put("/api/ai-providers/default", headers=H,
               json={"provider": "anthropic", "model": "claude-sonnet-x"})
    provider_http.queue.append(FakeResp(payload={"content": [{"type": "text", "text": "claude-reply"}]}))
    out = llm.generate("sys", "hello", model="qwen3:8b", history=[{"role": "user", "content": "earlier"}])
    assert out == "claude-reply"
    assert llm.seen == []                           # Ollama was not called
    call = provider_http.calls[-1]
    assert call["json"]["model"] == "claude-sonnet-x"  # agent's Ollama name not forwarded
    assert call["headers"]["x-api-key"] == KEY


def test_streaming_routes_to_selected_cloud_provider(client, llm, provider_http):
    client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY})
    client.put("/api/ai-providers/default", headers=H, json={"provider": "openai", "model": "gpt-4o"})
    provider_http.queue.append(FakeResp(lines=[
        'data: {"choices":[{"delta":{"content":"he"}}]}',
        'data: {"choices":[{"delta":{"content":"llo"}}]}', "data: [DONE]"]))
    assert "".join(llm.generate_stream("s", "q")) == "hello"


def test_generate_stream_accepts_think_for_the_assistant_chat_route(llm):
    # assistant_routes passes think=False; this raised TypeError before.
    assert "".join(llm.generate_stream("s", "q", think=False)) == "ab"
    assert llm.seen[0]["think"] is False


def test_removing_key_returns_chat_to_ollama(client, llm, provider_http):
    client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY})
    client.put("/api/ai-providers/default", headers=H, json={"provider": "openai", "model": "gpt-4o"})
    client.delete("/api/ai-providers/openai/key", headers=H)
    assert llm.generate("s", "q") == "ollama-reply"
    assert provider_http.calls == []


def test_lost_secrets_key_fails_clearly_instead_of_switching_provider(client, llm, fresh_db, monkeypatch):
    client.put("/api/ai-providers/openai", headers=H, json={"api_key": KEY})
    client.put("/api/ai-providers/default", headers=H, json={"provider": "openai", "model": "gpt-4o"})
    (fresh_db / ".loqai_secrets.key").unlink()
    provider_config._box_cache.clear()
    with pytest.raises(ProviderError, match="decrypted"):
        llm.generate("s", "q")
    assert llm.seen == []
