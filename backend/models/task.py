from __future__ import annotations

from pydantic import BaseModel, Field


class Task(BaseModel):

    id: str

    title: str

    description: str

    objective: str

    agent: str

    action: str = "execute"

    priority: str = "medium"

    complexity: str = "medium"

    estimated_duration: str = ""

    depends_on: list[str] = Field(
        default_factory=list
    )

    required_context: list[str] = Field(
        default_factory=list
    )

    required_files: list[str] = Field(
        default_factory=list
    )

    required_tools: list[str] = Field(
        default_factory=list
    )

    validation: str = ""

    expected_output: str = ""

    failure_recovery: str = ""

    success_criteria: str = ""

    status: str = "pending"