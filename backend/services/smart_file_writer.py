from __future__ import annotations

import shutil
from pathlib import Path
from datetime import datetime

from services.path_safety import PathSafetyError, resolve_within


class SmartFileWriter:

    """
    Intelligent file writer.

    Features
    --------
    ✓ Creates directories
    ✓ Creates backups
    ✓ Skips identical files
    ✓ Atomic writing
    ✓ UTF-8
    """

    def __init__(self):

        self.backup_folder = "backups"

    # ----------------------------------------------------

    def write(

        self,

        workspace: str,

        relative_path: str,

        content: str,

    ) -> dict:

        workspace = Path(workspace)

        # Containment is mandatory here: this is the writer Coder and
        # Fixer use for every generated and repaired file. Without it
        # `../` traversal and absolute paths wrote straight through
        # the workspace, and `mkdir(parents=True)` happily created the
        # parents they needed.
        try:
            target = resolve_within(workspace, relative_path)

        except PathSafetyError as exc:
            report = {
                "file": str(Path(workspace) / relative_path),
                "created": False,
                "updated": False,
                "skipped": True,
                "backup": None,
                "error": str(exc),
            }

            raise PathSafetyError(str(exc)) from exc

        report = {

            "file": str(target),

            "created": False,

            "updated": False,

            "skipped": False,

            "backup": None,

        }

        # Create folders

        target.parent.mkdir(

            parents=True,

            exist_ok=True,

        )

        # Existing file

        if target.exists():

            old = target.read_text(

                encoding="utf-8",

                errors="ignore",

            )

            if old == content:

                report["skipped"] = True

                return report

            backup = self.create_backup(

                workspace,

                target,

            )

            report["backup"] = backup

            report["updated"] = True

        else:

            report["created"] = True

        # Atomic write

        temp = target.with_suffix(

            target.suffix + ".tmp"

        )

        temp.write_text(

            content,

            encoding="utf-8",

        )

        temp.replace(target)
        
        return report

    # ----------------------------------------------------

    def create_backup(

        self,

        workspace: Path,

        file: Path,

    ) -> str:

        backup_dir = workspace / self.backup_folder

        backup_dir.mkdir(

            exist_ok=True,

        )

        timestamp = datetime.now().strftime(

            "%Y%m%d_%H%M%S"

        )

        backup = backup_dir / (

            file.stem

            + "_"

            + timestamp

            + file.suffix

            + ".bak"

        )

        shutil.copy2(

            file,

            backup,

        )

        return str(backup)