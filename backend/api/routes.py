from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from pathlib import Path
from datetime import datetime, UTC

import asyncio
import contextlib
import json
import queue as queue_module
import threading
import time
import traceback
import uuid


from api.dependencies import (
    get_controller,
    get_engine
)
from api.auth_deps import DEV_USER_ID, get_generate_user_id

from collaboration.execution_controller import ExecutionController
from collaboration.collaboration_engine import CollaborationEngine

from routing.fast_intent_classifier import FastIntentClassifier
from routing.intents import Intent

from services.service_container import get_services
from services.command_runner import CommandRunner
from services.project_registry import (
    ProjectNotFound,
    ProjectPathError,
    ProjectNotOwned,
    get_registry,
)
from services.workspace_opener import (
    VSCodeUnavailable,
    get_opener,
)
from config.settings import settings

from models.agent_state import (
    AgentState,
    build_error_records,
    select_unresolved_errors,
)


router = APIRouter(
    prefix="/api",
    tags=["LoqAI"]
)


# ============================================================
# SSE streaming
#
# The workflow runs synchronously on a worker thread (the agents
# call Ollama through blocking HTTP calls). The asyncio event loop
# therefore cannot execute it inline without stalling every other
# request, so it is dispatched with `asyncio.to_thread` and its
# events are pumped across the thread boundary by an async
# generator that interleaves:
#
#   * an acceptance event, sent before execution starts
#   * real agent lifecycle events, delivered as they happen
#   * `: keep-alive` comments while an agent is busy, so an
#     intermediary or client idle timer never sees a silent socket
#
# Heartbeats are SSE comments, never `data:` frames, so conforming
# SSE clients ignore them and they cannot be mistaken for agent
# progress.
# ============================================================

#: SSE headers that stop proxies and browsers from buffering the
#: stream. Without these a reverse proxy can hold the body until the
#: workflow ends, which reintroduces the original stall.
SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    # nginx honours this; it disables response buffering for this route.
    "X-Accel-Buffering": "no",
}


def _sse_frame(payload: dict) -> str:
    """Serialise one JSON payload as a single SSE data frame."""

    return "data:" + json.dumps(payload) + "\n\n"


#: `: keep-alive` is a comment frame. Comments are ignored by every
#: conforming SSE client and cannot be parsed as an event.
def _sse_heartbeat() -> str:
    return ": keep-alive\n\n"


# ============================================================
# In-flight run registry
#
# A retrying client, a double click, or two browser tabs can all
# reach this endpoint while one workflow is still running. The
# controller holds a single shared StateManager, so a second
# concurrent `execute()` would corrupt the first run's state.
#
# Every submission therefore carries a stable request id. A repeat
# of an id that is already running is refused with a clear error
# instead of starting a duplicate workflow.
# ============================================================

_RUN_LOCK = threading.Lock()

#: request_id -> metadata for workflows currently executing.
_ACTIVE_RUNS: dict[str, dict] = {}


def _register_run(request_id: str, prompt: str) -> bool:
    """
    Claim `request_id`. Returns False when it is already running.
    """

    with _RUN_LOCK:

        if request_id in _ACTIVE_RUNS:

            return False

        _ACTIVE_RUNS[request_id] = {
            "prompt": prompt,
            "started_at": time.monotonic(),
        }

        return True


def _release_run(request_id: str) -> None:
    with _RUN_LOCK:

        _ACTIVE_RUNS.pop(request_id, None)


def _active_run_ids() -> list[str]:
    with _RUN_LOCK:

        return sorted(_ACTIVE_RUNS)


# ============================================================
# Workflow execution bridge
# ============================================================

