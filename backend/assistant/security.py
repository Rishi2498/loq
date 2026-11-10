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

from fastapi import Header, HTTPException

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
