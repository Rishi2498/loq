from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router
from api.workspaces import router as workspaces_router
from api.voice import router as voice_router
from api.middleware import RequestLoggingMiddleware
from api.security import ApiKeyMiddleware
from api.exceptions import register_exception_handlers
from api.assistant_routes import router as assistant_router
from api.auth_routes import router as auth_router
from api.monitoring_routes import router as monitoring_router
from api.ai_providers import router as ai_providers_router
from assistant.db import init_db
from assistant.scheduler import start_scheduler, stop_scheduler
from config.settings import settings


def _parse_allowed_origins(value: str) -> list[str]:
    """Parse a comma-separated ALLOWED_ORIGINS setting into a list."""
    return [
        origin.strip()
        for origin in (value or "").split(",")
        if origin.strip()
    ]


# ---------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup / Shutdown hooks.
    """

    print("=" * 60)
    print("LoqAI REST API Starting...")
    print("=" * 60)

    # Create personal assistant tables (idempotent).
    # In production, schema is managed by Alembic migrations. In
    # development (AUTH_REQUIRED=false or no alembic), init_db() creates
    # tables idempotently so the app works out of the box.
    init_db()

    # Reminder scheduler (skipped under TEST_MODE by start_scheduler).
    start_scheduler()

    yield

    await stop_scheduler()

    print("=" * 60)
    print("LoqAI REST API Stopped.")
    print("=" * 60)


# ---------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------

app = FastAPI(
    title="LoqAI API",
    description="Autonomous Software Engineering Platform",
    version="1.0.0",
    lifespan=lifespan,
)

# ---------------------------------------------------------
# Middleware
#
# Registration order matters: the last middleware added is the
# outermost, so CORSMiddleware wraps everything (it must answer
# preflight before auth), and ApiKeyMiddleware sits inside it.
# ---------------------------------------------------------

app.add_middleware(RequestLoggingMiddleware)

app.add_middleware(ApiKeyMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------
# Routes
# ---------------------------------------------------------

app.include_router(router)
app.include_router(workspaces_router)
app.include_router(
    voice_router,
    prefix="/voice",
    tags=["Voice"],
)
app.include_router(auth_router)
app.include_router(assistant_router)
app.include_router(monitoring_router)
app.include_router(ai_providers_router)
register_exception_handlers(app)
# ---------------------------------------------------------
# Root
# ---------------------------------------------------------

@app.get("/")
def root():
    return {
        "application": "LoqAI",
        "version": "1.0.0",
        "status": "running",
    }

# ---------------------------------------------------------
# Health Check
# ---------------------------------------------------------

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "LoqAI API",
    }