class _WorkflowRun:
    """
    One workflow execution observed through a live event channel.

    The synchronous controller runs on a worker thread and publishes
    agent events to a plain `queue.Queue`. This class bridges that
    queue onto the event loop so the HTTP response can yield frames
    while the workflow is still in progress.

    Ordering is preserved: events are forwarded in the exact order
    the controller emitted them, and the terminal frame is always
    emitted last.
    """

    def __init__(
        self,
        controller,
        state,
        heartbeat_interval: float,
    ):

        self.controller = controller
        self.state = state

        self.heartbeat_interval = heartbeat_interval

        self._subscriber_id, self._channel = (
            controller.events.subscribe()
        )

        self._outcome: dict | None = None
        self._error: BaseException | None = None

        self._finished = threading.Event()

    # -----------------------------------------------------

    def run(self) -> None:
        """
        Execute the workflow. Runs on a worker thread.
        """

        try:
            self._outcome = self.controller.execute(
                self.state
            )

        except BaseException as exc:  # noqa: BLE001

            self._error = exc

        finally:
            # Unblock the consumer before the worker is released so a
            # disconnecting client never leaves the thread waiting.
            self._finished.set()

            self.controller.events.unsubscribe(
                self._subscriber_id
            )

    # -----------------------------------------------------

    async def frames(self):
        """
        Yield SSE text for this run: live agent events, keep-alive
        comments during silence, then exactly one terminal frame.

        This single generator owns both the event channel and the
        heartbeat, so the two can never drift out of sync or race
        into a second terminal frame.
        """

        loop = asyncio.get_running_loop()

        try:

            while True:

                if self._finished.is_set():

                    # The worker is done. Drain whatever it published
                    # before exiting so no event is lost at the
                    # boundary, then stop.

                    event = self._pop_nowait()

                    if event is None:
                        break

                else:

                    try:

                        # Bounded wait: while the workflow is quiet we
                        # return every `heartbeat_interval` seconds to
                        # emit a keep-alive, so a 90-second Ollama call
                        # never leaves the socket looking idle. The
                        # bound also means no thread is parked
                        # indefinitely, so client-disconnect
                        # cancellation stays prompt.
                        event = await loop.run_in_executor(
                            None,
                            self._channel.get,
                            True,
                            self.heartbeat_interval,
                        )

                    except queue_module.Empty:

                        yield _sse_heartbeat()

                        continue

                yield _sse_frame(event)

            yield self._terminal_frame()

        finally:

            # Covers client disconnect and generator close alike.
            self.controller.events.unsubscribe(
                self._subscriber_id
            )

    # -----------------------------------------------------

    def _pop_nowait(self):
        """
        Take one buffered event, or None when the channel is empty.
        """

        try:

            return self._channel.get_nowait()

        except queue_module.Empty:

            return None

    # -----------------------------------------------------

    def _terminal_frame(self) -> str:
        """
        Build the single completion frame for this run.

        The Project Card payload is derived by the same
        `_build_project_result` / `_completion_event` pair used
        before, so the card schema and success semantics are
        unchanged.
        """

        if self._error is not None:
            return _sse_frame(
                {
                    "event": "error",
                    "success": False,
                    "message": str(self._error),
                }
            )

        final_state = self._outcome

        if final_state is None:
            return _sse_frame(
                {
                    "event": "error",
                    "success": False,
                    "message": (
                        "The workflow finished without "
                        "producing a result."
                    ),
                }
            )

        try:
            project_result = _build_project_result(
                final_state
            )

            # Make the finished project addressable by a stable id
            # so the next follow-up edits this workspace instead of
            # allocating a new one.
            _register_project_run(
                final_state,
                final_state.user_request or "",
                final_state.metadata or {},
            )

            return _sse_frame(
                _completion_event(
                    final_state,
                    project_result,
                )
            )

        except Exception as exc:

            traceback.print_exc()

            return _sse_frame(
                {
                    "event": "error",
                    "success": False,
                    "message": (
                        f"The workflow finished but the "
f"result could not be assembled: {exc}"
                    )
                }
            )


def _reviewer_status(state: AgentState) -> str:
    """
    Status of the most recent Reviewer decision.

    `review_decision` / `review_sequence` are written by ReviewerAgent
    and describe the review that matches the *current* state. Any agent
    execution after that review (a repair that was never re-reviewed)
    makes it stale, which is reported instead of being passed off as a
    completed review.

    Returns one of:
        not_run | completed | fix_required | human_review_required | stale
    """

    if not state.review_report:
        return "not_run"

    metadata = state.metadata or {}

    # Staleness is decided before the decision itself: a review that
    # predates a later agent run describes an older state, whatever
    # it concluded.
    reviewed_at = metadata.get("review_sequence")

    if (
        reviewed_at is not None
        and reviewed_at != metadata.get("step_sequence")
    ):
        return "stale"

    decision = metadata.get("review_decision")

    if decision is None:
        # State written before the decision was recorded: fall back to
        # the historical flag.
        if metadata.get("needs_fix") is True:
            return "fix_required"
        return "completed"

    if decision == "human_review_required":
        return "human_review_required"

    if decision == "fix_required":
        return "fix_required"

    if decision == "clean":
        return "completed"

    return "stale"


# npm scripts that start a long running development server. They are
# never a production build, so they must never be reported as one.
_DEV_SCRIPT_NAMES = ("dev", "start", "serve", "preview", "watch")


def _script_name(command: str) -> str:
    """Return the npm script a command invokes, if it invokes one."""

    tokens = (command or "").split()

    if (
        len(tokens) >= 3
        and Path(tokens[0]).stem.lower() in ("npm", "npx")
        and tokens[1] == "run"
    ):
        return tokens[2].lower()

    return ""


def _is_dev_command(command: str) -> bool:
    return _script_name(command) in _DEV_SCRIPT_NAMES


def _declared_build_command(framework: str | None) -> str:
    """Logical production build command for a framework."""

    if framework in ("react", "vite", "next", "vue", "svelte", "node", "javascript"):
        return "npm run build"

    return ""


# Frameworks that are known to have NO separate build step. These are
# run from source, so reporting a "build" for them would invent work
# that never happened.
#
# Only a positively identified framework is treated this way. When the
# framework is unknown the historical fallback is kept, because state
# written before build and run were distinguished still depends on it.
_NO_BUILD_FRAMEWORKS = (
    "fastapi",
    "flask",
    "django",
    "python",
)


