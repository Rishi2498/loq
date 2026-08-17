from __future__ import annotations

from models.execution_report import ExecutionReport
from models.project_info import ProjectInfo
from services.framework_runner import FrameworkRunner
from services.command_runner import CommandRunner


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

            if not result.success:

                overall_success = False

                break

        report.success = overall_success

        report.stdout = "\n".join(stdout)

        report.stderr = "\n".join(stderr)

        report.duration = total_duration

        return report