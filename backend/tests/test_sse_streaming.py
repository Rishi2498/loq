"""
Regression tests for live SSE streaming of /api/generate-stream.

Covers the defect that produced "SSE read timed out [retrying in
2s attempt #4]": the route used to call `controller.execute(state)`
to full completion *before* yielding a single byte, so the socket
was silent for the entire multi-minute workflow. Any client or
intermediary idle timer then fired, and the retry started a second
workflow.

No real Ollama model is required: every test drives a deterministic
fake controller with deliberate sleeps.

Note on the harness: `client.post()` reads the entire response body
before returning, which makes arrival-time assertions meaningless.
Every test therefore uses `client.stream()`, so frames are consumed
as the server produces them.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from fastapi.testclient import TestClient

import api.routes as routes_module
from api.app import app


ENDPOINT = "/api/generate-stream"


# ============================================================
# Deterministic fake controller
# ============================================================

class FakeController:
    """
    Minimal stand-in for ExecutionController.

    Publishes agent events to a real PipelineEvents instance so the
    route's subscribe/unsubscribe path is exercised for real, and
    emits them from a worker thread with controlled delays.
    """

    def __init__(
        self,
        script,
        fail=False,
        terminal_error=None,
        agent_sleep=0.05,
    ):
        from collaboration.pipeline_events import PipelineEvents

        self.events = PipelineEvents()
        self.script = list(script)
        self.fail = fail
        self.terminal_error = terminal_error
        self.agent_sleep = agent_sleep

        self.execute_calls = 0
        self.execute_started = threading.Event()
        self.finished = threading.Event()

        self._state = None

    def execute(self, state):
        self.execute_calls += 1
        self.execute_started.set()

        for agent in self.script:
            self.events.add(agent, "started")
            self.events.add(
                agent,
                "running",
                f"{agent} started (attempt 1)",
            )

            # A deliberate gap with NO events: this is the window a
            # heartbeat has to cover.
            time.sleep(self.agent_sleep)

            self.events.add(
                agent, "completed", duration=self.agent_sleep
            )
            self.events.add(
                agent,
                "success",
                f"{agent} completed (attempt 1)",
                duration=self.agent_sleep,
            )

        if self.terminal_error:
            raise RuntimeError(self.terminal_error)

        # A recorded build step is the authoritative build evidence.
        # Without one `build_success` is False and the route correctly
        # reports failure, so the success case must record it.
        execution_report = SimpleNamespace(
            command="npm run dev",
            exit_code=0 if not self.fail else 1,
            success=not self.fail,
            metadata={
                "build": {
                    "executed": True,
                    "success": not self.fail,
                    "command": "npm run build",
                    "exit_code": 0 if not self.fail else 1,
                },
                "run": {
                    "command": "npm run dev",
                },
            },
        )

        # SimpleNamespace rather than MagicMock: a missing attribute
        # raises instead of silently producing a truthy mock, which
        # would let a broken Project Card pass as success.
        self._state = SimpleNamespace(
            user_request=state.user_request,
            workspace=state.workspace,
            metadata={"workspace": state.workspace},
            status=(
                "workflow_completed"
                if not self.fail
                else "workflow_failed"
            ),
            execution_success=not self.fail,
            execution_report=execution_report,
            generated_files=[
                "package.json",
                "src/App.jsx",
            ],
            validation_report={"passed": not self.fail},
            # No tests were configured, so the card must not claim a
            # passing test run.
            test_report={},
            review_report=None,
            project_info=None,
            project_context=None,
            project_manifest=None,
            project_name="Test Project",
            errors=(
                ["Executor failed to start the app."]
                if self.fail
                else []
            ),
            fix_attempts=1 if self.fail else 0,
        )

        self.finished.set()

        return self._state

    def stream_events(self):
        for event in self.events.summary():
            yield event


def override(controller):
    app.dependency_overrides[routes_module.get_controller] = (
        lambda: controller
    )


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    """Isolate the registry and use a short heartbeat by default."""
    routes_module._ACTIVE_RUNS.clear()
    app.dependency_overrides.clear()

    monkeypatch.setattr(
        routes_module.settings,
        "SSE_HEARTBEAT_INTERVAL",
        0.1,
    )

    yield

    routes_module._ACTIVE_RUNS.clear()
    app.dependency_overrides.clear()


# ============================================================
# Raw stream harness
# ============================================================

class Stream:
    """Parsed result of one streamed request."""

    def __init__(self):
        self.frames = []
        self.comments = []
        self.raw = ""
        self.headers = {}
        self.arrivals = []

    @property
    def terminal(self):
        """The single non-agent completion/failure frame."""

        return [
            f for f in self.frames
            if f.get("event") in ("completed", "failed")
            and not f.get("agent")
        ]

    @property
    def agent_frames(self):
        return [f for f in self.frames if f.get("agent")]

    @property
    def errors(self):
        return [
            f for f in self.frames if f.get("event") == "error"
        ]

    def agent_names(self):
        names = []
        for f in self.agent_frames:
            if f["agent"] not in names:
                names.append(f["agent"])
        return names


def post_stream(client, payload, on_chunk=None):
    """
    POST with a genuinely streaming read, parsing SSE framing.

    `client.post()` would buffer the whole body first, so arrival
    order and timing could not be observed.
    """
    result = Stream()

    with client.stream("POST", ENDPOINT, json=payload) as response:
        result.headers = dict(response.headers)

        buffer = ""

        for chunk in response.iter_text():
            if on_chunk:
                on_chunk(chunk)

            result.raw += chunk
            buffer += chunk

            while "\n\n" in buffer:
                block, buffer = buffer.split("\n\n", 1)
                block = block.strip()

                if not block:
                    continue

                result.arrivals.append(time.monotonic())

                if block.startswith(":"):
                    result.comments.append(block)
                    continue

                for line in block.splitlines():
                    line = line.strip()
                    if line.startswith("data:"):
                        result.frames.append(
                            json.loads(line[5:].strip())
                        )

    return result


def parse_blocks(blocks):
    """
    Parse SSE text already split into yielded blocks.

    Mirrors the parser in post_stream, for use with the direct ASGI
    driver where blocks arrive as the route yields them.
    """
    result = Stream()
    buffer = ""

    for block in blocks:
        result.raw += block
        result.arrivals.append(time.monotonic())
        buffer += block

        while "\n\n" in buffer:
            frame, buffer = buffer.split("\n\n", 1)
            frame = frame.strip()

            if not frame:
                continue

            if frame.startswith(":"):
                result.comments.append(frame)
                continue

            for line in frame.splitlines():
                line = line.strip()
                if line.startswith("data:"):
                    result.frames.append(
                        json.loads(line[5:].strip())
                    )

    return result


def drive(payload, controller, on_block=None):
    """
    Invoke the route and iterate its body exactly as an ASGI server
    would, block by block.

    Necessary because Starlette's TestClient funnels the whole body
    through one BytesIO before returning, which makes delivery timing
    and request concurrency impossible to observe.
    """

    async def main():
        response = await routes_module.generate_stream(
            payload,
            controller=controller,
        )

        blocks = []

        async for block in response.body_iterator:
            if on_block:
                on_block(block)
            blocks.append(block)

        return response, blocks

    response, blocks = asyncio.run(main())

    result = parse_blocks(blocks)
    result.headers = dict(response.headers)

    return result


def run_request(controller, payload, on_chunk=None):
    """
    Drive one full request through the route.

    Used by the content/schema assertions, where the exact delivery
    cadence does not matter.
    """
    return drive(payload, controller, on_chunk)


# ============================================================
# 1. Streams before workflow completion
# ============================================================

def test_first_agent_event_arrives_before_workflow_finishes():
    """
    The core regression: an agent event must be produced before the
    workflow finishes.

    Previously execute() ran to completion before the first yield, so
    nothing was emitted until the very end.
    """
    controller = FakeController(
        ["Planner", "Coder", "Tester"],
        agent_sleep=0.5,
    )

    seen = {}

    def on_block(block):
        if "Planner" in block and "t" not in seen:
            seen["t"] = time.monotonic()
            # Was the workflow still executing at this moment?
            seen["finished"] = controller.finished.is_set()

    result = drive(
        {"prompt": "Build a test app"},
        controller,
        on_block,
    )

    assert seen, "no agent event was produced at all"
    assert seen["finished"] is False, (
        "agent events were only produced after the workflow "
        "finished: the stream is still buffered"
    )

    assert result.agent_frames
    assert result.terminal


def test_events_are_produced_steadily_not_in_one_batch():
    """
    Agent events must arrive spread across the run, not all at the
    end. Each agent contributes four transitions with real gaps.
    """
    controller = FakeController(
        ["Planner", "Workspace", "Coder"],
        agent_sleep=0.25,
    )

    stamps = {}

    def on_block(block):
        if '"agent"' in block:
            stamps.setdefault("times", []).append(time.monotonic())

    result = drive(
        {"prompt": "Build a test app"},
        controller,
        on_block,
    )

    times = stamps.get("times", [])

    assert len(times) == 12

    # The first agent transition must be measurably earlier than the
    # last, which is only true if frames were emitted during the run.
    assert times[-1] - times[0] > 0.5, (
        "all agent frames were emitted within a single burst: "
        "the response is still buffered"
    )

    assert result.terminal


def test_accepted_event_precedes_agent_events():
    controller = FakeController(["Planner", "Coder"])

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert result.frames[0]["event"] == "accepted"
    assert result.frames[0]["request_id"]

    accepted_index = 0
    first_agent_index = next(
        i for i, f in enumerate(result.frames) if f.get("agent")
    )

    assert accepted_index < first_agent_index


def test_all_agent_events_precede_the_terminal_frame():
    controller = FakeController(
        ["Planner", "Workspace", "Coder", "Validator"],
        agent_sleep=0.15,
    )

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert len(result.terminal) == 1

    terminal_index = result.frames.index(result.terminal[0])
    agent_indexes = [
        i for i, f in enumerate(result.frames) if f.get("agent")
    ]

    assert agent_indexes
    assert max(agent_indexes) < terminal_index, (
        "an agent event arrived after the terminal frame"
    )


def test_every_pipeline_agent_is_reported():
    agents = [
        "Planner",
        "Workspace",
        "Coder",
        "Validator",
        "Tester",
        "Executor",
        "Reviewer",
    ]

    controller = FakeController(agents)

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert result.agent_names() == agents


def test_repair_agents_are_reported_when_they_appear():
    """Fixer/repair stages are shown when the backend reports them."""
    controller = FakeController(
        ["Planner", "Coder", "Validator", "Fixer", "Reviewer"]
    )

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert "Fixer" in result.agent_names()


def test_agent_status_transitions_are_real():
    controller = FakeController(["Planner"])

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    events = [
        f["event"] for f in result.agent_frames
    ]

    assert events == ["started", "running", "completed", "success"]


# ============================================================
# 2. Heartbeats during a long agent
# ============================================================

def test_heartbeats_arrive_while_agents_are_still_running():
    """
    A slow agent must produce keep-alive comments while it is still
    working, otherwise the socket looks dead.
    """
    controller = FakeController(
        ["Planner", "Coder"],
        agent_sleep=0.9,
    )

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert result.comments, "no keep-alive comments were sent"
    assert any("keep-alive" in c for c in result.comments)

    # Heartbeats must outnumber the few agent events, proving the
    # socket was kept warm through the silence.
    assert len(result.comments) >= len(result.agent_frames)


def test_heartbeat_interval_is_configurable(monkeypatch):
    """The interval comes from settings, not a hard-coded constant."""
    monkeypatch.setattr(
        routes_module.settings,
        "SSE_HEARTBEAT_INTERVAL",
        0.15,
    )

    controller = FakeController(["Coder"], agent_sleep=0.8)

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert result.frames[0]["heartbeat_interval"] == 0.15
    assert result.comments, (
        "a 0.15s interval must heartbeat inside 0.8s of silence"
    )


def test_heartbeats_stop_after_completion():
    controller = FakeController(["Planner"])

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    # The terminal frame is the last block; nothing may follow it.
    assert result.raw.rstrip().endswith("}")
    assert not result.raw.endswith("\n\n\n")


def test_default_heartbeat_interval_is_well_chosen():
    """
    The shipped default must sit in the 10-15s window: short enough
    to stay under typical proxy/client idle timeouts, long enough
    not to flood the stream.

    Reads the declared default rather than the live value, because the
    suite fixture overrides the instance attribute to keep tests fast.
    """
    declared = type(routes_module.settings).model_fields[
        "SSE_HEARTBEAT_INTERVAL"
    ].default

    assert declared == 12.0
    assert 10.0 <= declared <= 15.0


# ============================================================
# 3. Heartbeats are not progress and not terminal output
# ============================================================

def test_heartbeats_are_comments_not_data_frames():
    """
    A heartbeat must never be a data frame, so a conforming SSE
    client can never mistake it for agent progress or a log line.
    """
    controller = FakeController(
        ["Planner", "Coder"],
        agent_sleep=0.6,
    )

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert result.comments

    for frame in result.frames:
        assert frame.get("event") != "keep-alive"
        assert frame.get("agent") != "keep-alive"

    # Heartbeats added no agent transitions.
    assert len(result.agent_frames) == 4 * 2


def test_heartbeats_do_not_advance_agent_status():
    controller = FakeController(["Planner"], agent_sleep=0.6)

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    planner = [
        f for f in result.agent_frames if f["agent"] == "Planner"
    ]

    # Exactly the four real transitions, unchanged by heartbeats.
    assert [f["event"] for f in planner] == [
        "started",
        "running",
        "completed",
        "success",
    ]


# ============================================================
# 4. Exactly one terminal event
# ============================================================

def test_completion_event_sent_exactly_once():
    controller = FakeController(
        ["Planner", "Coder", "Validator", "Tester"],
        agent_sleep=0.35,
    )

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert len(result.terminal) == 1
    assert result.terminal[0]["event"] == "completed"
    assert result.terminal[0]["success"] is True


def test_failure_produces_truthful_failure_result():
    """
    A failed workflow reports failure, and the frontend is never
    allowed to override it, so the backend's own semantics are
    asserted directly.
    """
    controller = FakeController(
        ["Planner", "Coder", "Executor"],
        fail=True,
        agent_sleep=0.05,
    )

    result = run_request(
        controller,
        {"prompt": "Build a broken test app"},
    )

    assert len(result.terminal) == 1
    assert result.terminal[0]["event"] == "failed"
    assert result.terminal[0]["success"] is False

    project = result.terminal[0]["project"]

    assert project["success"] is False
    assert project["errors"]
    assert project["fix_attempts"] == 1
    assert project["build_success"] is False


def test_workflow_exception_becomes_single_error_frame():
    controller = FakeController(
        ["Planner"],
        terminal_error="Ollama refused the request",
    )

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert len(result.errors) == 1
    assert "Ollama refused" in result.errors[0]["message"]

    # No completion frame may follow an error frame.
    assert result.terminal == []


def test_success_is_not_claimed_without_a_successful_build():
    """
    Reaching the end of a workflow is not success. Without build
    evidence the card must report failure.
    """
    controller = FakeController(["Planner", "Coder"])

    controller_execution = controller.execute

    def execute_without_build_report(state):
        result = controller_execution(state)
        result.execution_report = None
        result.execution_success = True
        return result

    controller.execute = execute_without_build_report

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert result.terminal[0]["success"] is False
    assert result.terminal[0]["project"]["build_success"] is False


# ============================================================
# 5. Duplicate-request prevention
# ============================================================

def test_duplicate_request_id_does_not_start_a_second_workflow():
    """
    The exact production failure: a retry after a read timeout
    started another full workflow. A repeated request id must be
    refused instead of re-running the pipeline.

    Requires a genuinely in-flight first request, so the route is
    driven directly rather than through the buffering TestClient.
    """
    controller = FakeController(
        ["Planner", "Coder"],
        agent_sleep=0.6,
    )

    request_id = "stable-request-id"

    async def scenario():
        first = await routes_module.generate_stream(
            {
                "prompt": "Build a test app",
                "request_id": request_id,
            },
            controller=controller,
        )

        first_iter = first.body_iterator.__aiter__()

        # Take the acceptance frame, then let the loop run the worker.
        first_blocks = [await first_iter.__anext__()]

        deadline = time.monotonic() + 10
        while (
            not controller.execute_started.is_set()
            and time.monotonic() < deadline
        ):
            await asyncio.sleep(0.01)

        second = await routes_module.generate_stream(
            {
                "prompt": "Build a test app",
                "request_id": request_id,
            },
            controller=controller,
        )

        second_blocks = [
            b async for b in second.body_iterator
        ]

        async for block in first_iter:
            first_blocks.append(block)

        return parse_blocks(first_blocks), parse_blocks(
            second_blocks
        )

    first, second = asyncio.run(scenario())

    assert len(second.errors) == 1, (
        f"expected a duplicate refusal, got {second.frames}"
    )
    assert second.errors[0]["code"] == "duplicate_request"
    assert second.errors[0]["request_id"] == request_id

    # The refused request must not have streamed agent activity.
    assert second.agent_frames == []

    # The original run still completed normally, exactly once.
    assert first.terminal
    assert first.terminal[0]["event"] == "completed"

    # And only one workflow ever ran.
    assert controller.execute_calls == 1


def test_distinct_request_ids_are_allowed_sequentially():
    controller = FakeController(["Planner"])

    override(controller)

    client = TestClient(app)

    for request_id in ("run-a", "run-b"):
        result = post_stream(
            client,
            {
                "prompt": "Build a test app",
                "request_id": request_id,
            },
        )

        assert not [
            f for f in result.errors
            if f.get("code") == "duplicate_request"
        ]
        assert result.terminal

    assert controller.execute_calls == 2


def test_registry_released_after_a_run():
    """A finished run must not block the same id forever."""
    controller = FakeController(["Planner"])

    result = run_request(
        controller,
        {
            "prompt": "Build a test app",
            "request_id": "reusable",
        },
    )

    assert result.terminal
    assert "reusable" not in routes_module._ACTIVE_RUNS

    again = run_request(
        controller,
        {
            "prompt": "Build a test app",
            "request_id": "reusable",
        },
    )

    assert not [
        f for f in again.errors
        if f.get("code") == "duplicate_request"
    ]
    assert again.terminal


def test_missing_request_id_is_generated_per_request():
    controller = FakeController(["Planner", "Coder"])

    ids = []

    for _ in range(2):
        result = run_request(
            controller,
            {"prompt": "Build a test app"},
        )
        ids.append(result.frames[0]["request_id"])

    assert ids[0] != ids[1], (
        "two distinct submissions must not collide on one id"
    )
    assert controller.execute_calls == 2


# ============================================================
# 6. Client disconnect cleanup
# ============================================================

def test_client_disconnect_releases_the_registry():
    """
    A disconnecting client must not leave the run registered, or the
    id would be refused forever afterwards.
    """
    controller = FakeController(
        ["Planner", "Coder"],
        agent_sleep=1.2,
    )

    override(controller)

    with TestClient(app).stream(
        "POST",
        ENDPOINT,
        json={
            "prompt": "Build a test app",
            "request_id": "abandoned",
        },
    ) as response:
        for _ in response.iter_text():
            break  # disconnect immediately

    deadline = time.monotonic() + 15

    while (
        "abandoned" in routes_module._ACTIVE_RUNS
        and time.monotonic() < deadline
    ):
        time.sleep(0.05)

    assert "abandoned" not in routes_module._ACTIVE_RUNS, (
        "the in-flight registry leaked an entry after disconnect"
    )


def test_disconnect_does_not_leave_a_subscriber_attached():
    controller = FakeController(["Planner", "Coder"], agent_sleep=0.6)

    override(controller)

    with TestClient(app).stream(
        "POST",
        ENDPOINT,
        json={
            "prompt": "Build a test app",
            "request_id": "dropped",
        },
    ) as response:
        for _ in response.iter_text():
            break

    deadline = time.monotonic() + 15

    while (
        controller.events._subscribers
        and time.monotonic() < deadline
    ):
        time.sleep(0.05)

    assert controller.events._subscribers == {}


def test_subscriber_is_removed_after_a_normal_run():
    controller = FakeController(["Planner", "Coder"])

    run_request(
        controller,
        {
            "prompt": "Build a test app",
            "request_id": "cleanup",
        },
    )

    assert controller.events._subscribers == {}


# ============================================================
# 7. Existing contract preserved
# ============================================================

def test_prompt_key_still_accepted():
    controller = FakeController(["Planner"])

    result = run_request(
        controller,
        {"prompt": "Build a React dashboard"},
    )

    assert (
        result.terminal[0]["project"]["description"]
        == "Build a React dashboard"
    )


def test_user_request_key_still_accepted():
    controller = FakeController(["Planner"])

    result = run_request(
        controller,
        {"user_request": "Build a React dashboard"},
    )

    assert (
        result.terminal[0]["project"]["description"]
        == "Build a React dashboard"
    )


def test_empty_prompt_still_reports_an_error():
    controller = FakeController(["Planner"])

    result = run_request(controller, {"prompt": "   "})

    assert len(result.errors) == 1
    assert "prompt" in result.errors[0]["data"]["message"]
    assert controller.execute_calls == 0


def test_chat_short_circuit_still_skips_the_engine(monkeypatch):
    """A conversational message is answered without the pipeline."""
    services = MagicMock()
    services.llm.generate.return_value = "Hi! I am LoqAI."

    monkeypatch.setattr(
        routes_module, "get_services", lambda: services
    )

    controller = FakeController(["Planner"])

    result = run_request(
        controller,
        {"prompt": "Explain what LoqAI does."},
    )

    assert (
        result.terminal[0]["data"]["message"]
        == "Hi! I am LoqAI."
    )
    assert controller.execute_calls == 0


def test_project_card_schema_is_unchanged():
    """Every documented Project Card field is still present."""
    controller = FakeController(
        ["Planner", "Coder", "Tester", "Reviewer"]
    )

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    terminal = result.terminal[0]
    project = terminal["project"]

    for field in (
        "project_name",
        "project_location",
        "description",
        "technologies",
        "files_created",
        "run_commands",
        "suggestions",
        "url",
        "port",
        "tests_passed",
        "tests_available",
        "tests_run",
        "tests_reason",
        "build_success",
        "build_command",
        "build_exit_code",
        "run_command",
        "execution_success",
        "reviewer_status",
        "validation_passed",
        "success",
        "errors",
        "fix_attempts",
    ):
        assert field in project, f"missing field: {field}"

    assert terminal["workspace"]
    assert terminal["files"] == project["files_created"]


def test_build_and_run_commands_are_reported_separately():
    """
    A dev-server launch is never presented as the production build.
    """
    controller = FakeController(["Planner", "Executor"])

    result = run_request(
        controller,
        {"prompt": "Build a React app"},
    )

    project = result.terminal[0]["project"]

    assert project["build_command"] == "npm run build"
    assert project["run_command"] == "npm run dev"
    assert project["build_command"] != project["run_command"]


def test_unavailable_tests_are_not_reported_as_passing():
    controller = FakeController(["Planner", "Tester"])

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    project = result.terminal[0]["project"]

    assert project["tests_available"] is False
    assert project["tests_passed"] is False


def test_response_headers_disable_proxy_buffering():
    controller = FakeController(["Planner"])

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    headers = {k.lower(): v for k, v in result.headers.items()}

    assert "text/event-stream" in headers["content-type"]
    assert headers["x-accel-buffering"] == "no"
    assert "no-cache" in headers["cache-control"]
    assert "no-transform" in headers["cache-control"]


def test_frames_use_valid_sse_framing():
    controller = FakeController(["Planner", "Coder"])

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert result.raw.endswith("\n\n")

    for block in result.raw.split("\n\n"):
        block = block.strip()

        if not block or block.startswith(":"):
            continue

        assert block.startswith("data:")

        json.loads(block[5:].strip())  # must be valid JSON


def test_heartbeat_comments_use_valid_sse_comment_syntax():
    controller = FakeController(["Planner"], agent_sleep=0.5)

    result = run_request(
        controller,
        {"prompt": "Build a test app"},
    )

    assert result.comments

    for comment in result.comments:
        # A conforming SSE comment starts with a colon.
        assert comment.startswith(": keep-alive")