def _build_project_result(state: AgentState) -> dict:

    project_info = state.project_info
    project_context = state.project_context
    manifest = getattr(state, "project_manifest", None)
    workspace = state.workspace
    generated_files = state.generated_files or []
    execution_report = state.execution_report

    run_commands = []
    technologies = []

    # Use manifest for framework detection if available
    framework = None
    if manifest and manifest.framework:
        framework = manifest.framework
    elif project_context:
        framework = project_context.framework
    elif project_info:
        framework = project_info.framework

    if framework:
        technologies.append(framework.capitalize() if framework != "unknown" else "Unknown")

    if project_context and project_context.language and project_context.language != "unknown":
        technologies.append(project_context.language.capitalize())

    def _command_strings(raw) -> list:
        """Normalize ProjectInfo command lists."""
        items = []
        for cmd in (raw or []):
            if isinstance(cmd, list):
                items.append(" ".join(str(p) for p in cmd))
            else:
                items.append(str(cmd))
        if len(items) > 1 and not any(" " in i for i in items):
            return [" ".join(items)]
        return items

    if project_info:
        if project_info.framework and project_info.framework != "unknown":
            framework_name = project_info.framework.capitalize()
            if framework_name not in technologies:
                technologies.append(framework_name)
        for cmd_str in _command_strings(project_info.run_command):
            if cmd_str not in run_commands:
                run_commands.append(cmd_str)
        for cmd_str in _command_strings(project_info.install_command):
            if cmd_str not in run_commands:
                run_commands.append(cmd_str)

    if not run_commands:
        if framework in ("react", "vite", "node", "javascript"):
            run_commands = ["npm install", "npm run dev"]
        elif framework in ("fastapi", "python"):
            run_commands = ["pip install -r requirements.txt", "uvicorn main:app --reload"]
        elif framework == "django":
            run_commands = ["python manage.py migrate", "python manage.py runserver"]

    tests_passed = False
    build_success = False
    # A build is presumed expected until positively disproved. Absent
    # build evidence for an unidentified project is a failure, not a
    # pass: "we never saw a build" must never read as "it built".
    build_applicable = True
    build_status = "not_run"
    build_command = ""
    build_exit_code = None

    report_metadata = (
        getattr(execution_report, "metadata", None)
        if execution_report
        else None
    ) or {}

    build_step = report_metadata.get("build")
    build_step = build_step if isinstance(build_step, dict) else {}

    # A positively identified buildless framework (FastAPI, Django,
    # plain Python) is run from source. These are run from source, so
    # reporting a "build" for them would invent work that never
    # happened. Only a positively identified framework is treated this
    # way; when the framework is unknown the historical fallback is
    # kept, because state written before build and run were
    # distinguished still depends on it.
    buildless = framework in _NO_BUILD_FRAMEWORKS

    if build_step.get("executed"):
        # A recorded build is the authoritative build evidence:
        # its command and its real exit result.
        build_applicable = True
        build_success = bool(build_step.get("success", False))
        build_command = str(build_step.get("command") or "")
        build_exit_code = build_step.get("exit_code")
        build_status = "passed" if build_success else "failed"

    elif buildless:
        # Nothing ran, and this framework has no build step.
        #
        # The historical run reported
        # `uvicorn main:app --reload` as a passing BUILD because that
        # launch command was not recognised as a dev command, so a
        # FastAPI project with no build step at all was presented as
        # "Build: Passed" with the build command and the run command
        # reading identically.
        build_applicable = False
        build_success = False
        build_command = ""
        build_exit_code = None
        build_status = "not_applicable"

    elif execution_report:

        # No build step was recorded for a project that can have one.
        # This is state written before build and run were
        # distinguished, so the launch result stands in for it.
        build_applicable = True
        build_success = bool(execution_report.success)
        build_exit_code = execution_report.exit_code
        build_status = "passed" if build_success else "failed"

        declared_build = _declared_build_command(framework)

        if declared_build:
            build_command = declared_build

        else:
            reported = CommandRunner.logical_command(
                execution_report.command
            )

            build_command = (
                declared_build
                if _is_dev_command(reported)
                else reported
            )

    if not build_command:
        declared_build = _declared_build_command(framework)
        if declared_build:
            build_command = declared_build

    # The development command is reported separately from the build.
    run_step = report_metadata.get("run")
    run_step = run_step if isinstance(run_step, dict) else {}

    run_command = str(run_step.get("command") or "")

    if not run_command:
        for candidate in run_commands:
            if _is_dev_command(candidate):
                run_command = candidate
                break

    if not run_command and run_commands:
        first = run_commands[0]
        if "install" not in first.lower():
            run_command = first

    # Tests come from the Tester, never from the execution report.
    # Reaching the Tester is not evidence that tests passed.
    #
    # A repair invalidates validation and test results that describe
    # the files before it. Reporting them as the current truth is how
    # the historical run claimed `validation_passed: true` after five
    # repairs, none of which had been re-validated.
    metadata = state.metadata or {}

    validation_stale = bool(metadata.get("validation_stale"))
    tests_stale = bool(metadata.get("tests_stale"))

    test_report = state.test_report or {}
    tests_available = bool(test_report.get("tests_available", False))
    tests_passed = bool(test_report.get("passed", False))
    tests_run = test_report.get("tests_run", 0) or 0

    try:
        tests_run = int(tests_run)
    except (TypeError, ValueError):
        tests_run = 0

    # "Tests failed" and "there were no tests to run" are different
    # facts. Collapsing both into `passed: false` makes a project
    # with a working build look broken, so the four outcomes are
    # named explicitly.
    if not tests_available:
        tests_status = "not_available"
    elif tests_run <= 0:
        tests_status = "not_run"
    elif tests_passed:
        tests_status = "passed"
    else:
        tests_status = "failed"

    # Results from before the last edit describe files that no longer
    # exist, so they are reported as stale rather than as the current
    # truth.
    if tests_stale and tests_status in ("passed", "failed"):
        tests_status = "stale"

    reviewer_status = _reviewer_status(state)

    project_name = (
        project_context.project_name
        if project_context and project_context.project_name
        else (state.project_name if state.project_name else "LoqAI Project")
    )

    # Use manifest project name if available
    if manifest and manifest.metadata.get("project_name"):
        project_name = manifest.metadata["project_name"]

    description = (
        state.user_request
        if state.user_request
        else f"{project_name} project"
    )

    port = None
    if project_context and project_context.metadata:
        port = project_context.metadata.get("port")
    if not port and project_info:
        port = project_info.health_url

    # Use manifest default port if available
    if not port and manifest:
        port = manifest.metadata.get("default_port")

    url = None
    if port:
        url = f"http://localhost:{port}"
    elif project_info and project_info.health_url:
        url = project_info.health_url

    # -------------------------------------------------
    # Final outcome
    #
    # Every signal below describes the state as it stands now.
    # Failures that a later attempt repaired stay visible in
    # `error_history`, but they never decide success: a repair that
    # fixed the problem must not be reported as a failure because of
    # the failure it repaired.
    # -------------------------------------------------

    validation_passed = bool(
        (state.validation_report or {}).get("passed", False)
    ) and not validation_stale

    execution_ok = (
        bool(getattr(state, "execution_success", False))
        # A project with no build step (FastAPI, Django, plain Python)
        # is judged on execution alone. Counting a non-applicable
        # build as a failure would fail every server project that
        # actually runs correctly.
        and (build_success if build_applicable else True)
    )

    # A repair that was never re-reviewed is not a finished project.
    unreviewed_repair = metadata.get("review_required") is True

    # Errors from attempts that a later success repaired are
    # history, not outstanding problems.
    #
    # `build_error_records` backfills the ledger from the
    # append-only log, so a state restored from disk (which has
    # `errors` but no provenance) is handled the same way as a live
    # one, including a duck-typed state in tests.
    error_records = build_error_records(
        getattr(state, "errors", None),
        getattr(state, "error_records", None),
    )

    unresolved_errors = select_unresolved_errors(error_records)

    success = (
        validation_passed
        and execution_ok
        and reviewer_status in ("completed", "not_run")
        and not unreviewed_repair
        and state.status
        not in ("workflow_failed", "human_review_required")
        and not metadata.get("fix_loop_exhausted")
    )

    result = {
        "project_name": project_name,
        "project_location": (
            project_context.root
            if project_context and project_context.root
            else workspace
        ),
        "description": description,
        "technologies": technologies,
        "files_created": generated_files,
        "run_commands": run_commands,
        "suggestions": [],
        "url": url,
        "port": port,
        "tests_passed": tests_passed,
        "tests_available": tests_available,
        "tests_status": tests_status,
        "tests_run": tests_run,
        "tests_reason": test_report.get("reason", ""),
        "build_success": build_success,
        "build_applicable": build_applicable,
        "build_status": build_status,
        "build_command": build_command,
        "build_exit_code": build_exit_code,
        "run_command": run_command,
        "execution_success": bool(
            getattr(state, "execution_success", False)
        ),
        "reviewer_status": reviewer_status,
        "validation_passed": validation_passed,
        "validation_stale": validation_stale,
        "tests_stale": tests_stale,
        "completeness_gaps": list(
            metadata.get("completeness_gaps") or []
        ),
        "fix_loop_stop_reason": metadata.get(
            "fix_loop_stop_reason", ""
        ),
        "success": success,
        # `errors` is what is still wrong. `error_history` is every
        # failure ever recorded, including the ones a later attempt
        # repaired, so nothing is hidden by a successful retry.
        "errors": unresolved_errors,
        "error_history": list(
            getattr(state, "errors", None) or []
        ),
        "resolved_errors": [
            record.get("message")
            for record in error_records
            if record.get("resolved")
        ],
        "fix_attempts": state.fix_attempts,
    }

    if technologies:
        primary = technologies[0].lower()
        suggestions = []
        suggestions.append("Start the development server")
        suggestions.append("Open the application in your browser")
        if primary in ("react", "vite", "javascript", "node"):
            suggestions.append("Connect the frontend to the LoqAI API")
        elif primary in ("fastapi", "python", "django"):
            suggestions.append("Connect the backend to the LoqAI API")
        suggestions.append("Add voice interaction")
        result["suggestions"] = suggestions

    return result


