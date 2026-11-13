"""Tool package: registers all typed tools with the central registry.

Importing this package wires the built-in task, note, file, email,
calendar and browser tools into ``assistant.tools.registry.registry``.
"""

from __future__ import annotations

from assistant.tools.browser_tools import (
    BrowserClickInput, BrowserCloseInput, BrowserExtractLinksInput,
    BrowserFillInput, BrowserOpenInput, BrowserReadInput,
    BrowserScreenshotInput, BrowserSubmitInput, browser_click,
    browser_close_session, browser_extract_links, browser_fill_form,
    browser_open, browser_read_page, browser_screenshot,
    browser_submit_form,
)
from assistant.tools.note_tools import (
    NoteCreateInput, NoteDeleteInput, NoteGetInput, NoteListInput,
    NoteUpdateInput, note_create, note_delete, note_get, note_list,
    note_update,
)
from assistant.tools.registry import registry, Tool
from assistant.tools.reminder_tools import (
    ReminderActionInput, ReminderCreateInput, ReminderGetInput,
    ReminderListInput, ReminderSnoozeInput, reminder_cancel,
    reminder_complete, reminder_create, reminder_get, reminder_list,
    reminder_snooze,
)
from assistant.tools.stubs import (
    calendar_create, calendar_list,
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
# Reminder tools (personal, user-scoped)
#
# Approval policy follows the existing convention: writes (create,
# snooze, complete, cancel) require explicit approval exactly like
# task_create/note_create; reads (list, get) are approval-free.
# -----------------------------------------------------------------------

registry.register(Tool(
    name="reminder_create",
    description=(
        "Create a personal reminder at a specific date and time. "
        "due_at must be an ISO-8601 timestamp; if the user gave no time, "
        "ask for clarification instead of inventing one."
    ),
    input_schema=ReminderCreateInput,
    func=reminder_create,
    requires_approval=True,
    permission="assistant:reminders:write",
))

registry.register(Tool(
    name="reminder_list",
    description="List personal reminders, optionally filtered by status.",
    input_schema=ReminderListInput,
    func=reminder_list,
    requires_approval=False,
    permission="assistant:reminders:read",
))

registry.register(Tool(
    name="reminder_get",
    description="Get a single personal reminder by id.",
    input_schema=ReminderGetInput,
    func=reminder_get,
    requires_approval=False,
    permission="assistant:reminders:read",
))

registry.register(Tool(
    name="reminder_complete",
    description="Mark a personal reminder as completed.",
    input_schema=ReminderActionInput,
    func=reminder_complete,
    requires_approval=True,
    permission="assistant:reminders:write",
))

registry.register(Tool(
    name="reminder_snooze",
    description="Snooze a personal reminder for a number of minutes.",
    input_schema=ReminderSnoozeInput,
    func=reminder_snooze,
    requires_approval=True,
    permission="assistant:reminders:write",
))

registry.register(Tool(
    name="reminder_cancel",
    description="Cancel a personal reminder so it will not fire.",
    input_schema=ReminderActionInput,
    func=reminder_cancel,
    requires_approval=True,
    permission="assistant:reminders:write",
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
    name="browser_open",
    description="Open a target URL in the browser (SSRF protected).",
    input_schema=BrowserOpenInput,
    func=browser_open,
    requires_approval=False,
    permission="assistant:browser:read",
))

registry.register(Tool(
    name="browser_read_page",
    description="Read title and visible text content of the current browser page.",
    input_schema=BrowserReadInput,
    func=browser_read_page,
    requires_approval=False,
    permission="assistant:browser:read",
))

registry.register(Tool(
    name="browser_extract_links",
    description="Extract links from the current browser page.",
    input_schema=BrowserExtractLinksInput,
    func=browser_extract_links,
    requires_approval=False,
    permission="assistant:browser:read",
))

registry.register(Tool(
    name="browser_screenshot",
    description="Capture a screenshot of the current browser page.",
    input_schema=BrowserScreenshotInput,
    func=browser_screenshot,
    requires_approval=False,
    permission="assistant:browser:read",
))

registry.register(Tool(
    name="browser_click",
    description="Click an element on the current page matching a selector.",
    input_schema=BrowserClickInput,
    func=browser_click,
    requires_approval=True,
    permission="assistant:browser:write",
))

registry.register(Tool(
    name="browser_fill_form",
    description="Fill an input field on the current page matching a selector.",
    input_schema=BrowserFillInput,
    func=browser_fill_form,
    requires_approval=True,
    permission="assistant:browser:write",
))

registry.register(Tool(
    name="browser_submit_form",
    description="Submit a form or click submit element (requires approval).",
    input_schema=BrowserSubmitInput,
    func=browser_submit_form,
    requires_approval=True,
    permission="assistant:browser:write",
))

registry.register(Tool(
    name="browser_close_session",
    description="Close the active browser session.",
    input_schema=BrowserCloseInput,
    func=browser_close_session,
    requires_approval=False,
    permission="assistant:browser:read",
))

__all__ = ["registry"]
