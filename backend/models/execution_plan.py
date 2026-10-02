from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, ConfigDict

from models.task import Task
from models.project_manifest import ProjectManifest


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

    project_manifest: Optional[ProjectManifest] = None

    model_config = ConfigDict(
        extra="ignore"
    )