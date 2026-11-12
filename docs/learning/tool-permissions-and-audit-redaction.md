# Learning Notes — Tool Permissions and Audit Secret Redaction (Phase 2C)

Commit: `39f07e6` — `fix(assistant): enforce tool permissions and redact audit secrets`

## What problem does this feature solve?

Before Phase 2C, two security holes existed in the Personal Assistant's
tool system:

1. **Permissions were decoration, not enforcement.** Every registered tool
   declares a permission string such as `assistant:tasks:write`. That string
   was shown in the planner prompt and the `/tools` listing, but the code
   that actually runs tools (`ToolRegistry.execute`) never checked it. Any
   user identity could run *any* tool.
2. **Secrets landed in the audit database.** Every tool execution is recorded
   in the `tool_executions` table. If a user passed a password or API key as
   a tool argument, that secret was stored in plaintext SQLite forever.

## Why was this architecture chosen?

The project already had a central security module (`assistant/security.py`)
and a single choke point for tool execution (`ToolRegistry.execute`). The
smallest safe change was:

- Put the permission model **in the module that already owns identity**
  (`security.py`), so both API routes and internal callers share one source
  of truth.
- Put the redaction **inside `_record`**, the one function every audit write
  flows through. Redacting at each call site instead would be easy to forget.

We did **not** invent a role-based access control system — the personal
assistant has one owner today; Phase 7 (production auth) will add real
accounts. Over-engineering RBAC now would add code nobody can configure yet.

## How the backend works

### Permission model (`backend/assistant/security.py`)

- `TOOL_PERMISSIONS` — a frozen set of every permission string the registered
  tools actually declare (e.g. `assistant:tasks:read`, `assistant:gmail:send`).
- `_extra_grants` — an in-process dictionary mapping `user_id` → set of
  granted permissions (useful for tests and future fine-grained control).
- `_owner_ids()` — reads `settings.ASSISTANT_OWNER_IDS` (a comma-separated
  string from the environment, default `"dev-user"`). Owners hold the full
  canonical set.
- `has_permission(user_id, permission)` — **deny by default**. An empty
  permission or a permission not in the user's set returns `False`.
- `grant()` / `revoke()` — add or remove one permission for one user at
  runtime (in-process only; a restart resets them until Phase 7 persists
  them).

Key idea to remember: **unknown permissions can never be granted**, because
the owner set is a fixed, reviewed list. A typo in a tool's declared
permission makes that tool unexecutable rather than accidentally open.

### Enforcement point (`backend/assistant/tools/registry.py`)

`ToolRegistry.execute` checks the permission **immediately after tool lookup
and before argument validation and approval gating**:

```python
if not has_permission(user_id, tool.permission):
    # audited as a "denied" row, returns ToolResult(ok=False)
```

Checking *before* approval matters for two reasons:

1. An approval can never be "spent" on a tool the user is not allowed to
   run — the approval record stays unclaimed.
2. The planner (LLM output) can only *suggest* tool names; it cannot grant
   permissions, because the check happens in the registry, not in the plan.

### Audit redaction

`redact_sensitive(value)` walks any Python value (dict, list, tuple) and
replaces the value under any key whose name contains a sensitive marker
(`password`, `token`, `secret`, `api_key`, `authorization`, `cookie`, `otp`,
`credential` — case-insensitive, `-` and `_` treated the same) with the
literal string `[REDACTED]`.

`_record` applies it to `inputs` and `result`, and runs free-text `error`
messages through `redact_secret_text` (the regex scanner from
`assistant/memory/extraction.py`) so an exception message like
`login failed for password=hunter2` stores as `login failed for [REDACTED]`.

Two things are deliberately **not** redacted:

- The arguments the callable receives (the tool still works).
- `arguments_hash` (the SHA-256 approval binding) — it is computed from the
  *original* arguments, so an approval made for `{"password": "x"}` still
  matches the same arguments at execution time.

## How the frontend works

No frontend change was needed. The permission denial is just a normal
`ok: false` tool result that flows through the existing
`ToolExecuteResponse` / step-result paths. The React app already renders
errors as text.

## Data flow for one denied execution

```
POST /api/assistant/tools/echo/execute        (X-User-Id: user2)
  → execute_tool()                      api/assistant_routes.py
    → tool_registry.execute(user_id="user2", ...)
      → has_permission("user2", "assistant:tools:read")  → False
      → _record(... status="denied")  ← inputs redacted here
      → ToolResult(ok=False, error="Permission denied ...")
  → ToolExecuteResponse(ok=False, ...)
```

## Database and endpoints involved

- Model: `assistant.models.ToolExecution` (table `tool_executions`) —
  `inputs`, `result`, `error`, `approval_status`, `arguments_hash`,
  `execution_claimed_at`.
- Endpoints: `POST /api/assistant/tools/{name}/execute`, `POST /api/assistant/execute`
  (orchestrated), both unchanged in shape.

## Important functions and classes

| Name | File | Role |
|---|---|---|
| `has_permission`, `user_permissions`, `grant`, `revoke` | `assistant/security.py` | permission decisions |
| `redact_sensitive` | `assistant/security.py` | structural secret redaction |
| `ToolRegistry.execute` | `assistant/tools/registry.py` | enforcement point |
| `ToolRegistry._record` | `assistant/tools/registry.py` | central audit write (redaction applied) |
| `redact_secret_text` | `assistant/memory/extraction.py` | regex scanner for free text |

## How to run and test

```powershell
cd C:\Users\rishikesh\loq\backend
python -m pytest tests/test_assistant_tool_registry.py tests/test_assistant_tool_orchestration.py -q
```

The security-specific tests live in `tests/test_assistant_tool_registry.py`
and cover: granted → succeeds, missing → denied + audited, unknown
permission → denied, approval cannot override a missing permission, direct
(unbound) calls cannot bypass, orchestrated calls cannot bypass, nested
secrets redacted, result redaction, error redaction, original arguments
unchanged.

## Common errors and how to debug them

- **"Permission denied for tool 'X' (requires 'assistant:...')"** — the user
  id is not in `ASSISTANT_OWNER_IDS` and has no runtime grant. Fix by adding
  the id to the setting or calling `security.grant(...)`. In tests, the
  fixtures monkeypatch `security._extra_grants` or `ASSISTANT_OWNER_IDS`.
- **A newly registered tool nobody can execute** — its `permission` string
  is not in `TOOL_PERMISSIONS`. Add it there (or correct the typo).
- **Audit row still shows a secret** — check the *key name*: redaction is
  key-based, so a secret stored under a non-sensitive key name (e.g.
  `payload`) is not caught. Either rename the key or extend
  `_SENSITIVE_KEY_MARKERS`.
- **Test says `PermissionError` on revoke** — owners (via
  `ASSISTANT_OWNER_IDS`) hold permissions regardless of `revoke`, because
  owner grants are recomputed on every check.
