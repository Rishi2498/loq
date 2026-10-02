from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from models.execution_error import ExecutionError


@dataclass
class ExecutionReport:
    """
    Runtime execution report produced by the Executor.
    """

    success: bool = False

    project_type: str = "unknown"

    command: str = ""

    working_directory: str = ""

    exit_code: int = -1

    duration: float = 0.0

    stdout: str = ""

    stderr: str = ""
    
    # Test phase output. Declared with defaults so every report
    # (including early failure returns) exposes these attributes.
    test_exit_code: int = -1

    test_stdout: str = ""

    test_stderr: str = ""
    
    warnings: list[str] = field(default_factory=list)

    errors: list[ExecutionError] = field(default_factory=list)

    metadata: dict[str, Any] = field(default_factory=dict)

    # ---------------------------------------------------------

    def add_error(
        self,
        message: str,
        error_type: str = "RuntimeError",
        file: str = "",
        line: int = 0,
        traceback: str = "",
    ) -> None:
        """
        Convenience helper for adding execution errors.
        """

        self.errors.append(
            ExecutionError(
                type=error_type,
                message=message,
                file=file,
                line=line,
                traceback=traceback,
            )
        )

    # ---------------------------------------------------------

    def to_dict(self)-> dict:

        errors = []

        for error in self.errors:

            if isinstance(error, str):
                errors.append({
                    "type": "RuntimeError",
                    "message": error,
                    "file": "",
                    "line": 0,
                })

            else:
                errors.append({
                    "type": error.type,
                    "message": error.message,
                    "file": error.file,
                    "line": error.line,
                })

        return {
            "success": self.success,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "exit_code": self.exit_code,
            "errors": errors,
            "warnings": self.warnings,
        }