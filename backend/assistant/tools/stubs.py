"""Stub tools for future integration phases.

These are intentionally unimplemented. They declare schemas and approval
policy but raise ``NotImplementedError`` when executed, so the assistant
can list them without pretending the integrations exist.

Phase 4: Gmail (email_tools), Google Calendar (calendar_tools).
Phase 5/6: Browser research (browser_tools).
Phase 4: Telegram (not a tool here; separate integration).
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from assistant.tools.registry import ToolResult


class _BaseInput(BaseModel):
    pass


class FileSearchInput(BaseModel):
    query: str = Field(..., min_length=1)
    path: Optional[str] = Field(default=None)


class GmailInput(BaseModel):
    to: str = Field(..., min_length=1)
    subject: str = Field(default="")
    body: str = Field(default="")


class CalendarInput(BaseModel):
    title: str = Field(..., min_length=1)
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None


class BrowserInput(BaseModel):
    query: str = Field(..., min_length=1)


def _not_implemented(tool_name: str, **kwargs: Any) -> ToolResult:
    return ToolResult(
        ok=False,
        error=(
            f"Tool '{tool_name}' is not implemented yet. "
            "It is planned for a future integration phase."
        ),
        approval_status="not_required",
    )


def file_search(*, user_id: str, query: str, path: Optional[str] = None) -> ToolResult:
    """Read-only file search stub (restricted to authorised paths)."""
    return _not_implemented("file_search", user_id=user_id, query=query, path=path)


def file_summarise(*, user_id: str, path: str) -> ToolResult:
    """Read-only file summarisation stub."""
    return _not_implemented("file_summarise", user_id=user_id, path=path)


def gmail_send(*, user_id: str, to: str, subject: str = "", body: str = "") -> ToolResult:
    """Gmail send/draft stub. Requires approval (never auto-sends)."""
    return _not_implemented("gmail_send", user_id=user_id, to=to, subject=subject)


def calendar_list(*, user_id: str) -> ToolResult:
    """Calendar event retrieval stub."""
    return _not_implemented("calendar_list", user_id=user_id)


def calendar_create(*, user_id: str, title: str, starts_at: Optional[str] = None, ends_at: Optional[str] = None) -> ToolResult:
    """Calendar event creation stub. Requires approval."""
    return _not_implemented("calendar_create", user_id=user_id, title=title)


def browser_search(*, user_id: str, query: str) -> ToolResult:
    """Browser research stub (Playwright)."""
    return _not_implemented("browser_search", user_id=user_id, query=query)
