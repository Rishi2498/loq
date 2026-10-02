"""Open a LoqAI project in VS Code.

`VSCodeProvider` already knew how to launch the CLI but nothing called
it and it raised on a missing CLI. This service adds the pieces the
API needs: availability reporting, containment validation of the
project workspace, and per-process de-duplication so repeatedly
opening the same project reuses the existing window.
"""

from __future__ import annotations

import threading

from automation.applications.vscode import (
    VSCodeProvider,
    VSCodeUnavailable,
)
from services.project_registry import (
    ProjectNotFound,
    ProjectPathError,
    ProjectRegistry,
    get_registry,
)


class WorkspaceOpener:
    """
    Launches an editor for a registered project workspace.
    """

    def __init__(self, registry: ProjectRegistry | None = None):

        self.registry = registry or get_registry()

        self._opened: dict[str, str] = {}

        self._lock = threading.Lock()

    # -----------------------------------------------------------------

    @staticmethod
    def availability() -> dict:

        location = VSCodeProvider.locate()

        return {
            "available": location is not None,
            "command": location,
            "editor": "Visual Studio Code",
            "detail": (
                "VS Code CLI is available."
                if location
                else (
                    "The 'code' command was not found on PATH. "
                    "Install VS Code and enable 'Shell Command: "
                    "Install \'code\' command in PATH' to open "
                    "projects from LoqAI."
                )
            ),
        }

    # -----------------------------------------------------------------

    def open(self, project_id: str) -> dict:
        """
        Open a project workspace in VS Code.

        Raises ProjectNotFound / ProjectPathError for an unknown or
        unsafe project, and VSCodeUnavailable when the CLI is absent,
        so the route can map each to the right status code.
        """

        availability = self.availability()

        if not availability["available"]:
            raise VSCodeUnavailable(availability["detail"])

        # validate_for_editable resolves the id inside the workspace
        # root, so a crafted id cannot reach another directory.
        workspace = self.registry.workspace_for(project_id)

        if not workspace.is_dir():
            raise ProjectNotFound(
                f"Workspace for project '{project_id}' is missing."
            )

        with self._lock:
            already_open = self._opened.get(project_id)

        provider = VSCodeProvider()

        result = provider.open_workspace(
            str(workspace),
            reuse_window=True,
        )

        with self._lock:
            self._opened[project_id] = str(workspace)

        return {
            **result,
            "project_id": project_id,
            "workspace": str(workspace),
            # Reported honestly: a window for this project was
            # already requested in this backend process, so this call
            # focused the existing window instead of opening another.
            "reused_window": already_open is not None,
            "vscode": availability,
        }

    def forget(self, project_id: str) -> None:
        with self._lock:
            self._opened.pop(project_id, None)


_opener: WorkspaceOpener | None = None


def get_opener() -> WorkspaceOpener:
    global _opener

    if _opener is None:
        _opener = WorkspaceOpener()

    return _opener


def reset_opener() -> None:
    global _opener
    _opener = None


__all__ = [
    "ProjectNotFound",
    "ProjectPathError",
    "VSCodeUnavailable",
    "WorkspaceOpener",
    "get_opener",
    "reset_opener",
]