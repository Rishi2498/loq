from __future__ import annotations

import json
import shutil

from pathlib import Path
from datetime import datetime

from config.settings import settings
from utils.logger import LoggerService


class FileService:
    """
    Centralized filesystem service used by every LoqAI agent.

    Planner
        -> save execution plans

    Coder
        -> read/write generated source files

    Reviewer
        -> read generated files
        -> save review reports

    Fixer
        -> overwrite files after fixes

    Tester
        -> save test reports

    Builder
        -> create project folders

    Deployer
        -> export artifacts
    """

    def __init__(self):

        self.logger = LoggerService.get_logger("FileService")

        self.workspace = Path(settings.WORKSPACE)

        self.directories = {
            "backups": self.workspace / "backups",
            "outputs": self.workspace / "outputs",
            "plans": self.workspace / "plans",
            "logs": self.workspace / "logs",
            "tests": self.workspace / "tests",
            "reviews": self.workspace / "reviews",
            "fixes": self.workspace / "fixes",
            "deployments": self.workspace / "deployments",
        }

        self._initialize_workspace()

    # ============================================================
    # Workspace
    # ============================================================

    def _initialize_workspace(self):

        self.workspace.mkdir(
            parents=True,
            exist_ok=True,
        )

        for directory in self.directories.values():

            directory.mkdir(
                parents=True,
                exist_ok=True,
            )

    # ============================================================
    # Helpers
    # ============================================================

    def absolute(self, relative_path: str) -> Path:

        return self.workspace / relative_path

    def exists(self, relative_path: str) -> bool:

        return self.absolute(relative_path).exists()

    def ensure_directory(self, relative_path: str):

        self.absolute(relative_path).mkdir(
            parents=True,
            exist_ok=True,
        )

    # ============================================================
    # Reading
    # ============================================================

    def read(self, relative_path: str) -> str:

        path = self.absolute(relative_path)

        if not path.exists():
            raise FileNotFoundError(path)

        self.logger.info(f"Reading {path}")

        return path.read_text(
            encoding="utf-8"
        )

    # Backward compatibility
    read_file = read

    def read_json(self, relative_path: str):

        return json.loads(
            self.read(relative_path)
        )

    # ============================================================
    # Writing
    # ============================================================

    def write(
        self,
        relative_path: str,
        content: str,
        backup: bool = True,
    ):

        path = self.absolute(relative_path)

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        if backup and path.exists():
            self.backup(relative_path)

        path.write_text(
            content,
            encoding="utf-8",
        )

        self.logger.info(f"Saved {path}")

    # Backward compatibility
    write_file = write

    def write_json(
        self,
        relative_path: str,
        data,
    ):

        self.write(
            relative_path,
            json.dumps(
                data,
                indent=4,
                ensure_ascii=False,
            ),
        )

    # ============================================================
    # Multiple Files
    # ============================================================

    def write_files(
        self,
        files: dict[str, str],
    ) -> list[str]:

        saved = []

        for path, content in files.items():

            self.write(path, content)

            saved.append(path)

        self.logger.info(f"{len(saved)} files saved.")

        return saved

    # ============================================================
    # Append
    # ============================================================

    def append(
        self,
        relative_path: str,
        content: str,
    ):

        path = self.absolute(relative_path)

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with path.open(
            "a",
            encoding="utf-8",
        ) as file:

            file.write(content)

        self.logger.info(f"Appended {path}")

    # ============================================================
    # Delete
    # ============================================================

    def delete(self, relative_path: str):

        path = self.absolute(relative_path)

        if path.exists():

            path.unlink()

            self.logger.info(f"Deleted {path}")

    # ============================================================
    # Copy / Move
    # ============================================================

    def copy(
        self,
        source: str,
        destination: str,
    ):

        destination_path = self.absolute(destination)

        destination_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        shutil.copy2(
            self.absolute(source),
            destination_path,
        )

    def move(
        self,
        source: str,
        destination: str,
    ):

        destination_path = self.absolute(destination)

        destination_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        shutil.move(
            self.absolute(source),
            destination_path,
        )

    # ============================================================
    # Backup
    # ============================================================

    def backup(self, relative_path: str):

        source = self.absolute(relative_path)

        if not source.exists():
            return

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        backup = (
            self.directories["backups"]
            / f"{source.stem}_{timestamp}{source.suffix}.bak"
        )

        shutil.copy2(
            source,
            backup,
        )

        self.logger.info(
            f"Backup created: {backup.name}"
        )

    # ============================================================
    # Listing
    # ============================================================

    def list_files(
        self,
        directory: str = "",
    ) -> list[str]:

        root = self.absolute(directory)

        if not root.exists():
            return []

        return [
            str(file.relative_to(self.workspace))
            for file in root.rglob("*")
            if file.is_file()
        ]

    # ============================================================
    # Project
    # ============================================================

    def create_project(
        self,
        project_name: str,
    ) -> Path:

        project = self.workspace / project_name

        project.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.logger.info(f"Project created: {project}")

        return project

    # ============================================================
    # Reports
    # ============================================================

    def save_plan(
        self,
        filename: str,
        plan: dict,
    ):

        self.write_json(
            f"plans/{filename}.json",
            plan,
        )

    def save_review(
        self,
        filename: str,
        report: dict,
    ):

        self.write_json(
            f"reviews/{filename}.json",
            report,
        )

    def save_test_report(
        self,
        filename: str,
        report: dict,
    ):

        self.write_json(
            f"tests/{filename}.json",
            report,
        )

    def save_output(
        self,
        filename: str,
        content: str,
    ):

        self.write(
            f"outputs/{filename}.txt",
            content,
            backup=False,
        )

    # ============================================================
    # Workspace Cleanup
    # ============================================================

    def clear_workspace(self):

        for item in self.workspace.iterdir():

            if item.name == "backups":
                continue

            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()

        self.logger.info("Workspace cleaned.")