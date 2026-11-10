"""Assistant intent detection: personal vs Developer Mode.

Reuses the existing ``routing.fast_intent_classifier.FastIntentClassifier``
for Developer Mode signals (coding, review, execution, repository, ...).
Everything that is not a Developer Mode signal is treated as a Personal
Assistant concern (chat, tasks, notes).

Developer Mode intents are preserved exactly as-is and routed to the
existing CollaborationEngine. Personal intents never touch the
CollaborationEngine.
"""

from __future__ import annotations

import re

from routing.fast_intent_classifier import FastIntentClassifier
from routing.intents import Intent


class AssistantIntent(str, __import__("enum").Enum):
    DEVELOPER = "developer"
    PERSONAL_CHAT = "personal_chat"
    PERSONAL_TASK = "personal_task"
    PERSONAL_NOTE = "personal_note"
    UNKNOWN = "unknown"


# Task-related signals.
_TASK_PATTERNS = [
    r"\btask\b", r"\btodo\b", r"\breminder\b", r"\bremember\b",
    r"\bto ?do\b", r"\bcreate ?a ?task\b", r"\badd ?a ?task\b",
    r"\bmy tasks\b", r"\btask list\b",
]

# Note-related signals.
_NOTE_PATTERNS = [
    r"\bnote\b", r"\bnotes\b", r"\b jot\b", r"\bwrite ?down\b",
    r"\bmy notes\b", r"\btake ?a ?note\b", r"\badd ?a ?note\b",
]

# Developer-mode intents that must reach the existing CollaborationEngine.
_DEVELOPER_INTS = {
    Intent.CODING, Intent.REVIEW, Intent.EXECUTION,
    Intent.DOCUMENTATION, Intent.REPOSITORY, Intent.ARCHITECTURE,
}


class AssistantIntentRouter:
    def __init__(self) -> None:
        self._classifier = FastIntentClassifier()

    def classify(self, text: str) -> AssistantIntent:
        """Classify ``text`` into a developer or personal assistant intent."""
        text = (text or "").strip()
        if not text:
            return AssistantIntent.UNKNOWN

        # Developer-mode signals take precedence and reach the existing
        # CollaborationEngine unchanged.
        dev_intent = self._classifier.classify(text)
        if dev_intent in _DEVELOPER_INTS:
            return AssistantIntent.DEVELOPER

        lower = text.lower()

        # Personal task management.
        if any(re.search(p, lower) for p in _TASK_PATTERNS):
            return AssistantIntent.PERSONAL_TASK

        # Personal notes.
        if any(re.search(p, lower) for p in _NOTE_PATTERNS):
            return AssistantIntent.PERSONAL_NOTE

        # Everything else is a personal conversation.
        return AssistantIntent.PERSONAL_CHAT
