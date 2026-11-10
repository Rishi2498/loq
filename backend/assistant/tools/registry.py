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

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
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
        session_id: Optional[str] = None,
        step_order: Optional[int] = None,
        depends_on: Optional[list[str]] = None,
        arguments_hash: Optional[str] = None,
    ) -> ToolResult:
        """Execute ``name`` with validated ``arguments``.

        ``approved`` is set by the approval endpoint after the user has
        explicitly consented. It is never derived from the request body.
        """
        tool = self.get(name)
        if tool is None:
            self._record(
                user_id, name, arguments, None, "not_required", None,
                error="unknown tool", session_id=session_id,
                step_order=step_order, depends_on=depends_on,
            )
            return ToolResult(
                ok=False, error=f"Unknown tool: {name}", approval_status="not_required",
            )

        # 1. Validate inputs against the strict schema (when declared).
        validated = None
        if tool.input_schema is not None:
            try:
                validated = tool.validate(arguments)
            except ValidationError as exc:
                self._record(
                    user_id, name, arguments, None, "not_required", None,
                    error=str(exc), session_id=session_id,
                    step_order=step_order, depends_on=depends_on,
                )
                return ToolResult(
                    ok=False, error=f"Invalid inputs: {exc}", approval_status="not_required",
                )
        else:
            validated = type("V", (), {"model_dump": lambda self: arguments})()

        # Compute arguments hash for approval invalidation.
        validated_dict = validated.model_dump() if validated is not None else arguments
        computed_hash = hashlib.sha256(
            json.dumps(validated_dict, sort_keys=True, default=str).encode()
        ).hexdigest()
        if arguments_hash is not None and arguments_hash != computed_hash:
            # Arguments changed since approval: invalidate.
            self._record(
                user_id, name, validated_dict, None, "denied", None,
                error="Arguments changed since approval; approval invalidated.",
                session_id=session_id, step_order=step_order,
                depends_on=depends_on, arguments_hash=computed_hash,
            )
            return ToolResult(
                ok=False,
                error="Tool arguments changed since approval; re-approval required.",
                approval_status="denied",
            )

        # 2. Approval gating.
        if tool.requires_approval:
            if not approved:
                approval_id = uuid.uuid4().hex
                expires_at = datetime.now(timezone.utc) + timedelta(
                    minutes=DEFAULT_APPROVAL_EXPIRY_MINUTES
                )
                self._record(
                    user_id, name, validated_dict, approval_id, "pending", None,
                    session_id=session_id, step_order=step_order,
                    depends_on=depends_on, arguments_hash=computed_hash,
                    approval_expires_at=expires_at,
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
            # approved=True: check that a valid approval exists,
            # hasn't expired, and arguments match.
            db = next(get_db())
            try:
                record = (
                    db.query(models.ToolExecution)
                    .filter(
                        models.ToolExecution.user_id == user_id,
                        models.ToolExecution.tool_name == name,
                        models.ToolExecution.approval_status.in_(
                            ["pending", "approved"]
                        ),
                        models.ToolExecution.arguments_hash == computed_hash,
                    )
                    .order_by(models.ToolExecution.executed_at.desc())
                    .first()
                )
                if record is None:
                    return ToolResult(
                        ok=False,
                        error=f"No valid pending approval for tool '{name}'.",
                        approval_status="not_required",
                    )
                if record.approval_status == "expired" or (
                    record.approval_expires_at is not None
                    and _is_expired(record.approval_expires_at)
                ):
                    record.approval_status = "expired"
                    db.commit()
                    return ToolResult(
                        ok=False,
                        error=f"Approval for tool '{name}' has expired.",
                        approval_status="expired",
                    )
                # Mark as approved if it was still pending.
                if record.approval_status == "pending":
                    record.approval_status = "approved"
                    db.commit()
            finally:
                db.close()

        # 3. Execute.
        try:
            kwargs = validated_dict
            result = tool.func(user_id=user_id, **kwargs)
            executed_at = datetime.now(timezone.utc)
            self._record(
                user_id, name, validated_dict, None, "approved", result,
                executed_at=executed_at, session_id=session_id,
                step_order=step_order, depends_on=depends_on,
                arguments_hash=computed_hash,
            )
            return ToolResult(
                ok=True, result=result, approval_status="approved",
                executed_at=executed_at,
            )
        except Exception as exc:  # noqa: BLE001
            executed_at = datetime.now(timezone.utc)
            self._record(
                user_id, name, validated_dict, None, "denied", None,
                error=str(exc), executed_at=executed_at,
                session_id=session_id, step_order=step_order,
                depends_on=depends_on, arguments_hash=computed_hash,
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
        session_id: Optional[str] = None,
        step_order: Optional[int] = None,
        depends_on: Optional[list[str]] = None,
        arguments_hash: Optional[str] = None,
        approval_expires_at: Optional[datetime] = None,
    ) -> None:
        db = next(get_db())
        try:
            record = models.ToolExecution(
                id=approval_id or uuid.uuid4().hex,
                user_id=user_id,
                session_id=session_id,
                tool_name=tool_name,
                step_order=step_order,
                depends_on=json.dumps(depends_on or []),
                inputs=json.dumps(inputs or {}, default=str),
                arguments_hash=arguments_hash,
                approval_required=1 if approval_status in ("pending", "approved") else 0,
                approval_status=approval_status,
                approval_expires_at=approval_expires_at,
                result=json.dumps(result, default=str) if result is not None else "",
                error=error or "",
                executed_at=executed_at,
            )
            db.add(record)
            db.commit()
        finally:
            db.close()


#: Default approval expiration: 10 minutes.
DEFAULT_APPROVAL_EXPIRY_MINUTES = 10


def _is_expired(expires_at: Any) -> bool:
    """Compare an expiry datetime against now, handling naive/aware tz."""
    try:
        now = datetime.now(timezone.utc)
        if expires_at.tzinfo is None:
            # SQLite returns naive datetimes; compare as UTC-naive.
            now = now.replace(tzinfo=None)
        return expires_at < now
    except Exception:
        return True


#: Singleton registry instance.
registry = ToolRegistry()
