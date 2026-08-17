from __future__ import annotations

from pathlib import Path

from models.test_failure import TestFailure
from models.test_analysis import TestAnalysis


class TestAnalyzer:
    """
    Determines the real cause of failed tests.
    """

    def analyze(
        self,
        failures: list[TestFailure],
        workspace: str,
    ) -> list[TestAnalysis]:

        analyses = []

        workspace = Path(workspace)

        for failure in failures:

            analysis = TestAnalysis(
                failure=failure
            )

            analysis.category = self._detect_category(
                failure
            )

            analysis.root_cause = self._root_cause(
                failure
            )

            analysis.confidence = self._confidence(
                failure
            )

            analysis.suggested_agent = self._agent(
                analysis.category
            )

            analysis.affected_files = self._related_files(
                workspace,
                failure,
            )

            analysis.suggestions = self._suggestions(
                analysis.category
            )

            analyses.append(
                analysis
            )

        return analyses

    # ---------------------------------------------------

    def _detect_category(
        self,
        failure: TestFailure,
    ) -> str:

        error = failure.error_type.lower()

        if error == "assertionerror":
            return "logic"

        if error == "importerror":
            return "import"

        if error == "modulenotfounderror":
            return "dependency"

        if error == "typeerror":
            return "type"

        if error == "attributeerror":
            return "attribute"

        if error == "valueerror":
            return "validation"

        return "runtime"

    # ---------------------------------------------------

    def _root_cause(
        self,
        failure: TestFailure,
    ) -> str:

        mapping = {

            "AssertionError":
                "Business logic failure",

            "ImportError":
                "Import statement is incorrect",

            "ModuleNotFoundError":
                "Missing dependency",

            "TypeError":
                "Invalid data type",

            "AttributeError":
                "Missing attribute",

            "ValueError":
                "Invalid input",

        }

        return mapping.get(

            failure.error_type,

            "Unknown runtime error"

        )

    # ---------------------------------------------------

    def _confidence(
        self,
        failure: TestFailure,
    ) -> float:

        if failure.error_type:

            return 0.95

        return 0.60

    # ---------------------------------------------------

    def _agent(
        self,
        category: str,
    ) -> str:

        if category == "dependency":

            return "DependencyInstallerAgent"

        return "FixerAgent"

    # ---------------------------------------------------

    def _related_files(
        self,
        workspace: Path,
        failure: TestFailure,
    ) -> list[str]:

        files = []

        stem = Path(
            failure.file
        ).stem.replace("test_", "")

        for file in workspace.rglob("*.py"):

            if stem in file.stem:

                files.append(

                    str(

                        file.relative_to(
                            workspace
                        )

                    )

                )

        return files

    # ---------------------------------------------------

    def _suggestions(
        self,
        category: str,
    ) -> list[str]:

        mapping = {

            "logic": [

                "Review business logic",

                "Verify assertions",

            ],

            "dependency": [

                "Install missing package",

                "Update requirements",

            ],

            "import": [

                "Correct import path",

            ],

            "type": [

                "Verify variable types",

            ],

            "attribute": [

                "Check class members",

            ],

            "validation": [

                "Validate input",

            ],

            "runtime": [

                "Inspect traceback",

            ],

        }

        return mapping.get(

            category,

            []

        )