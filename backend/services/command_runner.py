from __future__ import annotations

import shutil
import socket
import subprocess
import re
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
    def _resolve_command(
        command: list[str],
    ) -> list[str]:
        """Resolve the executable for Windows.

        ``subprocess`` (shell=False) uses CreateProcess which cannot
        run ``.cmd``/``.bat`` launchers directly (npm/npx ship .cmd
        shims). Rewrite those into ``cmd.exe /c`` invocations and
        resolve bare names to their full path via ``PATH``.
        """

        if not command:
            return command

        exe = shutil.which(command[0])

        if not exe:
            return command

        ext = Path(exe).suffix.lower()

        if ext in (".cmd", ".bat"):

            return ["cmd", "/c", exe, *command[1:]]

        if Path(exe) != Path(command[0]):

            return [exe, *command[1:]]

        return command

    # ---------------------------------------------------------

    @staticmethod
    def logical_command(command: list[str] | str) -> str:
        """Render a command the way a user would actually type it.

        ``_resolve_command`` rewrites ``npm`` into
        ``cmd /c C:\\Program Files\\nodejs\\npm.CMD`` on Windows so
        that ``CreateProcess`` can launch the .cmd shim. Those platform
        details are an execution concern only and must never leak into
        user facing output such as the Project Card, so the wrapper is
        stripped and launcher extensions collapse back to the bare tool
        name (``npm run build``, not
        ``cmd /c C:\\...\\npm.CMD run build``).
        """

        if isinstance(command, str):
            return CommandRunner._logical_command_text(command.strip())

        tokens = [str(token) for token in command]

        # Undo the Windows "cmd /c <resolved shim>" rewrite while
        # keeping the launcher name itself.
        if (
            len(tokens) > 3
            and Path(tokens[0]).stem.lower() == "cmd"
            and tokens[1] in ("/c", "/k")
            and Path(tokens[2]).suffix.lower() in (".cmd", ".bat", ".exe")
        ):
            tokens = [tokens[2], *tokens[3:]]

        # Collapse launcher extensions on the executable only. Arguments
        # such as "run build" or "test:unit" are left untouched.
        if tokens:
            executable = Path(tokens[0])
            if executable.suffix.lower() in (".cmd", ".bat", ".exe"):
                tokens[0] = executable.stem

        return " ".join(tokens)

    # ---------------------------------------------------------

    @staticmethod
    def _logical_command_text(text: str) -> str:
        """Normalize a command that was flattened into a single string.

        ``" ".join(args)`` loses the token boundaries, and the resolved
        Windows shim path may contain spaces, so the launcher is located
        by its extension instead of by splitting on whitespace.
        """

        if not text:
            return ""

        match = re.match(
            r"^(?:cmd\s+/[ck]\s+)?"
            r"(?P<exe>[^\s\"].*?\.(?:cmd|bat|exe))(?=\s|$)",
            text,
            re.IGNORECASE,
        )

        if not match or "*" in match.group("exe") or "?" in match.group("exe"):
            return text

        executable = match.group("exe").strip('"')
        remainder = text[match.end():].strip()
        stem = Path(executable).stem

        return " ".join(part for part in (stem, remainder) if part)

    # ---------------------------------------------------------

    @staticmethod
    def run(
        command: list[str],
        cwd: str | Path,
        timeout: int = 300,
        env: Optional[dict] = None,
    ) -> ExecutionReport:

        report = ExecutionReport()

        command = CommandRunner._resolve_command(command)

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

        command = CommandRunner._resolve_command(command)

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
    def wait_for_startup(
        process: subprocess.Popen,
        timeout: float = 15,
        port: Optional[int] = None,
        poll_interval: float = 0.5,
    ) -> tuple[bool, str, str]:
        """Observe process startup without waiting for termination.

        Returns ``(running, stdout, stderr)`` where ``running`` is True
        when the process is still alive after the grace period (a
        healthy long-running server) or exited cleanly is reported via
        the collected output. A process that already exited is reported
        as not running together with its captured output.
        """

        start = time.time()

        while time.time() - start < timeout:
            if process.poll() is not None:
                try:
                    out, err = process.communicate(timeout=5)
                except Exception:
                    out, err = "", ""
                return False, out or "", err or ""
            if port is not None:
                try:
                    with socket.create_connection(
                        ("127.0.0.1", port),
                        timeout=0.5,
                    ):
                        return True, "", ""
                except OSError:
                    pass
            time.sleep(poll_interval)

        return process.poll() is None, "", ""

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