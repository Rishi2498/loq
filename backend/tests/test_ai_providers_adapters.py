"""Adapter and secret-box tests. Provider HTTP calls are mocked (no network).

These verify request construction, response parsing, error sanitising and
encryption. They do NOT prove the live OpenAI/Anthropic/Gemini APIs accept
these requests; that needs a real key and is a separate manual check.
"""

import os
import stat

import pytest
import requests

from services import ai_providers as ap
from services.ai_providers import ProviderError
from services.secret_box import SecretBox, SecretBoxError

KEY = "sk-test-SECRET-1234567890abcd"


class FakeResp:
    def __init__(self, status=200, payload=None, lines=None, text=""):
        self.status_code = status
        self._payload = payload
        self._lines = lines or []
        self.text = text
        self.closed = False

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload

    def iter_lines(self, decode_unicode=True):
        return iter(self._lines)

    def close(self):
        self.closed = True


class _Calls(list):
    queue: list


@pytest.fixture
def calls(monkeypatch):
    log = _Calls()
    queue = []

    def fake(method, url, **kwargs):
        log.append({"method": method, "url": url, **kwargs})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(ap, "_request", fake)
    log.queue = queue
    return log


# ---------------------------------------------------------------- secret box

def test_secret_box_roundtrip_and_ciphertext_differs(tmp_path):
    box = SecretBox(None, tmp_path / "k.key")
    token = box.encrypt(KEY)
    assert KEY not in token
    assert box.decrypt(token) == KEY


def test_secret_box_key_file_created_once_with_private_mode(tmp_path):
    path = tmp_path / "sub" / "k.key"
    token = SecretBox(None, path).encrypt("hello-world-1")
    assert path.exists()
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    # A second instance reuses the same key.
    assert SecretBox(None, path).decrypt(token) == "hello-world-1"


def test_secret_box_wrong_key_gives_safe_error(tmp_path):
    token = SecretBox(None, tmp_path / "a.key").encrypt(KEY)
    with pytest.raises(SecretBoxError) as exc:
        SecretBox(None, tmp_path / "b.key").decrypt(token)
    assert KEY not in str(exc.value)


def test_secret_box_env_key_and_invalid_env_key(tmp_path):
    from cryptography.fernet import Fernet

    env = Fernet.generate_key().decode()
    box = SecretBox(env, tmp_path / "unused.key")
    assert box.decrypt(box.encrypt("abc12345")) == "abc12345"
    assert not (tmp_path / "unused.key").exists()
    with pytest.raises(SecretBoxError):
        SecretBox("not-a-valid-key", tmp_path / "x.key")


# ------------------------------------------------------------- list / test

def test_ollama_lists_models_without_a_key(calls):
    calls.queue.append(FakeResp(payload={"models": [{"name": "qwen3:8b"}, {"name": "llama3.2"}]}))
    models = ap.list_models("ollama", None, ollama_host="http://localhost:11434/")
    assert models == ["llama3.2", "qwen3:8b"]
    assert calls[0]["url"] == "http://localhost:11434/api/tags"
    assert "headers" not in calls[0]


def test_ollama_unreachable_is_actionable(calls):
    calls.queue.append(requests.ConnectionError("boom http://x"))
    with pytest.raises(ProviderError, match="running"):
        ap.list_models("ollama", None, ollama_host="http://localhost:11434")


def test_openai_list_filters_chat_models_and_sends_key_in_header_only(calls):
    calls.queue.append(FakeResp(payload={"data": [
        {"id": "gpt-4o"}, {"id": "text-embedding-3-small"}, {"id": "o3-mini"},
        {"id": "whisper-1"}, {"id": "gpt-4o-audio-preview"}, {"id": "dall-e-3"}]}))
    models = ap.list_models("openai", KEY, ollama_host="")
    assert models == ["gpt-4o", "o3-mini"]
    assert calls[0]["headers"]["Authorization"] == f"Bearer {KEY}"
    assert KEY not in calls[0]["url"] and "params" not in calls[0]


def test_anthropic_list_uses_version_header(calls):
    calls.queue.append(FakeResp(payload={"data": [{"id": "claude-b"}, {"id": "claude-a"}]}))
    assert ap.list_models("anthropic", KEY, ollama_host="") == ["claude-a", "claude-b"]
    assert calls[0]["headers"]["x-api-key"] == KEY
    assert calls[0]["headers"]["anthropic-version"]


def test_gemini_list_keeps_generate_content_models_and_key_in_header(calls):
    calls.queue.append(FakeResp(payload={"models": [
        {"name": "models/gemini-2.5-pro", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]}]}))
    assert ap.list_models("gemini", KEY, ollama_host="") == ["gemini-2.5-pro"]
    assert calls[0]["headers"]["x-goog-api-key"] == KEY
    assert KEY not in calls[0]["url"] and KEY not in str(calls[0].get("params"))


@pytest.mark.parametrize("provider", ["openai", "anthropic", "gemini"])
def test_missing_key_is_rejected_before_any_request(calls, provider):
    with pytest.raises(ProviderError, match="No API key"):
        ap.list_models(provider, None, ollama_host="")
    assert calls == []


