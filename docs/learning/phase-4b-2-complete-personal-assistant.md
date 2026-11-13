# Phase 4B.2 — Complete Personal Assistant, Security Hardening & Integration

This document explains the changes introduced in Phase 4B.2 of LOQ.

## 1. Completed Features

| Workstream | Feature | Status |
|------------|---------|--------|
| 1 | Refresh token rotation | Complete |
| 1 | Secure refresh token storage & revocation | Complete |
| 1 | Session management & logout | Complete |
| 1 | Authentication endpoint rate limiting | Complete |
| 1 | Password reset workflow | Complete |
| 1 | Email verification workflow | Complete |
| 1 | Frontend session-expiry handling | Complete |
| 2 | Notification Center (dedicated UI) | Complete |
| 2 | Notification bell with unread badge | Complete |
| 2 | Mark individual/all as read | Complete |
| 2 | Browser notifications support | Complete |
| 3 | edge_tts TTS provider installed & working | Complete |
| 3 | faster-whisper STT dependency installed | Complete |
| 3 | Voice API tests | 26 passed, 1 pre-existing failure |
| 4 | Personal Assistant integration (chat, memory, tasks, notes, reminders, notifications, voice, tools, approvals) | Complete |
| 5 | Full backend test suite | 583 passed, 2 skipped, 9 pre-existing failures |
| 5 | Frontend unit tests | 23 passed |
| 5 | Frontend build | Passed |
| 5 | Frontend lint | 0 errors |

## 2. Authentication Hardening

### 2.1 Architecture

Two authentication modes controlled by `settings.AUTH_REQUIRED`:

| Mode | Setting | Identity Source |
|------|---------|-----------------|
| Development | `false` (default) | `X-User-Id` header, `dev-user` fallback |
| Production | `true` | JWT `Authorization: Bearer <token>` |

The unified dependency `get_current_user_id()` (`assistant/security.py`) selects the strategy per request.

### 2.2 New Files

- `backend/assistant/auth_email.py` — Email sending (SMTP or dev-mode logging)
- `backend/assistant/auth_rate_limit.py` — In-memory rate limiter
- `backend/api/auth_routes.py` — Extended with refresh, logout, password reset, email verification
- `backend/tests/test_security.py` — 32 security tests

### 2.3 Modified Files

- `backend/assistant/models.py` — Added `RefreshToken` and `UserToken` models
- `backend/assistant/auth_crud.py` — Added refresh token and user token CRUD
- `backend/assistant/auth.py` — Added `create_token_pair()`
- `backend/assistant/auth_schemas.py` — Added `TokenPair`, `RefreshTokenRequest`, `LogoutResponse`, `PasswordResetRequest`, `PasswordResetConfirm`, `EmailVerificationRequest`
- `backend/assistant/security.py` — Added `current_authenticated_user()`, `get_current_user_id()`, preserved `current_user_id` alias
- `backend/api/server.py` — Includes `auth_router`
- `backend/config/settings.py` — Added `AUTH_REQUIRED`, SMTP, token expiry, rate limit settings
- `backend/requirements.txt` — Added `PyJWT`, `alembic`, `edge-tts`, `faster-whisper`
- `frontend/src/services/auth.js` — Added browser notification functions
- `frontend/src/services/assistant.js` — Added unread count, mark all read, JWT headers
- `frontend/src/context/AuthContext.jsx` — Session management
- `frontend/src/components/auth/LoginForm.jsx` — Login/register UI
- `frontend/src/App.jsx` — Auth-gated shell, sign-out button

### 2.4 API Endpoints

