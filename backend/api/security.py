"""API authentication and confirmation guards.

LoqAI runs as a single-user localhost tool. These guards add real
authentication and an explicit-confirmation gate without breaking that
default: auth is only enforced once an API key is configured
(``LOQAI_API_KEY`` or ``LOQAI_REQUIRE_AUTH``), and the confirmation gate
is opt-in via ``LOQAI_REQUIRE_CONFIRMATION``.

The service is still expected to bind to 127.0.0.1 only; nothing here
makes it safe to expose publicly.
"""

from __future__ import annotations

import ipaddress
import secrets

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from config.settings import settings


AUTH_HEADER = "X-LoQAI-Key"

CONFIRM_HEADER = "X-LoQAI-Confirm"

# Routes that never require a key: liveness and API docs.
PUBLIC_PATHS = frozenset(
    {
        "/",
        "/health",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/voice/health",
        "/api/voice/health",
    }
)


def is_public_path(path: str) -> bool:

    if path in PUBLIC_PATHS:
        return True

    # API documentation assets.
    return path.startswith("/docs/") or path.startswith("/redoc/")


def extract_api_key(request: Request) -> str:
    """Read the key from the custom header or a Bearer token."""

    header = request.headers.get(AUTH_HEADER)

    if header:
        return header.strip()

    authorization = request.headers.get("Authorization", "")

    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()

    return ""


def is_authorized(request: Request) -> bool:

    if not settings.auth_required:
        return True

    provided = extract_api_key(request)

    expected = settings.API_KEY

    if not expected:
        # REQUIRE_AUTH without a key can never be satisfied; refuse
        # rather than silently opening up.
        return False

    return secrets.compare_digest(provided, expected)


def bound_host(request: Request) -> str:
    return str((request.scope.get("server") or ("", None))[0] or "")


def is_loopback_host(host: str) -> bool:
    # TestClient uses "testserver"; it never represents a real bind address.
    if host.lower() in {"localhost", "testserver"}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class ApiKeyMiddleware(BaseHTTPMiddleware):
    """Reject unauthenticated protected requests when a key is set."""

    async def dispatch(self, request: Request, call_next):

        # CORS preflight must pass through untouched.
        if request.method == "OPTIONS":
            return await call_next(request)

        if not settings.auth_required and not getattr(
            settings, "AUTH_REQUIRED", False
        ):
            if not is_loopback_host(bound_host(request)):
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": {
                            "code": "loopback_required",
                            "message": (
                                "Local unauthenticated mode is loopback-only. "
                                "Configure authentication before enabling LAN or "
                                "public access."
                            ),
                        }
                    },
                )

        if is_public_path(request.url.path):
            return await call_next(request)

        if not is_authorized(request):

            return JSONResponse(
                status_code=401,
                content={
                    "detail": {
                        "code": "unauthorized",
                        "message": (
                            "Missing or invalid API key. Send it in "
                            f"the '{AUTH_HEADER}' header."
                        ),
                    }
                },
            )

        return await call_next(request)


def confirmation_required(action: str):
    """Build a dependency requiring confirmation for a consequential op.

    Enforcement is opt-in (``LOQAI_REQUIRE_CONFIRMATION``) so the UI is
    unaffected by default. When enabled, the caller must send
    ``X-LoQAI-Confirm: true``.
    """

    async def _dependency(request: Request) -> None:

        if not settings.REQUIRE_CONFIRMATION:
            return

        value = request.headers.get(CONFIRM_HEADER, "").strip().lower()

        if value not in {"1", "true", "yes"}:

            raise HTTPException(
                status_code=428,
                detail={
                    "code": "confirmation_required",
                    "action": action,
                    "message": (
                        f"'{action}' requires explicit confirmation. "
                        f"Send header '{CONFIRM_HEADER}: true'."
                    ),
                },
            )

    return _dependency
