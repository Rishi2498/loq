from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ==========================================================
# Generate Request
# ==========================================================

class GenerateRequest(BaseModel):

    prompt: str = Field(
        ...,
        description="User request",
    )

    workspace: str | None = None


# ==========================================================
# Review Request
# ==========================================================

class ReviewRequest(BaseModel):

    workspace: str


# ==========================================================
# Fix Request
# ==========================================================

class FixRequest(BaseModel):

    workspace: str


# ==========================================================
# Run Request
# ==========================================================

class RunRequest(BaseModel):

    workspace: str


# ==========================================================
# Generic Response
# ==========================================================

class APIResponse(BaseModel):

    success: bool

    message: str


# ==========================================================
# Generate Response
# ==========================================================

class GenerateResponse(APIResponse):

    status: str

    generated_files: list[str] = []

    dependencies: list[str] = []

    metrics: dict[str, Any] = {}

    events: dict[str, Any] = {}


# ==========================================================
# Status Response
# ==========================================================

class StatusResponse(BaseModel):

    status: str

    current_agent: str | None = None

    execution_time: float | None = None


# ==========================================================
# Metrics Response
# ==========================================================

class MetricsResponse(BaseModel):

    metrics: dict[str, Any]


# ==========================================================
# Event Response
# ==========================================================

class EventResponse(BaseModel):

    events: dict[str, Any]


# ==========================================================
# Health Response
# ==========================================================

class HealthResponse(BaseModel):

    status: str

    service: str