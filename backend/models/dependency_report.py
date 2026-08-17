from dataclasses import dataclass, field


@dataclass
class DependencyReport:

    framework: str = ""

    success: bool = False

    command: list[str] = field(default_factory=list)

    installed: list[str] = field(default_factory=list)

    skipped: list[str] = field(default_factory=list)

    warnings: list[str] = field(default_factory=list)

    errors: list[str] = field(default_factory=list)

    duration: float = 0.0