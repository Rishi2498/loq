"""Monitoring, health, readiness, and telemetry API routes.
"""

from __future__ import annotations

import socket
import logging
import requests
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from assistant.db import get_db
from assistant.security import get_current_user_id
from assistant.telemetry import metrics
from assistant.scheduler import scheduler
from config.settings import settings

router = APIRouter()


@router.get("/health")
def health_check():
    """Liveness probe: returns basic process running status."""
    return {
        "status": "healthy",
        "service": "LoqAI API",
        "version": "1.0.0",
    }


@router.get("/health/ready")
def readiness_check():
    """Readiness probe: checks database, scheduler, and optional dependencies."""
    checks = {}
    ready = True

    # 1. Database check
    try:
        db = next(get_db())
        db.execute(text("SELECT 1"))
        db.close()
        checks["database"] = "ok"
    except Exception:
        # Detail stays in the server log; the probe is unauthenticated.
        logging.getLogger("LoqAI.API").exception("Readiness database check failed")
        checks["database"] = "error"
        ready = False

    # 2. Scheduler check
    checks["scheduler"] = "running" if (scheduler._task is not None and not scheduler._task.done()) else "stopped"

    # 3. Ollama LLM provider check
    try:
        resp = requests.get(f"{settings.OLLAMA_HOST}/api/tags", timeout=1.5)
        checks["ollama"] = "ok" if resp.status_code == 200 else f"status {resp.status_code}"
    except Exception:
        checks["ollama"] = "unavailable (optional)"

    # 4. Voice service check
    voice_url = settings.TTS_SERVICE if hasattr(settings, "TTS_SERVICE") else "http://127.0.0.1:8001"
    try:
        host, _, port = voice_url.replace("http://", "").partition("/")[0].partition(":")
        with socket.create_connection((host or "127.0.0.1", int(port or 8001)), timeout=0.8):
            checks["voice_service"] = "reachable"
    except Exception:
        checks["voice_service"] = "unavailable (optional)"

    status = "ready" if ready else "degraded"
    return {
        "status": status,
        "checks": checks,
    }


@router.get("/api/assistant/monitoring/metrics")
def get_metrics(user_id: str = Depends(get_current_user_id)):
    """Return aggregated operational telemetry metrics."""
    return metrics.snapshot()