# ----------------------------
# Generate Project
# ----------------------------


def _completion_event(
    state: AgentState,
    project_result: dict,
) -> dict:
    """
    Terminal SSE payload.

    The Project Card and the stream's `success` flag are the same
    fact. The card is derived from the final state, so the event is
    derived from the card: the two can never contradict each other.
    """

    success = bool(
        (project_result or {}).get("success")
    )

    workspace = (
        (state.metadata or {}).get("workspace")
        or state.workspace
        or ""
    )

    metadata = state.metadata or {}

    return {
        "event": (
            "completed" if success else "failed"
        ),
        "success": success,
        "project": project_result,
        "workspace": str(workspace),
        "files": list(state.generated_files or []),
        # Stable identity for follow-up requests, and whether this
        # run created a project or edited an existing one.
        "project_id": metadata.get("project_id"),
        "mode": metadata.get("mode"),
    }

# ----------------------------
# Registry integration
# ----------------------------

def _register_project_run(
    state: AgentState,
    request: str,
    target_metadata: dict,
    owner_id: str | None = None,
) -> dict:
    """
    Persist a completed run into the project registry and return the
    stored summary.

    Failures here are logged but never raised: a registry write
    problem must not turn a successful workflow into an error.
    """

    registry = get_registry()

    project_id = target_metadata.get("project_id")

    if not project_id:
        return {}

    try:

        record = registry.register(
            project_id,
            state.workspace,
            owner_id=owner_id or target_metadata.get("owner_id"),
            name=(
                state.project_name
                or target_metadata.get("project_name")
                or project_id
            ),
            framework=(
                state.metadata.get("framework")
                or getattr(
                    getattr(state, "project_info", None),
                    "framework",
                    "",
                )
                or ""
            ),
            language=(
                getattr(
                    getattr(state, "project_info", None),
                    "language",
                    "",
                )
                or ""
            ),
            status=state.status,
            files=list(state.generated_files or []),
            last_task=request or state.user_request,
        )

        card = _build_project_result(state)

        registry.record_run(
            project_id,
            request=request or state.user_request,
            mode=str(target_metadata.get("mode") or "create"),
            result={
                "status": state.status,
                "success": bool(
                    state.status == "workflow_completed"
                    and state.execution_success
                ),
                "files_created": list(
                    state.generated_files or []
                ),
                "fixed_files": list(state.fixed_files or []),
                "execution_success": bool(
                    state.execution_success
                ),
                "fix_attempts": len(state.fixed_files or []),
                "card": card,
            },
        )

        return record.summary()

    except Exception:
        traceback.print_exc()
        return {}


