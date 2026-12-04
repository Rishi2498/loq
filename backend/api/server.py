from __future__ import annotations

import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router
from api.voice import router as voice_router
from api.middleware import RequestLoggingMiddleware
from api.exceptions import register_exception_handlers
# ---------------------------------------------------------
# Reminder / scheduled-research loop
#
# The first tick runs immediately at startup, which is the restart
# recovery step: anything that came due while LoqAI was offline fires
# once (flagged as missed). Claiming is persisted before work runs,
# so a task can never fire twice.
# ---------------------------------------------------------
async def _assistant_scheduler(interval: float = 15.0):
    from services.assistant_service import get_assistant

    def generate(**kwargs):
        from services.service_container import get_services
        return get_services().llm.generate(**kwargs)

    while True:
        try:
            from config.settings import settings
            await asyncio.to_thread(
                get_assistant().tick, generate, settings.PLANNER_MODEL
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[SCHEDULER] tick failed: {exc}")
        await asyncio.sleep(interval)


# ---------------------------------------------------------
# Application Lifespan
# ---------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup / Shutdown hooks.
    """

    print("=" * 60)
    print("LoqAI REST API Starting...")
    print("=" * 60)

    scheduler = asyncio.create_task(_assistant_scheduler())

    yield

    scheduler.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await scheduler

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
# ---------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],        # Later replace with React URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------
# Routes
# ---------------------------------------------------------

app.include_router(router)
app.include_router(
    voice_router,
    prefix="/voice",
    tags=["Voice"],
)
app.add_middleware(RequestLoggingMiddleware)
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