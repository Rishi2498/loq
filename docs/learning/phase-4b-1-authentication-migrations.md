# Phase 4B.1 — Production Authentication & Database Migration Foundation

This document explains the authentication and database migration changes
introduced in Phase 4B.1 of LOQ.

## 1. Existing versus new authentication architecture

### Before (development-only)
The personal assistant used a single development identity boundary:
`assistant/security.current_user_id()` read the `X-User-Id` request
header (trusted client-provided identity) and fell back to a fixed
`dev-user` identity when the header was absent. The user id was never
read from request bodies. This was documented as a development boundary
to be replaced in Phase 7.

### After (production-ready)
Two authentication modes are supported, controlled by
`settings.AUTH_REQUIRED`:

| Mode | `AUTH_REQUIRED` | Identity source | `X-User-Id` header |
|------|----------------|-----------------|--------------------|
| Development | `false` (default) | `X-User-Id` header, `dev-user` fallback | Trusted |
| Production | `true` | JWT `Authorization: Bearer <token>` | Ignored |

The unified dependency `get_current_user_id()` selects the strategy at
request time. When `AUTH_REQUIRED=true`, requests without a valid JWT
receive `401 Unauthorized`.

## 2. Registration and login flow

Endpoints are mounted under `/auth` in `backend/api/auth_routes.py`:

* `POST /auth/register` — creates a new user. Validates unique email and
  username, hashes the password with bcrypt, returns the public user
  representation (no password hash).
* `POST /auth/login` — validates username/password against the stored
  bcrypt hash. On success, returns a signed JWT access token with
  expiration.
* `GET /auth/me` — returns the profile of the currently authenticated
  user (requires a valid JWT).
* `GET /auth/whoami` — returns the resolved user id (development mode
  only; 401 in production).

Registration request schema (`assistant/auth_schemas.py`):
```python
class UserRegister(BaseModel):
    email: str        # min 3, max 254
    username: str     # min 3, max 64
    password: str     # min 8, max 128
```

## 3. JWT validation

Implemented in `assistant/auth.py`:

* `create_access_token(subject, expires_delta)` — signs a JWT with HS256
  using `LOQAI_JWT_SECRET` from the environment. Includes `sub` (user id),
  `iat` (issued at), `exp` (expiration), and `type` claims.
* `decode_access_token(token)` — validates signature, expiration, and
  required claims. Returns `None` for malformed, expired, or
  incorrectly signed tokens.
* `hash_password(password)` / `verify_password(plain, hashed)` — bcrypt
  password hashing and verification.

The JWT secret is required via the `LOQAI_JWT_SECRET` environment
variable (minimum 16 characters). The application fails loudly at
startup if the secret is missing or too short when `AUTH_REQUIRED=true`.

Token expiry defaults to 60 minutes, configurable via
`LOQAI_JWT_EXPIRY_MINUTES`.

## 4. Authenticated user dependency

`assistant/security.get_current_user_id()` is the single dependency used
by all owner-scoped routes. It:

1. Checks `settings.AUTH_REQUIRED`.
2. If true: extracts the bearer token from `Authorization: Bearer <jwt>`,
   validates it via `auth.decode_access_token()`, verifies the user
   exists and is active in the database, returns the `sub` claim.
3. If false (dev): reads the `X-User-Id` header, falls back to
   `dev-user`.

The deprecated `current_user_id` alias points to `get_current_user_id`
for backward compatibility with existing imports.

## 5. User isolation

Every personal assistant resource is owner-scoped via `user_id`:

| Resource | Table | Owner-scoped query |
|----------|-------|-------------------|
| Tasks | `personal_tasks` | `WHERE user_id = ? AND id = ?` |
| Notes | `personal_notes` | `WHERE user_id = ? AND id = ?` |
| Memories | `personal_memories` | `WHERE user_id = ? AND id = ? AND is_deleted = 0` |
| Reminders | `personal_reminders` | `WHERE user_id = ? AND id = ?` |
| Notifications | `assistant_notifications` | `WHERE user_id = ? AND id = ?` |
| Conversations | `conversation_sessions` | `WHERE user_id = ? AND id = ?` |
| Tool executions | `tool_executions` | `WHERE user_id = ? AND id = ?` |

All CRUD functions in `assistant/crud.py` filter by `user_id`. Tool
execution in `assistant/tools/registry.py` checks permissions per user
and records audit entries with the authenticated `user_id`.

