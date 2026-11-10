"""Tool package: registers all typed tools with the central registry.

Importing this package wires the built-in task, note, file, email,
calendar and browser tools into ``assistant.tools.registry.registry``.
"""

from __future__ import annotations

from assistant.tools.note_tools import (
    NoteCreateInput, NoteDeleteInput, NoteGetInput, NoteListInput,
    NoteUpdateInput, note_create, note_delete, note_get, note_list,
    note_update,
)
from assistant.tools.registry import registry, Tool
from assistant.tools.stubs import (
    browser_search, calendar_create, calendar_list,
    file_search, file_summarise, gmail_send,
)
from assistant.tools.task_tools import (
    TaskCreateInput, TaskDeleteInput, TaskGetInput, TaskListInput,
    TaskUpdateInput, task_create, task_delete, task_get, task_list,
    task_update,
)

# -----------------------------------------------------------------------
# Task tools (personal, user-scoped)
# -----------------------------------------------------------------------

registry.register(Tool(
    name="task_create",
    description="Create a new personal task.",
    input_schema=TaskCreateInput,
    func=task_create,
    requires_approval=True,
    permission="assistant:tasks:write",
))

registry.register(Tool(
    name="task_list",
    description="List personal tasks, optionally filtered by status.",
    input_schema=TaskListInput,
    func=task_list,
    requires_approval=False,
    permission="assistant:tasks:read",
))

registry.register(Tool(
    name="task_get",
    description="Get a single personal task by id.",
    input_schema=TaskGetInput,
    func=task_get,
    requires_approval=False,
    permission="assistant:tasks:read",
))

registry.register(Tool(
    name="task_update",
    description="Update an existing personal task.",
    input_schema=TaskUpdateInput,
    func=task_update,
    requires_approval=True,
    permission="assistant:tasks:write",
))

registry.register(Tool(
    name="task_delete",
    description="Delete a personal task.",
    input_schema=TaskDeleteInput,
    func=task_delete,
    requires_approval=True,
    permission="assistant:tasks:write",
))

# -----------------------------------------------------------------------
# Note tools (personal, user-scoped)
# -----------------------------------------------------------------------

registry.register(Tool(
    name="note_create",
    description="Create a new personal note.",
    input_schema=NoteCreateInput,
    func=note_create,
    requires_approval=True,
    permission="assistant:notes:write",
))

registry.register(Tool(
    name="note_list",
    description="List personal notes.",
    input_schema=NoteListInput,
    func=note_list,
    requires_approval=False,
    permission="assistant:notes:read",
))

registry.register(Tool(
    name="note_get",
    description="Get a single personal note by id.",
    input_schema=NoteGetInput,
    func=note_get,
    requires_approval=False,
    permission="assistant:notes:read",
))

registry.register(Tool(
    name="note_update",
    description="Update an existing personal note.",
    input_schema=NoteUpdateInput,
    func=note_update,
    requires_approval=True,
    permission="assistant:notes:write",
))

registry.register(Tool(
    name="note_delete",
    description="Delete a personal note.",
    input_schema=NoteDeleteInput,
    func=note_delete,
    requires_approval=True,
    permission="assistant:notes:write",
))

# -----------------------------------------------------------------------
# Stub tools (future integration phases - not implemented)
# -----------------------------------------------------------------------

registry.register(Tool(
    name="file_search",
    description="Search files (read-only, authorised paths).",
    input_schema=None,  # schema defined in stubs
    func=file_search,
    requires_approval=False,
    permission="assistant:files:read",
))

registry.register(Tool(
    name="gmail_send",
    description="Send or draft a Gmail message (requires approval).",
    input_schema=None,
    func=gmail_send,
    requires_approval=True,
    permission="assistant:gmail:send",
))

registry.register(Tool(
    name="calendar_list",
    description="List calendar events.",
    input_schema=None,
    func=calendar_list,
    requires_approval=False,
    permission="assistant:calendar:read",
))

registry.register(Tool(
    name="calendar_create",
    description="Create a calendar event (requires approval).",
    input_schema=None,
    func=calendar_create,
    requires_approval=True,
    permission="assistant:calendar:write",
))

registry.register(Tool(
    name="browser_search",
    description="Research via browser (Playwright).",
    input_schema=None,
    func=browser_search,
    requires_approval=False,
    permission="assistant:browser:read",
))

__all__ = ["registry"]