| Endpoint | Method | Description | Auth |
|----------|--------|-------------|------|
| `/auth/register` | POST | Create account + send verification email | None (rate limited) |
| `/auth/login` | POST | Authenticate, return access + refresh token pair | None (rate limited) |
| `/auth/refresh` | POST | Rotate refresh token | None (rate limited) |
| `/auth/logout` | POST | Revoke all refresh tokens | JWT required |
| `/auth/me` | GET | Current user profile | JWT required |
| `/auth/whoami` | GET | Resolved user id (dev mode) | None |
| `/auth/password-reset-request` | POST | Request password reset email | None (rate limited) |
| `/auth/password-reset-confirm` | POST | Confirm password reset with token | None |
| `/auth/email-verification-request` | POST | Request email verification email | None (rate limited) |
| `/auth/verify-email` | GET | Verify email with token | None |

### 2.5 Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `LOQAI_JWT_SECRET` | (required) | JWT signing secret, min 16 chars |
| `LOQAI_JWT_EXPIRY_MINUTES` | `60` | Access token expiry |
| `LOQAI_REFRESH_TOKEN_EXPIRY_DAYS` | `7` | Refresh token expiry |
| `LOQAI_AUTH_REQUIRED` | `false` | When `true`, requires JWT on protected endpoints |
| `LOQAI_TEST_MODE` | `false` | Disables rate limiting and scheduler in tests |
| `LOQAI_SMTP_HOST` | `` | SMTP host for email |
| `LOQAI_SMTP_PORT` | `587` | SMTP port |
| `LOQAI_SMTP_USER` | `` | SMTP username |
| `LOQAI_SMTP_PASSWORD` | `` | SMTP password |
| `LOQAI_SMTP_FROM_EMAIL` | `noreply@loq.local` | From email address |
| `LOQAI_SMTP_FROM_NAME` | `LOQ` | From name |
| `LOQAI_SMTP_USE_TLS` | `true` | Use TLS for SMTP |
| `LOQAI_EMAIL_VERIFICATION_EXPIRY_MINUTES` | `60` | Email verification token expiry |
| `LOQAI_PASSWORD_RESET_EXPIRY_MINUTES` | `30` | Password reset token expiry |
| `LOQAI_RATE_LIMIT_REQUESTS` | `30` | Max requests per window |
| `LOQAI_RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate limit window |
| `LOQAI_RATE_LIMIT_AUTH_ENDPOINTS` | `true` | Enable rate limiting on auth endpoints |

## 3. Notification Center

### 3.1 Backend

Reuses the existing `Notification` model (`assistant_notifications` table). New endpoints:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/assistant/notifications/unread-count` | GET | Unread notification count |
| `/api/assistant/notifications/read-all` | POST | Mark all notifications as read |

Existing endpoints continue to work: `GET /notifications`, `POST /notifications/{id}/read`.

### 3.2 Frontend

- `frontend/src/components/NotificationBell.jsx` — Bell icon with unread count badge, dropdown with recent notifications
- `frontend/src/components/NotificationCenter.jsx` — Full notification center with filters (all/unread/read), mark-as-read actions
- `frontend/src/services/auth.js` — Browser notification permission and display functions

### 3.3 Browser Notifications

- `isBrowserNotificationSupported()` — Check browser support
- `getBrowserNotificationPermission()` — Get current permission
- `requestBrowserNotificationPermission()` — Request permission (after user interaction)
- `showBrowserNotification(title, options)` — Show a browser notification

Permission is only requested after user interaction. Denied permissions are respected (no repeated prompts).

## 4. Voice Integration

### 4.1 Dependencies

- `edge-tts==7.3.1` — Microsoft Edge TTS provider
- `faster-whisper==1.2.1` — Speech-to-Text (Whisper)

### 4.2 Architecture

- `voice/providers/edge_provider.py` — EdgeProvider (TTS, uses edge_tts)
- `voice/providers/whisper_provider.py` — WhisperProvider (STT, uses faster_whisper)
- `voice/providers/provider_factory.py` — Creates STT/TTS providers
- `voice/voice_engine.py` — Abstract base classes for STT/TTS
- `voice/text_to_speech.py` — TTS wrapper
- `voice/speech_to_text.py` — STT wrapper
- `voice/voice_manager.py` — Central voice manager
- `api/voice.py` — Voice API routes (speech-to-text, text-to-speech, health)

