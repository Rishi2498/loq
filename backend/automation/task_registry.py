from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TaskCategory(str, Enum):

    FILESYSTEM = "filesystem"

    TERMINAL = "terminal"

    BROWSER = "browser"

    DESKTOP = "desktop"

    APPLICATION = "application"


class RiskLevel(str, Enum):

    SAFE = "safe"

    LOW = "low"

    MEDIUM = "medium"

    HIGH = "high"

    CRITICAL = "critical"


@dataclass
class AutomationTask:
    """
    A single automation task.

    Example:

    Create Folder

    Open Chrome

    Run pytest

    Click Button

    """

    id: str

    action: str

    category: TaskCategory

    parameters: dict[str, Any] = field(default_factory=dict)

    risk: RiskLevel = RiskLevel.SAFE

    requires_confirmation: bool = False


class TaskRegistry:
    """
    Registry of all supported automation actions.
    """

    def __init__(self):

        self._actions: dict[str, AutomationTask] = {}

    # -----------------------------------------------------

    def register(self, task: AutomationTask):

        self._actions[task.action] = task

    # -----------------------------------------------------

    def get(self, action: str) -> AutomationTask | None:

        return self._actions.get(action)

    # -----------------------------------------------------

    def exists(self, action: str) -> bool:

        return action in self._actions

    # -----------------------------------------------------

    def all(self):

        return list(self._actions.values())