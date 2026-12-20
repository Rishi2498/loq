"""Authentication dependencies for the developer generate routes.

Reuses the existing JWT authentication (``assistant.auth``) so a single
token mechanism secures both assistant and developer endpoints.

* Production (``AUTH_REQUIRED=true``): a valid JWT Bearer token is
  required; identity is the JWT ``sub`` claim. Missing or invalid
  tokens produce 401.
* Development (``AUTH_REQUIRED=false``): the ``X-User-Id`` header is
  trusted, with ``dev-user`` as fallback, preserving backward
  compatibility with existing callers and local development.

The user id is resolved only from the authenticated principal (JWT or
trusted header) -- never from the request body -- so a caller cannot
impersonate another user by forging ``user_id`` in JSON.
"""

from __future__ import annotations

from typing import Optional

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials

from assistant.security import DEV_USER_ID, _bearer_scheme, get_current_user_id


def get_generate_user_id(
    x_user_id: str | None = Header(default=None),
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(
        _bearer_scheme
    ),
) -> str:
    """Resolve the authenticated owner id for developer and status routes.

    Delegates to ``assistant.security.get_current_user_id`` so JWT
    signature, expiration, ``sub`` presence, and database user
    existence / ``is_active`` checks are enforced consistently in
    production mode (``AUTH_REQUIRED=true``), while local development
    mode (``AUTH_REQUIRED=false``) preserves ``X-User-Id`` / ``dev-user``.
    """

    return get_current_user_id(x_user_id=x_user_id, credentials=credentials)
