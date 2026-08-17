from __future__ import annotations

from pathlib import Path

from models.project_context import ProjectContext
from services.file_hash_service import FileHashService


class IncrementalScanner:

    @staticmethod
    def compare(
        workspace: Path,
        context: ProjectContext,
    ):

        changed = []

        deleted = []

        current_files = set()

        for file in workspace.rglob("*"):

            if not file.is_file():

                continue

            relative = str(
                file.relative_to(workspace)
            )

            current_files.add(relative)

            current_hash = FileHashService.hash_file(file)

            old_hash = context.file_hashes.get(relative)

            if old_hash != current_hash:

                changed.append(relative)

        # deleted files

        for old_file in context.file_hashes:

            if old_file not in current_files:

                deleted.append(old_file)

        return {

            "changed": changed,

            "deleted": deleted,

        }