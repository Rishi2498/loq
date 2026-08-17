from __future__ import annotations
import subprocess
import time
from pathlib import Path

from models.execution_report import ExecutionReport
from services.error_analyzer import ErrorAnalyzer

class ExecutorService:
    """
    Responsible for executing generated projects.

    Responsibilities
    ----------------
    1. Detect project type
    2. Select execution command
    3. Execute safely
    4. Produce execution report
    """
        # ----------------------------------------------------------

    @staticmethod
    def detect_project_type(
        workspace: str | Path,
    ) -> str:

        workspace = Path(workspace)

        # Django
        if (workspace / "manage.py").exists():
            return "django"

        # React / Vite
        if (workspace / "package.json").exists():

            package = (
                workspace / "package.json"
            ).read_text(
                encoding="utf-8",
                errors="ignore",
            ).lower()

            if "vite" in package:
                return "vite"

            if "react" in package:
                return "react"

            return "node"

        # Python

        if (workspace / "main.py").exists():
            return "python"

        # Pytest

        if (workspace / "pytest.ini").exists():
            return "pytest"

        return "unknown"
    # ----------------------------------------------------------

    @staticmethod
    def create_report(
        workspace: str | Path,
    ) -> ExecutionReport:

        report = ExecutionReport()

        report.project_type = (
            ExecutorService.detect_project_type(
                workspace
            )
        )

        report.working_directory = str(
            Path(workspace).resolve()
        )

        return report
    @staticmethod
    def get_default_command(
        project_type: str,
    ) -> list[str]:

        commands = {

            "django": [
                "python",
                "manage.py",
                "check",
            ],

            "python": [
                "python",
                "main.py",
            ],

            "pytest": [
                "pytest",
            ],

            "react": [
                "npm",
                "run",
                "build",
            ],

            "vite": [
                "npm",
                "run",
                "build",
            ],

            "node": [
                "npm",
                "install",
            ],

        }

        return commands.get(project_type, [])
    @staticmethod
    def execute_command(
        command: list[str],
        working_directory: str | Path,
        timeout: int = 120,
    ) -> ExecutionReport:

        report = ExecutionReport()

        report.command = " ".join(command)

        report.working_directory = str(
            working_directory
        )

        start = time.perf_counter()

        try:

            result = subprocess.run(

                command,

                cwd=working_directory,

                capture_output=True,

                text=True,

                timeout=timeout,

            )

            report.success = (
                result.returncode == 0
            )

            report.exit_code = result.returncode

            report.stdout = result.stdout

            report.stderr = result.stderr

            report.errors = ErrorAnalyzer.analyze(
                result.stderr
            )
        except subprocess.TimeoutExpired:

            report.success = False

            report.errors.append(
                "Execution timed out."
            )

        except FileNotFoundError as e:

            report.success = False

            report.errors.append(str(e))

        except Exception as e:

            report.success = False

            report.errors.append(str(e))

        report.duration = round(

            time.perf_counter() - start,

            2,

        )

        return report
    @classmethod
    def execute_project(
        cls,
        workspace: str | Path,
    ) -> ExecutionReport:
        """
        Complete execution workflow.
        """

        report = cls.create_report(workspace)

        if report.project_type == "unknown":

            report.success = False

            report.errors.append(
                "Unable to detect project type."
            )

            return report

        command = cls.get_default_command(
            report.project_type
        )

        if not command:

            report.success = False

            report.errors.append(
                f"No execution command for "
                f"{report.project_type}"
            )

            return report

        execution = cls.execute_command(

            command,

            workspace,

        )

        execution.project_type = report.project_type

        return execution