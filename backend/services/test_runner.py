from __future__ import annotations

from models.execution_report import ExecutionReport
from models.project_info import ProjectInfo
from services.framework_runner import FrameworkRunner
from services.command_runner import CommandRunner


# Substrings that identify a command executable that could not be
# spawned. Spawning a missing program is not a test failure.
_MISSING_EXECUTABLE_MARKERS = (
    "winerror 2",
    "filenotfounderror",
    "no such file or directory",
    "cannot find the file specified",
    "is not recognized as an internal or external command",
)


def _runner_missing(result) -> bool:
    """
    True when the command never started because it does not exist.
    """

    if getattr(result, "exit_code", -1) is not None:

        try:
            if int(result.exit_code) != -1:
                return False

        except (TypeError, ValueError):
            return False

    stderr = (
        getattr(result, "stderr", "") or ""
    ).lower()

    return any(
        marker in stderr for marker in _MISSING_EXECUTABLE_MARKERS
    )


class TestRunner:
    """
    Runs project test suites.

    Responsibilities
    ----------------
    ✔ Obtain test commands
    ✔ Execute all test commands
    ✔ Merge execution reports
    """

    # ---------------------------------------------------------

    @staticmethod
    def run(
        project: ProjectInfo,
    ) -> ExecutionReport:

        report = ExecutionReport()

        report.project_type = project.framework
        report.working_directory = project.root

        commands = FrameworkRunner.get_test_commands(
            project
        )

        if not commands:

            report.success = True

            report.warnings.append(
                "No test commands configured."
            )

            return report

        overall_success = True

        stdout = []

        stderr = []

        total_duration = 0

        for command in commands:

            result = CommandRunner.run(

                command=command,

                cwd=project.root,

            )

            stdout.append(result.stdout)

            stderr.append(result.stderr)

            total_duration += result.duration

            report.command = " ".join(command)

            report.exit_code = result.exit_code

            # A test command whose executable does not exist never
            # ran. Reporting `[WinError 2] The system cannot find the
            # file specified` as test stderr reads like a broken test
            # suite, and it is what the historical repair loop
            # latched onto. Name the actual problem instead.
            if _runner_missing(result):

                executable = (
                    command[0] if command else "the test runner"
                )

                message = (
                    f"Test runner '{executable}' is not installed or "
                    f"not on PATH; the test suite was never executed."
                )

                report.success = False
                report.stderr = message
                report.warnings.append(message)

                report.metadata[
                    "test_runner_unavailable"
                ] = True

                report.metadata["test_runner"] = executable

                return report

            if not result.success:

                overall_success = False

                break

        report.success = overall_success

        report.stdout = "\n".join(stdout)

        report.stderr = "\n".join(stderr)

        report.duration = total_duration

        return report