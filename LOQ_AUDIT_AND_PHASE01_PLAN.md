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
# after Phase 1:
python -m pytest tests/ -q
# frontend
cd ../frontend && npm ci && npm run build && npm run lint
```

**Commands not yet run:** full `pytest tests/` (may require optional deps), `npm run build/lint` (node_modules not installed in frontend). These are baseline steps to complete after Phase 0 env cleanup.
