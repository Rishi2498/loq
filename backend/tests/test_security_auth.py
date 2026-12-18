"""Authentication + confirmation guards (Step 2 security).

Auth is enforced only when a key is configured, so these tests turn it
on explicitly and prove: protected routes reject missing/incorrect
keys, accept the right key (header or Bearer), and keep health/docs
public; the confirmation gate blocks consequential routes until the
``X-LoQAI-Confirm`` header is present.
"""

import pytest
from fastapi.testclient import TestClient

from config.settings import settings
from api.server import app

client = TestClient(app)


@pytest.fixture
def auth_on(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "s3cr3t-test-key")
    monkeypatch.setattr(settings, "REQUIRE_AUTH", False)
    yield "s3cr3t-test-key"
    monkeypatch.setattr(settings, "API_KEY", "")


def test_health_is_public_when_auth_enabled(auth_on):
    assert client.get("/health").status_code == 200


def test_protected_route_rejects_missing_key(auth_on):
    response = client.get("/api/projects")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"


def test_protected_route_rejects_wrong_key(auth_on):
    response = client.get(
        "/api/projects", headers={"X-LoQAI-Key": "wrong"}
    )

    assert response.status_code == 401


def test_protected_route_accepts_correct_header(auth_on):
    response = client.get(
        "/api/projects", headers={"X-LoQAI-Key": auth_on}
    )

    assert response.status_code == 200


def test_protected_route_accepts_bearer_token(auth_on):
    response = client.get(
        "/api/projects",
        headers={"Authorization": f"Bearer {auth_on}"},
    )

    assert response.status_code == 200