# ----------------------------
# Request target resolution
# ----------------------------

class SelectionRequired(Exception):
    """
    A follow-up request named no project, or named one that matches
    several registered projects.

    Raised instead of guessing so the user is asked to choose.
    """

    def __init__(
        self,
        message: str,
        candidates: list[dict],
        reference: str = "",
    ):
        super().__init__(message)
        self.message = message
        self.candidates = candidates
        self.reference = reference

    def payload(self) -> dict:
        return {
            "success": False,
            "code": "selection_required",
            "message": self.message,
            "reference": self.reference,
            "candidates": self.candidates,
        }


def _new_project_workspace() -> Path:
    """
    Allocate a fresh timestamped workspace.

    Only used when the request is genuinely a new project; a
    follow-up never reaches this path.
    """

    base = (
        Path(settings.WORKSPACE)
        /
        datetime.now().strftime("%Y%m%d_%H%M%S")
    )

    # A second request inside the same second must not land in the
    # directory created by the first one.
    suffix = 1
    workspace = base

    while workspace.exists():
        workspace = Path(f"{base}_{suffix}")
        suffix += 1

    workspace.mkdir(parents=True, exist_ok=True)

    return workspace


def _resolve_request_target(
    data: dict,
    prompt: str,
    current_user: str = DEV_USER_ID,
) -> tuple[Path, dict]:
    """
    Decide which workspace a request runs against.

    Returns ``(workspace, metadata)``. The metadata carries
    ``project_id``, ``edit_mode`` and ``mode`` so downstream agents
    can modify an existing project in place instead of generating a
    new one.

    Raises SelectionRequired when the target cannot be determined
    without guessing.
    """

    registry = get_registry()

    # Recover anything written before the registry existed so a
    # project the user can see is always addressable by id.
    registry.backfill()

    project_id = str(
        data.get("project_id") or ""
    ).strip()

    reference = str(
        data.get("project_reference")
        or data.get("project_name")
        or ""
    ).strip()

    # -------------------------------------------------
    # Explicit id: unambiguous by definition.
    # -------------------------------------------------

    if project_id:

        record = registry.get(project_id)

        if record is None:
            raise SelectionRequired(
                (
                    f"Project '{project_id}' is not a known "
                    "project. Pick one from the project list."
                ),
                [
                    r.summary()
                    for r in registry.list()
                    if _project_is_owned_by(r, current_user)
                ][:10],
                reference=project_id,
            )

        if not _project_is_owned_by(record, current_user):
            raise HTTPException(
                status_code=403,
                detail=f"Project '{project_id}' is not owned by the current user.",
            )

        workspace = registry.assert_editable(project_id)

        return workspace, {
            "project_id": project_id,
            "project_name": record.name,
            "mode": "modify",
            "edit_mode": True,
            "owner_id": record.owner_id or DEV_USER_ID,
        }

    # -------------------------------------------------
    # Name reference (or a bare follow-up such as "now add
    # dark mode"): resolve, and refuse to guess.
    # -------------------------------------------------

    if reference or prompt.strip():

        record, candidates = registry.resolve(
            reference or None,
            owner_id=current_user,
        )

        if record is not None:
            if not _project_is_owned_by(record, current_user):
                raise HTTPException(
                    status_code=403,
                    detail=f"Project '{record.id}' is not owned by the current user.",
                )

            workspace = registry.assert_editable(record.id)

            return workspace, {
                "project_id": record.id,
                "project_name": record.name,
                "mode": "modify",
                "edit_mode": True,
                "owner_id": record.owner_id or DEV_USER_ID,
            }

        candidates = [c for c in candidates if _project_is_owned_by(c, current_user)]
        if len(candidates) > 1:

            shown = [
                {
                    "id": c.id,
                    "name": c.name,
                    "workspace": c.workspace,
                    "updated_at": c.updated_at,
                    "last_task": c.last_task,
                }
                for c in candidates[:10]
            ]

            if reference:
                message = (
                    f"'{reference}' matches more than one "
                    "project. Which one should I change?"
                )
            else:
                message = (
                    "More than one project is registered, so I "
                    "will not guess which one to change. "
                    "Select the project first."
                )

            raise SelectionRequired(
                message,
                shown,
                reference=reference,
            )

    # -------------------------------------------------
    # No target: a genuinely new project.
    # -------------------------------------------------

    workspace = _new_project_workspace()

    return workspace, {
        "project_id": workspace.name,
        "mode": "create",
        "edit_mode": False,
        "owner_id": current_user,
    }


