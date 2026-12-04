"""Unified assistant layer: one conversation for chat, memory, reminders,
scheduled research and honest integration status.

Stdlib only. All state is persisted as small JSON files (atomic writes), so
conversation history, memory and reminders survive a restart. Reminders and
memory commands need NO LLM call; chat/research make exactly one.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

_UNITS = {
    "second": 1, "sec": 1, "minute": 60, "min": 60,
    "hour": 3600, "hr": 3600, "day": 86400, "week": 604800,
}
_REPEATS = (
    (r"\b(?:every day|daily|every morning)\b", 86400),
    (r"\b(?:every hour|hourly)\b", 3600),
    (r"\b(?:every week|weekly)\b", 604800),
)
_IN = re.compile(
    r"\bin (\d+|an?|one) ?(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b"
)
_AT = re.compile(r"\bat (\d{1,2})(?::(\d{2}))? ?(am|pm)?\b")
_TOMORROW = re.compile(r"\btomorrow\b")

HISTORY_LIMIT = 12          # messages kept per session
MEMORY_PROMPT_LIMIT = 5     # facts injected per chat turn


def _now() -> datetime:
    return datetime.now().astimezone()


def _atomic_write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


# ---------------------------------------------------------------- time parse

def parse_when(text: str, now: datetime | None = None):
    """Return (due, repeat_seconds, task_text). due is None if no time found."""
    now = now or _now()
    low = text.lower()
    repeat = 0
    for pattern, seconds in _REPEATS:
        if re.search(pattern, low):
            repeat = seconds
            low = re.sub(pattern, " ", low)
            break

    due = None
    m = _IN.search(low)
    if m:
        qty = 1 if m.group(1) in ("a", "an", "one") else int(m.group(1))
        unit = m.group(2).rstrip("s")
        due = now + timedelta(seconds=qty * _UNITS[unit])
        low = low.replace(m.group(0), " ")
    else:
        tomorrow = _TOMORROW.search(low)
        m = _AT.search(low)
        if tomorrow:
            low = _TOMORROW.sub(" ", low)
        if m:
            hour, minute = int(m.group(1)), int(m.group(2) or 0)
            meridiem = m.group(3)
            if meridiem == "pm" and hour < 12:
                hour += 12
            if meridiem == "am" and hour == 12:
                hour = 0
            if hour < 24 and minute < 60:
                due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if tomorrow or due <= now:
                    due += timedelta(days=1)
                low = low.replace(m.group(0), " ")
        elif tomorrow:
            due = (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)

    task = re.sub(r"\b(?:remind me|set (?:a |an )?reminder|research)\b( to| about| on)?", " ", low)
    task = re.sub(r"\s+", " ", task).strip(" ,.-")
    return due, repeat, task


# ------------------------------------------------------------------- stores

class AssistantStore:
    """Memory facts, reminders/scheduled tasks, outbox and conversations."""

    def __init__(self, base_dir: str | Path | None = None):
        self.dir = Path(
            base_dir
            or os.environ.get("LOQAI_DATA_DIR")
            or Path(__file__).resolve().parent.parent / ".loq" / "assistant"
        )
        self._lock = threading.RLock()

    def _p(self, name: str) -> Path:
        return self.dir / name

    # -- conversation continuity
    def history(self, session: str) -> list[dict]:
        with self._lock:
            return _read(self._p("conversations.json"), {}).get(session, [])

    def append(self, session: str, role: str, content: str) -> None:
        with self._lock:
            data = _read(self._p("conversations.json"), {})
            msgs = data.setdefault(session, [])
            msgs.append({"role": role, "content": content})
            data[session] = msgs[-HISTORY_LIMIT:]
            _atomic_write(self._p("conversations.json"), data)

    # -- persistent memory
    def remember(self, fact: str) -> bool:
        with self._lock:
            facts = _read(self._p("memory.json"), [])
            key = _norm(fact)
            if any(_norm(f["text"]) == key for f in facts):
                return False
            facts.append({"id": uuid.uuid4().hex[:8], "text": fact.strip(),
                          "ts": _now().isoformat()})
            _atomic_write(self._p("memory.json"), facts)
            return True

    def facts(self) -> list[dict]:
        return _read(self._p("memory.json"), [])

    def forget(self, needle: str) -> int:
        with self._lock:
            facts = _read(self._p("memory.json"), [])
            keep = [f for f in facts if _norm(needle) not in _norm(f["text"])]
            _atomic_write(self._p("memory.json"), keep)
            return len(facts) - len(keep)

    def relevant(self, query: str, k: int = MEMORY_PROMPT_LIMIT) -> list[str]:
        words = {w for w in _norm(query).split() if len(w) > 3}
        scored = []
        for f in self.facts():
            overlap = len(words & set(_norm(f["text"]).split()))
            if overlap:
                scored.append((overlap, f["text"]))
        scored.sort(key=lambda s: -s[0])
        return [t for _, t in scored[:k]]

    # -- reminders / scheduled tasks
    def add_task(self, kind: str, text: str, due: datetime, repeat: int = 0):
        """Returns (task, created). Duplicate kind+text+due-minute is a no-op."""
        with self._lock:
            tasks = _read(self._p("tasks.json"), [])
            key = hashlib.sha1(
                f"{kind}|{_norm(text)}|{due.strftime('%Y%m%d%H%M')}".encode()
            ).hexdigest()
            for t in tasks:
                if t["key"] == key and t["status"] == "pending":
                    return t, False
            task = {"id": uuid.uuid4().hex[:8], "key": key, "kind": kind,
                    "text": text, "due": due.isoformat(), "repeat": repeat,
                    "status": "pending", "last_fired": None}
            tasks.append(task)
            _atomic_write(self._p("tasks.json"), tasks)
            return task, True

    def pending(self, kind: str | None = None) -> list[dict]:
        return [t for t in _read(self._p("tasks.json"), [])
                if t["status"] == "pending" and (kind is None or t["kind"] == kind)]

    def cancel(self, needle: str) -> int:
        with self._lock:
            tasks = _read(self._p("tasks.json"), [])
            live = [t for t in tasks if t["status"] == "pending"]
            hits = [t for t in live if _norm(needle) and _norm(needle) in _norm(t["text"])]
            if not hits and len(live) == 1:
                hits = live
            for t in hits:
                t["status"] = "cancelled"
            _atomic_write(self._p("tasks.json"), tasks)
            return len(hits)

    def claim_due(self, now: datetime) -> list[dict]:
        """Atomically mark due tasks fired (or reschedule repeats) and return
        them. Because the claim happens under the lock before any work runs,
        a task can never fire twice - including after a restart."""
        fired = []
        with self._lock:
            tasks = _read(self._p("tasks.json"), [])
            for t in tasks:
                if t["status"] != "pending":
                    continue
                due = datetime.fromisoformat(t["due"])
                if due > now:
                    continue
                late = (now - due).total_seconds()
                fired.append({**t, "late_seconds": int(late)})
                t["last_fired"] = now.isoformat()
                if t["repeat"]:
                    nxt = due
                    while nxt <= now:
                        nxt += timedelta(seconds=t["repeat"])
                    t["due"] = nxt.isoformat()
                else:
                    t["status"] = "done"
            if fired:
                _atomic_write(self._p("tasks.json"), tasks)
        return fired

    # -- outbox (what the user has not yet seen)
    def notify(self, text: str) -> None:
        with self._lock:
            box = _read(self._p("outbox.json"), [])
            box.append({"id": uuid.uuid4().hex[:8], "ts": _now().isoformat(), "text": text})
            _atomic_write(self._p("outbox.json"), box)

    def drain_outbox(self) -> list[dict]:
        with self._lock:
            box = _read(self._p("outbox.json"), [])
            if box:
                _atomic_write(self._p("outbox.json"), [])
            return box


# ------------------------------------------------------------------ service

SYSTEM_PROMPT = (
    "You are LoqAI, one unified personal and engineering assistant. There "
    "are no separate modes: you chat, reason, plan, write code, remember "
    "facts, set reminders and schedule research in this same conversation. "
    "Build/fix/run requests for software are handed to the coding pipeline "
    "automatically. Gmail and calendar are NOT connected yet and you have "
    "no live web access in a plain reply; say so plainly if asked, and "
    "never claim an action you did not perform. Answer directly and concisely."
)

INTEGRATION_MESSAGE = (
    "Gmail and calendar access is not connected yet, so I can't read or "
    "change your mail or events. Connecting it needs Google OAuth "
    "credentials that you must create and authorise; nothing has been "
    "accessed."
)


class AssistantService:
    def __init__(self, store: AssistantStore | None = None):
        self.store = store or AssistantStore()

    # Entry point used by the API. `generate` is LLMService.generate.
    def respond(self, intent: str, prompt: str, session: str, generate, model=None) -> str:
        handler = {
            "reminder": self._reminder,
            "memory": self._memory,
            "integration": lambda p, s, g, m: INTEGRATION_MESSAGE,
            "research": self._research,
        }.get(intent)
        if handler:
            return handler(prompt, session, generate, model)
        return self._chat(prompt, session, generate, model)

    def _chat(self, prompt, session, generate, model, extra: str = "") -> str:
        facts = self.store.relevant(prompt)
        system = SYSTEM_PROMPT + extra
        if facts:
            system += "\nKnown facts about the user:\n- " + "\n- ".join(facts)
        reply = generate(
            model=model, system_prompt=system, user_prompt=prompt,
            history=self.store.history(session), think=False,
        )
        self.store.append(session, "user", prompt)
        self.store.append(session, "assistant", reply)
        return reply

    def _research(self, prompt, session, generate, model) -> str:
        due, repeat, task = parse_when(prompt)
        if due:
            _, created = self.store.add_task("research", task or prompt, due, repeat)
            return (f"Scheduled research '{task}' for {due:%Y-%m-%d %H:%M}"
                    f"{' (repeating)' if repeat else ''}. "
                    if created else "That research is already scheduled. ") + (
                "It runs on the local model without web access.")
        return self._chat(prompt, session, generate, model,
                          extra=" This is a research question: answer from "
                                "your own knowledge and say it is not "
                                "live-web verified.")

    def _memory(self, prompt, session, generate, model) -> str:
        low = prompt.lower()
        if re.search(r"\bforget\b", low):
            needle = re.sub(r"^.*?\bforget (?:that|about)?\s*", "", low).strip(" .")
            n = self.store.forget(needle)
            return f"Forgot {n} matching memor{'y' if n == 1 else 'ies'}."
        if re.search(r"what do you (?:remember|know)|do you remember", low):
            facts = self.store.facts()
            return ("I remember:\n- " + "\n- ".join(f["text"] for f in facts)
                    if facts else "I don't have any saved memories yet.")
        fact = re.sub(r"^\s*(?:remember|don'?t forget)\s*(?:that|to)?\s*", "",
                      prompt, flags=re.I).strip()
        if not fact:
            return "What should I remember?"
        return "Saved." if self.store.remember(fact) else "I already remember that."

    def _reminder(self, prompt, session, generate, model) -> str:
        low = prompt.lower()
        if re.search(r"\b(?:cancel|delete|remove)\b", low):
            needle = re.sub(r".*\breminder\b", "", low).strip(" .")
            n = self.store.cancel(needle)
            return f"Cancelled {n} reminder{'s' if n != 1 else ''}." if n else \
                "I couldn't find a matching reminder."
        if re.search(r"\b(?:list|show|what are)\b|\bmy reminders\b", low) and \
                not re.search(r"\bremind me\b", low):
            items = self.store.pending("reminder")
            return ("Your reminders:\n" + "\n".join(
                f"- {t['text']} ({datetime.fromisoformat(t['due']):%Y-%m-%d %H:%M})"
                for t in items)) if items else "You have no pending reminders."
        due, repeat, task = parse_when(prompt)
        if not due:
            return "When should I remind you? For example: 'in 30 minutes' or 'at 5pm'."
        if not task:
            return "What should I remind you about?"
        _, created = self.store.add_task("reminder", task, due, repeat)
        return (f"Reminder set: {task} at {due:%Y-%m-%d %H:%M}"
                f"{' (repeating)' if repeat else ''}."
                if created else "You already have that exact reminder.")

    # Called by the background loop and by tests.
    def tick(self, generate=None, model=None, now: datetime | None = None) -> int:
        fired = self.store.claim_due(now or _now())
        for t in fired:
            if t["kind"] == "research" and generate:
                try:
                    result = generate(
                        model=model, system_prompt=SYSTEM_PROMPT,
                        user_prompt=f"Research briefing: {t['text']}. Be concise; "
                                    "state that this is not live-web verified.",
                        think=False)
                except Exception as exc:  # keep the scheduler alive
                    result = f"(research failed: {exc})"
                self.store.notify(f"Research: {t['text']}\n{result}")
            else:
                late = " (missed while LoqAI was offline)" if t["late_seconds"] > 120 else ""
                self.store.notify(f"Reminder: {t['text']}{late}")
        return len(fired)


_service: AssistantService | None = None


def get_assistant() -> AssistantService:
    global _service
    if _service is None:
        _service = AssistantService()
    return _service
