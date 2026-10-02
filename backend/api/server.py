from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router
from api.voice import router as voice_router
from api.middleware import RequestLoggingMiddleware
from api.exceptions import register_exception_handlers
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

    yield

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