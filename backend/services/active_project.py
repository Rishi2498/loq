"""Active (current) project selection.

The Workspace API needs a "current project" concept so follow-ups
like "modify this project" / "continue this project" / "fix the
current project" resolve to one workspace instead of creating a new
one or guessing between several.

Persisted to ``<workspace_root>/.loq/active_project.json`` so the
selection survives a backend restart. Process-safe via a lock and
atomic writes.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


class ActiveProjectStore:
    """Persisted current-project pointer for one workspace root."""

    FILENAME = "active_project.json"

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self._lock = threading.RLock()

    @property
    def _path(self) -> Path:
        return self.root / ".loq" / self.FILENAME

    def get(self) -> dict[str, Any] | None:
        with self._lock:
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
            except (FileNotFoundError, ValueError):
                return None
            except Exception:
                return None

            project_id = str(raw.get("project_id") or "").strip()
            if not project_id:
                return None
            return raw

    def set(self, project_id: str, reason: str = "") -> dict[str, Any]:
        project_id = str(project_id or "").strip()
        if not project_id:
            raise ValueError("A project id is required.")

        # Reject traversal here too; registry validates again on use.
        candidate = Path(project_id)
        if (
            candidate.is_absolute()
            or candidate.drive
            or candidate.root
            or len(candidate.parts) != 1
            or candidate.parts[0] in ("", ".", "..")
        ):
            raise ValueError(f"Not a valid project id: {project_id}")

        payload = {
            "project_id": project_id,
            "reason": reason,
            "updated_at": _utc_now(),
        }

        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_suffix(".json.tmp")
            temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            temp.replace(self._path)

        return payload

    def clear(self) -> None:
        with self._lock:
            try:
                self._path.unlink()
            except FileNotFoundError:
                pass


_store: ActiveProjectStore | None = None
_store_lock = threading.Lock()


def get_active_store(root: str | Path | None = None) -> ActiveProjectStore:
    """Shared store bound to the configured workspace root."""

    global _store

    if root is not None:
        return ActiveProjectStore(root)

    if _store is None:
        with _store_lock:
            if _store is None:
                from config.settings import settings

                _store = ActiveProjectStore(settings.WORKSPACE)

    return _store


def reset_active_store() -> None:
    global _store
    with _store_lock:
        _store = None


__all__ = [
    "ActiveProjectStore",
    "get_active_store",
    "reset_active_store",
]
