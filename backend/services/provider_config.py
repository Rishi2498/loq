"""Persistence and orchestration for Settings -> AI Providers.

One row per provider in ``ai_provider_config``; API keys are encrypted with
``services.secret_box`` and never returned. ``get_active`` is what
``LLMService`` calls to learn which provider/model to use.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from assistant.db import _resolve_db_path, get_session_local
from assistant.models import AIProviderConfig
from config.settings import settings
from services import ai_providers
from services.ai_providers import PROVIDERS, ProviderError, validate_model_name
from services.secret_box import SecretBox, SecretBoxError
from utils.logger import LoggerService

logger = LoggerService.get_logger("ProviderConfig")

DEFAULT_PROVIDER = "ollama"
_KEY_RE = re.compile(r"^[\x21-\x7e]{8,512}$")  # printable ASCII, no spaces

_box_cache: dict = {}


def _key_file() -> Path:
    return Path(_resolve_db_path(settings.ASSISTANT_DB_PATH)).parent / ".loqai_secrets.key"


def _box() -> SecretBox:
    cache_key = (settings.SECRETS_KEY, str(_key_file()))
    if cache_key not in _box_cache:
        _box_cache.clear()
        try:
            _box_cache[cache_key] = SecretBox(settings.SECRETS_KEY, _key_file())
        except SecretBoxError as exc:
            raise ProviderError(str(exc)) from None
    return _box_cache[cache_key]


def _decrypt(row: AIProviderConfig) -> str:
    try:
        return _box().decrypt(row.encrypted_key)
    except SecretBoxError as exc:
        raise ProviderError(str(exc)) from None


def _spec(provider: str):
    if provider not in PROVIDERS:
        raise ProviderError("Unknown provider.")
    return PROVIDERS[provider]


def _validate_key(api_key: str) -> str:
    api_key = (api_key or "").strip()
    if not _KEY_RE.match(api_key):
        raise ProviderError(
            "That does not look like an API key. Paste it exactly as issued, "
            "without spaces or line breaks."
        )
    return api_key


def _row(db: Session, provider: str) -> Optional[AIProviderConfig]:
    return db.get(AIProviderConfig, provider)


def _ensure_row(db: Session, provider: str) -> AIProviderConfig:
    row = _row(db, provider)
    if row is None:
        row = AIProviderConfig(provider=provider, is_default=0)
        db.add(row)
    return row


def _configured(provider: str, row: Optional[AIProviderConfig]) -> bool:
    if not PROVIDERS[provider].requires_key:
        return True
    return bool(row and row.encrypted_key)


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

def list_providers(db: Session) -> dict:
    rows = {r.provider: r for r in db.query(AIProviderConfig).all()}
    default = next((p for p, r in rows.items() if r.is_default and p in PROVIDERS), DEFAULT_PROVIDER)
    items = []
    for pid, spec in PROVIDERS.items():
        row = rows.get(pid)
        selected = row.selected_model if row else None
        if pid == "ollama" and not selected:
            selected = settings.DEFAULT_MODEL
        items.append({
            "id": pid,
            "label": spec.label,
            "requires_key": spec.requires_key,
            "configured": _configured(pid, row),
            "key_hint": (row.key_hint if row and row.encrypted_key else None),
            "selected_model": selected,
            "is_default": pid == default,
        })
    return {"default_provider": default, "providers": items}


# ---------------------------------------------------------------------------
# Write
# ---------------------------------------------------------------------------

def save_provider(db: Session, provider: str, *, api_key: Optional[str] = None,
                  selected_model: Optional[str] = None) -> None:
    spec = _spec(provider)
    if api_key is None and selected_model is None:
        raise ProviderError("Nothing to save.")
    row = _ensure_row(db, provider)
    if api_key is not None:
        if not spec.requires_key:
            raise ProviderError(f"{spec.label} does not use an API key.")
        key = _validate_key(api_key)
        row.encrypted_key = _box().encrypt(key)
        row.key_hint = "\u2022\u2022\u2022\u2022" + key[-4:]
    if selected_model is not None:
        row.selected_model = validate_model_name(selected_model.strip())
    db.commit()


def remove_key(db: Session, provider: str) -> bool:
    """Delete the saved key. Returns True if the default provider was reset."""
    spec = _spec(provider)
    if not spec.requires_key:
        raise ProviderError(f"{spec.label} does not use an API key.")
    row = _row(db, provider)
    if row is None or not row.encrypted_key:
        raise ProviderError(f"No API key is saved for {spec.label}.")
    row.encrypted_key = None
    row.key_hint = None
    was_default = bool(row.is_default)
    row.is_default = 0
    db.commit()
    return was_default


def set_default(db: Session, provider: str, model: Optional[str] = None) -> None:
    spec = _spec(provider)
    row = _row(db, provider)
    if not _configured(provider, row):
        raise ProviderError(f"Add and test an API key for {spec.label} before making it the default.")
    chosen = (model or "").strip() or (row.selected_model if row else None)
    if not chosen and provider == "ollama":
        chosen = settings.DEFAULT_MODEL
    if not chosen:
        raise ProviderError(f"Choose a model for {spec.label} first.")
    validate_model_name(chosen)
    row = _ensure_row(db, provider)
    row.selected_model = chosen
    for other in db.query(AIProviderConfig).filter(AIProviderConfig.provider != provider).all():
        other.is_default = 0
    row.is_default = 1
    db.commit()


def check_connection(db: Session, provider: str, api_key: Optional[str] = None) -> dict:
    """Never raises for provider problems: returns ok=False with a safe message."""
    spec = _spec(provider)
    try:
        if api_key is not None and api_key.strip():
            key: Optional[str] = _validate_key(api_key)
        elif spec.requires_key:
            row = _row(db, provider)
            if not row or not row.encrypted_key:
                raise ProviderError(f"Enter an API key for {spec.label} to test the connection.")
            key = _decrypt(row)
        else:
            key = None
        models = ai_providers.list_models(provider, key, ollama_host=settings.OLLAMA_HOST)
    except ProviderError as exc:
        return {"ok": False, "models": [], "message": str(exc)}
    if not models:
        return {"ok": True, "models": [],
                "message": f"Connected to {spec.label}, but no usable models were listed."
                           + (" Pull one with `ollama pull <model>`." if provider == "ollama" else "")}
    return {"ok": True, "models": models,
            "message": f"Connected to {spec.label}. {len(models)} model(s) available."}


# ---------------------------------------------------------------------------
# Used by LLMService
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ActiveProvider:
    provider: str
    model: Optional[str]
    api_key: Optional[str] = field(default=None, repr=False)


def get_active() -> Optional[ActiveProvider]:
    """The user-selected default provider, or None to keep the built-in
    Ollama behaviour. Raises ProviderError if the selected provider cannot be
    used (so chat fails clearly instead of silently using another provider)."""
    if not Path(_resolve_db_path(settings.ASSISTANT_DB_PATH)).exists():
        return None
    try:
        with get_session_local()() as db:
            row = db.query(AIProviderConfig).filter(AIProviderConfig.is_default == 1).first()
            if row is None or row.provider not in PROVIDERS:
                return None
            if not PROVIDERS[row.provider].requires_key:
                return ActiveProvider(row.provider, row.selected_model)
            if not row.encrypted_key:
                raise ProviderError(f"No API key is saved for {PROVIDERS[row.provider].label}.")
            if not row.selected_model:
                raise ProviderError(f"No model is selected for {PROVIDERS[row.provider].label}.")
            return ActiveProvider(row.provider, row.selected_model, _decrypt(row))
    except OperationalError:
        logger.warning("AI provider configuration is unavailable (database not migrated?); using Ollama defaults.")
        return None
