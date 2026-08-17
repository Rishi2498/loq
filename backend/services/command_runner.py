from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Optional

from models.execution_report import ExecutionReport


class CommandRunner:
    """
    Executes shell commands.

    Responsibilities
    ----------------
    ✔ Execute foreground commands
    ✔ Execute background commands
    ✔ Capture stdout/stderr
    ✔ Handle timeouts
    ✔ Return ExecutionReport
    """

    # ---------------------------------------------------------

    @staticmethod
    def run(
        command: list[str],
        cwd: str | Path,
        timeout: int = 300,
        env: Optional[dict] = None,
    ) -> ExecutionReport:

        report = ExecutionReport()

        report.command = " ".join(command)
        report.working_directory = str(Path(cwd).resolve())

        start = time.time()

        try:

            result = subprocess.run(
                command,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )

            report.success = result.returncode == 0
            report.exit_code = result.returncode

            report.stdout = result.stdout
            report.stderr = result.stderr

        except subprocess.TimeoutExpired:

            report.success = False

            report.stderr = (
                f"Command timed out after {timeout} seconds."
            )

            report.exit_code = -1

        except FileNotFoundError as e:

            report.success = False
            report.stderr = str(e)
            report.exit_code = -1

        except Exception as e:

            report.success = False
            report.stderr = str(e)
            report.exit_code = -1

        finally:

            report.duration = round(
                time.time() - start,
                2,
            )

        return report

    # ---------------------------------------------------------

    @staticmethod
    def run_background(
        command: list[str],
        cwd: str | Path,
        env: Optional[dict] = None,
    ) -> subprocess.Popen:

        process = subprocess.Popen(
            command,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            env=env,
        )

        return process

    # ---------------------------------------------------------

    @staticmethod
    def terminate(
        process: subprocess.Popen,
    ) -> bool:

        try:

            process.terminate()

            process.wait(timeout=10)

            return True

        except Exception:

            try:

                process.kill()

                return True

            except Exception:

                return False

    # ---------------------------------------------------------

    @staticmethod
    def read_output(
        process: subprocess.Popen,
    ) -> tuple[str, str]:

        stdout = ""
        stderr = ""

        try:

            if process.stdout:

                stdout = process.stdout.read()

            if process.stderr:

                stderr = process.stderr.read()

        except Exception:
            pass

        return stdout, stderr

    # ---------------------------------------------------------

    @staticmethod
    def is_running(
        process: subprocess.Popen,
    ) -> bool:

        return process.poll() is None