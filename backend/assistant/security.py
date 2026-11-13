"""Development authentication boundary for the personal assistant.

The personal assistant requires an owner identity for every request so
that tasks, notes, conversations and memory remain user-scoped.

DEVELOPMENT BOUNDARY (documented):
  The client sends an ``X-User-Id`` header. When present, that value is
  used as the authenticated user id. When absent, a fixed dev identity
  (``dev-user``) is used so the assistant works out of the box during
  local development.

SECURITY RULE:
  The user id is NEVER read from request bodies. It is resolved only
  from the trusted request header (or the dev default). This prevents
  a user from impersonating another user by sending a forged ``user_id``
  in a JSON payload.

In Phase 7 (production hardening) this dependency is replaced with real
authentication (session cookie / JWT / OAuth identity) and the dev
default is removed.
"""

from __future__ import annotations

from typing import Any

from fastapi import Header, HTTPException
from config.settings import settings

# Fixed development identity. Only used when no X-User-Id header is sent.
DEV_USER_ID = "dev-user"


def current_user_id(x_user_id: str | None = Header(default=None)) -> str:
    """Resolve the authenticated owner id for the current request.

    Source of truth (in priority order):
      1. ``X-User-Id`` request header (trusted client-provided identity)
      2. Fixed development default ``dev-user``

    The value is never taken from the request body.
    """
    if x_user_id is not None and x_user_id.strip():
        return x_user_id.strip()
    return DEV_USER_ID


# ---------------------------------------------------------------------------
# Tool permission model
# ---------------------------------------------------------------------------
#
# Every registered tool declares one permission string. ``execute`` denies
# by default: a user may only run a tool whose permission they hold.
# Owners (``settings.ASSISTANT_OWNER_IDS``) hold the full canonical set;
# additional per-user grants can be added at runtime via ``grant``.
# Planner output and approvals can never add permissions.

TOOL_PERMISSIONS = frozenset(
    {
        "assistant:tools:read",
        "assistant:tasks:read",
        "assistant:tasks:write",
        "assistant:notes:read",
        "assistant:notes:write",
        "assistant:reminders:read",
        "assistant:reminders:write",
        "assistant:files:read",
        "assistant:gmail:send",
        "assistant:calendar:read",
        "assistant:calendar:write",
        "assistant:browser:read",
    }
)

_extra_grants: dict[str, set[str]] = {}


def _owner_ids() -> set[str]:
    raw = (getattr(settings, "ASSISTANT_OWNER_IDS", "") or "").strip()
    return {u.strip() for u in raw.split(",") if u.strip()}


def user_permissions(user_id: str) -> set[str]:
    """Return the permission strings ``user_id`` currently holds."""
    perms = set(_extra_grants.get(user_id, ()))
    if user_id in _owner_ids():
        perms |= TOOL_PERMISSIONS
    return perms


def has_permission(user_id: str, permission: str) -> bool:
    """Deny by default: empty or unheld permissions are never granted."""
    return bool(permission) and permission in user_permissions(user_id)


def grant(user_id: str, permission: str) -> None:
    """Grant one permission to one user (runtime, in-process)."""
    _extra_grants.setdefault(user_id, set()).add(permission)


def revoke(user_id: str, permission: str) -> None:
    held = _extra_grants.get(user_id)
    if held is not None:
        held.discard(permission)


# ---------------------------------------------------------------------------
# Audit redaction
# ---------------------------------------------------------------------------

_REDACTED = "[REDACTED]"

_SENSITIVE_KEY_MARKERS = (
    "password",
    "passwd",
    "pwd",
    "token",
    "secret",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "otp",
    "credential",
)


def _is_sensitive_key(key: Any) -> bool:
    name = str(key).lower().replace("-", "_")
    return any(marker in name for marker in _SENSITIVE_KEY_MARKERS)


def redact_sensitive(value: Any) -> Any:
    """Return a copy of ``value`` with sensitive-keyed entries redacted.

    Recurses into dicts, lists and tuples. Non-container leaves and
    values under non-sensitive keys are returned unchanged.
    """
    if isinstance(value, dict):
        return {
            k: (_REDACTED if _is_sensitive_key(k) else redact_sensitive(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_sensitive(v) for v in value]
    if isinstance(value, tuple):
        return tuple(redact_sensitive(v) for v in value)
    return value
