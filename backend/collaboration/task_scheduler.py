from __future__ import annotations

from typing import Optional

from models.agent_state import AgentState


class TaskScheduler:
    """
    Controls execution-plan task lifecycle.

    Responsibilities:
        - select next executable task
        - respect dependencies
        - mark tasks running
        - mark tasks completed
        - mark tasks failed

    Does NOT:
        - execute agents
        - call LLMs
        - decide implementation logic
    """

    # =====================================================
    # NEXT TASK
    # =====================================================

    def next_task(
        self,
        state: AgentState,
    ) -> Optional[object]:

        plan = state.execution_plan

        if plan is None:
            return None

        for phase in plan.phases:

            for task in phase.tasks:

                if task.status != "pending":
                    continue

                if self._dependencies_complete(
                    task,
                    plan.phases,
                ):
                    return task

        return None

    # =====================================================
    # DEPENDENCIES
    # =====================================================

    def _dependencies_complete(
        self,
        task,
        phases,
    ) -> bool:

        if not task.depends_on:
            return True

        completed_ids = {
            candidate.id
            for phase in phases
            for candidate in phase.tasks
            if candidate.status == "completed"
        }

        return all(
            dependency in completed_ids
            for dependency in task.depends_on
        )

    # =====================================================
    # RUNNING
    # =====================================================

    def mark_running(
        self,
        task,
    ) -> None:

        task.status = "running"

    # =====================================================
    # COMPLETED
    # =====================================================

    def mark_completed(
        self,
        task,
    ) -> None:

        task.status = "completed"

    # =====================================================
    # FAILED
    # =====================================================

    def mark_failed(
        self,
        task,
    ) -> None:

        task.status = "failed"

    # =====================================================
    # ALL COMPLETE
    # =====================================================

    def all_tasks_completed(
        self,
        state: AgentState,
    ) -> bool:

        plan = state.execution_plan

        if plan is None:
            return False

        tasks = [
            task
            for phase in plan.phases
            for task in phase.tasks
        ]

        if not tasks:
            return False

        return all(
            task.status == "completed"
            for task in tasks
        )

    # =====================================================
    # CURRENT TASK
    # =====================================================

    def set_current_task(
        self,
        state: AgentState,
        task,
    ) -> None:

        state.current_task_id = task.id

        state.current_phase = self._find_phase(
            state,
            task.id,
        )

    def _find_phase(
        self,
        state: AgentState,
        task_id: str,
    ) -> int:

        if state.execution_plan is None:
            return 1

        for phase in state.execution_plan.phases:

            for task in phase.tasks:

                if task.id == task_id:
                    return phase.phase

        return 1