@pytest.mark.parametrize("status,fragment", [
    (401, "rejected the API key"), (403, "rejected the API key"),
    (404, "could not find"), (429, "rate limit"), (503, "having problems"),
    (400, "HTTP 400"),
])
def test_http_errors_map_to_actionable_messages_without_leaking(calls, status, fragment):
    # Provider body echoes the key; it must never reach the message.
    calls.queue.append(FakeResp(status=status, payload={"error": f"bad key {KEY}"}, text=KEY))
    with pytest.raises(ProviderError) as exc:
        ap.list_models("openai", KEY, ollama_host="")
    assert fragment in str(exc.value)
    assert KEY not in str(exc.value)


def test_timeout_and_network_errors_are_sanitised(calls):
    calls.queue.append(requests.Timeout(f"timeout {KEY}"))
    with pytest.raises(ProviderError, match="in time") as exc:
        ap.list_models("openai", KEY, ollama_host="")
    assert KEY not in str(exc.value)
    calls.queue.append(requests.ConnectionError(f"https://x?key={KEY}"))
    with pytest.raises(ProviderError, match="network") as exc:
        ap.list_models("openai", KEY, ollama_host="")
    assert KEY not in str(exc.value)


# -------------------------------------------------------------------- chat

def test_openai_generate_request_and_parse(calls):
    calls.queue.append(FakeResp(payload={"choices": [{"message": {"content": "hi"}}]}))
    out = ap.generate("openai", KEY, "gpt-4o", system_prompt="sys", user_prompt="q",
                      history=[{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}],
                      json_mode=True, temperature=0.3)
    assert out == "hi"
    body = calls[0]["json"]
    assert body["model"] == "gpt-4o" and body["temperature"] == 0.3
    assert body["response_format"] == {"type": "json_object"}
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert calls[0]["url"].endswith("/chat/completions")


def test_openai_reasoning_models_omit_temperature(calls):
    calls.queue.append(FakeResp(payload={"choices": [{"message": {"content": "x"}}]}))
    ap.generate("openai", KEY, "o3-mini", system_prompt="s", user_prompt="q")
    assert "temperature" not in calls[0]["json"]


def test_anthropic_generate_request_and_parse(calls):
    calls.queue.append(FakeResp(payload={"content": [{"type": "text", "text": "hel"}, {"type": "text", "text": "lo"}]}))
    out = ap.generate("anthropic", KEY, "claude-x", system_prompt="sys", user_prompt="q",
                      history=[{"role": "system", "content": "extra"}], json_mode=True)
    assert out == "hello"
    body = calls[0]["json"]
    assert body["max_tokens"] > 0 and body["messages"] == [{"role": "user", "content": "q"}]
    assert "sys" in body["system"] and "extra" in body["system"] and "JSON" in body["system"]
    assert calls[0]["url"].endswith("/messages")


def test_gemini_generate_request_and_parse(calls):
    calls.queue.append(FakeResp(payload={"candidates": [{"content": {"parts": [{"text": "yo"}]}}]}))
    out = ap.generate("gemini", KEY, "gemini-2.5-pro", system_prompt="sys", user_prompt="q",
                      history=[{"role": "assistant", "content": "prev"}], json_mode=True)
    assert out == "yo"
    body = calls[0]["json"]
    assert body["systemInstruction"]["parts"][0]["text"] == "sys"
    assert [c["role"] for c in body["contents"]] == ["model", "user"]
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert calls[0]["url"].endswith("/models/gemini-2.5-pro:generateContent")
    assert KEY not in calls[0]["url"]


def test_empty_candidates_gives_clear_error(calls):
    calls.queue.append(FakeResp(payload={"candidates": []}))
    with pytest.raises(ProviderError, match="no text"):
        ap.generate("gemini", KEY, "gemini-2.5-pro", system_prompt="s", user_prompt="q")


@pytest.mark.parametrize("bad", ["../etc/passwd", "a b", "x?y=1", "", "m;rm", "a" * 101])
def test_model_name_validation_blocks_path_injection(calls, bad):
    with pytest.raises(ProviderError):
        ap.generate("gemini", KEY, bad, system_prompt="s", user_prompt="q")
    assert calls == []


def test_unknown_provider_rejected(calls):
    with pytest.raises(ProviderError):
        ap.generate("nope", KEY, "m", system_prompt="s", user_prompt="q")


# ------------------------------------------------------------------ stream

def test_openai_stream(calls):
    lines = ['data: {"choices":[{"delta":{"content":"Hel"}}]}', "",
             'data: {"choices":[{"delta":{"content":"lo"}}]}', "data: [DONE]"]
    resp = FakeResp(lines=lines)
    calls.queue.append(resp)
    assert "".join(ap.generate_stream("openai", KEY, "gpt-4o", system_prompt="s", user_prompt="q")) == "Hello"
    assert calls[0]["json"]["stream"] is True and calls[0]["stream"] is True
    assert resp.closed


def test_anthropic_stream(calls):
    lines = ['event: content_block_delta',
             'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"A"}}',
             'data: {"type":"message_stop"}',
             'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"B"}}']
    calls.queue.append(FakeResp(lines=lines))
    assert "".join(ap.generate_stream("anthropic", KEY, "claude-x", system_prompt="s", user_prompt="q")) == "AB"


def test_gemini_stream(calls):
    lines = ['data: {"candidates":[{"content":{"parts":[{"text":"x"}]}}]}',
             'data: {"candidates":[{"content":{"parts":[{"text":"y"}]}}]}']
    calls.queue.append(FakeResp(lines=lines))
    assert "".join(ap.generate_stream("gemini", KEY, "gemini-2.5-pro", system_prompt="s", user_prompt="q")) == "xy"
    assert ":streamGenerateContent?alt=sse" in calls[0]["url"]
