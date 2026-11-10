"""Tool execution engine.

Executes a :class:`ToolPlan` step by step with strict validation,
permission checks, approval gating, dependency handling, and audit
recording. Never executes arbitrary shell commands or unrestricted code.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from assistant import crud
from assistant.db import get_db
from assistant.memory.retrieval import MemoryRetrievalService
from assistant.models import ToolExecution
from assistant.planning import ToolPlan, ToolPlanStep
from assistant.tools.registry import registry as tool_registry


MAX_TOOL_CALLS_PER_REQUEST = 10
TOOL_EXECUTION_TIMEOUT_SECONDS = 60


@dataclass
class StepResult:
    """Result of executing one plan step."""

    step: int
    tool: str
    ok: bool
    result: Any = None
    error: Optional[str] = None
    approval_required: bool = False
    approval_id: Optional[str] = None
    approval_status: str = "not_required"
    execution_id: Optional[str] = None


@dataclass
class ExecutionResult:
    """Result of executing a full plan."""

    plan: ToolPlan
    step_results: list[StepResult]
    overall_ok: bool
    summary: str
    execution_ids: list[str]


class ToolExecutionService:
    """Executes tool plans sequentially with validation and auditing."""

    def __init__(self) -> None:
        self.registry = tool_registry
        self.retriever = MemoryRetrievalService()

    async def execute_plan(
        self,
        plan: ToolPlan,
        user_id: str,
        session_id: Optional[str] = None,
        db=None,
    ) -> ExecutionResult:
        """Execute ``plan`` step by step.

        Steps are executed in order. If a step has dependencies on
        earlier steps that failed, the dependent step is skipped.
        Steps requiring approval are not executed unless already
        approved.
        """
        own_db = False
        if db is None:
            db = next(get_db())
            own_db = True

        step_results: list[StepResult] = []
        execution_ids: list[str] = []
        step_outputs: dict[int, Any] = {}  # step number -> result
        failed_steps: set[int] = set()
        total_calls = 0

        try:
            for step in plan.steps:
                if total_calls >= MAX_TOOL_CALLS_PER_REQUEST:
                    step_results.append(
                        StepResult(
                            step=step.step,
                            tool=step.tool,
                            ok=False,
                            error=(
                                "Maximum tool calls per request reached."
                            ),
                        )
                    )
                    failed_steps.add(step.step)
                    continue

                # Check dependencies: skip if any dependency failed.
                dep_failed = any(
                    d in failed_steps for d in step.depends_on
                )
                if dep_failed:
                    step_results.append(
                        StepResult(
                            step=step.step,
                            tool=step.tool,
                            ok=False,
                            error=(
                                "Skipped: a dependency step failed."
                            ),
                        )
                    )
                    failed_steps.add(step.step)
                    continue

                # Inject outputs from dependency steps into arguments.
                arguments = dict(step.arguments)
                for dep in step.depends_on:
                    if dep in step_outputs:
                        arguments[f"step_{dep}_output"] = step_outputs[dep]

                total_calls += 1

                # Execute the tool.
                try:
                    tool_result = await asyncio.wait_for(
                        asyncio.to_thread(
                            self.registry.execute,
                            user_id=user_id,
                            name=step.tool,
                            arguments=arguments,
                            approved=False,
                            session_id=session_id,
                            step_order=step.step,
                            depends_on=list(step.depends_on),
                        ),
                        timeout=TOOL_EXECUTION_TIMEOUT_SECONDS,
                    )
                except asyncio.TimeoutError:
                    step_results.append(
                        StepResult(
                            step=step.step,
                            tool=step.tool,
                            ok=False,
                            error="Tool execution timed out.",
                        )
                    )
                    failed_steps.add(step.step)
                    continue

                exec_id = tool_result.get("execution_id") or tool_result.get("approval_id")
                if exec_id:
                    execution_ids.append(exec_id)

                step_result = StepResult(
                    step=step.step,
                    tool=step.tool,
                    ok=bool(tool_result.get("ok", False)),
                    result=tool_result.get("result"),
                    error=tool_result.get("error"),
                    approval_required=bool(tool_result.get("approval_required", False)),
                    approval_id=tool_result.get("approval_id"),
                    approval_status=tool_result.get("approval_status", "not_required"),
                    execution_id=exec_id,
                )
                step_results.append(step_result)

                if step_result.ok:
                    step_outputs[step.step] = step_result.result
                else:
                    failed_steps.add(step.step)

            overall_ok = not failed_steps and len(step_results) > 0
            summary = self._build_summary(plan, step_results)

            return ExecutionResult(
                plan=plan,
                step_results=step_results,
                overall_ok=overall_ok,
                summary=summary,
                execution_ids=execution_ids,
            )
        finally:
            if own_db:
                db.close()

    def _build_summary(self, plan: ToolPlan, results: list[StepResult]) -> str:
        """Build a human-readable summary of the execution."""
        if not results:
            return "No tools were executed."
        lines = [f"Executed {len(results)} tool step(s):"]
        for r in results:
            status = "OK" if r.ok else "FAILED"
            lines.append(
                f"  Step {r.step} ({r.tool}): {status}"
            )
            if r.error:
                lines.append(f"    Error: {r.error}")
            if r.approval_required and r.approval_status == "pending":
                lines.append(
                    f"    Approval required (id: {r.approval_id})"
                )
        return "\n".join(lines)

    def get_execution_history(
        self,
        user_id: str,
        session_id: Optional[str] = None,
        limit: int = 50,
        db=None,
    ) -> list[dict[str, Any]]:
        """Return tool execution records for a user (optionally a session)."""
        own_db = False
        if db is None:
            db = next(get_db())
            own_db = True
        try:
            query = db.query(ToolExecution).filter(
                ToolExecution.user_id == user_id,
            )
            if session_id:
                query = query.filter(ToolExecution.session_id == session_id)
            records = (
                query.order_by(ToolExecution.executed_at.desc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "id": r.id,
                    "session_id": r.session_id,
                    "tool_name": r.tool_name,
                    "step_order": r.step_order,
                    "depends_on": r.depends_on or "[]",
                    "inputs": r.inputs or "{}",
                    "arguments_hash": r.arguments_hash,
                    "approval_required": bool(r.approval_required),
                    "approval_status": r.approval_status,
                    "approval_expires_at": (
                        r.approval_expires_at.isoformat()
                        if r.approval_expires_at else None
                    ),
                    "result": r.result or "",
                    "error": r.error or "",
                    "executed_at": (
                        r.executed_at.isoformat() if r.executed_at else None
                    ),
                }
                for r in records
            ]
        finally:
            if own_db:
                db.close()

    def get_pending_approvals(
        self,
        user_id: str,
        db=None,
    ) -> list[dict[str, Any]]:
        """Return pending approval records for a user."""
        own_db = False
        if db is None:
            db = next(get_db())
            own_db = True
        try:
            now = datetime.now(timezone.utc)
            records = (
                db.query(ToolExecution)
                .filter(
                    ToolExecution.user_id == user_id,
                    ToolExecution.approval_status == "pending",
                )
                .order_by(ToolExecution.executed_at.desc())
                .all()
            )
            out = []
            for r in records:
                expired = (
                    r.approval_expires_at is not None
                    and r.approval_expires_at < now
                )
                out.append(
                    {
                        "id": r.id,
                        "tool_name": r.tool_name,
                        "inputs": r.inputs or "{}",
                        "arguments_hash": r.arguments_hash,
                        "approval_expires_at": (
                            r.approval_expires_at.isoformat()
                            if r.approval_expires_at else None
                        ),
                        "expired": expired,
                        "step_order": r.step_order,
                        "session_id": r.session_id,
                    }
                )
            return out
        finally:
            if own_db:
                db.close()
