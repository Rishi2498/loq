from __future__ import annotations

from models.error_classification import ErrorClassification
from models.execution_report import ExecutionReport


class ErrorClassifier:
    """
    Converts runtime errors into structured categories.
    """

    def classify(
        self,
        report: ExecutionReport,
    ) -> ErrorClassification:

        result = ErrorClassification()

        if report.success:

            result.category = "success"
            result.severity = "none"
            result.confidence = 1.0
            result.suggested_agent = ""
            return result

        if isinstance(report, dict):
            stderr = report.get("stderr", "")

            errors = "\n".join(
                e.get("message", "")
                for e in report.get("errors", [])
            )

        else:
            stderr = report.stderr

            errors = "\n".join(
                e.message if hasattr(e, "message") else str(e)
                for e in report.errors
            )

        error_text = (stderr + "\n" + errors).lower()

        result.raw_error = error_text

        # -------------------------------------
        # Missing Dependency
        # -------------------------------------

        if (
            "modulenotfounderror" in error_text
            or "no module named" in error_text
        ):

            result.category = "missing_dependency"

            result.suggested_agent = (
                "DependencyInstallerAgent"
            )

            result.severity = "high"

            result.confidence = 0.99

            result.explanation = (
                "Python dependency missing."
            )

            return result

        # -------------------------------------

        if "syntaxerror" in error_text:

            result.category = "syntax_error"

            result.suggested_agent = "FixerAgent"

            result.severity = "critical"

            result.confidence = 1.0

            result.explanation = (
                "Generated invalid syntax."
            )

            return result

        # -------------------------------------

        if "importerror" in error_text:

            result.category = "import_error"

            result.suggested_agent = "FixerAgent"

            result.severity = "high"

            result.confidence = 0.95

            result.explanation = (
                "Incorrect imports."
            )

            return result

        # -------------------------------------

        if "manage.py" in error_text:

            result.category = "django_project_missing"

            result.suggested_agent = (
                "ScaffoldAgent"
            )

            result.severity = "critical"

            result.confidence = 1.0

            result.explanation = (
                "Django project structure missing."
            )

            return result

        # -------------------------------------

        if "404" in error_text:

            result.category = "routing_error"

            result.suggested_agent = "FixerAgent"

            result.severity = "medium"

            result.confidence = 0.90

            result.explanation = (
                "Route configuration issue."
            )

            return result

        # -------------------------------------

        if "assertionerror" in error_text:

            result.category = "test_failure"

            result.suggested_agent = (
                "TestFixAgent"
            )

            result.severity = "medium"

            result.confidence = 0.95

            result.explanation = (
                "Tests are failing."
            )

            return result

        # -------------------------------------

        result.category = "runtime_error"

        result.suggested_agent = "FixerAgent"

        result.severity = "medium"

        result.confidence = 0.60

        result.explanation = (
            "General runtime error."
        )

        return result