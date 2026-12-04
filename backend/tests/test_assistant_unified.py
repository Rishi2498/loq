"""Unified assistant: routing, memory, reminders, restart recovery, voice.

Stdlib + pytest only (no fastapi/ollama), so it runs anywhere:
    pytest tests/test_assistant_unified.py --noconftest
"""

from datetime import timedelta

import pytest

from routing.fast_intent_classifier import FastIntentClassifier
from routing.intents import Intent
from services.assistant_service import (
    AssistantService,
    AssistantStore,
    INTEGRATION_MESSAGE,
    _now,
    parse_when,
)

classify = FastIntentClassifier().classify


def no_llm(**kwargs):
    raise AssertionError("this request must not call the LLM")


class FakeLLM:
    def __init__(self, reply="ok"):
        self.reply = reply
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self.reply


@pytest.fixture
def svc(tmp_path):
    return AssistantService(AssistantStore(tmp_path))


# ------------------------------------------------------------- routing

@pytest.mark.parametrize("prompt,intent", [
    ("Remind me to call mom in 30 minutes", Intent.REMINDER),
    ("set a reminder for tomorrow at 9am", Intent.REMINDER),
    ("show my reminders", Intent.REMINDER),
    ("Remember that my dog is called Bruno", Intent.MEMORY),
    ("what do you remember about me?", Intent.MEMORY),
    ("check my gmail inbox", Intent.INTEGRATION),
    ("what's on my calendar tomorrow", Intent.INTEGRATION),
    ("research quantum computing daily at 8am", Intent.RESEARCH),
    ("look up the latest news on LLM inference", Intent.RESEARCH),
])
def test_assistant_intents_route_without_coding_pipeline(prompt, intent):
    assert classify(prompt) == intent


@pytest.mark.parametrize("prompt", [
    "Build a FastAPI hello-world application.",
    "Create a React application.",
    "Fix a bug in my project.",
    "build an email app",
    "Add authentication to my app.",
])
def test_coding_requests_still_reach_pipeline(prompt):
    assert classify(prompt) == Intent.CODING


@pytest.mark.parametrize("prompt", [
    "Hello", "What is Python?", "Explain React.", "Tell me a joke.",
    "write an email to my boss about the delay",
])
def test_conversation_stays_chat(prompt):
    assert classify(prompt) == Intent.CHAT


# ----------------------------------------------------------- time parsing

def test_parse_relative_and_clock_times():
    now = _now().replace(hour=10, minute=0, second=0, microsecond=0)

    due, repeat, task = parse_when("remind me to call mom in 30 minutes", now)
    assert due == now + timedelta(minutes=30) and repeat == 0
    assert task == "call mom"

    due, _, _ = parse_when("remind me at 5pm to stretch", now)
    assert (due.hour, due.minute) == (17, 0) and due.date() == now.date()

    due, _, _ = parse_when("remind me at 9am to stretch", now)
    assert due.date() == (now + timedelta(days=1)).date()  # already past

    due, _, _ = parse_when("remind me tomorrow at 7:30am to run", now)
    assert (due.hour, due.minute) == (7, 30)
    assert due.date() == (now + timedelta(days=1)).date()

    _, repeat, _ = parse_when("research AI news daily at 8am", now)
    assert repeat == 86400


# --------------------------------------------------------------- reminders

def test_reminder_needs_no_llm_and_dedupes(svc):
    reply = svc.respond("reminder", "remind me to call mom in 30 minutes",
                        "s", no_llm)
    assert "Reminder set" in reply
    assert len(svc.store.pending("reminder")) == 1

    listing = svc.respond("reminder", "show my reminders", "s", no_llm)
    assert "call mom" in listing

    assert "Cancelled 1" in svc.respond(
        "reminder", "cancel reminder call mom", "s", no_llm)
    assert svc.store.pending() == []


def test_duplicate_reminder_not_created_twice(svc):
    due = _now() + timedelta(hours=1)
    _, first = svc.store.add_task("reminder", "Pay rent", due)
    _, second = svc.store.add_task("reminder", "pay  rent!", due)
    assert first is True and second is False
    assert len(svc.store.pending()) == 1


def test_reminder_without_time_asks_instead_of_guessing(svc):
    reply = svc.respond("reminder", "remind me to call mom", "s", no_llm)
    assert "When should I remind you" in reply
    assert svc.store.pending() == []


# ------------------------------------------- restart recovery / no duplicates

