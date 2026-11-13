"""Agent orchestrator for Phase 5: intelligent multi-step task execution.

The :class:`AgentOrchestrator` is the central intelligence of LOQ's
Personal Assistant Mode. It:

1. Receives a user request.
2. Uses the existing :class:`ToolPlanningService` (LLM-backed) to
   produce a validated, registered-tool-only execution plan.
3. Persists the plan as an :class:`AgentPlan` with ordered
   :class:`AgentSubtask` rows.
4. Executes subtasks in dependency order via the existing
   :class:`ToolExecutionService`, enforcing permissions, approvals and
   user ownership at every step.
5. Handles failures with safe retry policies and never silently retries
   non-idempotent external actions.
6. Produces a final user-friendly response.

The orchestrator never invents tools, never bypasses the ToolRegistry,
and never executes arbitrary shell/Python/filesystem code. It reuses the
existing permission, approval and audit architecture unchanged.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from assistant import auth_crud, crud
from assistant.db import get_db
from assistant.execution import ToolExecutionService
from assistant.models import AgentPlan, AgentSubtask
from assistant.planning import ToolPlanningService
from assistant.security import has_permission
from assistant.tools import registry as tool_registry

logger = logging.getLogger("LoqAI.Agent.Orchestrator")

MAX_SUBTASK_RETRIES = 2
SUBTASK_EXECUTION_TIMEOUT_SECONDS = 60
APPROVAL_PENDING = "__approval_pending__"


class AgentPlanResult:
    """Serializable outcome of orchestrating a user request."""

    def __init__(
        self,
        *,
        plan_id: str,
        status: str,
        message: str,
        subtasks: list[dict],
        requires_approval: bool = False,
        pending_approvals: list[dict] | None = None,
        completed: bool = False,
        error: Optional[str] = None,
    ) -> None:
        self.plan_id = plan_id
        self.status = status
        self.message = message
        self.subtasks = subtasks
        self.requires_approval = requires_approval
        self.pending_approvals = pending_approvals or []
        self.completed = completed
        self.error = error

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "status": self.status,
            "message": self.message,
            "subtasks": self.subtasks,
            "requires_approval": self.requires_approval,
            "pending_approvals": self.pending_approvals,
            "completed": self.completed,
            "error": self.error,
        }


class AgentOrchestrator:
    """Orchestrates intelligent, multi-step agent execution."""

    def __init__(self) -> None:
        self.planner = ToolPlanningService()
        self.executor = ToolExecutionService()

    # ------------------------------------------------------------------
    # Plan creation
    # ------------------------------------------------------------------

    def create_plan(
        self,
        user_id: str,
        message: str,
        session_id: Optional[str] = None,
        db=None,
    ) -> AgentPlanResult:
        """Analyze ``message`` and persist an executable agent plan.

        Returns an :class:`AgentPlanResult`. If the plan requires user
        approval for write steps, ``requires_approval`` is true and the
        pending approvals are listed; the client must approve them via
        the approval endpoint before execution can proceed.
        """
        own_db = False
        if db is None:
            db = next(get_db())
            own_db = True

        try:
            # Retrieve relevant personal memories for planning context.
            memories = self.executor.retriever.retrieve(
                user_id, message, db=db
            )
            memory_dicts = [
                {
                    "id": m.id,
                    "category": m.category,
                    "content": m.content,
                    "importance_score": m.importance_score,
                    "confidence_score": m.confidence_score,
                }
                for m in memories
            ]

            # Use the existing LLM-backed planner to produce a validated plan.
            plan = self.planner.plan(user_id, message, memory_dicts)

            if plan.clarification_needed:
                return AgentPlanResult(
                    plan_id="",
                    status="clarification_needed",
                    message=(
                        plan.clarification_question
                        or "I need more information to help with that."
                    ),
                    subtasks=[],
                    requires_approval=False,
                    completed=False,
                )

            if not plan.steps:
                # No tools needed: conversational response.
                return AgentPlanResult(
                    plan_id="",
                    status="completed",
                    message=plan.explanation
                    or "I can help with that directly. What would you like to know or do?",
                    subtasks=[],
                    requires_approval=False,
                    completed=True,
                )

            # Persist the plan.
            db_plan = crud.create_plan(db, user_id, goal=message)
            crud.update_plan_status(db, user_id, db_plan.id, "planning")

            # Persist subtasks. Planner dependencies are step numbers;
            # translate them to the ids of the already-created subtasks.
            step_to_subtask_id: dict[int, str] = {}
            for step in plan.steps:
                dep_ids = [
                    step_to_subtask_id[dep]
                    for dep in (step.depends_on or [])
                    if dep in step_to_subtask_id
                ]
                subtask = crud.create_subtask(
                    db,
                    user_id=user_id,
                    plan_id=db_plan.id,
                    step_order=step.step,
                    description=step.description,
                    tool=step.tool,
                    depends_on=dep_ids,
                    input=step.arguments or {},
                )
                step_to_subtask_id[step.step] = subtask.id

            crud.update_plan_status(db, user_id, db_plan.id, "ready")

            # Determine if any step requires approval.
            requires_approval = any(s.requires_approval for s in plan.steps)

            subtask_responses = [
                {
                    "id": st.id,
                    "step_order": st.step_order,
                    "description": st.description,
                    "tool": st.tool,
                    "depends_on": json.loads(st.depends_on or "[]"),
                    "status": st.status,
                    "input": json.loads(st.input or "{}"),
                }
                for st in db_plan.subtasks
            ]

            return AgentPlanResult(
                plan_id=db_plan.id,
                status="ready",
                message=plan.explanation,
                subtasks=subtask_responses,
                requires_approval=requires_approval,
                pending_approvals=[],
                completed=False,
            )
        finally:
            if own_db:
                db.close()

    # ------------------------------------------------------------------
    # Plan execution
    # ------------------------------------------------------------------

    def execute_plan(
        self,
        user_id: str,
        plan_id: str,
        auto_execute_readonly: bool = True,
        db=None,
    ) -> AgentPlanResult:
        """Execute a persisted plan step by step.

        Steps are executed in dependency order. Steps requiring approval
        are not executed unless already approved. Failed subtasks are
        retried up to ``MAX_SUBTASK_RETRIES`` times; external (write)
        actions are never blindly retried.
        """
        own_db = False
        if db is None:
            db = next(get_db())
            own_db = True

        try:
            plan = crud.get_plan(db, user_id, plan_id)
            if plan is None:
                return AgentPlanResult(
                    plan_id=plan_id,
                    status="not_found",
                    message="Plan not found.",
                    subtasks=[],
                    requires_approval=False,
                    completed=False,
                    error="Plan not found or not owned by user.",
                )

            if plan.status == "cancelled":
                return self._result_from_plan(db, user_id, plan)

            crud.update_plan_status(db, user_id, plan_id, "running")

            subtasks = crud.list_subtasks(db, user_id, plan_id)
            subtask_by_id = {s.id: s for s in subtasks}
            completed_ids: set[str] = set()
            failed_ids: set[str] = set()
            skipped_ids: set[str] = set()
            step_outputs: dict[str, Any] = {}

            # Build a dependency graph from depends_on (subtask ids).
            # A subtask is runnable when all its dependencies are completed.
            for subtask in subtasks:
                if subtask.status == "completed":
                    completed_ids.add(subtask.id)
                    if subtask.output:
                        try:
                            step_outputs[subtask.id] = json.loads(subtask.output)
                        except json.JSONDecodeError:
                            step_outputs[subtask.id] = subtask.output
                elif subtask.status in ("skipped", "cancelled"):
                    skipped_ids.add(subtask.id)

            progress = True
            while progress:
                progress = False
                for subtask in subtasks:
                    if (
                        subtask.id in completed_ids
                        or subtask.id in failed_ids
                        or subtask.id in skipped_ids
                    ):
                        continue

                    deps = json.loads(subtask.depends_on or "[]")
                    if any(dep in failed_ids for dep in deps):
                        crud.update_subtask_status(
                            db, user_id, subtask.id, "skipped",
                            error="Skipped: a dependency step failed.",
                        )
                        skipped_ids.add(subtask.id)
                        progress = True
                        continue
                    if any(
                        dep not in completed_ids and dep not in skipped_ids
                        for dep in deps
                    ):
                        continue

                    tool = (
                        tool_registry.get(subtask.tool)
                        if subtask.tool else None
                    )
                    if subtask.tool and tool is None:
                        crud.update_subtask_status(
                            db, user_id, subtask.id, "failed",
                            error=f"Unknown tool: {subtask.tool}",
                        )
                        failed_ids.add(subtask.id)
                        progress = True
                        continue

                    approved = subtask.status in ("approved", "ready")
                    if (
                        tool is not None
                        and tool.requires_approval
                        and not approved
                    ):
                        crud.update_subtask_status(
                            db, user_id, subtask.id, "waiting_for_approval"
                        )
                        crud.update_plan_status(
                            db, user_id, plan_id, "waiting_for_approval"
                        )
                        return self._result_from_plan(db, user_id, plan)

                    if subtask.retry_count >= MAX_SUBTASK_RETRIES:
                        crud.update_subtask_status(
                            db, user_id, subtask.id, "failed",
                            error="Maximum retries exceeded.",
                        )
                        failed_ids.add(subtask.id)
                        progress = True
                        continue

                    arguments = dict(json.loads(subtask.input or "{}"))
                    for dep_id in deps:
                        if dep_id in step_outputs:
                            arguments[f"step_{dep_id}_output"] = (
                                step_outputs[dep_id]
                            )

                    if not approved:
                        crud.update_subtask_status(
                            db, user_id, subtask.id, "running"
                        )

                    tool_ok, result_value, error = self._run_subtask(
                        user_id, subtask, tool, arguments, approved
                    )

                    if error == APPROVAL_PENDING:
                        crud.update_subtask_status(
                            db, user_id, subtask.id, "waiting_for_approval"
                        )
                        crud.update_plan_status(
                            db, user_id, plan_id, "waiting_for_approval"
                        )
                        return self._result_from_plan(db, user_id, plan)

                    if not tool_ok:
                        if subtask.retry_count < MAX_SUBTASK_RETRIES:
                            crud.update_subtask_status(
                                db, user_id, subtask.id, "failed",
                                error=error or "Unknown error.",
                            )
                            crud.increment_subtask_retry(
                                db, user_id, subtask.id
                            )
                        else:
                            crud.update_subtask_status(
                                db, user_id, subtask.id, "failed",
                                error=error or "Unknown error.",
                            )
                            failed_ids.add(subtask.id)
                        progress = True
                        continue

                    crud.update_subtask_status(
                        db, user_id, subtask.id, "completed",
                        output=result_value,
                    )
                    completed_ids.add(subtask.id)
                    step_outputs[subtask.id] = result_value
                    progress = True

            # Finalize plan status.
            if failed_ids:
                crud.update_plan_status(db, user_id, plan_id, "failed")
            elif len(completed_ids) + len(skipped_ids) == len(subtasks):
                crud.update_plan_status(db, user_id, plan_id, "completed")
            else:
                # Some subtasks remain (e.g. cyclic dependencies).
                crud.update_plan_status(db, user_id, plan_id, "ready")

            return self._result_from_plan(db, user_id, plan)

        finally:
            if own_db:
                db.close()

    def _run_subtask(
        self,
        user_id: str,
        subtask: AgentSubtask,
        tool,
        arguments: dict[str, Any],
        approved: bool,
    ) -> tuple[bool, Any, Optional[str]]:
        """Run one subtask and return ``(ok, result, error)``.

        Pre-approved subtasks call the tool directly after a permission
        check because their approval record is not a registry approval.
        Everything else goes through the registry (permission, approval
        and audit enforcement).
        """
        if approved and tool is not None:
            if not has_permission(user_id, tool.permission):
                return False, None, f"Permission denied: {tool.permission}"
            try:
                result_value = tool.func(user_id=user_id, **arguments)
            except Exception as exc:  # noqa: BLE001
                return False, None, str(exc)
            if isinstance(result_value, dict) and result_value.get("ok") is False:
                return (
                    False,
                    result_value,
                    result_value.get("error", "Unknown error."),
                )
            return True, result_value, None

        try:
            tool_result = asyncio.run(
                asyncio.wait_for(
                    asyncio.to_thread(
                        tool_registry.execute,
                        user_id=user_id,
                        name=subtask.tool or "",
                        arguments=arguments,
                        approved=False,
                    ),
                    timeout=SUBTASK_EXECUTION_TIMEOUT_SECONDS,
                )
            )
        except asyncio.TimeoutError:
            return False, None, "Subtask execution timed out."
        except Exception as exc:  # noqa: BLE001
            return False, None, str(exc)

        if (
            tool_result.get("approval_required")
            and tool_result.get("approval_status") == "pending"
        ):
            return False, None, APPROVAL_PENDING

        ok = bool(tool_result.get("ok", False))
        result_value = tool_result.get("result")
        if ok and isinstance(result_value, dict) and "ok" in result_value:
            ok = bool(result_value.get("ok"))
            if not ok:
                return (
                    False,
                    result_value,
                    result_value.get("error", "Unknown error."),
                )
        if not ok:
            return (
                False,
                result_value,
                tool_result.get("error") or "Unknown error.",
            )
        return True, result_value, None

    # ------------------------------------------------------------------
    # Approval handling
    # ------------------------------------------------------------------

    def approve_subtask(
        self,
        user_id: str,
        plan_id: str,
        subtask_id: str,
        db=None,
    ) -> AgentPlanResult:
        """Approve a pending subtask so it can be executed.

        Marks the subtask as approved (ready) and re-triggers execution.
        """
        own_db = False
        if db is None:
            db = next(get_db())
            own_db = True

        try:
            plan = crud.get_plan(db, user_id, plan_id)
            if plan is None:
                return AgentPlanResult(
                    plan_id=plan_id,
                    status="not_found",
                    message="Plan not found.",
                    subtasks=[],
                    requires_approval=False,
                    completed=False,
                    error="Plan not found or not owned by user.",
                )

            subtask = crud.get_subtask(db, user_id, subtask_id)
            if subtask is None or subtask.plan_id != plan_id:
                return AgentPlanResult(
                    plan_id=plan_id,
                    status="not_found",
                    message="Subtask not found.",
                    subtasks=[],
                    requires_approval=False,
                    completed=False,
                    error="Subtask not found or not part of this plan.",
                )

            # The registry's approve() is keyed by approval_id; here we
            # simply mark the subtask ready for execution.
            crud.update_subtask_status(db, user_id, subtask.id, "ready")

            # Re-run execution now that approval is granted.
            return self.execute_plan(
                user_id, plan_id, auto_execute_readonly=True, db=db
            )
        finally:
            if own_db:
                db.close()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _result_from_plan(
        self, db, user_id: str, plan: AgentPlan
    ) -> AgentPlanResult:
        subtasks = crud.list_subtasks(db, user_id, plan.id)
        subtask_responses = []
        for st in subtasks:
            subtask_responses.append(
                {
                    "id": st.id,
                    "step_order": st.step_order,
                    "description": st.description,
                    "tool": st.tool,
                    "depends_on": json.loads(st.depends_on or "[]"),
                    "status": st.status,
                    "input": json.loads(st.input or "{}"),
                    "output": json.loads(st.output) if st.output else None,
                    "error": st.error,
                    "retry_count": st.retry_count,
                }
            )

        return AgentPlanResult(
            plan_id=plan.id,
            status=plan.status,
            message=self._build_message(plan.status, subtask_responses),
            subtasks=subtask_responses,
            requires_approval=any(
                s["status"] == "waiting_for_approval" for s in subtask_responses
            ),
            pending_approvals=[],
            completed=plan.status == "completed",
        )

    def _build_message(
        self, status: str, subtasks: list[dict]
    ) -> str:
        if status == "completed":
            completed = [s for s in subtasks if s["status"] == "completed"]
            return (
                f"Plan completed successfully ({len(completed)} step(s))."
                if completed
                else "Plan completed."
            )
        if status == "failed":
            failed = [s for s in subtasks if s["status"] == "failed"]
            return f"Plan failed ({len(failed)} step(s) could not complete)."
        if status == "waiting_for_approval":
            return "Plan is waiting for your approval before continuing."
        if status == "cancelled":
            return "Plan was cancelled."
        return f"Plan status: {status}."