def test_cors_preflight_is_not_blocked_by_auth(auth_on):
    response = client.options(
        "/api/projects",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code in (200, 204)


def test_dev_open_when_no_key_configured(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "")
    monkeypatch.setattr(settings, "REQUIRE_AUTH", False)

    # No key configured: localhost development stays open.
    assert client.get("/api/projects").status_code == 200


def test_local_mode_rejects_non_loopback_bind(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "")
    monkeypatch.setattr(settings, "REQUIRE_AUTH", False)
    monkeypatch.setattr(settings, "AUTH_REQUIRED", False)
    monkeypatch.setattr("api.security.bound_host", lambda request: "0.0.0.0")

    response = client.get("/api/projects")

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "loopback_required"


def test_local_mode_allows_loopback_bind(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "")
    monkeypatch.setattr(settings, "REQUIRE_AUTH", False)
    monkeypatch.setattr(settings, "AUTH_REQUIRED", False)
    monkeypatch.setattr("api.security.bound_host", lambda request: "127.0.0.1")

    assert client.get("/api/projects").status_code == 200


def test_remote_auth_mode_bypasses_loopback_guard(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "")
    monkeypatch.setattr(settings, "REQUIRE_AUTH", False)
    monkeypatch.setattr(settings, "AUTH_REQUIRED", True)
    monkeypatch.setattr("api.security.bound_host", lambda request: "0.0.0.0")

    assert client.get("/api/projects").status_code == 401


def test_require_auth_without_key_refuses(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "")
    monkeypatch.setattr(settings, "REQUIRE_AUTH", True)

    assert client.get("/api/projects").status_code == 401


def test_cors_default_origins_are_not_wildcard():
    assert "*" not in settings.cors_origins
    assert "http://127.0.0.1:5173" in settings.cors_origins


def test_error_response_has_cors_headers_for_allowed_origin():
    response = client.get(
        "/does-not-exist",
        headers={"Origin": "http://127.0.0.1:5173"},
    )

    assert response.status_code == 404
    assert (
        response.headers.get("access-control-allow-origin")
        == "http://127.0.0.1:5173"
    )


def test_unhandled_error_has_cors_headers_only_for_allowed_origins():
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from api.exceptions import register_exception_handlers
    from api.middleware import RequestLoggingMiddleware

    test_app = FastAPI()
    test_app.add_middleware(RequestLoggingMiddleware)
    test_app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @test_app.get("/boom")
    def boom():
        raise RuntimeError("boom")

    register_exception_handlers(test_app)
    test_client = TestClient(test_app, raise_server_exceptions=False)

    allowed = test_client.get(
        "/boom", headers={"Origin": "http://127.0.0.1:5173"}
    )
    denied = test_client.get(
        "/boom", headers={"Origin": "http://evil.example"}
    )

    assert allowed.status_code == 500
    assert (
        allowed.headers.get("access-control-allow-origin")
        == "http://127.0.0.1:5173"
    )
    assert allowed.headers.get("vary") == "Origin"
    assert denied.status_code == 500
    assert "access-control-allow-origin" not in denied.headers


# -------------------------------------------------------------------------
# Confirmation gate for consequential operations
# -------------------------------------------------------------------------


def test_consequential_route_requires_confirmation(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_CONFIRMATION", True)

    response = client.post(
        "/api/workspaces/nonexistent/files",
        json={"path": "a.txt", "content": "hi"},
    )

    assert response.status_code == 428
    assert (
        response.json()["detail"]["code"] == "confirmation_required"
    )


def test_consequential_route_passes_gate_with_confirmation(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_CONFIRMATION", True)

    response = client.post(
        "/api/workspaces/nonexistent/files",
        json={"path": "a.txt", "content": "hi"},
        headers={"X-LoQAI-Confirm": "true"},
    )

    # The gate is satisfied; the handler then reports the unknown
    # project (404) rather than the confirmation error.
    assert response.status_code != 428
    assert response.status_code == 404


def test_consequential_route_open_by_default(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_CONFIRMATION", False)

    response = client.post(
        "/api/workspaces/nonexistent/files",
        json={"path": "a.txt", "content": "hi"},
    )

    # Default (opt-in) configuration: no confirmation demanded.
    assert response.status_code != 428


# -------------------------------------------------------------------------
# Milestone 5: security.py deduplication, lazy lifecycle, safe errors
# -------------------------------------------------------------------------


def test_assistant_security_permissions_and_redaction_preserved():
    from assistant import security

    assert "loqai:plan:execute" in security.TOOL_PERMISSIONS
    assert "developer:files:write" in security.TOOL_PERMISSIONS
    assert "developer:dependencies:write" in security.TOOL_PERMISSIONS

    uid = "milestone5-test-user"
    security.revoke(uid, "assistant:tasks:write")
    assert security.has_permission(uid, "assistant:tasks:write") is False

    security.grant(uid, "assistant:tasks:write")
    assert security.has_permission(uid, "assistant:tasks:write") is True
    security.revoke(uid, "assistant:tasks:write")
    assert security.has_permission(uid, "assistant:tasks:write") is False

    redacted = security.redact_sensitive(
        {
            "api_key": "secret-123",
            "nested": [{"password": "pw", "safe": "ok"}],
            "token": "abc",
        }
    )
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["token"] == "[REDACTED]"
    assert redacted["nested"][0]["password"] == "[REDACTED]"
    assert redacted["nested"][0]["safe"] == "ok"


def test_api_dependencies_are_lazy_and_support_monkeypatch(monkeypatch):
    import subprocess
    import sys
    from pathlib import Path
    from unittest.mock import MagicMock

    import api.dependencies as deps

    backend_dir = str(Path(__file__).resolve().parent.parent)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import api.dependencies as d; "
                "assert d._pipeline is None and d._controller is None and d._engine is None"
            ),
        ],
        cwd=backend_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    deps.reset_dependencies()
    assert deps._pipeline is None
    assert deps._controller is None
    assert deps._engine is None

    sentinel_pipeline = MagicMock()
    sentinel_controller = MagicMock()
    sentinel_engine = MagicMock()

    monkeypatch.setattr(deps, "pipeline", sentinel_pipeline, raising=False)
    monkeypatch.setattr(deps, "controller", sentinel_controller, raising=False)
    monkeypatch.setattr(deps, "engine", sentinel_engine, raising=False)

    assert deps.get_pipeline() is sentinel_pipeline
    assert deps.get_controller() is sentinel_controller
    assert deps.get_engine() is sentinel_engine
    assert deps._pipeline is None
    assert deps._controller is None
    assert deps._engine is None


def test_unhandled_exception_does_not_leak_internal_details(caplog):
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from api.exceptions import register_exception_handlers

    test_app = FastAPI()
    test_app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @test_app.get("/secret-boom")
    def secret_boom():
        raise RuntimeError("sqlite failure at C:\\private\\secret.db")

    register_exception_handlers(test_app)
    test_client = TestClient(test_app, raise_server_exceptions=False)

    with caplog.at_level("ERROR", logger="LoqAI.API"):
        resp = test_client.get(
            "/secret-boom", headers={"Origin": "http://127.0.0.1:5173"}
        )

    assert resp.status_code == 500
    body = resp.json()
    assert body == {"success": False, "error": "Internal server error."}
    assert "secret.db" not in resp.text
    assert resp.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    assert any("Unhandled API exception" in r.message for r in caplog.records)


def test_readiness_database_error_does_not_leak_exception(monkeypatch):
    import api.monitoring_routes as mr

    def broken_db():
        raise RuntimeError("sqlite error at C:\\secret\\db.sqlite")
        yield

    monkeypatch.setattr(mr, "get_db", broken_db)
    res = client.get("/health/ready")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "degraded"
    assert data["checks"]["database"] == "error"
    assert "secret" not in res.text
