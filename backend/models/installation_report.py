from dataclasses import dataclass, field


@dataclass
class InstallationReport:

    success: bool = False

    manager: str = ""

    command: list[str] = field(default_factory=list)

    stdout: str = ""

    stderr: str = ""

    duration: float = 0

    installed_packages: list[str] = field(default_factory=list)

    skipped_packages: list[str] = field(default_factory=list)

    errors: list[str] = field(default_factory=list)