from __future__ import annotations

import subprocess
import threading
import time

from pathlib import Path
from dataclasses import dataclass


@dataclass
class TerminalResult:

    success: bool

    command: str

    return_code: int

    stdout: str

    stderr: str

    duration: float


@dataclass
class TerminalProcess:

    pid: int

    command: str

    process: subprocess.Popen

    started_at: float
class TerminalManager:

    def __init__(self):

        self.processes = {}

    # --------------------------------------------------

    def register(
        self,
        process: TerminalProcess,
    ):

        self.processes[process.pid] = process

    # --------------------------------------------------

    def get(
        self,
        pid: int,
    ):

        return self.processes.get(pid)

    # --------------------------------------------------

    def remove(
        self,
        pid: int,
    ):

        self.processes.pop(
            pid,
            None,
        )

    # --------------------------------------------------

    def list_processes(self):

        return list(
            self.processes.values()
        )

class TerminalProvider:

    """
    Executes shell commands.

    Supports

    Python

    Git

    npm

    pip

    pytest

    Docker

    Any shell command
    """

    def __init__(self):

        self.manager = TerminalManager()

    def run_command(

        self,

        command: str,

        cwd: str | None = None,

        timeout: int = 300,

    ) -> TerminalResult:

        start = time.perf_counter()

        completed = subprocess.run(

            command,

            shell=True,

            cwd=cwd,

            capture_output=True,

            text=True,

            timeout=timeout,

        )

        duration = round(

            time.perf_counter() - start,

            2,

        )

        return TerminalResult(

            success=completed.returncode == 0,

            command=command,

            return_code=completed.returncode,

            stdout=completed.stdout,

            stderr=completed.stderr,

            duration=duration,

        )
    
    def run_background(

        self,

        command: str,

        cwd: str | None = None,

    ):

        process = subprocess.Popen(

            command,

            cwd=cwd,

            shell=True,

            stdout=subprocess.PIPE,

            stderr=subprocess.PIPE,

            text=True,

        )

        model = TerminalProcess(

            pid=process.pid,

            command=command,

            process=process,

            started_at=time.time(),

        )

        self.manager.register(

            model

        )

        return model
    
    def kill_process(

        self,

        pid: int,

    ):

        process = self.manager.get(pid)

        if process is None:

            return False

        process.process.kill()

        self.manager.remove(pid)

        return True
    
    def read_output(

        self,

        pid: int,

    ):

        process = self.manager.get(pid)

        if process is None:

            return None

        stdout = process.process.stdout.read()

        stderr = process.process.stderr.read()

        return {

            "stdout": stdout,

            "stderr": stderr,

        }