# ----------------------------
# Generation (non-streaming)
# ----------------------------

@router.post("/generate")
def generate(
    data: dict,
    current_user: str = Depends(get_generate_user_id),
    controller: ExecutionController = Depends(get_controller)
):



    start = time.perf_counter()

    try:

        workspace, target_metadata = _resolve_request_target(
            data,
            str(
                data.get("prompt")
                or data.get("user_request")
                or ""
            ),
            current_user,
        )

    except SelectionRequired as exc:

        return exc.payload()


    state = AgentState(

        user_request=data.get(
            "prompt",
            ""
        ),

        workspace=str(workspace),

        metadata={
            "workspace":str(workspace),
            "created":
                datetime.now(
                    UTC
                ).isoformat(),
            **target_metadata,
        }
    )



    try:


        result = controller.execute(
            state
        )


        # Register the project so it becomes addressable by a stable
        # id for every later follow-up, even across a restart.
        _register_project_run(
            result,
            data.get("prompt", ""),
            target_metadata,
            owner_id=current_user,
        )


        return {


            "success":True,


            "status":
            result.status,


            "workspace":
            str(workspace),


            "project_id":
            target_metadata.get("project_id"),


            "mode":
            target_metadata.get("mode"),


            "generated_files":
            result.generated_files,


            "fixed_files":
            result.fixed_files,


            "execution_time":
            round(
                time.perf_counter()-start,
                2
            )

        }


    except Exception as e:


        traceback.print_exc()


        return {


            "success":False,


            "error":
                str(e)

        }





# ----------------------------
# Streaming generation
# ----------------------------


@router.post(
    "/generate-stream"
)
async def generate_stream(
    data:dict,
    current_user: str = Depends(get_generate_user_id),
    controller:ExecutionController = Depends(get_controller)
):


    # Accept both request keys. `prompt` is what the frontend and
    # GenerateRequest use; `user_request` is the field name used by
    # the rest of this module and by AgentState. Accepting only
    # `prompt` silently produced an empty request for any client
    # sending `user_request`, which then fell through to the chat
    # branch and answered a generic greeting.
    prompt = (
        data.get("prompt")
        or data.get("user_request")
        or ""
    )

    if not str(prompt).strip():

        def empty_stream():

            yield (
                "data:"
                +
                json.dumps(
                    {
                        "event": "error",
                        "success": False,
                        "workspace": "",
                        "files": [],
                        "data": {
                            "message": (
                                "Missing request text. Send "
                                "'prompt' or 'user_request'."
                            ),
                        },
                    }
                )
                +
                "\n\n"
            )

        return StreamingResponse(
            empty_stream(),
            media_type="text/event-stream",
        )

    # ---------------------------------------------
    # Conversational messages are answered directly.
    # No AgentState is created, no workspace directory
    # is allocated, and the autonomous Planner → agents
    # workflow is never entered for chat. This uses the
    # same classifier contract as the rest of LoqAI and
    # never touches orchestration for chat.
    # ---------------------------------------------

    if FastIntentClassifier().classify(
        prompt
    ) == Intent.CHAT:

        def chat_stream():

            try:

                reply = get_services().llm.generate(
                    model=settings.PLANNER_MODEL,
                    system_prompt=(
                        "You are LoqAI, a friendly AI software "
                        "engineer. Reply conversationally and briefly. "
                        "Do NOT create plans, tasks, or code."
                    ),
                    user_prompt=prompt,
                )

                yield (
                    "data:"
                    +
                    json.dumps(
                        {
                            "event": "completed",
                            "success": True,
                            "workspace": "",
                            "files": [],
                            "data": {
                                "message": reply,
                            },
                        }
                    )
                    +
                    "\n\n"
                )

            except Exception as e:

                # Chat failures stay chat failures: report the
                # error through SSE, never fall back to the
                # autonomous coding pipeline.

                yield (
                    "data:"
                    +
                    json.dumps(
                        {
                            "event": "error",
                            "message": str(e),
                        }
                    )
                    +
                    "\n\n"
                )

        return StreamingResponse(

            chat_stream(),

            media_type=
            "text/event-stream"

        )


    try:

        workspace, target_metadata = _resolve_request_target(
            data,
            str(prompt),
            current_user,
        )

    except SelectionRequired as exc:

        # Terminal SSE frame rather than a silent new workspace: the
        # user is asked to choose, and the stream ends cleanly.
        return StreamingResponse(
            _sse_frame(exc.payload()),
            media_type="text/event-stream",
            headers=SSE_HEADERS,
        )


    state = AgentState(

        user_request=prompt,

        workspace=str(workspace),

        metadata={
            "workspace":
            str(workspace),
            **target_metadata,
        }

    )



