from __future__ import annotations

import re

from models.test_failure import TestFailure


class FailedTestParser:

    """
    Converts raw test output into TestFailure objects.
    """

    def parse(
        self,
        execution_report,
    ) -> list[TestFailure]:

        failures = []

        stderr = execution_report.stderr

        framework = execution_report.project_type

        if framework in ("django", "python", "fastapi", "flask"):

            failures.extend(

                self._parse_pytest(stderr)

            )

        elif framework in ("react", "vite", "node"):

            failures.extend(

                self._parse_jest(stderr)

            )

        return failures

    # ---------------------------------------------------------

    def _parse_pytest(
        self,
        text: str,
    ) -> list[TestFailure]:

        failures = []

        pattern = re.compile(

            r"FAILED\s+(.*?)::(.*?)\s+-\s+(.*)"

        )

        for match in pattern.finditer(text):

            failure = TestFailure()

            failure.framework = "pytest"

            failure.file = match.group(1)

            failure.test_name = match.group(2)

            failure.message = match.group(3)

            failure.error_type = self._detect_error_type(
                failure.message
            )

            failure.traceback = text

            failures.append(failure)

        return failures

    # ---------------------------------------------------------

    def _parse_jest(
        self,
        text: str,
    ) -> list[TestFailure]:

        failures = []

        pattern = re.compile(

            r"FAIL\s+(.*)"

        )

        matches = pattern.findall(text)

        for item in matches:

            failure = TestFailure()

            failure.framework = "jest"

            failure.file = item.strip()

            failure.message = "Test Failed"

            failure.traceback = text

            failures.append(failure)

        return failures

    # ---------------------------------------------------------

    def _detect_error_type(
        self,
        message: str,
    ) -> str:

        message = message.lower()

        if "assertionerror" in message:

            return "AssertionError"

        if "importerror" in message:

            return "ImportError"

        if "modulenotfounderror" in message:

            return "ModuleNotFoundError"

        if "typeerror" in message:

            return "TypeError"

        if "attributeerror" in message:

            return "AttributeError"

        if "valueerror" in message:

            return "ValueError"

        return "RuntimeError"