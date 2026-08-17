from dataclasses import dataclass, field


@dataclass
class ScaffoldReport:

    framework: str = ""

    success: bool = True

    created_files: list[str] = field(default_factory=list)

    created_directories: list[str] = field(default_factory=list)

    skipped_files: list[str] = field(default_factory=list)

    warnings: list[str] = field(default_factory=list)

    errors: list[str] = field(default_factory=list)

    metadata: dict = field(default_factory=dict)