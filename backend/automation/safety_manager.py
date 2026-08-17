from __future__ import annotations

from automation.task_registry import (
    AutomationTask,
    RiskLevel,
)


class SafetyManager:
    """
    Determines whether an automation task is allowed.

    Prevents destructive or unsafe operations.
    """

    def __init__(self):

        self.blocked_actions = {
            "delete_system_files",
            "format_drive",
            "shutdown_pc",
            "restart_pc",
        }

    # ---------------------------------------------------------

    def is_allowed(
        self,
        task: AutomationTask,
    ) -> tuple[bool, str]:

        # Block explicitly forbidden actions
        if task.action in self.blocked_actions:

            return (
                False,
                "Blocked by safety policy.",
            )

        # High/Critical actions require confirmation
        if task.risk in (
            RiskLevel.HIGH,
            RiskLevel.CRITICAL,
        ):

            return (
                False,
                "Requires confirmation.",
            )

        return (
            True,
            "Allowed.",
        )

    # ---------------------------------------------------------

    def register_blocked_action(
        self,
        action: str,
    ):

        self.blocked_actions.add(action)

    # ---------------------------------------------------------

    def remove_blocked_action(
        self,
        action: str,
    ):

        self.blocked_actions.discard(action)