def test_overdue_reminder_fires_once_after_restart(tmp_path):
    first = AssistantService(AssistantStore(tmp_path))
    first.store.add_task("reminder", "Submit report",
                         _now() - timedelta(hours=3))

    # "restart": brand-new objects over the same data directory
    second = AssistantService(AssistantStore(tmp_path))
    assert second.tick() == 1
    note = second.store.drain_outbox()[0]["text"]
    assert "Submit report" in note and "missed" in note

    third = AssistantService(AssistantStore(tmp_path))
    assert third.tick() == 0          # never fires twice
    assert third.store.drain_outbox() == []


def test_repeating_task_reschedules_not_duplicates(svc):
    svc.store.add_task("reminder", "Stand up", _now() - timedelta(minutes=1),
                       repeat=3600)
    assert svc.tick() == 1
    pending = svc.store.pending()
    assert len(pending) == 1
    assert pending[0]["due"] > _now().isoformat()
    assert svc.tick() == 0


def test_scheduled_research_runs_one_llm_call_and_reports(svc):
    reply = svc.respond("research", "research solid state batteries in 1 hour",
                        "s", no_llm)           # scheduling itself: no LLM
    assert "Scheduled research" in reply

    svc.store.add_task("research", "solid state batteries",
                       _now() - timedelta(seconds=5))
    llm = FakeLLM("battery briefing")
    assert svc.tick(generate=llm) == 1
    assert len(llm.calls) == 1
    assert "battery briefing" in svc.store.drain_outbox()[0]["text"]


# ------------------------------------------------------------------ memory

def test_memory_remember_recall_forget_without_llm(svc):
    assert svc.respond("memory", "Remember that my dog is called Bruno",
                       "s", no_llm) == "Saved."
    assert "already" in svc.respond(
        "memory", "remember that my dog is called bruno", "s", no_llm)
    assert "Bruno" in svc.respond(
        "memory", "what do you remember about me?", "s", no_llm)
    assert "Forgot 1" in svc.respond(
        "memory", "forget that my dog is called Bruno", "s", no_llm)
    assert "don't have any" in svc.respond(
        "memory", "what do you remember about me?", "s", no_llm)


def test_chat_uses_memory_history_and_skips_thinking(tmp_path):
    svc = AssistantService(AssistantStore(tmp_path))
    svc.respond("memory", "remember that my dog is called Bruno", "s", no_llm)

    llm = FakeLLM("Bruno is your dog.")
    svc.respond("chat", "What is my dog called?", "s", llm)
    call = llm.calls[0]
    assert "Bruno" in call["system_prompt"]
    assert call["think"] is False                 # latency: no reasoning tokens
    assert "Do NOT" not in call["system_prompt"]  # no false disclaimers

    # continuity, including across a restart
    restarted = AssistantService(AssistantStore(tmp_path))
    llm2 = FakeLLM("Yes.")
    restarted.respond("chat", "and what did I just ask?", "s", llm2)
    history = llm2.calls[0]["history"]
    assert [m["content"] for m in history] == [
        "What is my dog called?", "Bruno is your dog."]


def test_one_llm_call_per_chat_turn(svc):
    llm = FakeLLM()
    svc.respond("chat", "tell me about black holes", "s", llm)
    assert len(llm.calls) == 1


def test_integration_is_honest_and_makes_no_llm_call(svc):
    assert svc.respond("integration", "check my gmail", "s",
                       no_llm) == INTEGRATION_MESSAGE
    assert "not connected" in INTEGRATION_MESSAGE


# ------------------------------------------------------------------- voice

def test_wake_word_is_exact_phrase_and_honest_without_model(monkeypatch):
    from voice.wake_word import WakeWordDetector

    monkeypatch.delenv("LOQAI_WAKEWORD_MODEL", raising=False)
    d = WakeWordDetector()
    assert d.wake_word == "Hey LOQ"
    assert d.available is False and "LOQAI_WAKEWORD_MODEL" in d.reason
    assert d.detect([0] * 1280) is False        # never fires without a model


def test_wake_word_missing_model_file_reports_reason(tmp_path):
    from voice.wake_word import WakeWordDetector

    d = WakeWordDetector(str(tmp_path / "hey_loq.onnx"))
    assert d.available is False and "not found" in d.reason


def test_voice_defaults_are_local_only_with_push_to_talk():
    from voice.voice_settings import VoiceSettings

    s = VoiceSettings()
    assert (s.wake_word, s.local_only, s.push_to_talk) == ("Hey LOQ", True, True)
