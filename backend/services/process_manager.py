from __future__ import annotations

from concurrent.futures import process
import subprocess
from pathlib import Path
import subprocess
from models.process_info import ProcessInfo


class ProcessManager:

    """
    Manages long-running processes.

    Examples:
        Django server
        React dev server
        FastAPI
        Flask
    """

    # ----------------------------------------------------

    @staticmethod
    def start(
        command: list[str],
        working_directory: str | Path,
    ) -> ProcessInfo:

        process = subprocess.Popen(

            command,

            cwd=working_directory,

            stdout=subprocess.PIPE,

            stderr=subprocess.PIPE,

            text=True,

        )

        return ProcessInfo(

            process=process,

            pid=process.pid,

            command=" ".join(command),

            working_directory=str(working_directory),

            running=True,

        )

    # ----------------------------------------------------
    
    @staticmethod
    def stop(info: ProcessInfo):

        if info.process is None:
            return

        if info.process.poll() is None:

            info.process.terminate()
            info.process.wait(timeout=5)

        info.running = False

    # ----------------------------------------------------

    @staticmethod
    def kill(
        info: ProcessInfo,
    ):

        if info.process is None:

            return

        if info.process.poll() is None:

            info.process.kill()

        info.running = False

    # ----------------------------------------------------

    @staticmethod
    def restart(
        info: ProcessInfo,
    ) -> ProcessInfo:

        ProcessManager.stop(info)

        command = info.command.split()

        return ProcessManager.start(

            command,

            info.working_directory,

        )

    # ----------------------------------------------------

    @staticmethod
    def is_running(
        info: ProcessInfo,
    ) -> bool:

        if info.process is None:

            return False

        return info.process.poll() is None
    
    