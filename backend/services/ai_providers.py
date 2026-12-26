"""Chat/model-listing adapters for the supported AI providers.

Supported: Ollama (local, no key), OpenAI, Anthropic, Gemini.

Security properties:
  * Base URLs for cloud providers are constants; a key can never be sent to a
    user-supplied host.
  * Keys travel only in request headers, never in URLs or logs.
  * Every error raised is a ``ProviderError`` whose message is safe to show:
    it never contains the key, a request URL or a provider response body.

This module imports nothing from the application so it can be tested alone.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional

import requests


class ProviderError(Exception):
    """An error with a message that is always safe to display."""


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    requires_key: bool


PROVIDERS: Dict[str, ProviderSpec] = {
    "ollama": ProviderSpec("ollama", "Ollama (local)", False),
    "openai": ProviderSpec("openai", "OpenAI", True),
    "anthropic": ProviderSpec("anthropic", "Anthropic", True),
    "gemini": ProviderSpec("gemini", "Google Gemini", True),
}

_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}

_ANTHROPIC_VERSION = "2023-06-01"
_ANTHROPIC_MAX_TOKENS = 4096
_LIST_TIMEOUT = (10, 20)
_CHAT_TIMEOUT = (10, 180)

# Allowed characters in a model name (it is placed in a URL path for Gemini).
MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/\-]{0,99}$")


def validate_model_name(model: str) -> str:
    if not isinstance(model, str) or not MODEL_NAME_RE.match(model) or ".." in model:
        raise ProviderError("The model name contains unsupported characters.")
    return model


# ---------------------------------------------------------------------------
# HTTP plumbing (single seam, patched in tests)
# ---------------------------------------------------------------------------

def _request(method: str, url: str, **kwargs):
    return requests.request(method, url, **kwargs)


def _label(provider: str) -> str:
    return PROVIDERS[provider].label


def _check_response(provider: str, response) -> None:
    status = response.status_code
    if status < 400:
        return
    label = _label(provider)
    if status in (401, 403):
        raise ProviderError(
            f"{label} rejected the API key. Check that it is correct, active "
            "and allowed to use this API."
        )
    if status == 404:
        raise ProviderError(
            f"{label} could not find that model or endpoint. Pick a model "
            "from the list."
        )
    if status == 429:
        raise ProviderError(
            f"{label} rate limit or quota reached. Check your plan and billing."
        )
    if status >= 500:
        raise ProviderError(f"{label} is having problems (HTTP {status}). Try again later.")
    raise ProviderError(f"{label} rejected the request (HTTP {status}).")


def _call(provider: str, method: str, url: str, **kwargs):
    label = _label(provider)
    try:
        response = _request(method, url, **kwargs)
    except requests.Timeout:
        raise ProviderError(f"{label} did not respond in time.") from None
    except requests.RequestException:
        if provider == "ollama":
            raise ProviderError(
                "Could not reach Ollama. Check that it is running and that "
                "the Ollama host setting is correct."
            ) from None
        raise ProviderError(f"Could not reach {label}. Check your network connection.") from None
    _check_response(provider, response)
    return response


def _json(provider: str, response) -> dict:
    try:
        data = response.json()
    except ValueError:
        raise ProviderError(f"{_label(provider)} returned an unreadable response.") from None
    if not isinstance(data, dict):
        raise ProviderError(f"{_label(provider)} returned an unexpected response.")
    return data


def _headers(provider: str, api_key: Optional[str]) -> Dict[str, str]:
    if provider == "openai":
        return {"Authorization": f"Bearer {api_key}"}
    if provider == "anthropic":
        return {"x-api-key": api_key or "", "anthropic-version": _ANTHROPIC_VERSION}
    if provider == "gemini":
        return {"x-goog-api-key": api_key or ""}
    return {}


def _require_key(provider: str, api_key: Optional[str]) -> None:
    if PROVIDERS[provider].requires_key and not api_key:
        raise ProviderError(f"No API key is saved for {_label(provider)}.")


# ---------------------------------------------------------------------------
# Model listing / connection test
# ---------------------------------------------------------------------------

def list_models(provider: str, api_key: Optional[str], *, ollama_host: str) -> List[str]:
    """Return available model names. Doubles as the connection test."""
    if provider not in PROVIDERS:
        raise ProviderError("Unknown provider.")
    _require_key(provider, api_key)

    if provider == "ollama":
        resp = _call(provider, "GET", ollama_host.rstrip("/") + "/api/tags", timeout=_LIST_TIMEOUT)
        models = [m.get("name") or m.get("model") for m in _json(provider, resp).get("models", [])]
        return sorted(m for m in models if m)

    headers = _headers(provider, api_key)
    base = _BASE_URLS[provider]
    if provider == "openai":
        resp = _call(provider, "GET", f"{base}/models", headers=headers, timeout=_LIST_TIMEOUT)
        ids = [m.get("id") for m in _json(provider, resp).get("data", [])]
        chat = [i for i in ids if i and re.match(r"^(gpt-|o\d|chatgpt-)", i)
                and not re.search(r"(embed|whisper|tts|audio|image|realtime|moderation|transcribe)", i)]
        return sorted(set(chat))
    if provider == "anthropic":
        resp = _call(provider, "GET", f"{base}/models", headers=headers,
                     params={"limit": 100}, timeout=_LIST_TIMEOUT)
        return sorted({m.get("id") for m in _json(provider, resp).get("data", []) if m.get("id")})
    resp = _call(provider, "GET", f"{base}/models", headers=headers,
                 params={"pageSize": 1000}, timeout=_LIST_TIMEOUT)
    names = []
    for m in _json(provider, resp).get("models", []):
        if "generateContent" in (m.get("supportedGenerationMethods") or []):
            name = (m.get("name") or "").removeprefix("models/")
            if name:
                names.append(name)
    return sorted(set(names))


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

def _split_history(history: Optional[List[dict]]) -> tuple[list[str], list[dict]]:
    """Return (extra system text, user/assistant turns)."""
    system_extra: list[str] = []
    turns: list[dict] = []
    for item in history or []:
        role, content = item.get("role"), item.get("content")
        if not content:
            continue
        if role == "system":
            system_extra.append(str(content))
        elif role in ("user", "assistant"):
            turns.append({"role": role, "content": str(content)})
    return system_extra, turns


def _openai_fixed_temperature(model: str) -> bool:
    # Reasoning-style models only accept the default temperature.
    return bool(re.match(r"^(o\d|gpt-5)", model))


def _build_request(provider, model, system_prompt, user_prompt, history,
                   json_mode, temperature, stream):
    validate_model_name(model)
    base = _BASE_URLS[provider]
    extra_system, turns = _split_history(history)
    system_text = "\n\n".join([system_prompt, *extra_system]) if system_prompt else "\n\n".join(extra_system)
    turns = [*turns, {"role": "user", "content": user_prompt}]

    if provider == "openai":
        messages = ([{"role": "system", "content": system_text}] if system_text else []) + turns
        body: dict = {"model": model, "messages": messages, "stream": stream}
        if not _openai_fixed_temperature(model):
            body["temperature"] = temperature
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        return f"{base}/chat/completions", body

    if provider == "anthropic":
        if json_mode:
            system_text = (system_text + "\n\n" if system_text else "") + \
                "Respond with a single valid JSON value and nothing else."
        body = {"model": model, "max_tokens": _ANTHROPIC_MAX_TOKENS, "messages": turns,
                "temperature": temperature, "stream": stream}
        if system_text:
            body["system"] = system_text
        return f"{base}/messages", body

    # gemini
    contents = [{"role": "model" if t["role"] == "assistant" else "user",
                 "parts": [{"text": t["content"]}]} for t in turns]
    gen_cfg: dict = {"temperature": temperature}
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"
    body = {"contents": contents, "generationConfig": gen_cfg}
    if system_text:
        body["systemInstruction"] = {"parts": [{"text": system_text}]}
    action = "streamGenerateContent?alt=sse" if stream else "generateContent"
    return f"{base}/models/{model}:{action}", body


def _extract_text(provider: str, data: dict) -> str:
    try:
        if provider == "openai":
            return data["choices"][0]["message"]["content"] or ""
        if provider == "anthropic":
            return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except (KeyError, IndexError, TypeError):
        raise ProviderError(
            f"{_label(provider)} returned no text (the request may have been blocked or the model returned nothing)."
        ) from None


def generate(provider: str, api_key: Optional[str], model: str, *, system_prompt: str,
             user_prompt: str, history: Optional[List[dict]] = None,
             json_mode: bool = False, temperature: float = 0.2) -> str:
    if provider not in _BASE_URLS:
        raise ProviderError("Unknown provider.")
    _require_key(provider, api_key)
    url, body = _build_request(provider, model, system_prompt, user_prompt, history,
                               json_mode, temperature, stream=False)
    resp = _call(provider, "POST", url, headers=_headers(provider, api_key),
                 json=body, timeout=_CHAT_TIMEOUT)
    return _extract_text(provider, _json(provider, resp))


def _sse_events(response) -> Iterator[dict]:
    for raw in response.iter_lines(decode_unicode=True):
        if not raw or not raw.startswith("data:"):
            continue
        payload = raw[5:].strip()
        if payload == "[DONE]":
            return
        try:
            yield json.loads(payload)
        except ValueError:
            continue


def generate_stream(provider: str, api_key: Optional[str], model: str, *, system_prompt: str,
                    user_prompt: str, history: Optional[List[dict]] = None,
                    json_mode: bool = False, temperature: float = 0.2) -> Iterator[str]:
    if provider not in _BASE_URLS:
        raise ProviderError("Unknown provider.")
    _require_key(provider, api_key)
    url, body = _build_request(provider, model, system_prompt, user_prompt, history,
                               json_mode, temperature, stream=True)
    resp = _call(provider, "POST", url, headers=_headers(provider, api_key),
                 json=body, timeout=_CHAT_TIMEOUT, stream=True)
    try:
        for event in _sse_events(resp):
            text = ""
            if provider == "openai":
                choices = event.get("choices") or []
                text = (choices[0].get("delta") or {}).get("content") or "" if choices else ""
            elif provider == "anthropic":
                if event.get("type") == "content_block_delta":
                    text = (event.get("delta") or {}).get("text", "")
                elif event.get("type") == "error":
                    raise ProviderError(f"{_label(provider)} reported an error while streaming.")
            else:
                cands = event.get("candidates") or []
                if cands:
                    text = "".join(p.get("text", "") for p in
                                   (cands[0].get("content") or {}).get("parts", []))
            if text:
                yield text
    finally:
        resp.close()