# -----------------------------------------------------
    # Duplicate-workflow guard
    #
    # A retried or double-submitted request must not start a second
    # workflow: the controller shares one StateManager, so a
    # concurrent execute() would corrupt the running one.
    # -----------------------------------------------------

    request_id = str(
        data.get("request_id") or ""
    ).strip() or uuid.uuid4().hex

    if not _register_run(request_id, str(prompt)):

        return StreamingResponse(
            _sse_frame(
                {
                    "event": "error",
                    "success": False,
                    "code": "duplicate_request",
                    "request_id": request_id,
                    "active_requests": _active_run_ids(),
                    "message": (
                        "A LoqAI workflow is already running "
                        "for this request id. Wait for it to "
                        "finish instead of submitting a duplicate."
                    ),
                }
            ),
            media_type="text/event-stream",
            headers=SSE_HEADERS,
        )

    run = _WorkflowRun(
        controller,
        state,
        heartbeat_interval=(
            settings.SSE_HEARTBEAT_INTERVAL
        ),
    )

    worker = asyncio.create_task(
        asyncio.to_thread(run.run)
    )

    async def stream():

        try:

            # ---------------------------------------------
            # 1. Acceptance event
            #
            # Sent before execution starts so the client knows the
            # request was accepted and can stop its idle timer
            # immediately. It carries no agent status.
            # ---------------------------------------------

            yield _sse_frame(
                {
                    "event": "accepted",
                    "request_id": request_id,
                    "success": True,
                    "workspace": str(workspace),
                    "project_id": target_metadata.get(
                        "project_id"
                    ),
                    "mode": target_metadata.get("mode"),
                    "files": [],
                    "heartbeat_interval": (
                        settings.SSE_HEARTBEAT_INTERVAL
                    ),
                    "message": (
                        "Request accepted. The LoqAI "
                        "workflow is starting."
                    ),
                }
            )

            # ---------------------------------------------
            # 2. Live agent events interleaved with heartbeats
            #
            # Agent events flow as the workflow runs, and a
            # keep-alive comment is emitted whenever the agent
            # channel stays quiet, so a 90-second Ollama call never
            # looks like a dead socket. `frames()` emits the single
            # terminal frame itself, last.
            # ---------------------------------------------

            async for frame in run.frames():

                yield frame

        finally:

            # Covers success, failure and client disconnect: the
            # worker is never left running unattached, and the
            # in-flight registry never leaks an entry.
            _release_run(request_id)

            if not worker.done():

                worker.cancel()

            with contextlib.suppress(
                Exception,
                asyncio.CancelledError,
            ):
                await worker

    return StreamingResponse(

        stream(),

        media_type=
        "text/event-stream",

        # Disable proxy/browser buffering so frames reach the client
        # as they are produced.
        headers=SSE_HEADERS,

    )




# ----------------------------
# Metrics
# ----------------------------


@router.get("/metrics")
def metrics(
    current_user: str = Depends(get_generate_user_id),
    engine:CollaborationEngine = Depends(get_engine)
):

    return {

        "metrics":
            engine.get_metrics()

    }




# ----------------------------
# Events
# ----------------------------


@router.get("/events")
def events(
    current_user: str = Depends(get_generate_user_id),
    engine:CollaborationEngine = Depends(get_engine)
):

    return {

        "events":
            engine.get_events()

    }




# ----------------------------
# Status
# ----------------------------


@router.get("/status")
def status(
    current_user: str = Depends(get_generate_user_id),
    engine:CollaborationEngine = Depends(get_engine)
):


    return engine.summary()





# ----------------------------
# Review
# ----------------------------


@router.post("/review")
def review(
    current_user: str = Depends(get_generate_user_id),
):

    return {

        "success":True,

        "message":
        "Reviewer ready"

    }




# ----------------------------
# Fix
# ----------------------------


@router.post("/fix")
def fix(
    current_user: str = Depends(get_generate_user_id),
):

    return {

        "success":True,

        "message":
        "Fixer ready"

    }




# ----------------------------
# Run
# ----------------------------


@router.post("/run")
def run(
    current_user: str = Depends(get_generate_user_id),
):

    return {

        "success":True,

        "message":
        "Executor ready"

    }




# ----------------------------
# Projects
# ----------------------------


# Anchored to the configured workspace (an absolute path) instead of
# the current working directory, so the projects API resolves the same
# directory no matter where the backend was started from.
_WORKSPACE_ROOT = Path(settings.WORKSPACE)

_SKIP_DIRS = {
    "plans",
    ".loqai_vector_db",
}


def _load_project_summary(
    project_id: str,
    workspace: Path,
    state: dict,
) -> dict:
    """Build the project-card payload from a persisted AgentState.

    Reads the same `.loq/project_state.json` written by ProjectState.save,
    so the Projects page and the live Project Card stay consistent.
    """

    metadata = state.get("metadata") or {}

    framework = (
        metadata.get("framework")
        or (state.get("project_info") or {}).get("framework")
        or ""
    )

    language = (
        (state.get("project_info") or {}).get("language")
        or (state.get("project_context") or {}).get("language")
        or ""
    )

    technologies = []

    if framework and framework != "unknown":
        technologies.append(str(framework).capitalize())

    if language and language != "unknown":
        technologies.append(str(language).capitalize())

    errors = state.get("errors") or []

    summary = {
        "id": project_id,
        "workspace": str(workspace),
        "project_name": state.get("project_name") or "Untitled Project",
        "description": state.get("user_request") or "",
        "status": state.get("status") or "unknown",
        "execution_success": state.get("execution_success", False),
        "files_created": state.get("generated_files") or [],
        "technologies": technologies,
        "attempt_id": metadata.get("attempt_id"),
        "last_error": (
            state.get("last_error")
            or (errors[-1] if errors else None)
        ),
        "created_at": (
            datetime.fromtimestamp(
                workspace.stat().st_mtime,
                UTC,
            ).isoformat()
        ),
        "completed_at": (
            metadata.get("completed_at")
            or metadata.get("last_execution")
        ),
    }

    execution_report = state.get("execution_report")

    if isinstance(execution_report, dict):
        summary["execution_report"] = execution_report

    return summary


