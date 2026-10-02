"""
Regression tests for the software-generation intent fix.

Root cause: a build request that reached `/api/generate-stream` with
an empty prompt was silently classified CHAT, so the autonomous
Planner -> Coder -> Validator -> Tester -> Executor -> Reviewer
workflow never ran and a generic greeting was returned.
"""

import json

from queue import Queue
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

import api.routes as routes_module
from api.app import app
from routing.fast_intent_classifier import FastIntentClassifier
from routing.intents import Intent


JARVIS = "Build a professional UI for Jarvis in React."


def _subscribable_controller():
    """
    A controller mock that honours the live-event contract.

    `/api/generate-stream` subscribes to the controller's event stream
    so it can forward agent progress while the workflow runs, and
    requires `subscribe()` to return a `(subscriber_id, queue)` pair.
    A bare MagicMock returns a Mock, which cannot be unpacked, so the
    contract is set up explicitly here.
    """
    controller = MagicMock()

    channel = Queue()
    controller.events.subscribe.return_value = (1, channel)
    controller.events.unsubscribe.return_value = None

    return controller


def _stream_payloads(response):
    events = []
    for line in response.text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            events.append(json.loads(line[5:].strip()))
    return events


# -------------------------------------------------------------------------
# required CODING classifications
# -------------------------------------------------------------------------

CODING_CASES = [
    JARVIS,
    "Create a React application.",
    "Build a FastAPI backend.",
    "Create a Django project.",
    "Develop a Python application.",
    "Implement authentication in my project.",
    "Add a feature to an existing codebase.",
    "Fix a bug in my project.",
]


def test_build_requests_classify_as_coding():
    classifier = FastIntentClassifier()

    for prompt in CODING_CASES:
        assert classifier.classify(prompt) == Intent.CODING, (
            f"{prompt!r} was not classified CODING"
        )


# -------------------------------------------------------------------------
# genuine conversation stays CHAT
# -------------------------------------------------------------------------

CHAT_CASES = [
    "Hello",
    "How are you?",
    "What can you do?",
    "Explain React.",
    "Explain what React is.",
    "Tell me a joke.",
    "What is Python?",
    "Explain my project.",
]


def test_conversational_requests_stay_chat():
    classifier = FastIntentClassifier()

    for prompt in CHAT_CASES:
        assert classifier.classify(prompt) == Intent.CHAT, (
            f"{prompt!r} was not classified CHAT"
        )


# -------------------------------------------------------------------------
# general signals, not one hardcoded sentence
# -------------------------------------------------------------------------

def test_classifier_uses_general_signals_not_exact_sentence():
    classifier = FastIntentClassifier()

    # Same intent with the framework name removed.
    assert classifier.classify(
        "Build a professional UI for the analytics team."
    ) == Intent.CODING

    # A framework mention alone is not enough (it stays a question).
    assert classifier.classify(
        "Explain React."
    ) == Intent.CHAT

    # A weak action verb needs a software noun.
    assert classifier.classify("Make me a joke.") == Intent.CHAT
    assert classifier.classify(
        "Add authentication to my app."
    ) == Intent.CODING


def test_blank_prompt_is_not_chat():
    """
    An empty request must not be answered conversationally.

    Returning CHAT for "" masked the real fault: no prompt arrived.
    """
    classifier = FastIntentClassifier()

    assert classifier.classify("") == Intent.UNKNOWN
    assert classifier.classify("   ") == Intent.UNKNOWN


# -------------------------------------------------------------------------
# route behaviour
# -------------------------------------------------------------------------

def test_user_request_key_reaches_engine(monkeypatch):
    """
    A client sending `user_request` must reach the engine.

    Previously only `prompt` was read, so `user_request` produced an
    empty prompt that fell through to the chat branch.
    """

    services = MagicMock()
    services.llm.generate.return_value = "unused"
    monkeypatch.setattr(
        routes_module, "get_services", lambda: services
    )

    state = MagicMock()
    state.execution_success = True
    state.generated_files = []

    controller = _subscribable_controller()
    controller.execute.return_value = state
    controller.stream_events.return_value = iter([])

    app.dependency_overrides[routes_module.get_controller] = (
        lambda: controller
    )
    try:
        response = TestClient(app).post(
            "/api/generate-stream",
            json={"user_request": JARVIS},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    controller.execute.assert_called_once()

    forwarded = controller.execute.call_args[0][0]
    assert forwarded.user_request == JARVIS


def test_prompt_key_still_reaches_engine(monkeypatch):

    services = MagicMock()
    services.llm.generate.return_value = "unused"
    monkeypatch.setattr(
        routes_module, "get_services", lambda: services
    )

    state = MagicMock()
    state.execution_success = True
    state.generated_files = []

    controller = _subscribable_controller()
    controller.execute.return_value = state
    controller.stream_events.return_value = iter([])

    app.dependency_overrides[routes_module.get_controller] = (
        lambda: controller
    )
    try:
        response = TestClient(app).post(
            "/api/generate-stream",
            json={"prompt": JARVIS},
        )
    finally:
        app.dependency_overrides.clear()

    controller.execute.assert_called_once()
    assert (
        controller.execute.call_args[0][0].user_request == JARVIS
    )


def test_missing_prompt_is_reported_not_answered_as_chat(monkeypatch):
    """
    A request with no text must produce a clear error, never a chat
    reply and never an empty autonomous run.
    """

    services = MagicMock()
    services.llm.generate.return_value = "Should not be used."
    monkeypatch.setattr(
        routes_module, "get_services", lambda: services
    )

    controller = MagicMock()
    app.dependency_overrides[routes_module.get_controller] = (
        lambda: controller
    )
    try:
        response = TestClient(app).post(
            "/api/generate-stream",
            json={},
        )
    finally:
        app.dependency_overrides.clear()

    events = _stream_payloads(response)

    assert events
    assert events[0]["event"] == "error"
    assert events[0]["success"] is False
    assert "prompt" in events[0]["data"]["message"]

    controller.execute.assert_not_called()
    services.llm.generate.assert_not_called()
