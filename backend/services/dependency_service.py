from __future__ import annotations

import subprocess
import time
from pathlib import Path

from models.installation_report import InstallationReport


class DependencyService:
    """
    Installs project dependencies automatically.

    Responsibilities
    ----------------
    1. Detect package manager
    2. Build install command
    3. Install dependencies
    4. Return InstallationReport
    """

    # -------------------------------------------------------
    # Detect Package Manager
    # -------------------------------------------------------

    @staticmethod
    def detect_package_manager(workspace: str | Path) -> str:

        workspace = Path(workspace)

        if (workspace / "requirements.txt").exists():
            return "pip"

        if (workspace / "package.json").exists():
            return "npm"

        if (workspace / "poetry.lock").exists():
            return "poetry"

        if (workspace / "Pipfile").exists():
            return "pipenv"

        if (workspace / "Cargo.toml").exists():
            return "cargo"

        if (workspace / "go.mod").exists():
            return "go"

        return "unknown"

    # -------------------------------------------------------
    # Install Command
    # -------------------------------------------------------

    @staticmethod
    def get_install_command(manager: str) -> list[str]:

        commands = {

            "pip": [
                "pip",
                "install",
                "-r",
                "requirements.txt",
            ],

            "npm": [
                "npm",
                "install",
            ],

            "poetry": [
                "poetry",
                "install",
            ],

            "pipenv": [
                "pipenv",
                "install",
            ],

            "cargo": [
                "cargo",
                "build",
            ],

            "go": [
                "go",
                "mod",
                "download",
            ],

        }

        return commands.get(manager, [])

    # -------------------------------------------------------
    # Install Dependencies
    # -------------------------------------------------------

    def install(
        self,
        workspace: str | Path,
    ) -> InstallationReport:

        workspace = Path(workspace)

        report = InstallationReport()

        manager = self.detect_package_manager(workspace)

        report.manager = manager

        if manager == "unknown":

            report.errors.append(
                "Unable to determine package manager."
            )

            return report

        command = self.get_install_command(manager)

        report.command = command

        start = time.perf_counter()

        try:

            result = subprocess.run(

                command,

                cwd=workspace,

                capture_output=True,

                text=True,

                timeout=600,

            )

            report.stdout = result.stdout
            report.stderr = result.stderr

            report.success = result.returncode == 0

            if not report.success:

                report.errors.append(
                    result.stderr.strip()
                )

        except subprocess.TimeoutExpired:

            report.errors.append(
                "Dependency installation timed out."
            )

        except FileNotFoundError:

            report.errors.append(
                f"{manager} is not installed."
            )

        except Exception as e:

            report.errors.append(str(e))

        report.duration = round(
            time.perf_counter() - start,
            2,
        )

        return report

    # -------------------------------------------------------
    # Verify Installation
    # -------------------------------------------------------

    def verify(
        self,
        workspace: str | Path,
    ) -> bool:

        workspace = Path(workspace)

        manager = self.detect_package_manager(workspace)

        if manager == "pip":

            return (
                workspace / ".venv"
            ).exists() or (
                workspace / "venv"
            ).exists()

        if manager == "npm":

            return (
                workspace / "node_modules"
            ).exists()

        if manager == "cargo":

            return (
                workspace / "target"
            ).exists()

        if manager == "go":

            return True

        return False