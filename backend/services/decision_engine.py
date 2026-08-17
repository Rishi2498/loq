from __future__ import annotations

from models.decision import Decision
from models.error_classification import ErrorClassification


class DecisionEngine:
    """
    Chooses which agent should execute next.

    Input:
        ErrorClassification

    Output:
        Decision
    """

    def decide(
        self,
        classification: ErrorClassification,
    ) -> Decision:

        decision = Decision()

        # ----------------------------------
        # Success
        # ----------------------------------

        if classification.category == "success":

            decision.action = "finish"

            decision.stop_pipeline = True

            decision.reason = "Execution completed successfully."

            decision.confidence = 1.0

            return decision

        # ----------------------------------
        # Missing dependency
        # ----------------------------------

        if classification.category == "missing_dependency":

            decision.next_agent = "DependencyInstallerAgent"

            decision.action = "install_dependencies"

            decision.reason = (
                "Missing package detected."
            )

            decision.retry_execution = True

            decision.confidence = 0.99

            return decision

        # ----------------------------------
        # Django scaffold
        # ----------------------------------

        if classification.category == "django_project_missing":

            decision.next_agent = "ScaffoldAgent"

            decision.action = "create_project"

            decision.reason = (
                "Project structure missing."
            )

            decision.retry_execution = True

            decision.confidence = 1.0

            return decision

        # ----------------------------------
        # Syntax error
        # ----------------------------------

        if classification.category == "syntax_error":

            decision.next_agent = "FixerAgent"

            decision.action = "repair_code"

            decision.reason = (
                "Syntax error detected."
            )

            decision.retry_execution = True

            decision.confidence = 1.0

            return decision

        # ----------------------------------
        # Import error
        # ----------------------------------

        if classification.category == "import_error":

            decision.next_agent = "FixerAgent"

            decision.action = "repair_imports"

            decision.reason = (
                "Import problem detected."
            )

            decision.retry_execution = True

            decision.confidence = 0.95

            return decision

        # ----------------------------------
        # Test failure
        # ----------------------------------

        if classification.category == "test_failure":

            decision.next_agent = "TestFixAgent"

            decision.action = "repair_tests"

            decision.reason = (
                "Tests are failing."
            )

            decision.retry_execution = True

            decision.confidence = 0.95

            return decision

        # ----------------------------------
        # Routing error
        # ----------------------------------

        if classification.category == "routing_error":

            decision.next_agent = "FixerAgent"

            decision.action = "repair_routes"

            decision.reason = (
                "Routing configuration issue."
            )

            decision.retry_execution = True

            decision.confidence = 0.90

            return decision

        # ----------------------------------
        # Default
        # ----------------------------------

        decision.next_agent = "FixerAgent"

        decision.action = "repair_runtime"

        decision.reason = (
            "General runtime failure."
        )

        decision.retry_execution = True

        decision.confidence = 0.60

        return decision