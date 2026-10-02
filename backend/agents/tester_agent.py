from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from agents.memory_aware_agent import MemoryAwareAgent
from models.agent_state import AgentState

_TEST_PATTERNS = ("test_*.py", "*_test.py")

# Directories never searched for tests.
_IGNORED_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    ".venv",
    "venv",
    ".loq",
}


def _parse_pytest_counts(output: str) -> dict[str, int]:
    counts = {"passed": 0, "failed": 0, "error": 0, "skipped": 0}
    for num, kind in re.findall(
        r"(\d+)\s+(passed|failed|error|skipped)", output or ""
    ):
        counts[kind] += int(num)
    return counts


class TesterAgent(MemoryAwareAgent):
    """
    Discovers and executes project tests.

    Responsibilities
    - Execute the configured suite via TestRunner when the project
      declares test commands (existing behavior, preserved)
    - Otherwise discover test files in the workspace and run pytest
    - Never report success when zero tests executed
    - Never generate code
    """

    def __init__(self, services):
        super().__init__(
            "Tester",
            services,
        )

    # -----------------------------------------------------

    def _current_task(self, state: AgentState):
        plan = state.execution_plan
        if plan is None:
            return None
        wanted = state.current_task_id
        for phase in plan.phases:
            for task in phase.tasks:
                if wanted is not None and task.id == wanted:
                    return task
        return None

    # -----------------------------------------------------

    def _discover_test_files(
        self,
        workspace: Path,
        task,
    ) -> list[str]:
        found: list[str] = []

        def _add(rel: str):
            rel = (rel or "").strip().replace("\\", "/").lstrip("./")
            if not rel or rel in found:
                return
            if (workspace / rel).is_file():
                found.append(rel)

        if task is not None:
            for rel in list(task.required_files or []):
                _add(rel)
        if workspace.exists():
            for pattern in _TEST_PATTERNS:
                for path in sorted(workspace.rglob(pattern)):
                    if not path.is_file():
                        continue
                    if set(path.parts) & _IGNORED_DIRS:
                        continue
                    try:
                        _add(str(path.relative_to(workspace)))
                    except ValueError:
                        continue
        return found

    # -----------------------------------------------------

    def _run_pytest(
        self,
        workspace: Path,
        test_files: list[str],
    ) -> dict:
        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    *test_files,
                    "-q",
                    "--tb=short",
                ],
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=300,
            )
        except subprocess.TimeoutExpired:
            return {
                "passed": False,
                "skipped": False,
                "tests_run": 0,
                "test_files": list(test_files),
                "reason": "pytest timed out.",
            }
        except Exception as exc:
            return {
                "passed": False,
                "skipped": False,
                "tests_run": 0,
                "test_files": list(test_files),
                "reason": f"Test execution failed: {exc}",
            }
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        counts = _parse_pytest_counts(stdout + "\n" + stderr)
        ran = counts["passed"] + counts["failed"] + counts["error"]
        report = {
            "passed": bool(proc.returncode == 0 and ran > 0),
            "skipped": False,
            "tests_run": ran,
            "test_files": list(test_files),
            "counts": counts,
            "exit_code": proc.returncode,
            "stdout": stdout[-4000:],
            "stderr": stderr[-4000:],
        }
        if ran == 0:
            report["reason"] = "pytest executed but no tests ran."
        return report

    # -----------------------------------------------------

    @staticmethod
    def _node_test_script(
        workspace: Path,
    ) -> str | None:
        """
        Return the package.json test script, if the project has one.

        A React/Vite project without a `test` script has no automated
        test suite. Reporting that as "tests passed" would be false.
        """
        pkg = workspace / "package.json"
        if not pkg.is_file():
            return None
        try:
            import json

            data = json.loads(pkg.read_text(encoding="utf-8") or "{}")
        except Exception:
            return None
        scripts = data.get("scripts") or {}
        script = scripts.get("test")
        return script if isinstance(script, str) and script.strip() else None

    # -----------------------------------------------------

    def execute(self, state: AgentState) -> AgentState:
        self.start_reflection(state)
        self.logger.info("Tester Agent Started")

        workspace = Path(
            state.metadata.get("workspace")
            or state.workspace
            or "workspace"
        )
        project = state.project_info
        report: dict | None = None

        # Existing TestRunner behavior, preserved where valid:
        # a configured project suite runs through TestRunner.
        if project is not None:
            try:
                from services.framework_runner import FrameworkRunner
                from services.test_runner import TestRunner

                if FrameworkRunner.get_test_commands(project):
                    result = TestRunner.run(project)
                    stdout = getattr(result, "stdout", "") or ""
                    stderr = getattr(result, "stderr", "") or ""
                    counts = _parse_pytest_counts(
                        stdout + "\n" + stderr
                    )
                    ran = (
                        counts["passed"]
                        + counts["failed"]
                        + counts["error"]
                    )
                    report = {
                        "passed": bool(
                            getattr(result, "success", False)
                            and ran > 0
                        ),
                        "skipped": False,
                        "tests_run": ran,
                        "counts": counts,
                        "exit_code": getattr(
                            result, "exit_code", None
                        ),
                        "stdout": stdout[-4000:],
                        "stderr": stderr[-4000:],
                    }
                    if ran == 0:
                        report["reason"] = (
                            "TestRunner ran but no tests ran."
                        )
                        # Reaching a configured runner is not proof
                        # that a suite exists. A runner that reports
                        # zero tests means no tests are available.
                        report["tests_available"] = False
            except Exception as exc:
                report = {
                    "passed": False,
                    "skipped": False,
                    "tests_run": 0,
                    "reason": f"TestRunner failed: {exc}",
                }

        if report is None:
            task = self._current_task(state)
            test_files = self._discover_test_files(workspace, task)
            node_test_script = self._node_test_script(workspace)

            if not test_files and not node_test_script:
                report = {
                    "passed": False,
                    "skipped": False,
                    "tests_run": 0,
                    "tests_available": False,
                    "needs_tests": True,
                    "test_files": [],
                    "reason": (
                        "No automated test suite in this project "
                        "(no test files and no package.json 'test' "
                        "script). Tests did not run."
                    ),
                }
            elif not test_files:
                report = {
                    "passed": False,
                    "skipped": False,
                    "tests_run": 0,
                    "tests_available": True,
                    "needs_tests": True,
                    "test_files": [],
                    "reason": (
                        "A 'test' script is declared but no test "
                        "files were found; tests did not run."
                    ),
                }
            else:
                report = self._run_pytest(workspace, test_files)
                report["tests_available"] = True

        report.setdefault("tests_available", True)
        report.setdefault("tests_run", 0)

        state.test_report = report
        state.status = "testing_completed"

        # This run describes the test files as they are NOW, so any
        # staleness a repair introduced is retired.
        state.metadata["tests_stale"] = False

        self.finish_reflection(
            state,
            success=bool(report.get("passed", False)),
            notes="Testing completed.",
        )
        self.update_statistics(state)
        self.append_history(state)
        self.logger.info("Tester Agent Finished")
        return state
