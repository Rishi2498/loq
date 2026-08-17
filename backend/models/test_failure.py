from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TestFailure:
    """
    Represents one failed test.
    """

    framework: str = ""

    test_name: str = ""

    file: str = ""

    line: int = 0

    message: str = ""

    traceback: str = ""

    error_type: str = ""

    source_code: str = ""

    related_files: list[str] = field(default_factory=list)

    severity: str = "medium"

    metadata: dict = field(default_factory=dict)

    def to_dict(self):

        return {
            "framework": self.framework,
            "test_name": self.test_name,
            "file": self.file,
            "line": self.line,
            "message": self.message,
            "traceback": self.traceback,
            "error_type": self.error_type,
            "source_code": self.source_code,
            "related_files": self.related_files,
            "severity": self.severity,
            "metadata": self.metadata,
        }