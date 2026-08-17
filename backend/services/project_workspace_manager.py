from __future__ import annotations

from pathlib import Path
from datetime import datetime


class ProjectWorkspaceManager:

    def __init__(
        self,
        root: str | Path = "workspace/projects",
    ):
        self.root = Path(root)

        self.root.mkdir(
            parents=True,
            exist_ok=True,
        )

    def create(
        self,
        project_name: str,
    ) -> Path:

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        safe_name = (
            project_name
            .strip()
            .lower()
            .replace(" ", "_")
        )

        workspace = (
            self.root
            / f"{safe_name}_{timestamp}"
        )

        workspace.mkdir(
            parents=True,
            exist_ok=False,
        )

        return workspace