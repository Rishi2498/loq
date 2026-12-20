"""Persistent project registry.

Before this existed the only notion of a "project" was a timestamped
directory under ``settings.WORKSPACE`` containing
``.loq/project_state.json``. ``ProjectState.save`` wrote that file but
nothing ever read it back, so there was no stable identity: a
follow-up message could not target an existing project, and the
frontend could not select one.

This registry is the single index of projects. It persists to
``<root>/.loq/projects.json`` so identity survives a backend restart,
and it backfills itself from any workspace directory that already has
a persisted state, which means the workspaces generated before this
registry existed become addressable immediately.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from services.path_safety import (
    PathSafetyError,
    is_within,
    resolve_within,
    safe_child,
)


_REGISTRY_DIR = ".loq"
_REGISTRY_FILE = "projects.json"
_SKIP_DIRS = {"plans", ".loqai_vector_db", _REGISTRY_DIR}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _clean(value: Any) -> str:
    """
    Normalise an unknown/placeholder metadata value to "".
    """

    text = str(value or "").strip()

    return "" if text.lower() in ("", "unknown", "none", "null") else text


class ProjectHistoryEntry(BaseModel):
    """One completed task against a project."""

    at: str = Field(default_factory=_utc_now)
    request: str = ""
    mode: str = "create"
    status: str = "unknown"
    success: bool = False
    changed_files: list[str] = Field(default_factory=list)
    fix_attempts: int = 0


class ProjectRecord(BaseModel):
    """
    A project the user can return to.
    """

    id: str
    name: str = "Untitled Project"
    workspace: str
    project_type: str = ""
    framework: str = ""
    language: str = ""

    # Owner identity (user id). Empty means a legacy record created
    # before ownership was enforced; ownership is not required for such
    # records until they are touched by an authenticated owner.
    owner_id: str = ""

    created_at: str = Field(default_factory=_utc_now)
    updated_at: str = Field(default_factory=_utc_now)

    last_task: str = ""
    last_result: dict[str, Any] = Field(default_factory=dict)
    status: str = "unknown"

    files: list[str] = Field(default_factory=list)
    task_count: int = 0
    history: list[ProjectHistoryEntry] = Field(
        default_factory=list
    )

    # Set when the record was recovered from a workspace directory
    # rather than written by this registry.
    backfilled: bool = False

    def summary(self) -> dict[str, Any]:
        """
        Compact payload for the projects list.
        """

        return {
            "id": self.id,
            "name": self.name,
            "project_name": self.name,
            "workspace": self.workspace,
            "project_type": self.project_type,
            "framework": self.framework,
            "language": self.language,
            "technologies": [
                value.capitalize()
                for value in (self.framework, self.language)
                if value and value != "unknown"
            ],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_task": self.last_task,
            "status": self.status,
            "files": self.files,
            "task_count": self.task_count,
            "last_result": self.last_result,
        }


class ProjectNotFound(LookupError):
    """No project matches the requested reference."""


class ProjectAmbiguous(LookupError):
    """More than one project matches; the caller must choose."""

    def __init__(self, message: str, candidates: list[str]):
        super().__init__(message)
        self.candidates = candidates


class ProjectPathError(ValueError):
    """The project path is not a safe, allowed workspace."""


class ProjectNotOwned(PermissionError):
    """The requested project is not owned by the current user."""

    def __init__(self, project_id: str):
        super().__init__(
            f"Project '{project_id}' is not owned by the current user."
        )
        self.project_id = project_id


class ProjectRegistry:
    """
    Persistent, process-safe index of projects under one root.
    """

    def __init__(self, root: str | Path):

        self.root = Path(root).resolve()

        self.root.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()

        self._records: dict[str, ProjectRecord] | None = None

    # -----------------------------------------------------------------
    # storage
    # -----------------------------------------------------------------

    @property
    def _path(self) -> Path:
        return (
            resolve_within(self.root, _REGISTRY_DIR) / _REGISTRY_FILE
        )

    def _load(self) -> dict[str, ProjectRecord]:

        if self._records is not None:
            return self._records

        records: dict[str, ProjectRecord] = {}

        try:

            raw = json.loads(
                self._path.read_text(encoding="utf-8")
            )

            for entry in raw.get("projects", []):

                try:
                    record = ProjectRecord(**entry)

                except Exception:
                    continue

                records[record.id] = record

        except FileNotFoundError:
            pass

        except Exception:
            # A corrupt index must never take the API down; the
            # workspaces on disk are the source of truth and are
            # recovered by `backfill`.
            records = {}

        repaired = False

        for project_id, record in records.items():
            try:
                local = safe_child(self.root, project_id)
            except PathSafetyError:
                continue
            if local.is_dir() and record.workspace != str(local):
                record.workspace = str(local)
                repaired = True

        self._records = records

        if repaired:
            self._flush()

        return records

    def _flush(self) -> None:
        """
        Persist the index. Callers must hold the lock.
        """

        path = self._path

        path.parent.mkdir(parents=True, exist_ok=True)

        payload = {
            "version": 1,
            "updated_at": _utc_now(),
            "projects": [
                record.model_dump(mode="json")
                for record in self._load().values()
            ],
        }

        temp = path.with_suffix(".json.tmp")

        temp.write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8",
        )

        temp.replace(path)

    def invalidate(self) -> None:
        """Drop the in-memory cache so the next read hits disk."""

        with self._lock:
            self._records = None

    # -----------------------------------------------------------------
    # path safety
    # -----------------------------------------------------------------

    def workspace_for(self, project_id: str) -> Path:
        """
        Absolute workspace for a project id, validated as a direct
        child of the registry root.

        This is the guard that stops a crafted id such as
        ``../../Windows`` from reaching outside the workspace.
        """

        if not project_id or not str(project_id).strip():
            raise ProjectPathError("A project id is required.")

        try:
            path = safe_child(self.root, str(project_id).strip())

        except PathSafetyError as exc:
            raise ProjectPathError(str(exc)) from exc

        if not path.is_dir():
            raise ProjectNotFound(
                f"No workspace directory for project '{project_id}'."
            )

        return path

    def assert_editable(self, project_id: str) -> Path:
        """
        Workspace for a project that is about to be modified.
        """

        path = self.workspace_for(project_id)

        if not is_within(self.root, path):
            raise ProjectPathError(
                f"Project '{project_id}' is outside the workspace root."
            )

        return path

    # -----------------------------------------------------------------
    # reading
    # -----------------------------------------------------------------

    def get(self, project_id: str) -> ProjectRecord | None:
        with self._lock:
            return self._load().get(str(project_id))

    def require(self, project_id: str) -> ProjectRecord:
        record = self.get(project_id)

        if record is None:
            raise ProjectNotFound(
                f"Unknown project: {project_id}"
            )

        return record

    def require_owner(self, project_id: str, user_id: str) -> ProjectRecord:
        """
        Return the project record when ``user_id`` owns it.

        Raises ``ProjectNotFound`` when the project is unknown and
        ``ProjectNotOwned`` when the record has an established owner
        that differs from ``user_id``. Records with an empty owner_id
        (legacy, pre-ownership) pass through unchanged.
        """

        record = self.require(project_id)

        if record.owner_id and record.owner_id != user_id:
            raise ProjectNotOwned(project_id)

        return record

    def list(self) -> list[ProjectRecord]:
        with self._lock:
            records = list(self._load().values())

        records.sort(key=lambda r: r.updated_at, reverse=True)

        return records

    # -----------------------------------------------------------------
    # reference resolution
    # -----------------------------------------------------------------

    def resolve(
        self,
        reference: str | None,
        owner_id: str | None = None,
    ) -> tuple[ProjectRecord | None, list[ProjectRecord]]:
        """
        Map a user reference such as ``"this project"`` or a project
        name onto a record.

        Returns ``(record, [])`` when exactly one project matches and
        ``(None, candidates)`` when the reference is ambiguous or
        matches nothing. Guessing between several equally good
        matches is never allowed -- the caller must ask the user.
        """

        with self._lock:
            records = list(self._load().values())

        if owner_id is not None:
            records = [
                record
                for record in records
                if not record.owner_id or record.owner_id == owner_id
            ]

        ref = str(reference or "").strip()

        # An explicit id is never ambiguous.

        if ref:
            for record in records:
                if record.id == ref:
                    return record, []

        # Otherwise match on the visible name.

        matches = records

        if ref:
            needle = ref.lower()
            matches = [
                record
                for record in records
                if needle in record.name.lower()
                or needle in record.id.lower()
            ]

        if len(matches) == 1:
            return matches[0], []

        if not matches:
            return None, []

        matches.sort(key=lambda r: r.updated_at, reverse=True)

        return None, matches

    # -----------------------------------------------------------------
    # writing
    # -----------------------------------------------------------------

    def register(
        self,
        project_id: str,
        workspace: str | Path,
        owner_id: str | None = None,
        **fields: Any,
    ) -> ProjectRecord:
        """
        Create or refresh the record for a project id.

        When ``owner_id`` is provided for a new project it is stored as
        the project's owner. Existing records keep their owner unless
        ``owner_id`` is explicitly passed.
        """

        with self._lock:

            records = self._load()

            path = Path(workspace).resolve()

            if not is_within(self.root, path):
                raise ProjectPathError(
                    f"Workspace {path} is outside {self.root}."
                )

            existing = records.get(project_id)

            if existing is None:
                existing = ProjectRecord(
                    id=project_id,
                    workspace=str(path),
                    created_at=_utc_now(),
                    owner_id=owner_id or "",
                )
                records[project_id] = existing

            existing.workspace = str(path)

            # Only (re)set ownership when explicitly provided, so a
            # re-registration never strips an established owner.
            if owner_id is not None:
                existing.owner_id = owner_id

            for key, value in fields.items():
                if value is None:
                    continue
                if hasattr(existing, key):
                    setattr(existing, key, value)

            existing.updated_at = _utc_now()

            self._flush()

            return existing

    def record_run(
        self,
        project_id: str,
        *,
        request: str = "",
        mode: str = "create",
        result: dict[str, Any] | None = None,
    ) -> ProjectRecord:
        """
        Store the outcome of one task against a project.
        """

        with self._lock:

            record = self.require(project_id)

            result = result or {}

            record.last_task = request or record.last_task
            record.last_result = result
            record.task_count += 1
            record.updated_at = _utc_now()

            status = result.get("status")

            if status:
                record.status = status

            changed = result.get("files_created") or []

            if changed:
                record.files = list(changed)

            record.history.append(
                ProjectHistoryEntry(
                    request=request or record.last_task,
                    mode=mode,
                    status=str(status or record.status),
                    success=bool(result.get("success", False)),
                    changed_files=list(changed),
                    fix_attempts=int(result.get("fix_attempts", 0) or 0),
                )
            )

            # History is useful, not unbounded.
            record.history = record.history[-50:]

            self._flush()

            return record

    def touch(self, project_id: str) -> None:
        with self._lock:
            record = self._load().get(project_id)
            if record is not None:
                record.updated_at = _utc_now()
                self._flush()

    # -----------------------------------------------------------------
    # recovery of pre-registry workspaces
    # -----------------------------------------------------------------

    def backfill(self) -> list[ProjectRecord]:
        """
        Register any workspace that has a persisted state but is not
        in the index yet.

        Every workspace generated before this registry existed is
        recovered this way, so no project is stranded.
        """

        recovered: list[ProjectRecord] = []

        if not self.root.is_dir():
            return recovered

        for workspace in sorted(self.root.iterdir()):

            if not workspace.is_dir():
                continue

            if workspace.name in _SKIP_DIRS:
                continue

            state_file = workspace / ".loq" / "project_state.json"

            if not state_file.is_file():
                continue

            with self._lock:

                if workspace.name in self._load():
                    continue

            try:

                state = json.loads(
                    state_file.read_text(encoding="utf-8")
                )

            except Exception:
                continue

            record = self._record_from_state(
                workspace.name,
                workspace,
                state,
            )

            recovered.append(record)

        return recovered

    def _record_from_state(
        self,
        project_id: str,
        workspace: Path,
        state: dict,
    ) -> ProjectRecord:
        """
        Derive a registry record from a persisted AgentState.
        """

        metadata = state.get("metadata") or {}
        project_info = state.get("project_info") or {}
        manifest = state.get("project_manifest") or {}
        context = state.get("project_context") or {}

        framework = (
            metadata.get("framework")
            or project_info.get("framework")
            or manifest.get("framework")
            or ""
        )

        language = (
            project_info.get("language")
            or context.get("language")
            or manifest.get("language")
            or ""
        )

        created = _utc_now()

        try:
            created = datetime.fromtimestamp(
                workspace.stat().st_ctime,
                UTC,
            ).isoformat()

        except OSError:
            pass

        return self.register(
            project_id,
            workspace,
            name=state.get("project_name")
            or metadata.get("project_name")
            or "Untitled Project",
            project_type=manifest.get("project_type") or "",
            framework=_clean(framework),
            language=_clean(language),
            created_at=created,
            status=state.get("status") or "unknown",
            files=list(state.get("generated_files") or []),
            last_task=state.get("user_request") or "",
            backfilled=True,
        )


# ---------------------------------------------------------------------
# process-wide accessor
# ---------------------------------------------------------------------

_registry: ProjectRegistry | None = None


def get_registry(root: str | Path | None = None) -> ProjectRegistry:
    """
    Shared registry instance, created against the configured
    workspace root.
    """

    global _registry

    if root is not None:
        return ProjectRegistry(root)

    if _registry is None:

        from config.settings import settings

        _registry = ProjectRegistry(settings.WORKSPACE)

    return _registry


def reset_registry() -> None:
    """Drop the shared instance (tests and workspace-root changes)."""

    global _registry
    _registry = None