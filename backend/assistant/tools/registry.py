"""Central, typed tool registry for the personal assistant.

Every registered tool declares:
  * name
  * description
  * pydantic input schema (strict validation)
  * execution function
  * required permission
  * approval policy

Tool executions are recorded in the assistant database (audit trail).
Shell execution and unrestricted filesystem tools are never registered.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from pydantic import BaseModel, ValidationError

from assistant import crud, models
from assistant.db import get_db
from assistant.security import current_user_id


class ToolResult(dict):
    """Serialisable result of a tool execution."""

    def __init__(
        self,
        *,
        ok: bool,
        result: Any = None,
        approval_required: bool = False,
        approval_id: Optional[str] = None,
        approval_status: str = "not_required",
        error: Optional[str] = None,
        executed_at: Optional[datetime] = None,
    ) -> None:
        super().__init__(
            ok=ok,
            result=result,
            approval_required=approval_required,
            approval_id=approval_id,
            approval_status=approval_status,
            error=error,
            executed_at=(
                executed_at.isoformat() if executed_at else None
            ),
        )

    def __getattr__(self, name: str):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None


class Tool:
    """A single registered, typed tool."""

    def __init__(
        self,
        *,
        name: str,
        description: str,
        input_schema: type[BaseModel],
        func: Callable[..., Any],
        requires_approval: bool = False,
        permission: str = "assistant:tools:read",
    ) -> None:
        self.name = name
        self.description = description
        self.input_schema = input_schema
        self.func = func
        self.requires_approval = requires_approval
        self.permission = permission

    def validate(self, arguments: dict[str, Any]) -> BaseModel:
        """Validate ``arguments`` against the input schema."""
        return self.input_schema(**arguments)


class ToolRegistry:
    """Registry of typed tools with approval gating and execution records."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, Any]]:
        out = []
        for t in self._tools.values():
            schema = None
            if t.input_schema is not None:
                schema = t.input_schema.model_json_schema()
            out.append(
                {
                    "name": t.name,
                    "description": t.description,
                    "requires_approval": t.requires_approval,
                    "permission": t.permission,
                    "input_schema": schema,
                }
            )
        return out

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def execute(
        self,
        user_id: str,
        name: str,
        arguments: dict[str, Any],
        approved: bool = False,
    ) -> ToolResult:
        """Execute ``name`` with validated ``arguments``.

        ``approved`` is set by the approval endpoint after the user has
        explicitly consented. It is never derived from the request body.
        """
        tool = self.get(name)
        if tool is None:
            self._record(user_id, name, arguments, None, "not_required", None, error="unknown tool")
            return ToolResult(
                ok=False, error=f"Unknown tool: {name}", approval_status="not_required",
            )

        # 1. Validate inputs against the strict schema (when declared).
        validated = None
        if tool.input_schema is not None:
            try:
                validated = tool.validate(arguments)
            except ValidationError as exc:
                self._record(user_id, name, arguments, None, "not_required", None, error=str(exc))
                return ToolResult(
                    ok=False, error=f"Invalid inputs: {exc}", approval_status="not_required",
                )
        else:
            validated = type("V", (), {"model_dump": lambda self: arguments})()

        # 2. Approval gating.
        if tool.requires_approval and not approved:
            approval_id = uuid.uuid4().hex
            self._record(
                user_id, name, validated.model_dump(), approval_id, "pending", None,
            )
            return ToolResult(
                ok=False,
                approval_required=True,
                approval_id=approval_id,
                approval_status="pending",
                error=(
                    f"Tool '{name}' requires explicit approval before execution."
                ),
            )

        # 3. Execute.
        try:
            kwargs = validated.model_dump() if validated is not None else arguments
            result = tool.func(user_id=user_id, **kwargs)
            executed_at = datetime.now(timezone.utc)
            self._record(
                user_id, name, validated.model_dump(), None, "approved", result,
                executed_at=executed_at,
            )
            return ToolResult(
                ok=True, result=result, approval_status="approved",
                executed_at=executed_at,
            )
        except Exception as exc:  # noqa: BLE001
            executed_at = datetime.now(timezone.utc)
            self._record(
                user_id, name, validated.model_dump(), None, "denied", None,
                error=str(exc), executed_at=executed_at,
            )
            return ToolResult(
                ok=False, error=str(exc), approval_status="denied",
                executed_at=executed_at,
            )

    def approve(self, approval_id: str, user_id: str) -> bool:
        """Approve a pending execution by id.

        In Phase 1 this marks the record approved; a follow-up call to
        ``execute`` with ``approved=True`` runs the tool. A full
        two-phase approval (store pending call, replay on approval) is
        added in Phase 3.
        """
        db = next(get_db())
        try:
            record = (
                db.query(models.ToolExecution)
                .filter(
                    models.ToolExecution.id == approval_id,
                    models.ToolExecution.user_id == user_id,
                    models.ToolExecution.approval_status == "pending",
                )
                .first()
            )
            if record is None:
                return False
            record.approval_status = "approved"
            db.commit()
            return True
        finally:
            db.close()

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------

    def _record(
        self,
        user_id: str,
        tool_name: str,
        inputs: Any,
        approval_id: Optional[str],
        approval_status: str,
        result: Any,
        *,
        error: Optional[str] = None,
        executed_at: Optional[datetime] = None,
    ) -> None:
        db = next(get_db())
        try:
            record = models.ToolExecution(
                id=approval_id or uuid.uuid4().hex,
                user_id=user_id,
                tool_name=tool_name,
                inputs=json.dumps(inputs or {}, default=str),
                approval_required=1 if approval_status in ("pending", "approved") else 0,
                approval_status=approval_status,
                result=json.dumps(result, default=str) if result is not None else "",
                error=error or "",
                executed_at=executed_at,
            )
            db.add(record)
            db.commit()
        finally:
            db.close()


#: Singleton registry instance.
registry = ToolRegistry()
