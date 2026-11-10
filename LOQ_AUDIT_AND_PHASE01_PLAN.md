# LOQ Repository Audit & Phase 0 / Phase 1 Implementation Plan

**Repository:** `C:\Users\rishikesh\loq` (cloned from https://github.com/Rishi2498/loq, branch `master`, commit `ef3ebdb`)
**Audited:** 2026-11-10 | **Baseline tests:** 14 passed, 1 failed (pre-existing environment gap)

---

## 1. Executive summary

LOQ is a single Python + FastAPI + React/Vite personal AI / autonomous software-engineering platform. It is **not** two applications; it is one codebase to evolve into dual mode (Developer Mode + Personal Assistant Mode).

Preserved: FastAPI app, central `LLMService` (Ollama), all existing developer agents, ChromaDB project memory, voice (XTTS), SSE streaming, project registry, workspace/repo indexing.

Added (Phase 0/1): assistant orchestration layer, developer-vs-personal intent detection, typed tool registry, personal task/note CRUD, persistent conversation sessions, SQLite personal memory (separate from ChromaDB project memory), React assistant UI, `.gitignore`/CORS/baseline hardening.

Not touched: existing developer-agent modules, `/api/generate*`, `/api/projects*`, voice routes, models, prompts.

---

## 2. Repository layout (source only; excludes 29k tracked node_modules/venvs/zip artifacts)

```
backend/
  main.py                  -> re-exports api.server:app  (canonical app)
  api.py                   -> legacy LoqAIBackend wrapper (unused by server)
  docker-compose.yml
  requirements.txt         fastapi, ollama, chromadb, langgraph, playwright,
                           requests-oauthlib, sqlalchemy, bcrypt, pytest, ruff
  .env                     (TRACKED in git - credentials risk, see Phase 0)
  pytest.ini               testpaths=tests, pythonpath=., timeout=300
  api/
    server.py              FastAPI app, CORS allow_origins=["*"], lifespan,
                           /, /health, mounts router + voice_router (/voice)
    routes.py              /api/generate, /api/generate-stream, /api/projects*,
                           /api/metrics, /api/events, /api/status,
                           /api/review, /api/fix, /api/run.
                           Intent split via FastIntentClassifier (CHAT short-circuits
                           the CollaborationEngine).
    schemas.py             pydantic GenerateRequest/Response, etc.
    voice.py               /voice/speech-to-text (WhisperProvider),
                           /voice/text-to-speech (proxies to XTTS :8001)
    middleware.py          RequestLoggingMiddleware
    exceptions.py          APIException + JSON handlers
    dependencies.py        singleton ExecutionController + CollaborationEngine
    app.py                 re-export of api.server.app
  agents/                  planner, coder, executor, fixer, tester, reviewer,
                           validator, scaffold, docker_repair, git_recovery,
                           installer, memory_aware, workspace (+base_agent)
  services/                72 modules incl. llm_service.py (central Ollama client),
                           chroma_vector_store.py, vector_memory.py,
                           memory_retriever.py, semantic_search.py,
                           file_service.py, file_summarizer.py,
                           command_runner.py, service_container.py (singleton),
                           context_builder.py, repository_indexer.py
  routing/                 Intent (enum), IntentClassifier, FastIntentClassifier,
                           IntentRouter  (intents: CHAT, CODING, REVIEW,
                           EXECUTION, VOICE, DOCUMENTATION, REPOSITORY,
                           ARCHITECTURE, UNKNOWN)
  collaboration/           CollaborationEngine, AgentPipeline, ExecutionController,
                           StateManager, WorkflowRouter, task_scheduler
  graphs/                  planner_graph.py  (LangGraph - langgraph NOT installed in env)
  automation/              automation_engine, task_executor, task_registry,
                           safety_manager, confirmation_manager
  config/                  settings.py  (pydantic-settings, anchors paths to backend/)
  models/                  AgentState, Task, ProjectContext, ExecutionPlan,
                           ExecutionReport, RetryInfo, etc.
  utils/                   logger.py, json_utils.py, output_cleaner.py
  tests/                   64 test files + conftest.py (isolated tmp workspace,
                           redirects WORKSPACE + CHROMA_DIR, LOQAI_TEST_MODE=true)
  voice/                   audio_player, conversation_manager, text_to_speech,
                           speech_to_text, interruption_manager, voice_engine,
                           providers/ (whisper_provider imports faster_whisper - MISSING)
  logs/                    server_stdout.log, server_stderr.log (TRACKED)
  .loq/                    chroma vector DB (TRACKED)
  .loqai_cache.json        (TRACKED)
  output.wav, test.mp3     (TRACKED)
  workspace/               generated projects (TRACKED)
  debug_router*.py, test_output.txt, test_result.txt, test_debug_router.py
frontend/                  React 19 + Vite + axios + zustand + lucide + monaco
  src/
    services/  api.js (BACKEND_URL), generate.js, project.js, voice.js
    hooks/     useChat.js (POST /api/generate-stream SSE), useAgentRun.js,
               useVoice.js, useRecentProjects.js, useBackendStatus.js
    context/   ChatContext, ProjectContext, VoiceContext
    components/ Chat, Agents, Dashboard, Voice, Workspace, Project,
                Sidebar, layout, Input/composer, console
  vite.config.js           proxies /api, /voice, /health -> http://127.0.0.1:8000
  package.json             scripts: dev, build, lint (oxlint), test (voice/sse/layout)
voice_service/             XTTS TTS on port 8001 (app.py: /readyz, /tts)
launcher/                  loqai_launcher.py  (Ollama -> XTTS -> backend -> frontend -> browser)
logs/                      server_stdout.log, server_stderr.log
```

---

## 3. Architecture findings (what exists and is reusable)

| Concern | Existing implementation | Reusable for Phase 0/1 |
|---|---|---|
| Central LLM | `services.llm_service.LLMService` (Ollama client, generate/generate_stream, per-model methods) | **Yes** - reused by assistant |
| Intent detection (dev) | `routing.intents.Intent` + `FastIntentClassifier` + `IntentRouter` | **Yes** - extended, not replaced |
| Conversation shortcut | `routes.py` CHAT branch short-circuits engine, calls `services.llm.generate` directly | **Yes** - model for personal chat |
| Streaming | SSE `/api/generate-stream`, `lib/sse.js` frontend | **Yes** - reused for assistant chat |
| Voice | `api/voice.py` STT/TTS routes + XTTS service :8001 + frontend `useVoice` | **Yes** - reused |
| Project memory | ChromaDB (`chroma_vector_store`, `vector_memory`, `semantic_search`) | **Yes** - stays developer/project only |
| Sessions | none persistent (AgentState is in-memory per request) | **No** - added in Phase 1 |
| Personal memory | none | **No** - added in Phase 1 (SQLite) |
| Tool registry | none | **No** - added in Phase 1 |
| Tasks/notes | none (agent-internal `models.Task` is plan-internal, not user CRUD) | **No** - added in Phase 1 |
| Auth | none | Phase 7 |
| CORS | `allow_origins=["*"]` | Phase 0 restrict |
| `.gitignore` | only `venv/`, `vvenv/` | Phase 0 expand |

### Duplicate / divergent code
- Two intent classifiers: `routing.intent_classifier.IntentClassifier` and `routing.fast_intent_classifier.FastIntentClassifier` (slightly different pattern lists). `routes.py` uses `FastIntentClassifier`; `IntentRouter` uses `IntentClassifier`. Keep both but route assistant through one canonical classifier.
- `main.py` / `api.py` / `api/app.py` / `api/server.py` all re-export the same app (already consolidated, good).
- `models.task.Task` is an agent plan task, not a user personal task. Do not reuse; add `assistant` domain models.

### Environment gaps (pre-existing, NOT introduced by this plan)
- `langgraph` in requirements but not installed (`graphs/planner_graph.py` imports it).
- `playwright` in requirements but not installed.
- `faster_whisper` missing -> `voice/providers/whisper_provider.py` STT fails (baseline failure).
- `pytest-timeout` in requirements but not installed (pytest.ini `timeout` unknown-option warnings).

---

## 4. Baseline test results (before any change)

Run: `pytest tests/test_chat_route.py tests/test_voice_api.py tests/test_memory.py -q`

Result: **14 passed, 1 failed**.
- Failed: `test_voice_api.py::test_speech_to_text_endpoint_wired` — `ModuleNotFoundError: faster_whisper`. Pre-existing environment gap; unrelated to this plan. STT route is wired correctly; provider dependency is absent from the environment.
- All chat-route tests pass (CHAT intent short-circuits engine, no workspace allocated).
- `pytest.ini` references `timeout`/`timeout_method` but `pytest-timeout` is not installed (warning only).

No changes were made to establish this baseline.

---

## 5. Security / git hygiene findings (Phase 0 scope)

- `backend/.env` is **tracked** in git and contains model/host config (no API keys today, but must be excluded before any secrets are added).
- Tracking: `chroma.sqlite3`, `__pycache__`/*.pyc, `logs/*.log`, `server_stderr.log`, `server_stdout.log`, `output.wav`, `test.mp3`, `workspace/`, `.loq/`, `.loqai_cache.json`, `*.zip`, `package-lock.json`, `node_modules`.
- CORS `allow_origins=["*"]` (unrestricted).
- No authentication, no OAuth token storage, no approval ledger.
- Debug scripts and logs committed in `backend/`.

---

## 6. Phase 0: Repository audit & stabilisation (no feature work)

Goal: clean git hygiene, stable config, restricted CORS, baseline locked. Do not rewrite any agent or route.

### Phase 0 file changes

| File | Action |
|---|---|
| `backend/.gitignore` | Replace 2-line file with comprehensive ignore: `venv/`, `vvenv/`, `__pycache__/`, `*.pyc`, `*.pyo`, `.env`, `backend/.loq/`, `backend/.loqai_cache.json`, `backend/chroma_db/`, `backend/memory/chroma_db/`, `backend/logs/`, `backend/*.log`, `backend/server_stdout.log`, `backend/server_stderr.log`, `backend/output.wav`, `backend/test.mp3`, `backend/workspace/`, `backend/*.zip`, `backend/package-lock.json`, `frontend/node_modules/`, `frontend/dist/`, `voice_service/__pycache__/`, `voice_service/output/`, `voice_service/*.log`, `*.DS_Store` |
| `backend/.env` | Keep values, **remove from git** (add to .gitignore). Provide `backend/.env.example` with placeholder keys and no secrets. Never print/copy secret values. |
| `backend/api/server.py` | Restrict CORS: `allow_origins` from `settings.ALLOWED_ORIGINS` (default `["http://127.0.0.1:5173","http://localhost:5173"]`), `allow_methods`/`allow_headers` narrowed. |
| `backend/config/settings.py` | Add `ALLOWED_ORIGINS: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]`, `ASSISTANT_DB_PATH = "memory/assistant.sqlite"`, `PERSONAL_MEMORY_ENABLED = True`. |
| `backend/tests/` | Add `tests/conftest.py` already exists (isolated workspace). Add note that STT failure is pre-existing (`faster_whisper`). |
| `requirements.txt` | No change (do not add deps in Phase 0). Document missing `faster_whisper`, `langgraph`, `playwright`, `pytest-timeout` as environment gaps. |
| `backend/debug_router*.py`, `test_output.txt`, `test_result.txt`, `logs/*.log` | Leave in place (audit only); optionally move to an `attic/` — **no deletion without user approval**. |

### Phase 0 verification
- `git status` shows `.env`, logs, caches, dbs no longer tracked.
- `pytest tests/test_chat_route.py tests/test_voice_api.py tests/test_memory.py` still 14 pass / 1 pre-existing fail.
- `uvicorn api.server:app` imports cleanly; `/health` returns healthy.

---

## 7. Phase 1: Personal assistant foundation

Goal: add personal chat, task CRUD, note CRUD, persistent conversation sessions, reuse `LLMService`, add React assistant UI while preserving Developer Mode entirely. No external integrations (Gmail/Calendar/Telegram) yet — those are Phase 4 stubs only.

### Design rules
- One FastAPI app (no second application). Assistant routes live under `/api/assistant/*`; developer routes under `/api/*` unchanged.
- Central `LLMService` reused via `services.service_container.get_services().llm`.
- Intent detection: existing `FastIntentClassifier` decides developer vs chat; a new assistant-level router classifies personal vs developer domain.
- Personal data in SQLite (`sqlalchemy` already installed), file `backend/memory/assistant.sqlite`, separate from ChromaDB project memory. No cross-access.
- Tools: typed, pydantic input schemas, execution records, approval gate for external/irreversible ops. No unrestricted model-generated shell commands.
- All new code in `backend/assistant/` and `backend/integrations/` stubs.

### Phase 1 new modules (backend)

```
backend/assistant/
  __init__.py
  orchestrator.py        AssistantOrchestrator: route user input -> developer or personal path
  intent_router.py       AssistantIntent: PERSONAL_CHAT, PERSONAL_TASK, PERSONAL_NOTE,
                         PERSONAL_FILE, DEVELOPER, UNKNOWN; classify() reuses
                         routing.FastIntentClassifier for developer signals
  conversation.py        ConversationSession CRUD (SQLite): create, list, get, append message, history
  context_builder.py     build assistant context from session + personal memory (read-only)
  modes/
    __init__.py
    developer_mode.py    delegate to existing CollaborationEngine / /api/generate-stream path
    personal_mode.py     PersonalMode: LLM conversation with session history + personal memory
  tools/
    __init__.py
    registry.py          ToolRegistry: register(name, input_schema, func, requires_approval),
                         execute(name, args, user_id) -> ToolResult with execution record
    task_tools.py        task_create, task_list, task_get, task_update, task_delete
    note_tools.py        note_create, note_list, note_get, note_update, note_delete
    file_tools.py        file_search (read-only, authorised paths only), file_summarise
    email_tools.py       STUB (Phase 4): gmail_send draft only, requires approval, raises NotImplementedError
    calendar_tools.py    STUB (Phase 4): calendar list/create, requires approval, raises NotImplementedError
    browser_tools.py     STUB (Phase 5/6): read-only search, raises NotImplementedError until Playwright available
  memory/
    __init__.py
    personal_memory.py   SQLite-backed personal memory store (facts/preferences), user-scoped
backend/integrations/
  __init__.py
  telegram/              __init__.py + STUB bot with sender allowlisting (Phase 4)
  gmail/                 __init__.py + STUB OAuth client (Phase 4)
  google_calendar/       __init__.py + STUB OAuth client (Phase 4)
  whatsapp/              __init__.py (future)
  telephony/             __init__.py (future)
backend/models/
  personal_task.py       Pydantic: PersonalTask (id, user_id, title, description, due, status, created_at)
  personal_note.py       Pydantic: PersonalNote (id, user_id, title, content, created_at, updated_at)
  conversation_session.py Pydantic: ConversationSession, ConversationMessage
  assistant_tool.py      Pydantic: ToolCall, ToolResult, ApprovalRecord
backend/api/
  assistant_routes.py    router /api/assistant:
                           POST /chat            (personal conversation, SSE)
                           POST /sessions        (create session)
                           GET  /sessions        (list sessions)
                           GET  /sessions/{id}   (get session + messages)
                           DELETE /sessions/{id}
                           POST  /tasks          (create task)
                           GET  /tasks           (list tasks)
                           GET  /tasks/{id}
                           PATCH /tasks/{id}
                           DELETE /tasks/{id}
                           POST  /notes          (create note)
                           GET  /notes           (list notes)
                           GET  /notes/{id}
                           PATCH /notes/{id}
                           DELETE /notes/{id}
                           POST  /tools/{name}/execute  (typed tool execution + approval)
                           GET  /tools           (list registered tools)
                           GET  /health          (assistant service health)
  schemas.py             add assistant pydantic schemas (ChatRequest, TaskRequest, NoteRequest, etc.)
backend/api/server.py    mount assistant_router under /api/assistant (Phase 1)
```

### Phase 1 models detail

`personal_task.py`:
```python
class PersonalTask(BaseModel):
    id: str
    user_id: str
    title: str
    description: str = ""
    due_at: Optional[datetime] = None
    status: str = "pending"   # pending | in_progress | done | cancelled
    created_at: datetime
    updated_at: datetime
```

`personal_note.py`:
```python
class PersonalNote(BaseModel):
    id: str
    user_id: str
    title: str
    content: str
    created_at: datetime
    updated_at: datetime
```

`conversation_session.py`:
```python
class ConversationMessage(BaseModel):
    role: str   # user | assistant | system
    content: str
    created_at: datetime
```

### Phase 1 tool registry contract

Each tool: `name`, `input_schema` (pydantic BaseModel), `description`, `requires_approval: bool`, `func(user_id, **kwargs) -> dict`. Registry.execute validates args against schema, checks permission, returns `ToolResult` {ok, result, approval_required, approval_id, executed_at}. All executions recorded (append-only log in SQLite). **No shell/exec tools ever registered.**

### Phase 1 frontend changes

```
frontend/src/
  services/  assistant.js   (axios: /api/assistant/* chat, tasks, notes, tools)
  hooks/     useAssistantChat.js  (SSE to /api/assistant/chat, mirrors useChat)
             useAssistantTasks.js
             useAssistantNotes.js
  components/
    ModeToggle.jsx          (Developer | Personal assistant) persisted in localStorage/context
    AssistantChat.jsx       (chat window, reuses ChatMessage/TypingIndicator)
    TaskList.jsx, TaskForm.jsx
    NoteList.jsx, NoteForm.jsx
  context/  AssistantContext.jsx  (mode, user_id, current session)
  lib/      assistant_sse.js
```

`App.jsx`: add mode toggle; in Personal mode render AssistantChat + TaskList + NoteList instead of (or alongside) the developer pipeline. Developer mode keeps `useAgentRun` + `/api/generate-stream` unchanged.

### Phase 1 tests (all new, mock external services)

```
tests/test_assistant_orchestrator.py    route personal vs developer (mock LLM, mock engine)
tests/test_assistant_conversation.py    session CRUD (SQLite in tmp dir)
tests/test_assistant_tasks.py           task CRUD endpoints
tests/test_assistant_notes.py           note CRUD endpoints
tests/test_assistant_tool_registry.py   typed schema validation, approval gate, no shell
tests/test_assistant_memory_isolation.py cross-user isolation (personal vs project memory)
tests/test_assistant_routes.py          FastAPI TestClient for /api/assistant/*
tests/test_assistant_regression.py      existing /api/generate-stream chat still skips engine
```

Run: existing suite + new assistant tests; must remain 14+ pass with no new failures. Voice baseline (1 pre-existing fail) unchanged.

### Phase 1 verification checklist
- [ ] `POST /api/assistant/chat` returns a conversational reply (LLMService), no workspace allocated, no CollaborationEngine invoked.
- [ ] `POST /api/assistant/sessions` + `GET /api/assistant/sessions` persist + list sessions in SQLite.
- [ ] Task CRUD + Note CRUD return 200/201/404 correctly; user_id scoping enforced.
- [ ] Tool registry rejects unknown tool, validates schema, flags `requires_approval`, records execution; no shell tool registered.
- [ ] Developer mode: `POST /api/generate-stream` with "hi" still skips engine (regression test passes).
- [ ] Frontend: `npm run build` and `npm run lint` pass in `frontend/`.
- [ ] No secret values in logs; `.env` not tracked.

---

## 8. Remaining work (Phases 2-7, out of scope for this deliverable)

- Phase 2: personal memory search/inspect/delete, retention rules, cross-user isolation tests.
- Phase 3: typed tools (task/note/file-search) wired into orchestrator, approval UI, execution records.
- Phase 4: Telegram (sender allowlisting), Gmail OAuth read-only + drafts (approval), Calendar read + create (approval), secure token storage + refresh.
- Phase 5: voice integration with orchestrator, playback controls, interruption; recorded messages first.
- Phase 6: scheduled reminders (APScheduler already installed), n8n webhooks, daily briefings, execution/failure log.
- Phase 7: auth, OAuth scopes, restricted CORS, user permissions, audit logging, rate limits, DB migrations (SQLite dev / PostgreSQL compat), automated tests, docs.

---

## 9. How to run baseline / Phase 1 tests

```powershell
# from backend/
python -m pytest tests/test_chat_route.py tests/test_voice_api.py tests/test_memory.py -q
# full suite (excludes test_voice.py: pre-existing edge_tts import error)
python -m pytest tests/ -q --ignore=tests/test_voice.py
# assistant tests only
python -m pytest tests/test_assistant_*.py -q
# frontend
cd ../frontend && npm run build && npm run lint
```

---

## 10. Implementation results (actual)

### 10.1 Git commits

- `904f45e` Phase 0: repository audit and stabilisation
- `9e25aa7` Phase 1: Personal Assistant Mode (chat, tasks, notes, tools)
- `da77fb7` Phase 2A: Personal Long-Term Memory
- `3f6a2c1` Phase 2B: Intelligent Tool Orchestration

### 10.2 Files changed / added

**Backend (new):**
- `backend/assistant/__init__.py`
- `backend/assistant/db.py` — SQLAlchemy engine/session, SQLite at `backend/memory/assistant.sqlite`
- `backend/assistant/models.py` — `ConversationSession`, `ConversationMessage`, `PersonalTask`, `PersonalNote`, `ToolExecution`, `PersonalMemory`
- `backend/assistant/schemas.py` — Pydantic API schemas
- `backend/assistant/security.py` — Dev identity boundary (`X-User-Id` header → `dev-user` default; never from body)
- `backend/assistant/conversation.py` — session + message CRUD (user-scoped)
- `backend/assistant/crud.py` — task + note + memory CRUD (user-scoped)
- `backend/assistant/orchestrator.py` — `AssistantOrchestrator` (personal vs developer routing + tool planning)
- `backend/assistant/intent_router.py` — `AssistantIntentRouter` (reuses `FastIntentClassifier`)
- `backend/assistant/modes/__init__.py`
- `backend/assistant/modes/personal_mode.py` — LLMService conversation + memory retrieval/extraction, never CollaborationEngine
- `backend/assistant/modes/developer_mode.py` — delegates to existing `ExecutionController`
- `backend/assistant/memory/__init__.py` — memory package exports
- `backend/assistant/memory/extraction.py` — LLM-based memory extraction (secret filtering, dedup, scoring)
- `backend/assistant/memory/retrieval.py` — DB-backed memory retrieval (owner-scoped, relevance-limited)
- `backend/assistant/tools/__init__.py` — registers all built-in tools
- `backend/assistant/tools/registry.py` — `ToolRegistry` (typed schemas, approval gating, execution audit)
- `backend/assistant/tools/task_tools.py` — task create/list/get/update/delete
- `backend/assistant/tools/note_tools.py` — note create/list/get/update/delete
- `backend/assistant/tools/stubs.py` — gmail/calendar/browser/file stubs (future phases)
- `backend/assistant/planning.py` — `ToolPlanningService`, `ToolPlan`, `ToolPlanStep` (LLM-based tool planning)
- `backend/assistant/execution.py` — `ToolExecutionService` (sequential execution, dependency handling, approval gating)

**Backend (modified):**
- `backend/api/server.py` — restricted CORS (`ALLOWED_ORIGINS`), mounted assistant router, init assistant tables in lifespan
- `backend/api/assistant_routes.py` (new) — `/api/assistant/*` routes including planning, execution, approvals, memories
- `backend/config/settings.py` — added `ALLOWED_ORIGINS`, `ASSISTANT_DB_PATH`

**Backend (new tests):**
- `backend/tests/test_assistant_conversation.py`
- `backend/tests/test_assistant_tasks_notes.py`
- `backend/tests/test_assistant_tool_registry.py`
- `backend/tests/test_assistant_orchestrator.py`
- `backend/tests/test_assistant_routes.py`
- `backend/tests/test_assistant_memory.py`
- `backend/tests/test_assistant_tool_orchestration.py`

**Git hygiene (Phase 0):**
- `backend/.gitignore` — expanded (caches, dbs, logs, audio, zips, node_modules, `.env`)
- `backend/.env` — untracked (kept locally)
- `backend/.env.example` — added with placeholders
- Removed ~725 tracked generated/cache files from git (kept locally)

**Frontend (new):**
- `frontend/src/services/assistant.js`
- `frontend/src/context/AssistantContext.jsx`
- `frontend/src/components/ModeToggle.jsx`
- `frontend/src/components/AssistantChat.jsx`
- `frontend/src/components/TaskList.jsx`
- `frontend/src/components/NoteList.jsx`

**Frontend (modified):**
- `frontend/src/main.jsx` — added `AssistantProvider`
- `frontend/src/App.jsx` — mode toggle + conditional developer/personal UI
- `frontend/src/styles/components.css` — assistant component styles

### 10.3 APIs implemented (`/api/assistant*`)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/assistant/health` | Assistant service health |
| POST | `/api/assistant/chat` | Personal conversation (LLMService + session history) |
| POST | `/api/assistant/sessions` | Create conversation session |
| GET | `/api/assistant/sessions` | List sessions (owner-scoped) |
| GET | `/api/assistant/sessions/{id}` | Get one session (owner-scoped) |
| DELETE | `/api/assistant/sessions/{id}` | Delete session (owner-scoped) |
| GET | `/api/assistant/sessions/{id}/messages` | List messages |
| POST | `/api/assistant/sessions/{id}/messages` | Add a message |
| POST | `/api/assistant/tasks` | Create task |
| GET | `/api/assistant/tasks` | List tasks (owner-scoped, optional status filter) |
| GET | `/api/assistant/tasks/{id}` | Get task (owner-scoped) |
| PATCH | `/api/assistant/tasks/{id}` | Update task (owner-scoped) |
| DELETE | `/api/assistant/tasks/{id}` | Delete task (owner-scoped) |
| POST | `/api/assistant/notes` | Create note |
| GET | `/api/assistant/notes` | List notes (owner-scoped) |
| GET | `/api/assistant/notes/{id}` | Get note (owner-scoped) |
| PATCH | `/api/assistant/notes/{id}` | Update note (owner-scoped) |
| DELETE | `/api/assistant/notes/{id}` | Delete note (owner-scoped) |
| GET | `/api/assistant/tools` | List registered typed tools |
| POST | `/api/assistant/tools/{name}/execute` | Execute typed tool (schema validation + approval gate) |
| POST | `/api/assistant/tools/{name}/approve` | Approve a pending tool execution |

**Tool planning & execution (`/api/assistant*`, Phase 2B):**

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/assistant/plan` | Plan tool execution for a user message (LLM-based, no execution) |
| POST | `/api/assistant/execute` | Plan and execute tools (read-only auto-executed, write requires approval) |
| GET | `/api/assistant/executions` | Tool execution history (owner-scoped) |
| GET | `/api/assistant/approvals/pending` | Pending tool approvals (owner-scoped) |
| POST | `/api/assistant/approvals/{id}/approve` | Approve a pending tool execution |
| POST | `/api/assistant/approvals/{id}/reject` | Reject a pending tool execution |

**Personal long-term memory (`/api/assistant/memories*`):**

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/assistant/memories` | List memories (owner-scoped, optional category filter) |
| GET | `/api/assistant/memories/{id}` | Get one memory (owner-scoped) |
| POST | `/api/assistant/memories` | Create a memory (secrets rejected) |
| PATCH | `/api/assistant/memories/{id}` | Update a memory (owner-scoped) |
| DELETE | `/api/assistant/memories/{id}` | Soft-delete a memory (owner-scoped) |
| POST | `/api/assistant/memories/search` | Search memories by keyword (owner-scoped) |
| POST | `/api/assistant/memories/extract` | Propose memories from text (LLM-based) |
| POST | `/api/assistant/memories/review` | Accept/reject/edit a memory proposal |

Developer Mode routes (`/api/generate`, `/api/generate-stream`, `/api/projects*`, `/api/voice*`) are unchanged.

### 10.4 Database schema (SQLite, `backend/memory/assistant.sqlite`)

```sql
conversation_sessions (id, user_id, title, created_at, updated_at)
conversation_messages (id, session_id, role, content, created_at)
personal_tasks (id, user_id, title, description, due_at, status, created_at, updated_at)
personal_notes (id, user_id, title, content, created_at, updated_at)
personal_memories (id, user_id, category, content, source_reference, importance_score, confidence_score, created_at, updated_at, last_accessed_at, is_active, is_deleted)
tool_executions (id, user_id, session_id, tool_name, step_order, depends_on, inputs, arguments_hash, approval_required, approval_status, approval_expires_at, result, error, executed_at)
```

All tables are user-scoped via `user_id`. The assistant DB is physically separate from ChromaDB project memory. Tables are created idempotently on first engine use (`create_all`).

### 10.5 Tool registry & planning contract

Each tool registers: `name`, `description`, `input_schema` (pydantic BaseModel), `func(user_id, **kwargs)`, `requires_approval`, `permission`. `registry.execute(user_id, name, arguments, approved, session_id, step_order, depends_on, arguments_hash)` validates inputs, gates on approval, records an audit row (invocation, validated inputs, approval status, result, errors, timestamp). No shell or unrestricted filesystem tools are registered.

**Tool planning** (`ToolPlanningService`): LLM-based planner that analyzes user requests and produces a `ToolPlan` with ordered steps, validated arguments, approval requirements, and dependencies. Only selects tools from the existing registry — never invents tool names. Returns empty plan for conversational requests, or a clarification question for ambiguous input.

**Tool execution** (`ToolExecutionService`): Sequential execution engine that validates schemas, checks permissions, enforces approval gating with expiration, handles step dependencies (skips dependents on failure), records all executions, and supports max tool calls per request + execution timeouts.

### 10.6 Identity / authentication boundary (development)

`current_user_id()` resolves the owner from the trusted `X-User-Id` header, falling back to `dev-user`. The value is never read from request bodies. This is a documented development boundary to be replaced with real auth (JWT/session/OAuth) in Phase 7.

### 10.7 Test results

**New assistant tests (63 total):** all pass
- `test_assistant_conversation.py` — session CRUD, message CRUD, ownership, table separation
- `test_assistant_tasks_notes.py` — task + note CRUD, ownership, status filter, due dates
- `test_assistant_tool_registry.py` — schema validation, approval gating, approved execution, invalid inputs, unknown tool, audit records, no shell tools
- `test_assistant_orchestrator.py` — developer vs personal routing, forced mode override, CollaborationEngine never called for personal chat
- `test_assistant_routes.py` — FastAPI TestClient: health, chat (mocked LLM), sessions, tasks, notes, tools execute/approve
- `test_assistant_memory.py` — memory CRUD, ownership isolation, update/delete, duplicate detection, relevant/irrelevant retrieval, secret filtering, prompt-injection resistance, personal/developer isolation, FastAPI route tests (CRUD, search, extract, review)
- `test_assistant_tool_orchestration.py` — tool planning, execution, approval workflows, expired approval, argument invalidation, tool failure, dependent steps, duplicate execution, user isolation, memory during planning, prompt injection resistance

**Existing developer-mode regression:** no regression.
- Full suite `pytest tests/ -q --ignore=tests/test_voice.py`: **466 passed, 8 failed, 2 skipped**
- All 8 failures are pre-existing environment gaps, confirmed by running with Phase 0 changes stashed:
  - `test_voice_api::test_speech_to_text_endpoint_wired` — `faster_whisper` not installed
  - `test_voice.py` collection — `edge_tts` not installed
  - `test_launcher.py` ×4 — requires live Ollama/XTTS/backend services and models
  - `test_projects_routes.py` ×3 — requires seeded workspace projects

**Baseline (pre-change):** `test_chat_route` + `test_voice_api` + `test_memory` = 14 passed, 1 failed (faster_whisper).

**Frontend:** `npm run build` ✓, `npm run lint` ✓ (only pre-existing warnings).

### 10.8 Known limitations

- No real authentication yet (dev identity boundary only; Phase 7).
- Gmail/Calendar/Telegram/browser tools are stubs raising `NotImplementedError` (Phases 4-5).
- Tool approval is single-call; no persisted two-phase replay (Phase 3).
- No scheduled reminders / n8n / daily briefings (Phase 6).
- `langgraph` and `playwright` are in `requirements.txt` but not installed in this environment.
- `test_voice.py` cannot be collected (missing `edge_tts`); `test_voice_api.py` STT test fails (missing `faster_whisper`). Both pre-existing.
- Memory retrieval uses keyword matching (SQL ILIKE), not semantic vector search. ChromaDB is reserved for Developer Mode only.

**Security audit findings (Phase 2B verification):**
- Approval is bound to user_id, tool_name, and arguments_hash — changing arguments invalidates approval.
- Expired approvals are detected and cannot be used.
- Rejected approvals cannot be used for execution.
- Cross-user approval/execution is prevented by user_id filtering on all queries.
- Only registered tools can execute; unknown tools return `ok=False` with "Unknown tool".
- Pydantic schema validation is enforced on all tool inputs.
- Dependency failures skip dependent steps.
- Max 10 tool calls per request is enforced.
- Execution timeouts (60s) return `ok=False` with timeout error.
- No stack traces or secrets leak to the client — errors are sanitized strings.
- Tool output is treated as untrusted data; it is stored and returned as-is without execution.
- Retried requests with the same approved arguments create new execution records (approval can be reused — known limitation for Phase 3).

### 10.9 Remaining work (Phases 3-7)

- Phase 3: two-phase execution replay, approval UI, persistent approval expiration enforcement.
- Phase 4: Telegram (sender allowlisting), Gmail OAuth read-only + drafts (approval), Calendar read + create (approval), secure token storage + refresh.
- Phase 5: voice integration with orchestrator, playback controls, interruption; recorded messages first.
- Phase 6: scheduled reminders (APScheduler installed), n8n webhooks, daily briefings, execution/failure log.
- Phase 7: real auth, OAuth scopes, restricted CORS, user permissions, audit logging, rate limits, DB migrations (SQLite dev / PostgreSQL compat), docs.

---

