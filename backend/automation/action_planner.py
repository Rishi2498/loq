from __future__ import annotations

from typing import Any

from automation.task_registry import (
    AutomationTask,
    TaskCategory,
    RiskLevel,
)


class ActionPlanner:
    """
    Converts a high-level goal into executable automation tasks.

    Example:
        "Create React project"

    becomes

        create_folder
        open_terminal
        run_command
        open_vscode
    """

    def __init__(self):
        self._planners = {}

    # ---------------------------------------------------------

    def register(
        self,
        goal: str,
        planner,
    ):
        """
        Register a custom planner for a goal.
        """
        self._planners[goal.lower()] = planner

    # ---------------------------------------------------------

    def plan(
        self,
        goal: str,
        parameters: dict[str, Any] | None = None,
    ) -> list[AutomationTask]:

        parameters = parameters or {}

        planner = self._planners.get(goal.lower())

        if planner:

            return planner(parameters)

        return [
            AutomationTask(
                id="generic_task",
                action=goal.lower().replace(" ", "_"),
                category=TaskCategory.APPLICATION,
                parameters=parameters,
                risk=RiskLevel.LOW,
            )
        ]