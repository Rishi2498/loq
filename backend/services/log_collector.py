from __future__ import annotations

from models.process_info import ProcessInfo


class LogCollector:

    """
    Collects logs from running processes.
    """

    # -----------------------------------------------------

    @staticmethod
    def collect(
        process: ProcessInfo,
    ) -> dict:

        stdout = ""
        stderr = ""

        if process.process is None:

            return {

                "stdout": "",

                "stderr": "",

            }

        try:

            if process.process.stdout:

                stdout = process.process.stdout.read()

            if process.process.stderr:

                stderr = process.process.stderr.read()

        except Exception:

            pass

        return {

            "stdout": stdout,

            "stderr": stderr,

        }

    # -----------------------------------------------------

    @staticmethod
    def tail_stdout(

        process: ProcessInfo,

        lines: int = 20,

    ):

        logs = LogCollector.collect(process)

        return "\n".join(

            logs["stdout"].splitlines()[-lines:]

        )

    # -----------------------------------------------------

    @staticmethod
    def tail_stderr(

        process: ProcessInfo,

        lines: int = 20,

    ):

        logs = LogCollector.collect(process)

        return "\n".join(

            logs["stderr"].splitlines()[-lines:]

        )

    # -----------------------------------------------------

    @staticmethod
    def merge_logs(

        process: ProcessInfo,

    ):

        logs = LogCollector.collect(process)

        return (

            logs["stdout"]

            + "\n"

            + logs["stderr"]

        )