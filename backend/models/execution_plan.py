from __future__ import annotations

from typing import List

from pydantic import BaseModel, ConfigDict

from models.task import Task


class Phase(BaseModel):
    phase: int
    name: str
    tasks: List[Task]


class ExecutionPlan(BaseModel):

    request_type: str

    summary: str

    goal: str

    workspace_action: str = "modify_project"

    overall_complexity: str

    estimated_duration: str

    requires_memory: bool

    requires_browser: bool

    requires_repository_scan: bool

    requires_existing_code: bool

    missing_information: List[str]

    assumptions: List[str]

    risks: List[str]

    phases: List[Phase]

    model_config = ConfigDict(
        extra="ignore"
    )