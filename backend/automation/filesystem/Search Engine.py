from __future__ import annotations

from pathlib import Path
from typing import List


class SearchEngine:
    """
    Filesystem searching utilities.
    """

    # -----------------------------------------------------

    def find_files(
        self,
        root: str,
        pattern: str = "*",
        recursive: bool = True,
    ) -> List[str]:

        root = Path(root)

        if recursive:
            files = root.rglob(pattern)
        else:
            files = root.glob(pattern)

        return [
            str(file)
            for file in files
            if file.is_file()
        ]

    # -----------------------------------------------------

    def find_directories(
        self,
        root: str,
        pattern: str = "*",
        recursive: bool = True,
    ) -> List[str]:

        root = Path(root)

        if recursive:
            folders = root.rglob(pattern)
        else:
            folders = root.glob(pattern)

        return [
            str(folder)
            for folder in folders
            if folder.is_dir()
        ]

    # -----------------------------------------------------

    def search_content(
        self,
        root: str,
        keyword: str,
        extensions: tuple = (".py", ".txt", ".md"),
    ):

        matches = []

        for file in Path(root).rglob("*"):

            if not file.is_file():
                continue

            if file.suffix not in extensions:
                continue

            try:

                text = file.read_text(
                    encoding="utf-8",
                    errors="ignore",
                )

            except Exception:
                continue

            if keyword.lower() in text.lower():

                matches.append(

                    {
                        "file": str(file),
                        "keyword": keyword,
                    }

                )

        return matches

    # -----------------------------------------------------

    def recent_files(
        self,
        root: str,
        limit: int = 20,
    ):

        files = [

            file

            for file in Path(root).rglob("*")

            if file.is_file()

        ]

        files.sort(

            key=lambda f: f.stat().st_mtime,

            reverse=True,

        )

        return [

            str(f)

            for f in files[:limit]

        ]