## 6. Tool execution authentication

Tool execution (`assistant/tools/registry.py` → `execute()`) receives
`user_id` from the authenticated dependency (not from the request body).
Permission checks happen at execution time:

1. Runtime permission enforcement: `has_permission(user_id, tool.permission)`
2. Input validation against Pydantic schemas
3. Approval gating for write tools
4. Single-use approval claim (atomic UPDATE)
5. Tool execution with server-side `user_id`
6. Audit recording with redacted inputs/results

Planner output and approvals can never add permissions or bypass the
registry.

## 7. Alembic architecture

### Configuration
* `backend/alembic.ini` — Alembic configuration, SQLAlchemy URL points
  to the assistant SQLite database.
* `backend/alembic/env.py` — imports `Base` from `assistant.db` and all
  models from `assistant.models`, sets `target_metadata = Base.metadata`.
* `backend/alembic/versions/` — migration scripts.

### Baseline migration
`backend/alembic/versions/3c3530494907_baseline.py` creates all tables:
`conversation_sessions`, `conversation_messages`, `personal_tasks`,
`personal_notes`, `personal_memories`, `personal_reminders`,
`assistant_notifications`, `tool_executions`, and `personal_users`
(new for Phase 4B.1).

### Database layer changes (`assistant/db.py`)
* `get_engine()` no longer calls `Base.metadata.create_all()` — schema
  is managed by Alembic in production.
* `init_db()` still calls `create_all()` for development/test use.
* Startup in `api/server.py` calls `init_db()` for dev compatibility.

## 8. Existing database upgrade

For an existing Phase 4A database:

```bash
# From the backend directory
cd backend

# Mark the existing database as already at the baseline version
# (does not run any DDL, preserves all existing data)
python -m alembic stamp 3c3530494907

# Future migrations will apply on top of the baseline
python -m alembic upgrade head
```

## 9. Fresh database setup

For a new database:

```bash
# From the backend directory
cd backend

# Create all tables from the baseline migration
python -m alembic upgrade head
```

This creates all tables including `personal_users` for authentication.

## 10. Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `LOQAI_JWT_SECRET` | (required) | JWT signing secret, min 16 chars |
| `LOQAI_JWT_EXPIRY_MINUTES` | `60` | Access token expiry in minutes |
| `LOQAI_AUTH_REQUIRED` | `false` | When `true`, requires JWT on protected endpoints |
| `LOQAI_TEST_MODE` | `false` | Skips scheduler in tests |

Set `LOQAI_JWT_SECRET` in `backend/.env` or the environment before
running with `AUTH_REQUIRED=true`.

## 11. Testing and troubleshooting

### Run security tests
```bash
cd backend
python -m pytest tests/test_security.py -q
```

### Run full backend suite
```bash
cd backend
python -m pytest --ignore=tests/test_voice.py -q
```

### Verify Alembic migration
```bash
cd backend
# Check current migration version
python -m alembic current

# Create a migration from model changes
python -m alembic revision --autogenerate -m "describe changes"

# Apply migrations
python -m alembic upgrade head

# Roll back one migration
python -m alembic downgrade -1
```

### Common issues
* **401 Unauthorized**: Ensure `LOQAI_JWT_SECRET` is set and the token
  is valid and not expired.
* **Missing tables**: Run `python -m alembic upgrade head` to create
  the schema, or `init_db()` for development.
* **Token validation fails**: Verify `LOQAI_JWT_SECRET` matches the
  secret used to sign the token.

### Test results (actual)
* Security tests: 20 passed
* Reminder tests: 50 passed
* Assistant regression tests: 58 passed
* Tool orchestration: 24 passed
* Full backend suite: 571 passed, 2 skipped, 9 failed
  (8 pre-existing: 4 launcher, 3 projects_routes, 1 voice_api;
   1 time-sensitive: hardcoded date now in the past)
* Frontend unit tests: 23 passed
* Frontend build: passed
* Frontend lint: 0 errors

## 12. Known limitations

* `tests/test_voice.py` cannot collect in this environment because
  `edge_tts` is not installed (pre-existing dependency gap).
* `test_create_reminder_naive_time_uses_default_timezone` uses a
  hardcoded date that is now in the past (pre-existing test fragility).
* Frontend authentication UI is minimal (login/register form only);
  no password reset, email verification, or session management UI.
* Development mode (`AUTH_REQUIRED=false`) still trusts `X-User-Id`.
  Never enable this in production.
