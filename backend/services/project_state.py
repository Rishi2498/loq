from __future__ import annotations

import json
import shutil
from pathlib import Path
from datetime import datetime
from typing import Any

from models.agent_state import AgentState


class ProjectState:
    """
    Persistent project state manager.

    Stores the latest AgentState inside:

        workspace/
            .loq/
                project_state.json

    Also keeps automatic backups.
    """

    STATE_DIR = ".loq"
    STATE_FILE = "project_state.json"
    BACKUP_DIR = "backups"

    def __init__(self, workspace: str | Path):

        self.workspace = Path(workspace).resolve()

        self.state_directory = self.workspace / self.STATE_DIR

        self.state_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.state_file = (
            self.state_directory /
            self.STATE_FILE
        )

        self.backup_directory = (
            self.state_directory /
            self.BACKUP_DIR
        )

        self.backup_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

    # ---------------------------------------------------------
    # Exists
    # ---------------------------------------------------------

    def exists(self) -> bool:

        return self.state_file.exists()

    # ---------------------------------------------------------
    # Save
    # ---------------------------------------------------------

    def save(
        self,
        state: AgentState | dict[str, Any],
    ) -> None:

        if isinstance(state, AgentState):

            if hasattr(state, "model_dump"):
                data = state.model_dump(mode="json")

            else:
                data = state.dict()

        else:

            data = state

        self._create_backup()

        self.state_file.write_text(

            json.dumps(

                data,

                indent=4,

                default=str,

            ),

            encoding="utf-8",

        )

    # ---------------------------------------------------------
    # Load
    # ---------------------------------------------------------

    def load(self) -> AgentState | None:

        if not self.exists():

            return None

        try:

            data = json.loads(

                self.state_file.read_text(

                    encoding="utf-8"

                )

            )

            return AgentState(**data)

        except Exception:

            return None

    # ---------------------------------------------------------
    # Raw dictionary
    # ---------------------------------------------------------

    def load_dict(self) -> dict:

        if not self.exists():

            return {}

        try:

            return json.loads(

                self.state_file.read_text(

                    encoding="utf-8"

                )

            )

        except Exception:

            return {}

    # ---------------------------------------------------------
    # Delete
    # ---------------------------------------------------------

    def clear(self):

        if self.exists():

            self.state_file.unlink()

    # ---------------------------------------------------------
    # Backup
    # ---------------------------------------------------------

    def _create_backup(self):

        if not self.exists():

            return

        timestamp = datetime.now().strftime(

            "%Y%m%d_%H%M%S"

        )

        backup = (

            self.backup_directory /

            f"state_{timestamp}.json"

        )

        shutil.copy2(

            self.state_file,

            backup,

        )

    # ---------------------------------------------------------
    # Latest Backup
    # ---------------------------------------------------------

    def latest_backup(self):

        backups = sorted(

            self.backup_directory.glob("*.json")

        )

        if not backups:

            return None

        return backups[-1]

    # ---------------------------------------------------------
    # Restore Backup
    # ---------------------------------------------------------

    def restore_latest_backup(self):

        backup = self.latest_backup()

        if backup is None:

            return False

        shutil.copy2(

            backup,

            self.state_file,

        )

        return True