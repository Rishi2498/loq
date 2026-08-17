from __future__ import annotations

import time
from pathlib import Path


class FileWatcher:
    """
    Lightweight polling-based file watcher.

    Can later be replaced with watchdog
    without changing the API.
    """

    def __init__(self):

        self._snapshot = {}

    # -----------------------------------------------------

    def snapshot(
        self,
        directory: str,
    ):

        root = Path(directory)

        self._snapshot = {

            str(file): file.stat().st_mtime

            for file in root.rglob("*")

            if file.is_file()

        }

    # -----------------------------------------------------

    def poll(
        self,
        directory: str,
    ):

        root = Path(directory)

        current = {

            str(file): file.stat().st_mtime

            for file in root.rglob("*")

            if file.is_file()

        }

        created = [

            file

            for file in current

            if file not in self._snapshot

        ]

        deleted = [

            file

            for file in self._snapshot

            if file not in current

        ]

        modified = [

            file

            for file in current

            if file in self._snapshot
            and current[file] != self._snapshot[file]

        ]

        self._snapshot = current

        return {

            "created": created,

            "modified": modified,

            "deleted": deleted,

        }

    # -----------------------------------------------------

    def watch(
        self,
        directory: str,
        callback,
        interval: float = 1.0,
    ):

        self.snapshot(directory)

        while True:

            changes = self.poll(directory)

            if (

                changes["created"]

                or changes["modified"]

                or changes["deleted"]

            ):

                callback(changes)

            time.sleep(interval)