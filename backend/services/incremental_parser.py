from __future__ import annotations

from pathlib import Path
from typing import Callable

from models.project_context import ProjectContext
from services.file_hash_service import FileHashService


class IncrementalParser:
    """
    Updates only the files that have changed.

    This class is intentionally independent of ProjectAnalyzer
    to avoid circular imports.
    """

    @staticmethod
    def update_context(
        workspace: Path,
        context: ProjectContext,
        changed_files: list[str],
        analyze_python_file: Callable,
    ) -> ProjectContext:

        for relative in changed_files:

            file = workspace / relative

            if not file.exists():
                continue

            # -----------------------------------------
            # Update hash
            # -----------------------------------------

            context.file_hashes[relative] = (
                FileHashService.hash_file(file)
            )

            # -----------------------------------------
            # Ensure file exists in file list
            # -----------------------------------------

            if relative not in context.files:
                context.files.append(relative)

            # -----------------------------------------
            # Remove previous analysis
            # -----------------------------------------

            context.file_index.pop(relative, None)

            # -----------------------------------------
            # Parse only Python files
            # -----------------------------------------

            if file.suffix == ".py":

                analyze_python_file(
                    file,
                    Path(relative),
                    context,
                )

        return context