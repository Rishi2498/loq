"""Chat intent short-circuits the autonomous engine on /api/generate-stream."""
import json
from pathlib import Path
from queue import Queue
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

import api.routes as routes_module
from api.app import app
from config.settings import settings


def _stream_payloads(response):
    events = []
    for line in response.text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            events.append(json.loads(line[5:].strip()))
    return events


def _mock_services(monkeypatch, reply):
    services = MagicMock()
    services.llm.generate.return_value = reply
    monkeypatch.setattr(routes_module, "get_services", lambda: services)
    return services


def _exploding_controller(monkeypatch):
    controller = MagicMock()
    controller.execute.side_effect = AssertionError(
        "engine must not run for chat"
    )
    app.dependency_overrides[routes_module.get_controller] = (
        lambda: controller
    )
    return controller


def _subscribable_controller():
    """
    A controller mock that honours the live-event contract.

    `/api/generate-stream` now subscribes to the controller's event
    stream so it can forward agent progress while the workflow runs,
    and requires `subscribe()` to return a `(subscriber_id, queue)`
    pair. A bare MagicMock returns a Mock, which cannot be unpacked,
    so the contract is set up explicitly here.
    """
    controller = MagicMock()

    channel = Queue()
    controller.events.subscribe.return_value = (1, channel)
    controller.events.unsubscribe.return_value = None

    return controller


def test_chat_greeting_skips_engine(monkeypatch):
    _mock_services(monkeypatch, "Hey! I am LoqAI. How can I help?")
    controller = _exploding_controller(monkeypatch)
    try:
        response = TestClient(app).post(
            "/api/generate-stream",
            json={"prompt": "hi"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    completed = [
        e for e in _stream_payloads(response)
        if e.get("event") == "completed"
    ]
    assert len(completed) == 1
    assert (
        completed[0]["data"]["message"]
        == "Hey! I am LoqAI. How can I help?"
    )
    controller.execute.assert_not_called()


def test_conversational_question_skips_engine(monkeypatch):
    _mock_services(monkeypatch, "I am LoqAI.")
    controller = _exploding_controller(monkeypatch)
    try:
        response = TestClient(app).post(
            "/api/generate-stream",
            json={"prompt": "Hey hi, are you getting me?"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    controller.execute.assert_not_called()
    completed = [
        e for e in _stream_payloads(response)
        if e.get("event") == "completed"
    ]
    assert completed[0]["data"]["message"] == "I am LoqAI."


def test_build_request_still_uses_engine(monkeypatch):
    _mock_services(monkeypatch, "unused")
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
            json={"prompt": "Build a FastAPI hello world app"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    controller.execute.assert_called_once()


CHAT_CASES = [
    "Hey hi, are you getting me?",
    "Explain what LoqAI does.",
    "What is Python?",
    "What is FastAPI?",
    "Explain Docker.",
    "Explain my project.",
]

PIPELINE_CASES = [
    ("Build me a FastAPI hello-world application.", "coding"),
    ("Fix the login bug in my application.", "review"),
    ("Add dark mode to my React application.", "coding"),
    ("Create a Django project.", "coding"),
]


def test_user_chat_cases_never_touch_engine(monkeypatch):
    _mock_services(monkeypatch, "Hello! How can I help?")
    controller = _exploding_controller(monkeypatch)
    # Watch the real configured workspace (absolute), not a
    # CWD-relative "workspace" directory.
    workspace_root = Path(settings.WORKSPACE)
    before = set(workspace_root.iterdir()) \
        if workspace_root.exists() else set()
    try:
        for prompt in CHAT_CASES:
            response = TestClient(app).post(
                "/api/generate-stream",
                json={"prompt": prompt},
            )
            assert response.status_code == 200
            completed = [
                e for e in _stream_payloads(response)
                if e.get("event") == "completed"
            ]
            assert completed, prompt
    finally:
        app.dependency_overrides.clear()
    controller.execute.assert_not_called()
    # CHAT must not allocate workspace directories either.
    after = set(workspace_root.iterdir()) \
        if workspace_root.exists() else set()
    assert after == before


def test_user_pipeline_cases_reach_engine(monkeypatch):
    _mock_services(monkeypatch, "unused")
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
        for prompt, _ in PIPELINE_CASES:
            response = TestClient(app).post(
                "/api/generate-stream",
                json={"prompt": prompt},
            )
            assert response.status_code == 200
    finally:
        app.dependency_overrides.clear()
    assert controller.execute.call_count == len(PIPELINE_CASES)


def test_classifier_intents_for_all_ten_cases():
    from routing.fast_intent_classifier import FastIntentClassifier
    from routing.intents import Intent

    classifier = FastIntentClassifier()

    assert classifier.classify("Hey hi, are you getting me?") == Intent.CHAT
    assert classifier.classify("Explain what LoqAI does.") == Intent.CHAT
    assert classifier.classify("What is Python?") == Intent.CHAT
    assert classifier.classify("What is FastAPI?") == Intent.CHAT
    assert classifier.classify("Explain Docker.") == Intent.CHAT
    assert classifier.classify("Explain my project.") == Intent.CHAT

    assert classifier.classify(
        "Build me a FastAPI hello-world application.") == Intent.CODING
    assert classifier.classify(
        "Fix the login bug in my application.") == Intent.CODING
    assert classifier.classify(
        "Add dark mode to my React application.") == Intent.CODING
    assert classifier.classify(
        "Create a Django project.") == Intent.CODING