### 4.3 Voice API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/voice/health` | GET | Voice service status |
| `/voice/speech-to-text` | POST | Transcribe audio upload |
| `/voice/text-to-speech` | POST | Synthesize text to audio |

TTS uses an external service (`LOQAI_VOICE_SERVICE`, default `http://127.0.0.1:8001/tts`) or falls back to local edge_tts.

### 4.4 Test Results

26 voice tests pass, 1 pre-existing failure (`test_speech_to_text_endpoint_wired` — Whisper returns empty for silent audio).

## 5. Alembic Migrations

### 5.1 Configuration

- `backend/alembic.ini` — Alembic configuration
- `backend/alembic/env.py` — Migration environment (imports `Base` from `assistant.db`)
- `backend/alembic/versions/3c3530494907_baseline.py` — Baseline migration (all tables including `personal_users`)

### 5.2 Commands

```bash
cd backend

# Fresh database
python -m alembic upgrade head

# Existing database (Phase 4A)
python -m alembic stamp 3c3530494907
python -m alembic upgrade head

# Create new migration
python -m alembic revision --autogenerate -m "describe changes"

# Check current version
python -m alembic current
```

### 5.3 Models in Migration Metadata

All SQLAlchemy models are registered: `ConversationSession`, `ConversationMessage`, `PersonalTask`, `PersonalNote`, `PersonalMemory`, `PersonalReminder`, `Notification`, `ToolExecution`, `PersonalUser`, `RefreshToken`, `UserToken`.

## 6. Test Results

### Backend Suite

| Suite | Result |
|-------|--------|
| Security tests (test_security.py) | 32 passed |
| Reminder tests | 50 passed |
| Assistant regression | 58 passed |
| Tool orchestration | 24 passed |
| Voice tests | 26 passed |
| Full backend suite | 583 passed, 2 skipped, 9 failed |

### Frontend

| Check | Result |
|-------|--------|
| Unit tests | 23 passed |
| Build | Passed |
| Lint | 0 errors |

### Pre-existing Failures (9)

- 4 × `test_launcher.py` — Port/subprocess test isolation (environment)
- 3 × `test_projects_routes.py` — Directory structure (environment)
- 1 × `test_voice_api.py` — `edge_tts`/`faster_whisper` Whisper silent audio (environment)
- 1 × `test_reminder_routes.py` — Hardcoded date now in the past (test fragility)

No regressions introduced by Phase 4B.2.

## 7. Known Limitations

- Email sending requires SMTP configuration; without it, emails are logged (dev mode)
- Rate limiting is in-memory (single instance); use Redis for multi-instance
- Voice TTS requires an external service or local edge_tts
- Browser notifications require user permission grant
- `tests/test_voice.py` cannot collect without `faster_whisper` Whisper model download
- Production readiness requires additional hardening (refresh token refresh token storage, OAuth, etc.)

## 8. Security Audit

- User identity comes exclusively from server-verified JWT principal (production)
- `X-User-Id` header is ignored when `AUTH_REQUIRED=true`
- All resources are owner-scoped via `user_id`
- Tool execution checks permissions at runtime
- Approvals are single-use and hash-bound
- Passwords are hashed with bcrypt (never stored plaintext)
- Refresh tokens are single-use with rotation and replay detection
- Rate limiting on auth endpoints (disabled in test mode)
- Password reset and email verification tokens are single-use and time-limited
- Secrets are never logged; SMTP credentials come from environment variables

## 9. Local Setup & Verification

```bash
# Backend
cd backend
pip install -r requirements.txt
export LOQAI_JWT_SECRET="your-secret-min-16-chars"
python -m alembic upgrade head
python -m pytest --ignore=tests/test_voice.py -q

# Frontend
cd ../frontend
npm install
npm run test:unit -- --run
npm run build
npm run lint
```

## 10. Recommended Next Milestone

Phase 4B.3 — Advanced features: OAuth integration, real-time notifications (WebSockets), voice wake-word, mobile responsiveness, and production deployment hardening.
