from __future__ import annotations

import shutil
from pathlib import Path


class FileActions:
    """
    Filesystem automation provider.

    All paths are resolved using pathlib.
    """

    # -----------------------------------------------------

    def create_folder(self, path: str):

        folder = Path(path)

        folder.mkdir(parents=True, exist_ok=True)

        return {
            "success": True,
            "path": str(folder),
        }

    # -----------------------------------------------------

    def create_file(
        self,
        path: str,
        content: str = "",
    ):

        file = Path(path)

        file.parent.mkdir(parents=True, exist_ok=True)

        file.write_text(
            content,
            encoding="utf-8",
        )

        return {
            "success": True,
            "path": str(file),
        }

    # -----------------------------------------------------

    def read_file(
        self,
        path: str,
    ):

        file = Path(path)

        return file.read_text(
            encoding="utf-8",
        )

    # -----------------------------------------------------

    def write_file(
        self,
        path: str,
        content: str,
    ):

        file = Path(path)

        file.write_text(
            content,
            encoding="utf-8",
        )

        return {
            "success": True,
        }

    # -----------------------------------------------------

    def append_file(
        self,
        path: str,
        content: str,
    ):

        file = Path(path)

        with open(
            file,
            "a",
            encoding="utf-8",
        ) as f:

            f.write(content)

        return {
            "success": True,
        }

    # -----------------------------------------------------

    def copy_file(
        self,
        source: str,
        destination: str,
    ):

        shutil.copy2(
            source,
            destination,
        )

        return {
            "success": True,
        }

    # -----------------------------------------------------

    def move_file(
        self,
        source: str,
        destination: str,
    ):

        shutil.move(
            source,
            destination,
        )

        return {
            "success": True,
        }

    # -----------------------------------------------------

    def rename_file(
        self,
        source: str,
        new_name: str,
    ):

        src = Path(source)

        dst = src.parent / new_name

        src.rename(dst)

        return {
            "success": True,
            "path": str(dst),
        }

    # -----------------------------------------------------

    def delete_file(
        self,
        path: str,
    ):

        Path(path).unlink(
            missing_ok=True,
        )

        return {
            "success": True,
        }

    # -----------------------------------------------------

    def delete_folder(
        self,
        path: str,
    ):

        shutil.rmtree(
            path,
            ignore_errors=True,
        )

        return {
            "success": True,
        }

    # -----------------------------------------------------

    def copy_folder(
        self,
        source: str,
        destination: str,
    ):

        shutil.copytree(
            source,
            destination,
            dirs_exist_ok=True,
        )

        return {
            "success": True,
        }

    # -----------------------------------------------------

    def move_folder(
        self,
        source: str,
        destination: str,
    ):

        shutil.move(
            source,
            destination,
        )

        return {
            "success": True,
        }

    # -----------------------------------------------------

    def list_directory(
        self,
        path: str,
    ):

        return [
            str(item)
            for item in Path(path).iterdir()
        ]

    # -----------------------------------------------------

    def exists(
        self,
        path: str,
    ):

        return Path(path).exists()