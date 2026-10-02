from __future__ import annotations

from models.execution_report import ExecutionReport
from models.project_info import ProjectInfo

from services.command_runner import CommandRunner
from services.framework_runner import FrameworkRunner
from services.test_runner import TestRunner


def _safe_print(*args, sep=" ", end="\n"):
    """Console-safe print."""
    text = sep.join(str(a) for a in args)
    try:
        print(text, end=end, flush=True)
    except Exception:
        try:
            print(text.encode("ascii", "replace").decode(), end=end, flush=True)
        except Exception:
            pass


class ExecutionService:

    @staticmethod
    def create_empty_report():
        return ExecutionReport()

    @staticmethod
    def execute(
        project: ProjectInfo,
    ) -> ExecutionReport:

        report = ExecutionReport()

        report.project_type = project.framework
        report.working_directory = project.root

        _metadata = getattr(project, "metadata", None) or {}
        events = _metadata.get("events") if isinstance(_metadata, dict) else None

        # =========================================================
        # For React/Vite: install deps + build before starting
        # =========================================================
        if project.framework in ("react", "vite"):
            if events:
                events.add("Executor", "install", "Installing npm dependencies")
            _safe_print("[Executor] Running npm install...")
            install_reports = FrameworkRunner.install(project)
            for r in install_reports:
                if not r.success:
                    report.add_error(f"npm install failed: {r.stderr}")
                    report.success = False
                    report.exit_code = r.exit_code
                    report.stdout = getattr(r, "stdout", "") or ""
                    report.stderr = getattr(r, "stderr", "") or r.stderr or "npm install failed"
                    report.metadata["failed_command"] = getattr(r, "command", "") or "npm install"
                    report.metadata["commands_attempted"] = "install"
                    return report

            if events:
                events.add("Executor", "build", "Building project")
            _safe_print("[Executor] Running npm run build...")

            # The production build is a step of its own. Record the
            # logical command and the real outcome separately from the
            # dev server launch below, so reporting never describes a
            # dev server as if it were a build.
            _build_commands = FrameworkRunner.get_build_commands(project)

            _build_command = (
                CommandRunner.logical_command(_build_commands[0])
                if _build_commands
                else ""
            )

            build_reports = FrameworkRunner.build(project)

            report.metadata["build"] = {
                "command": _build_command,
                "executed": bool(build_reports),
                "success": (
                    all(r.success for r in build_reports)
                    if build_reports
                    else False
                ),
                "exit_code": (
                    build_reports[0].exit_code if build_reports else -1
                ),
            }

            for r in build_reports:
                if not r.success:
                    report.add_error(f"npm build failed: {r.stderr}")
                    report.success = False
                    report.exit_code = r.exit_code
                    report.stdout = getattr(r, "stdout", "") or ""
                    report.stderr = getattr(r, "stderr", "") or r.stderr or "npm build failed"
                    report.metadata["failed_command"] = getattr(r, "command", "") or "npm run build"
                    report.metadata["commands_attempted"] = "build"
                    return report
            _safe_print("[Executor] Build succeeded")

        report.metadata["commands_attempted"] = "run"

        # =========================================================
        # Run Project
        # =========================================================
        if events:
            events.add("Executor", "run", "Starting application")

        process = FrameworkRunner.run(project)

        # Application servers are long-running: a process that is still
        # alive after the startup grace period counts as a successful
        # launch instead of a timeout failure. Finite commands are
        # judged by their exit code as before.
        try:
            running, _out, _err = CommandRunner.wait_for_startup(
                process,
                port=FrameworkRunner.default_server_port(
                    project.framework
                ),
            )
        except Exception as exc:
            running, _out, _err = False, "", f"Startup failed: {exc}"

        _out = _out if isinstance(_out, str) else ""
        _err = _err if isinstance(_err, str) else ""

        # The dev server command is reported in logical form. The
        # resolved Windows launcher (cmd /c ...\npm.CMD) is an execution
        # detail and must not be shown to the user.
        _run_commands = FrameworkRunner.get_run_commands(project)

        _run_command = (
            CommandRunner.logical_command(_run_commands[0])
            if _run_commands
            else ""
        )

        report.metadata["run"] = {
            "command": _run_command,
            "executed": True,
        }

        report.command = _run_command or CommandRunner.logical_command(
            getattr(process, "args", []) or []
        )

        if running:
            report.stdout = _out
            report.stderr = _err
            report.exit_code = 0
            report.success = True
        else:
            _code = (
                process.returncode
                if isinstance(process.returncode, int)
                else -1
            )
            report.stdout = _out
            report.stderr = _err
            report.exit_code = _code
            report.success = _code == 0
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
        # Always clean up the observed process: no orphaned servers.
        # wait_for_startup never reaps a still-running process.
        try:
            if CommandRunner.is_running(process):
                CommandRunner.terminate(process)
                report.metadata["server_cleanup"] = "terminated"
            else:
                report.metadata["server_cleanup"] = "not_running"
        except Exception as exc:
            report.metadata["server_cleanup"] = f"failed: {exc}"

        report.metadata.update(
            {
                "runtime_stdout": report.stdout,
                "runtime_stderr": report.stderr,
                "return_code": report.exit_code,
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

        report.test_exit_code = getattr(test_report, "exit_code", -1)
        report.test_stdout = getattr(test_report, "stdout", "") or ""
        report.test_stderr = getattr(test_report, "stderr", "") or ""

        if not report.success:

            _err_text = getattr(test_report, "stderr", "") or report.stderr or ""
            if _err_text:
                report.add_error(_err_text)

        return report