from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ProjectInfo:
    framework: str = "unknown"

    root: str = ""

    run_command: list[str] = field(default_factory=list)

    build_command: list[str] = field(default_factory=list)

    install_command: list[str] = field(default_factory=list)

    test_command: list[str] = field(default_factory=list)

    entry_file: str = ""

    confidence: float = 0.0

    health_url: Optional[str] = None