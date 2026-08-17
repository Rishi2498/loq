from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProcessInfo:
    """
    Stores runtime process information for the Executor.
    """

    # ---------------------------------------------------------
    # Project Information
    # ---------------------------------------------------------

    framework: str = "unknown"

    root: str = ""

    entry_file: str = ""

    install_command: list[str] = field(default_factory=list)

    run_command: list[str] = field(default_factory=list)

    build_command: list[str] = field(default_factory=list)

    test_command: list[str] = field(default_factory=list)

    confidence: float = 0.0

    # ---------------------------------------------------------
    # Runtime Information
    # ---------------------------------------------------------

    process: Any | None = None

    pid: int | None = None

    running: bool = False

    exit_code: int | None = None

    stdout: str = ""

    stderr: str = ""