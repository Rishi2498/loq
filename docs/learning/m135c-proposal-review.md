# M13.5C — Memory Proposal Review and Durable Extraction

## Overview

M13.5C completes the durable memory extraction pipeline started in M13.5A
(memory extraction jobs and proposals) and M13.5B (scheduler worker for
durable job processing). It adds:

1. **Chat/job transaction atomicity** — assistant message persistence and
   memory extraction job enqueue happen in a single database transaction.
2. **Proposal review backend** — owner-scoped proposal listing, explicit
   accept/reject actions, and `PersonalMemory` creation only on explicit
   user accept.
3. **Proposal notifications** — the owning user is notified when proposals
   are available, with duplicate prevention on retries.
4. **Frontend proposal inbox** — minimal UI to review, accept, or reject
   pending memory proposals.

## Migration

### `b8762ecca1b7` — memory_extraction_jobs_and_proposals

Created by M13.5A (published on `m13-local`):

- `memory_extraction_jobs` — durable, owner-scoped extraction jobs with
  idempotency via `request_key` unique constraint on `(user_id, request_key)`.
- `memory_proposal_items` — pending proposals awaiting user review, with
  deduplication via `(job_id, content_hash)` unique constraint.

Chain: `b8762ecca1b7` → `fe3c1e7b075d` → `3c3530494907` → `None`.

Verify with:
```
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

## Scheduler Worker (`process_due_memory_extraction_jobs`)

Located in `backend/assistant/scheduler.py`. The worker:

1. **Reclaims stale running jobs** — jobs with `claimed_at` older than
   `MEMORY_EXTRACTION_STALE_CLAIM_SECONDS` (600s) are flipped back to
   `pending` so a dead worker cannot block a job forever.
2. **Claims jobs atomically** — guarded `UPDATE` with `rowcount` check,
   owner scope (`user_id`), and `attempts < max_attempts` guard.
3. **Runs extraction** — calls `MemoryExtractionService.extract()` (existing
   behavior: redaction, heuristic, deduplication, error handling preserved).
4. **Creates proposals** — via `crud.create_memory_proposal_items()` which
   dedupes by `(job_id, content_hash)` and never creates `PersonalMemory`.
5. **Marks job done** — or retries/backs off on failure (max 3 attempts),
   terminal `failed` status with `last_error`.
6. **Notifies the owner** — creates a `memory_proposals` notification when
   proposals are created (idempotent: skips if an unread one already exists).

Wired into `ReminderScheduler.tick()` alongside reminders.

## Chat/Job Transaction Atomicity

In `backend/assistant/modes/personal_mode.py`, `handle()` now:

1. Persists the assistant reply via `db.add()` (no intermediate commit).
2. Enqueues a memory extraction job via `enqueue_memory_extraction_job(commit=False)`.
3. Creates a proposal-available notification.
4. Commits once — both message persistence and job enqueue succeed or
   neither does.
5. Calls `extractor.extract()` synchronously for immediate inline proposals
   in the chat response (existing behavior preserved).

## Proposal Review Backend

### API Routes

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/assistant/memories/proposals` | List owner-scoped proposals (default `status=pending`) |
| `POST` | `/api/assistant/memories/proposals/{id}/accept` | Accept proposal, create `PersonalMemory` |
| `POST` | `/api/assistant/memories/proposals/{id}/reject` | Reject proposal, no memory created |

### Accept Flow

1. Proposal is fetched owner-scoped via `get_memory_proposal_item`.
2. Must be in `pending` status (idempotent: already-accepted returns
   existing memory; already-rejected returns 404).
3. Secret content check — proposals containing secrets are rejected.
4. `PersonalMemory` is created from the proposal content.
5. Proposal is marked `accepted` with `accepted_memory_id` and `resolved_at`.
6. All in one transaction.

### Reject Flow

1. Proposal is fetched owner-scoped.
2. Must be in `pending` status (idempotent: already-rejected returns True).
3. Proposal is marked `rejected` with `resolved_at`.
4. No `PersonalMemory` is ever created.

### CRUD Functions

- `accept_memory_proposal(db, user_id, proposal_id)` → `PersonalMemory | None`
- `reject_memory_proposal(db, user_id, proposal_id)` → `bool`
- `create_memory_proposals_notification(db, user_id)` → `Notification | None`
- `list_memory_proposal_items(db, user_id, status, limit)` (existing)

## Frontend

### `ProposalInbox.jsx` (`frontend/src/components/ProposalInbox.jsx`)

- Lists pending memory proposals with content, category, importance/confidence scores, and reason.
- Accept button: calls `POST /memories/proposals/{id}/accept`, removes proposal from list on success.
- Reject button: calls `POST /memories/proposals/{id}/reject`, removes proposal from list on success.
- Loading/error/success states per proposal.
- Refresh button to reload proposals.

Integrated into `PersonalPages.jsx` `ChatPage` alongside `MemoryList`.

### API Client (`frontend/src/services/assistant.js`)

- `listProposals(status, limit)` — `GET /memories/proposals`
- `acceptProposal(proposalId)` — `POST /memories/proposals/{id}/accept`
- `rejectProposal(proposalId)` — `POST /memories/proposals/{id}/reject`

## CI

`.github/workflows/ci.yml` runs on push/PR to `master`, `m13-local`, `m13-completion`:

- **Backend**: install Python deps, run M13 tests + regression suites, verify Alembic upgrade/downgrade cycle.
- **Frontend**: install Node deps, run lint, unit tests, and production build.

## Verification

### Backend Tests

```
cd backend
python -m pytest tests/test_memory_extraction_jobs.py tests/test_memory_project_scope.py tests/test_memory_extraction_scheduler.py tests/test_assistant_memory.py tests/test_assistant_routes.py -q
```

### Alembic Migration

```
cd backend
python -m alembic upgrade head
python -m alembic downgrade base
python -m alembic upgrade head
```

### Frontend

```
cd frontend
npm run lint
npm run test:unit
npm run build
```

## Published Branch

- `m13-local` — M13.1–M13.5A + durable extraction worker (commit `9d9bf5a`)
- `m13-completion` — M13.5C completion work (local, not yet pushed)
