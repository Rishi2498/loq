"""Authentication boundary for the personal assistant.

Supports two modes controlled by ``settings.AUTH_REQUIRED``:

* **Development mode** (``AUTH_REQUIRED=false``, default): the
  ``X-User-Id`` header is trusted; a fixed dev identity (``dev-user``)
  is used when the header is absent. This preserves backward
  compatibility with existing tests and local development.

* **Production mode** (``AUTH_REQUIRED=true``): the ``Authorization:
  Bearer <jwt>`` header is required and validated. The ``X-User-Id``
  header is ignored. User identity comes exclusively from the
  server-verified JWT principal.

SECURITY RULE:
  The user id is NEVER read from request bodies. It is resolved only
  from the validated authentication principal (JWT in production,
  trusted header in dev). This prevents a user from impersonating
  another user by sending a forged ``user_id`` in a JSON payload.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from assistant import auth as auth_module
from assistant.db import get_db
from assistant.auth_crud import get_user
from config.settings import settings

# Fixed development identity. Only used when no X-User-Id header is sent
# and AUTH_REQUIRED is false.
DEV_USER_ID = "dev-user"

#: Bearer token scheme for extracting ``Authorization: Bearer <jwt>``.
_bearer_scheme = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# JWT-authenticated user dependency (production)
# ---------------------------------------------------------------------------

def current_authenticated_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(
        _bearer_scheme
    ),
) -> str:
    """Resolve the authenticated owner id from a validated JWT.

    Source of truth: the ``Authorization: Bearer <jwt>`` header. The JWT
    is validated for signature, expiration, and required claims. The
    ``X-User-Id`` header is never consulted.

    Returns the user id (the JWT ``sub`` claim). Raises ``HTTPException``
    (401) when no credentials are provided or the token is invalid.
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = auth_module.decode_access_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user identity.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Verify the user still exists and is active.
    db = next(get_db())
    try:
        user = get_user(db, user_id)
        if user is None or user.is_active != 1:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    finally:
        db.close()

    return user_id


# ---------------------------------------------------------------------------
# Development identity dependency (header-based, backward compatible)
# ---------------------------------------------------------------------------

def current_user_id(x_user_id: str | None = Header(default=None)) -> str:
    """Resolve the authenticated owner id for the current request.

    When ``settings.AUTH_REQUIRED`` is true, this dependency rejects the
    request with 401 because identity must come from a validated JWT.
    When false (development), the ``X-User-Id`` header is trusted, with
    a fixed dev identity (``dev-user``) as fallback.

    Source of truth (in priority order):
      1. Production (AUTH_REQUIRED=true): JWT via ``current_authenticated_user``
      2. Development (AUTH_REQUIRED=false): ``X-User-Id`` header
      3. Development fallback: fixed ``dev-user`` identity

    The value is never taken from the request body.
    """
    if getattr(settings, "AUTH_REQUIRED", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Use Authorization: Bearer <jwt>.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if x_user_id is not None and x_user_id.strip():
        return x_user_id.strip()
    return DEV_USER_ID


# ---------------------------------------------------------------------------
# Unified dependency: picks the right strategy based on AUTH_REQUIRED
# ---------------------------------------------------------------------------

def get_current_user_id(
    x_user_id: str | None = Header(default=None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(
        _bearer_scheme
    ),
) -> str:
    """Resolve the current user id using the configured auth mode.

    * When ``AUTH_REQUIRED=true``: validates the JWT bearer token and
      returns the ``sub`` claim.
    * When ``AUTH_REQUIRED=false`` (dev): trusts ``X-User-Id`` header
      with ``dev-user`` fallback.

    This is the dependency all owner-scoped routes should use.
    """
    if getattr(settings, "AUTH_REQUIRED", False):
        if credentials is None or not credentials.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authentication credentials.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = credentials.credentials
        payload = auth_module.decode_access_token(token)
        if payload is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token missing user identity.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        # Verify the user still exists and is active.
        db = next(get_db())
        try:
            user = get_user(db, user_id)
            if user is None or user.is_active != 1:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found or inactive.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
        finally:
            db.close()
        return user_id

    # Development path: header-based identity.
    if x_user_id is not None and x_user_id.strip():
        return x_user_id.strip()
    return DEV_USER_ID


# Deprecated alias kept for backward compatibility with existing imports.
current_user_id = get_current_user_id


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
