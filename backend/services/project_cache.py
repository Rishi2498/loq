from __future__ import annotations

import json
from pathlib import Path

from models.project_context import ProjectContext
from services.project_serializer import ProjectSerializer
from services.project_version_manager import (
    ProjectVersionManager,
)


class ProjectCache:
    """
    Handles saving and loading ProjectContext.

    Uses JSON instead of pickle so that:

    - cache is human-readable
    - cache is versionable
    - cache is language-independent
    """

    CACHE_FILE = ".loqai_cache.json"

    # -----------------------------------------------------

    @staticmethod
    def save(
        workspace: Path,
        context: ProjectContext,
    ) -> None:

        workspace = Path(workspace)

        cache = workspace / ProjectCache.CACHE_FILE

        data = ProjectSerializer.serialize(
            context
        )

        with open(
            cache,
            "w",
            encoding="utf-8",
        ) as f:

            json.dump(
                data,
                f,
                indent=4,
                ensure_ascii=False,
            )

    # -----------------------------------------------------

    @staticmethod
    def load(
        workspace: Path,
    ) -> ProjectContext | None:

        workspace = Path(workspace)

        cache = workspace / ProjectCache.CACHE_FILE

        if not cache.exists():

            return None

        try:

            with open(
                cache,
                "r",
                encoding="utf-8",
            ) as f:

                data = json.load(f)

            return ProjectVersionManager.load(
                data
            )

        except Exception as e:

            print(e)

            return None