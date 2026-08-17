from __future__ import annotations

import re
import traceback

from models.execution_report import ExecutionError


class ErrorAnalyzer:
    """
    Converts raw runtime output into structured ExecutionError objects.

    Supports:
    - Python Tracebacks
    - SyntaxError
    - ImportError
    - ModuleNotFoundError
    - NameError
    - AttributeError
    - TypeError
    - ValueError
    - RuntimeError
    """

    ERROR_PATTERN = re.compile(
        r'File "(.*?)", line (\d+).*?\n(.*)',
        re.DOTALL,
    )

    @staticmethod
    def analyze(stderr: str) -> list[ExecutionError]:

        errors = []

        if not stderr:
            return errors

        # -------------------------
        # Split multiple tracebacks
        # -------------------------

        blocks = stderr.split("Traceback")

        for block in blocks:

            if not block.strip():
                continue

            block = "Traceback" + block

            error = ErrorAnalyzer.parse_traceback(block)

            if error:
                errors.append(error)

        # fallback

        if not errors:

            errors.append(
                ExecutionError(
                    type="RuntimeError",
                    message=stderr.strip(),
                    traceback=stderr,
                )
            )

        return errors

    @staticmethod
    def parse_traceback(text: str):

        file = ""
        line = 0

        m = ErrorAnalyzer.ERROR_PATTERN.search(text)

        if m:

            file = m.group(1)

            line = int(m.group(2))

        last_line = text.strip().splitlines()[-1]

        if ":" in last_line:

            error_type, message = last_line.split(
                ":",
                1,
            )

            error_type = error_type.strip()

            message = message.strip()

        else:

            error_type = "RuntimeError"

            message = last_line

        return ExecutionError(

            type=error_type,

            message=message,

            file=file,

            line=line,

            traceback=text,
        )