from __future__ import annotations

import time
from typing import Any

from automation.action_planner import ActionPlanner
from automation.confirmation_manager import ConfirmationManager
from automation.safety_manager import SafetyManager
from automation.task_executor import TaskExecutor
from automation.task_registry import (
    AutomationTask,
    TaskRegistry,
)


class AutomationEngine:
    """
    Central Automation Orchestrator.

    Goal
        ↓
    Action Planner
        ↓
    Safety Manager
        ↓
    Confirmation Manager
        ↓
    Task Executor
        ↓
    Providers
        ├── Filesystem
        ├── Terminal
        ├── Browser
        ├── Desktop
        └── Applications
    """

    def __init__(self):

        self.registry = TaskRegistry()

        self.planner = ActionPlanner()

        self.safety = SafetyManager()

        self.confirmation = ConfirmationManager()

        self.executor = TaskExecutor()

    # -----------------------------------------------------
    # Provider Registration
    # -----------------------------------------------------

    def register_provider(
        self,
        category,
        provider,
    ):

        if category in self.executor.providers:
            raise ValueError(
                f"Provider already registered for '{category}'."
            )

        self.executor.register_provider(
            category,
            provider,
        )

    # -----------------------------------------------------
    # Task Registration
    # -----------------------------------------------------

    def register_task(
        self,
        task: AutomationTask,
    ):

        self.registry.register(task)

    # -----------------------------------------------------
    # Execute Single Task
    # -----------------------------------------------------

    def execute_task(
        self,
        task: AutomationTask,
    ):

        allowed, reason = self.safety.is_allowed(task)

        if not allowed:

            if "confirmation" in reason.lower():

                approved = self.confirmation.confirm(task)

                if not approved:

                    return {
                        "status": "cancelled",
                        "reason": "User denied confirmation.",
                    }

            else:

                return {
                    "status": "blocked",
                    "reason": reason,
                }

        return self.executor.execute(task)

    # -----------------------------------------------------
    # Execute Multiple Tasks
    # -----------------------------------------------------

    def execute_tasks(
        self,
        tasks: list[AutomationTask],
    ):

        results = []

        for task in tasks:

            try:

                results.append(

                    self.execute_task(task)

                )

            except Exception as e:

                results.append(

                    {
                        "status": "failed",
                        "reason": str(e),
                    }

                )

        return results

    # -----------------------------------------------------
    # Goal → Plan → Execute
    # -----------------------------------------------------

    def execute_goal(
        self,
        goal: str,
        parameters: dict[str, Any] | None = None,
    ) -> dict:

        start = time.perf_counter()

        parameters = parameters or {}

        tasks = self.planner.plan(
            goal,
            parameters,
        )

        results = self.execute_tasks(tasks)

        duration = round(
            time.perf_counter() - start,
            2,
        )

        return {
            "goal": goal,
            "duration": duration,
            "task_count": len(tasks),
            "results": results,
        }

    # -----------------------------------------------------
    # Utilities
    # -----------------------------------------------------

    def providers(self):

        return list(
            self.executor.providers.keys()
        )

    # -----------------------------------------------------

    def tasks(self):

        return self.registry.list_tasks()

    # -----------------------------------------------------

    def summary(self):

        return {
            "providers": self.providers(),
            "registered_tasks": len(
                self.tasks()
            ),
        }