def _iter_persisted_projects():
    """Yield (id, workspace_path, state_dict) for every saved project."""

    if not _WORKSPACE_ROOT.is_dir():
        return

    for workspace in sorted(
        _WORKSPACE_ROOT.iterdir(),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ):

        if not workspace.is_dir():
            continue

        if workspace.name in _SKIP_DIRS:
            continue

        state_file = workspace / ".loq" / "project_state.json"

        if not state_file.is_file():
            continue

        try:

            state = json.loads(
                state_file.read_text(
                    encoding="utf-8"
                )
            )

        except Exception:
            continue

        yield (
            workspace.name,
            workspace,
            state,
        )

def _project_is_owned_by(record, current_user: str) -> bool:
    owner_id = record.owner_id if record is not None else ""
    return (owner_id or DEV_USER_ID) == current_user


@router.get("/projects")
def list_projects(
    current_user: str = Depends(get_generate_user_id),
):

    registry = get_registry()

    # Recover any workspace generated before the registry existed so
    # nothing the user can already see becomes unreachable.
    registry.backfill()

    projects = [
        record.summary()
        for record in registry.list()
        if _project_is_owned_by(record, current_user)
    ]

    return {
        "projects": projects,
        "workspace_root": str(registry.root),
        "count": len(projects),
    }


@router.get("/projects/{project_id}")
def get_project(
    project_id: str,
    current_user: str = Depends(get_generate_user_id),
):
    """
    Return one registered project.

    The id is validated as a direct child of the workspace root, so a
    crafted id such as '../../Windows' is rejected instead of being
    joined onto the root.
    """

    registry = get_registry()

    try:

        workspace = registry.workspace_for(project_id)

    except ProjectPathError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except ProjectNotFound as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    record = registry.get(project_id)

    if record is None:

        # A workspace directory exists but has not been indexed yet.
        state_file = workspace / ".loq" / "project_state.json"

        if not state_file.is_file():

            raise HTTPException(
                status_code=404,
                detail=(
                    f"Project '{project_id}' not found."
                ),
            )

        try:

            state = json.loads(
                state_file.read_text(
                    encoding="utf-8"
                )
            )

        except Exception as exc:

            raise HTTPException(
                status_code=500,
                detail=(
                    f"Project '{project_id}' is unreadable: {exc}"
                ),
            ) from exc

        registry.backfill()

        record = registry.get(project_id)

    if record is None:

        raise HTTPException(
            status_code=404,
            detail=f"Project '{project_id}' not found.",
        )

    if not _project_is_owned_by(record, current_user):

        raise HTTPException(
            status_code=403,
            detail=(
                f"Project '{project_id}' is not owned by the "
                "current user."
            ),
        )

    state_file = workspace / ".loq" / "project_state.json"

    state = None

    if state_file.is_file():
        try:
            state = json.loads(
                state_file.read_text(encoding="utf-8")
            )
        except Exception:
            state = None

    payload = {
        "project": {
            **record.summary(),
            "history": [
                entry.model_dump(mode="json")
                for entry in record.history
            ],
        },
        "workspace_exists": workspace.is_dir(),
    }

    if state is not None:

        payload["state"] = _load_project_summary(
            project_id,
            workspace,
            state,
        )

    return payload


@router.get("/projects/{project_id}/files")
def get_project_files(
    project_id: str,
    current_user: str = Depends(get_generate_user_id),
):
    """
    List the files currently in a project workspace.

    Used by the frontend to show what a run changed. Reads are
    confined to the validated project workspace.
    """

    registry = get_registry()

    try:

        workspace = registry.workspace_for(project_id)

    except (ProjectPathError, ProjectNotFound) as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    record = registry.get(project_id)

    if record is None:

        raise HTTPException(
            status_code=404,
            detail=f"Project '{project_id}' not found.",
        )

    if not _project_is_owned_by(record, current_user):

        raise HTTPException(
            status_code=403,
            detail=(
                f"Project '{project_id}' is not owned by the "
                "current user."
            ),
        )

    excluded = {".loq", "node_modules", "__pycache__", ".git"}

    files: list[str] = []

    for path in sorted(workspace.rglob("*")):

        if not path.is_file():
            continue

        relative = path.relative_to(workspace)

        if any(
            part in excluded for part in relative.parts
        ):
            continue

        files.append(relative.as_posix())

    return {
        "project_id": project_id,
        "workspace": str(workspace),
        "files": files,
        "tracked_files": list(record.files) if record else [],
    }


@router.get("/vscode/status")
def vscode_status():
    """
    Whether the VS Code CLI can be launched.

    Reported separately so the UI can disable its "Open in VS Code"
    button with an explanation instead of failing on click.
    """

    return get_opener().availability()


@router.post("/projects/{project_id}/open-vscode")
def open_project_in_vscode(
    project_id: str,
    current_user: str = Depends(get_generate_user_id),
):
    """
    Open a project workspace in VS Code.
    """

    registry = get_registry()

    record = registry.get(project_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Project '{project_id}' not found.",
        )

    if not _project_is_owned_by(record, current_user):
        raise HTTPException(
            status_code=403,
            detail=(
                f"Project '{project_id}' is not owned by the "
                "current user."
            ),
        )

    opener = get_opener()

    try:

        return opener.open(project_id)

    except VSCodeUnavailable as exc:

        raise HTTPException(
            status_code=503,
            detail={
                "code": "vscode_unavailable",
                "message": str(exc),
                **opener.availability(),
            },
        ) from exc

    except ProjectPathError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except ProjectNotFound as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc
