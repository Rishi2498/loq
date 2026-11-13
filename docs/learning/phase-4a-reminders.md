# Phase 4A — Persistent Reminders and Scheduled Tasks

This document explains the reminder feature as implemented in LOQ.

## 1. What a reminder is
A reminder is a point-in-time alert owned by a user (e.g. “call the client tomorrow at 10 AM”). It has a message/title, a due time, a status, and a delivery history. When its due time arrives, LOQ creates an in-app notification for that reminder cycle.

## 2. Difference between a task and a reminder
- **Task** (`assistant/models.py` → `PersonalTask`, `personal_tasks`): work to be done, with `title`, `description`, optional `due_at`, and work status (`pending | in_progress | done | cancelled`). Managed via `assistant/tools/task_tools.py` and `/api/assistant/tasks` in `api/assistant_routes.py`.
- **Reminder** (`assistant/models.py` → `PersonalReminder`, `personal_reminders`): a time-based alert with a required `due_at`, `timezone`, delivery state (`last_notified_at`), and reminder status (`scheduled | due | snoozed | completed | cancelled | failed`). Managed via `assistant/tools/reminder_tools.py` and `/api/assistant/reminders`.

A reminder can optionally link to a task via `related_task_id`, but they are different models and lifecycles.

## 3. How the database stores reminders
- **ORM/models**: `backend/assistant/models.py`
  - `PersonalReminder`: `id`, `user_id`, `title`, `due_at` (UTC, timezone-aware), `timezone`, `status`, `completed_at`, `last_notified_at`, `related_task_id`, `created_at`, `updated_at`.
  - `Notification`: `id`, `user_id`, `type`, `title`, `body`, `reminder_id`, `due_at`, `created_at`, `read_at`, with `UniqueConstraint("reminder_id", "due_at", name="uq_notification_reminder_cycle")` to prevent duplicate delivery for the same due cycle.
- **DB/session**: `backend/assistant/db.py` (`get_engine`, `init_db`, `get_db`) uses SQLite at `settings.ASSISTANT_DB_PATH` (default `memory/assistant.sqlite`, see `backend/config/settings.py`). Tables are created idempotently via `Base.metadata.create_all(bind=_engine)`.
- **CRUD**: `backend/assistant/crud.py` — `create_reminder`, `get_reminder`, `list_reminders`, `complete_reminder`, `snooze_reminder`, `cancel_reminder`, plus notification helpers `create_notification`, `list_notifications`, `mark_notification_read`. All queries are filtered by `user_id`.
- **Schemas**: `backend/assistant/schemas.py` — `ReminderCreate`, `ReminderSnooze`, `ReminderResponse`, `REMINDER_STATUSES`, `NotificationResponse`.
- **Migrations**: no Alembic migration system is present in this repository; schema is managed by SQLAlchemy `create_all` in `assistant/db.py` (called on startup in `api/server.py`).

## 4. What a scheduler does
`backend/assistant/scheduler.py` implements a DB-backed poller:
- `process_due_reminders(db, now=None, batch_size=50)` scans claimable reminders (`status in scheduled|snoozed`, `due_at <= now`), atomically claims each row by updating it to `status='due'` with a guarded `UPDATE` (`rowcount == 1`), creates an in-app notification, sets `last_notified_at`, and commits.
- `ReminderScheduler` runs an async loop (`asyncio.to_thread(self.tick)`) at `ASSISTANT_SCHEDULER_INTERVAL_SECONDS` (default 30s). Exceptions in a tick are caught and logged so the API is not crashed.
- `start_scheduler()` / `stop_scheduler()` are wired into the FastAPI lifespan in `backend/api/server.py` and are skipped when `settings.TEST_MODE` or `ASSISTANT_SCHEDULER_ENABLED` is false. Standalone run: `python -m assistant.scheduler` (from `backend/`).

## 5. How a reminder becomes due
1. A reminder is stored with `status='scheduled'` and a UTC `due_at`.
2. On each scheduler tick, rows past due are selected (`scheduler.py`).
3. A guarded claim update prevents two workers from processing the same row; only the worker with `rowcount == 1` proceeds.
4. `crud.create_notification(...)` inserts a `Notification` for `(reminder_id, due_at)`; the unique constraint/lookup prevents duplicates for the same cycle.
5. The reminder is marked `due` with `last_notified_at` set. If delivery fails, `_mark_failed` marks it `failed` so it is not retried forever.

Because the DB is the source of truth (not in-memory timers), overdue reminders are delivered on restart (“catch-up” is just `due_at <= now`).

## 6. How notifications are generated
- In-app only (no email/Telegram/WhatsApp): `assistant/crud.py` `create_notification` and `Notification` model in `assistant/models.py`.
- Scheduler-created notifications use `type="reminder_due"` with the reminder title and `Due <iso timestamp>` body (`assistant/scheduler.py`).
- API: `GET /api/assistant/notifications` and `POST /api/assistant/notifications/{id}/read` in `api/assistant_routes.py` (owner-scoped via `current_user_id`).
- Frontend API helpers: `listNotifications`, `markNotificationRead` in `frontend/src/services/assistant.js`. (This milestone does not add a separate notification UI panel; reminders UI and existing assistant flows remain functional.)

## 7. How the planner understands natural-language dates
- `assistant/planning.py` (`ToolPlanningService.plan`) builds a prompt with current UTC time and `settings.ASSISTANT_DEFAULT_TIMEZONE`, instructs the LLM to convert natural-language times into exact ISO-8601 `due_at` with timezone offset for reminder tools, and to set `clarification_needed=true` if no time is specified (never guess/invent or schedule in the past).
- The planner only outputs registered tool steps; `assistant/orchestrator.py` returns clarification or a plan for execution. It does not execute tools directly.
- **Validated timestamp boundary**: reminder tools require ISO-8601 `due_at` (`assistant/tools/reminder_tools.py` `ReminderCreateInput`) and resolve/validate it via `assistant/timeparse.py` `resolve_due_at(...)` (rejects empty/unparseable/unknown timezone/past times, interprets naive times in the reminder/default timezone, stores UTC). The scheduler never receives raw natural language.

## 8. How tool permissions protect reminder operations
- Permissions are defined in `assistant/security.py`: `assistant:reminders:read`, `assistant:reminders:write` in `TOOL_PERMISSIONS`; `has_permission` denies by default; owners (`ASSISTANT_OWNER_IDS`, default `dev-user`) hold canonical permissions. `user_id` comes from `current_user_id` (`X-User-Id` header or dev default), never request bodies.
- Tools registered in `assistant/tools/__init__.py`: `reminder_create|complete|snooze|cancel` require approval and `assistant:reminders:write`; `reminder_list|reminder_get` are read-only with `assistant:reminders:read`.
- Enforcement and audit: `assistant/tools/registry.py` checks permission before validation/approval, validates args with Pydantic schemas, atomically claims single-use approvals, records executions in `ToolExecution` with redacted inputs/results/errors (`security.redact_sensitive`, `memory.extraction.redact_secret_text`), and scopes operations by server-side `user_id`. Tool functions in `assistant/tools/reminder_tools.py` and CRUD always filter by `user_id`.

## 9. How frontend and backend communicate
- HTTP client: `frontend/src/services/assistant.js` (axios, base `${BACKEND_URL}/api/assistant`, dev identity header `X-User-Id: dev-user`).
- Reminder endpoints used: `GET/POST /reminders`, `GET /reminders/{id}`, `POST /reminders/{id}/complete|snooze|cancel`.
- Backend routes: `backend/api/assistant_routes.py` (FastAPI router mounted under `/api/assistant` in `api/server.py`). Routes resolve `user_id` via `Depends(current_user_id)` and validate times with `resolve_due_at`.

## 10. Important functions, classes and API routes
- Models: `PersonalReminder`, `Notification` (`assistant/models.py`)
- CRUD: `create_reminder`, `list_reminders`, `get_reminder`, `complete_reminder`, `snooze_reminder`, `cancel_reminder`, `create_notification`, `list_notifications`, `mark_notification_read` (`assistant/crud.py`)
- Time validation: `resolve_due_at`, `localize_naive` (`assistant/timeparse.py`)
- Scheduler: `process_due_reminders`, `ReminderScheduler`, `start_scheduler`, `stop_scheduler` (`assistant/scheduler.py`)
- Tools: `reminder_create/list/get/complete/snooze/cancel` and schemas (`assistant/tools/reminder_tools.py`, registered in `assistant/tools/__init__.py`)
- Planning/orchestration: `ToolPlanningService` (`assistant/planning.py`), `AssistantOrchestrator` (`assistant/orchestrator.py`)
- Routes: `/api/assistant/reminders*`, `/api/assistant/notifications*` (`api/assistant_routes.py`)
- Frontend: `ReminderList` component (`frontend/src/components/ReminderList.jsx`), service methods in `frontend/src/services/assistant.js`, integrated in `frontend/src/App.jsx`

## 11. How to start and test the scheduler
- **With API**: run backend normally (`uvicorn` with `api.server:app` from `backend/`); lifespan in `api/server.py` calls `init_db()` and `start_scheduler()` (unless disabled/test mode).
- **Standalone**: from `backend/`, run `python -m assistant.scheduler` (uses `assistant.scheduler._run_standalone`).
- **Config** (`backend/config/settings.py`): `ASSISTANT_SCHEDULER_ENABLED`, `ASSISTANT_SCHEDULER_INTERVAL_SECONDS`, `ASSISTANT_DEFAULT_TIMEZONE`, `ASSISTANT_DB_PATH`.
- **Automated tests (no real waits)**: `backend/tests/test_reminders.py`, `test_reminder_scheduler.py`, `test_reminder_tools.py`, `test_reminder_routes.py` mock/inject `now` and use temporary DBs.

## 11. Verification results (actual)
Targeted reminder + assistant regression suites run against this implementation:

- Reminder CRUD/ownership/timezone/scheduler: `tests/test_reminders.py`, `test_reminder_tools.py`, `test_reminder_scheduler.py`, `test_reminder_routes.py` → **50 passed**.
- Tool registry + task/note/route/memory/orchestrator/conversation regressions → **58 passed**.
- Tool orchestration regression → **24 passed**.
- Full backend suite (`--ignore=tests/test_voice.py`): **552 passed, 2 skipped, 8 failed** — the 8 failures are pre-existing environment gaps (launcher port/subprocess ×4, projects_routes directory structure ×3, voice_api requiring missing `edge_tts` TTS dependency ×1), none reminder-related.
- Frontend unit tests → **23 passed**; frontend build → **passed**; frontend lint → **0 errors** (pre-existing warnings only).

`tests/test_voice.py` fails to collect in this environment solely because `edge_tts` is not installed (a pre-existing dependency gap, not a Phase 4A regression).

## 12. Common errors and debugging
- **400 “Reminder time must be in the future” / “Could not understand the time…” / “Unknown timezone”**: from `assistant/timeparse.py` `resolve_due_at`; ensure ISO-8601 `due_at` and valid timezone.
- **404 on get/complete/snooze/cancel**: record missing or not owned by `user_id` (`crud`/routes enforce ownership).
- **Permission denied for tool**: `assistant/tools/registry.py` + `assistant/security.py`; check `ASSISTANT_OWNER_IDS` / grants and tool permission.
- **Approval required/pending/consumed**: write tools require approval (`requires_approval=True`); approvals are single-use and hash-bound to validated args.
- **No duplicate notifications after restart**: `process_due_reminders` claims by DB state and `Notification` unique `(reminder_id, due_at)` cycle; check `personal_reminders.status/last_notified_at` and `assistant_notifications`.
- **Reminder marked `failed`**: delivery exception in scheduler (`_mark_failed`); inspect logs `LoqAI.Assistant.Scheduler`.
- **Frontend create fails**: `ReminderList` converts local datetime input to ISO and shows `err.response?.data?.detail`; verify backend reachable and `X-User-Id`/CORS.
- **State inspection**: SQLite DB at resolved `ASSISTANT_DB_PATH` tables `personal_reminders`, `assistant_notifications`, `tool_executions`.
