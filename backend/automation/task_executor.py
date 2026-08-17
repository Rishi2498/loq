from __future__ import annotations

from automation.task_registry import AutomationTask


class TaskExecutor:
    """
    Executes automation tasks.

    Providers are registered dynamically.

    Filesystem

    Browser

    Desktop

    Applications

    Terminal
    """

    def __init__(self):

        self.providers = {}

    # ---------------------------------------------------------

    def register_provider(
        self,
        category,
        provider,
    ):

        self.providers[category] = provider

    # ---------------------------------------------------------

    def execute(
        self,
        task: AutomationTask,
    ):

        provider = self.providers.get(task.category)

        if provider is None:

            raise RuntimeError(

                f"No provider registered for "

                f"{task.category}"

            )

        if not hasattr(provider, task.action):

            raise RuntimeError(

                f"{provider.__class__.__name__} "

                f"does not implement "

                f"{task.action}"

            )

        action = getattr(

            provider,

            task.action,

        )

        return action(

            **task.parameters

        )

    # ---------------------------------------------------------

    def execute_all(
        self,
        tasks: list[AutomationTask],
    ):

        results = []

        for task in tasks:

            result = self.execute(task)

            results.append(result)

        return results