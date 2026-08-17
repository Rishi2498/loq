from __future__ import annotations

from automation.task_registry import (
    AutomationTask,
    RiskLevel,
)


class ConfirmationManager:
    """
    Handles user confirmation for risky actions.

    GUI:
        Popup

    CLI:
        y/n

    API:
        confirmation token

    Voice:
        Spoken confirmation
    """

    def __init__(self):

        self.auto_confirm = False

    # ---------------------------------------------------------

    def requires_confirmation(
        self,
        task: AutomationTask,
    ) -> bool:

        if self.auto_confirm:
            return False

        return task.requires_confirmation or (
            task.risk in (
                RiskLevel.HIGH,
                RiskLevel.CRITICAL,
            )
        )

    # ---------------------------------------------------------

    def confirm(
        self,
        task: AutomationTask,
    ) -> bool:

        if not self.requires_confirmation(task):
            return True

        print()

        print("=" * 60)
        print("CONFIRMATION REQUIRED")
        print("=" * 60)

        print(f"Action : {task.action}")
        print(f"Risk   : {task.risk.value}")

        if getattr(task, "description", ""):
            print(task.description)

        print()

        answer = input("Proceed? (y/n): ")

        return answer.lower().startswith("y")

    # ---------------------------------------------------------

    def enable_auto_confirm(self):

        self.auto_confirm = True

    # ---------------------------------------------------------

    def disable_auto_confirm(self):

        self.auto_confirm = False