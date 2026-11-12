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
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from pydantic import BaseModel, ValidationError
from sqlalchemy import text

from assistant import crud, models
from assistant.db import get_db
from assistant.memory.extraction import redact_secret_text
from assistant.security import has_permission, redact_sensitive

logger = logging.getLogger("LoqAI.Assistant.Tools")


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
        approval_id: Optional[str] = None,
    ) -> ToolResult:
        """Execute ``name`` with validated ``arguments``.

        ``approved`` is set by the approval endpoint after the user has
        explicitly consented. It is never derived from the request body.

        Approvals are single-use: the first ``execute`` call with
        ``approved=true`` atomically claims the approval (transitioning
        ``approval_status`` from ``'approved'`` to ``'consumed'``). Any
        subsequent attempt to execute with the same approval is rejected.
        """
        logger.debug(
            "ToolRegistry.execute: entry user_id=%s tool=%s approved=%s "
            "approval_id=%s arguments_hash=%s",
            user_id,
            name,
            approved,
            approval_id,
            arguments_hash,
        )
        tool = self.get(name)
        logger.debug(
            "ToolRegistry.execute: lookup tool=%s -> %s",
            name,
            "found" if tool is not None else "missing",
        )
        if tool is None:
            logger.debug(
                "ToolRegistry.execute: unknown tool=%s, returning error", name
            )
            return ToolResult(
                ok=False,
                error=f"Unknown tool: {name}",
                approval_status="not_required",
            )

        # 0. Runtime permission enforcement. Checked before validation
        # and approval gating so neither planner output nor an approval
        # can grant a permission the user does not hold.
        if not has_permission(user_id, tool.permission):
            logger.debug(
                "ToolRegistry.execute: permission DENIED user=%s tool=%s "
                "permission=%s",
                user_id,
                name,
                tool.permission,
            )
            error = (
                f"Permission denied for tool '{name}' "
                f"(requires '{tool.permission}')."
            )
            self._record(
                user_id,
                name,
                arguments,
                None,
                "denied",
                None,
                error=error,
                session_id=session_id,
                step_order=step_order,
                depends_on=depends_on,
            )
            return ToolResult(
                ok=False,
                error=error,
                approval_status="denied",
            )
        logger.debug(
            "ToolRegistry.execute: permission validation tool=%s "
            "permission=%s requires_approval=%s (ownership enforced via "
            "user_id scoping in callables and audit records)",
            name,
            tool.permission,
            tool.requires_approval,
        )

        # 1. Validate inputs against the strict schema (when declared).
        validated = None
        if tool.input_schema is not None:
            try:
                validated = tool.validate(arguments)
            except ValidationError as exc:
                logger.debug(
                    "ToolRegistry.execute: argument validation FAILED "
                    "tool=%s error=%s",
                    name,
                    exc,
                )
                self._record(
                    user_id,
                    name,
                    arguments,
                    None,
                    "not_required",
                    None,
                    error=str(exc),
                    session_id=session_id,
                    step_order=step_order,
                    depends_on=depends_on,
                )
                return ToolResult(
                    ok=False,
                    error=f"Invalid inputs: {exc}",
                    approval_status="not_required",
                )
        else:
            validated = type("V", (), {"model_dump": lambda self: arguments})()

        validated_dict = validated.model_dump() if validated is not None else arguments
        logger.debug(
            "ToolRegistry.execute: argument validation OK tool=%s "
            "arguments=%s",
            name,
            redact_sensitive(validated_dict),
        )
        computed_hash = hashlib.sha256(
            json.dumps(validated_dict, sort_keys=True, default=str).encode()
        ).hexdigest()
        if arguments_hash is not None and arguments_hash != computed_hash:
            # Arguments changed since approval: invalidate.
            self._record(
                user_id,
                name,
                validated_dict,
                None,
                "denied",
                None,
                error="Arguments changed since approval; approval invalidated.",
                session_id=session_id,
                step_order=step_order,
                depends_on=depends_on,
                arguments_hash=computed_hash,
            )
            return ToolResult(
                ok=False,
                error="Tool arguments changed since approval; re-approval required.",
                approval_status="denied",
            )

        # 2. Approval gating.
        if tool.requires_approval:
            if not approved:
                logger.debug(
                    "ToolRegistry.execute: permission validation DENIED "
                    "tool=%s (approval required, not approved); recording "
                    "pending approval",
                    name,
                )
                approval_id = uuid.uuid4().hex
                expires_at = datetime.now(timezone.utc) + timedelta(
                    minutes=DEFAULT_APPROVAL_EXPIRY_MINUTES
                )
                self._record(
                    user_id,
                    name,
                    validated_dict,
                    approval_id,
                    "pending",
                    None,
                    session_id=session_id,
                    step_order=step_order,
                    depends_on=depends_on,
                    arguments_hash=computed_hash,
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
            # approved=True: atomically claim the approval.
            # If approval_id was not provided (e.g. called via the HTTP
            # route which doesn't pass it), look up the most recent
            # matching pending/approved record by user+tool+hash.
            logger.debug(
                "ToolRegistry.execute: permission validation PASSED "
                "tool=%s (approved=True); claiming approval",
                name,
            )
            if approval_id is None:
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
                        # Distinguish "nothing to execute" from "this
                        # exact call was already executed once" so the
                        # caller gets an accurate single-use error.
                        consumed = (
                            db.query(models.ToolExecution)
                            .filter(
                                models.ToolExecution.user_id == user_id,
                                models.ToolExecution.tool_name == name,
                                models.ToolExecution.approval_status
                                == "consumed",
                                models.ToolExecution.arguments_hash
                                == computed_hash,
                            )
                            .first()
                        )
                        if consumed is not None:
                            return ToolResult(
                                ok=False,
                                error=(
                                    f"Approval for tool '{name}' has "
                                    f"already been consumed; each "
                                    f"approval is single-use."
                                ),
                                approval_status="consumed",
                            )
                        return ToolResult(
                            ok=False,
                            error=f"No valid pending approval for tool '{name}'.",
                            approval_status="not_required",
                        )
                    approval_id = record.id
                finally:
                    db.close()

            # Atomically claim the approval. The UPDATE sets
            # execution_claimed_at only if the record is still in
            # 'approved' state and not yet claimed. SQLite guarantees
            # this is atomic at the storage-engine level.
            db = next(get_db())
            try:
                now = datetime.now(timezone.utc)
                result = db.execute(
                    text(
                        """
                        UPDATE tool_executions
                        SET execution_claimed_at = :now,
                            approval_status = 'consumed'
                        WHERE id = :id
                          AND user_id = :user_id
                          AND tool_name = :tool_name
                          AND approval_status = 'approved'
                          AND execution_claimed_at IS NULL
                          AND arguments_hash = :arguments_hash
                          AND (approval_expires_at IS NULL OR approval_expires_at > :now)
                        """
                    ),
                    {
                        "id": approval_id,
                        "user_id": user_id,
                        "tool_name": name,
                        "arguments_hash": computed_hash,
                        "now": now,
                    },
                )
                db.commit()
                rowcount = result.rowcount

                if rowcount == 0:
                    # Determine why the claim failed for a clear error message.
                    record = (
                        db.query(models.ToolExecution)
                        .filter(
                            models.ToolExecution.id == approval_id,
                            models.ToolExecution.user_id == user_id,
                        )
                        .first()
                    )
                    if record is None:
                        return ToolResult(
                            ok=False,
                            error=f"No such approval for tool '{name}'.",
                            approval_status="not_required",
                        )
                    if record.execution_claimed_at is not None:
                        return ToolResult(
                            ok=False,
                            error=(
                                f"Approval for tool '{name}' has already been "
                                f"consumed; each approval is single-use."
                            ),
                            approval_status="consumed",
                        )
                    if record.approval_status != "approved":
                        return ToolResult(
                            ok=False,
                            error=(
                                f"Approval for tool '{name}' is not in "
                                f"'approved' state (current: "
                                f"{record.approval_status})."
                            ),
                            approval_status=record.approval_status,
                        )
                    if (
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
                    # Fallthrough: should not reach here.
                    return ToolResult(
                        ok=False,
                        error=f"Cannot claim approval for tool '{name}'.",
                        approval_status=record.approval_status,
                    )

                # Claim succeeded. Mark status as consumed and execute.
                # (approval_status and execution_claimed_at already set
                #  in the UPDATE above)
                db.commit()
            finally:
                db.close()

        # 3. Execute. This block runs for every tool that passed the
        # gating above: tools that do not require approval reach it
        # directly; approval-required tools reach it only after the
        # single-use approval claim succeeded.
        logger.debug(
            "ToolRegistry.execute: invoking callable tool=%s func=%r",
            name,
            tool.func,
        )
        try:
            kwargs = validated_dict
            result = tool.func(user_id=user_id, **kwargs)
            logger.debug(
                "ToolRegistry.execute: callable returned tool=%s "
                "result_type=%s",
                name,
                type(result).__name__,
            )
            executed_at = datetime.now(timezone.utc)
            # Approval status: "consumed" only if tool required approval
            # and was explicitly approved. Otherwise "approved".
            approval_status = (
                "consumed" if tool.requires_approval else "approved"
            )
            logger.debug(
                "ToolRegistry.execute: persisting audit record tool=%s "
                "approval_status=%s",
                name,
                approval_status,
            )
            self._record(
                user_id,
                name,
                validated_dict,
                None,
                approval_status,
                result,
                executed_at=executed_at,
                session_id=session_id,
                step_order=step_order,
                depends_on=depends_on,
                arguments_hash=computed_hash,
            )
            logger.debug(
                "ToolRegistry.execute: returning ok=True tool=%s", name
            )
            return ToolResult(
                ok=True,
                result=result,
                approval_status=approval_status,
                executed_at=executed_at,
            )
        except Exception as exc:  # noqa: BLE001
            safe_error = redact_secret_text(str(exc))
            logger.debug(
                "ToolRegistry.execute: callable RAISED tool=%s "
                "error_type=%s error=%s; recording denied and returning "
                "error result (never silently returning None)",
                name,
                type(exc).__name__,
                safe_error,
            )
            executed_at = datetime.now(timezone.utc)
            self._record(
                user_id,
                name,
                validated_dict,
                None,
                "denied",
                None,
                error=safe_error,
                executed_at=executed_at,
                session_id=session_id,
                step_order=step_order,
                depends_on=depends_on,
                arguments_hash=computed_hash,
            )
            logger.debug(
                "ToolRegistry.execute: returning ok=False tool=%s "
                "error=%s",
                name,
                exc,
            )
            return ToolResult(
                ok=False,
                error=safe_error,
                approval_status="denied",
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
            # Audit records never persist sensitive values: inputs and
            # results are structurally redacted, free-text errors are
            # redacted with the shared secret-pattern scanner. The hash
            # and the callable itself keep the original arguments.
            safe_inputs = redact_sensitive(inputs)
            safe_result = (
                redact_sensitive(result) if result is not None else None
            )
            record = models.ToolExecution(
                id=approval_id or uuid.uuid4().hex,
                user_id=user_id,
                session_id=session_id,
                tool_name=tool_name,
                step_order=step_order,
                depends_on=json.dumps(depends_on or []),
                inputs=json.dumps(safe_inputs or {}, default=str),
                arguments_hash=arguments_hash,
                approval_required=1 if approval_status in ("pending", "approved") else 0,
                approval_status=approval_status,
                approval_expires_at=approval_expires_at,
                result=json.dumps(safe_result, default=str) if safe_result is not None else "",
                error=redact_secret_text(error) if error else "",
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