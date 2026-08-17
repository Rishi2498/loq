from __future__ import annotations

from models.execution_report import ExecutionReport
from models.project_info import ProjectInfo

from services.framework_runner import FrameworkRunner
from services.test_runner import TestRunner


class ExecutionService:

    @staticmethod
    def create_empty_report():

        return {
            "success": False,
            "output": "",
            "stderr": "",
            "errors": [],
            "warnings": [],
        }

    @staticmethod
    def execute(
        project: ProjectInfo,
    ) -> ExecutionReport:

        report = ExecutionReport()

        report.project_type = project.framework
        report.working_directory = project.root

        # -----------------------------
        # Run Project
        # -----------------------------
        events = project.metadata.get("events")

        if events:

            events.add(

                "Executor",

                "install",

                "Installing dependencies",

            )
        if events:

            events.add(

                "Executor",

                "run",

                "Starting application",

            )
        process = FrameworkRunner.run(project)

        report.command = " ".join(process.args)

        report.stdout = process.stdout
        process.stderr = process.stderr
        report.return_code = process.returncode

        report.success = process.returncode == 0
        if events:

            if report.success:

                events.add(

                    "Executor",

                    "success",

                    "Application started successfully",

                )

            else:

                events.add(

                    "Executor",

                    "failed",

                    "Application failed to start",

                )
        report.metadata.update(
            {
                "runtime_stdout": process.stdout,
                "runtime_stderr": process.stderr,
                "return_code": process.returncode,
            }
        )

        # -----------------------------
        # Run Tests
        # -----------------------------
        if events:

            events.add(

                "Executor",

                "tests",

                "Running tests",

            )
        test_report = TestRunner.run(project)

        report.test_exit_code = test_report.exit_code
        report.test_stdout = test_report.stderr
        report.test_stderr = test_report.stderr

        if not report.success:

            report.errors.append(test_report.stderr or process.stderr)

        return report