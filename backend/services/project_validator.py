from __future__ import annotations

from models.project_context import ProjectContext
from models.validation_report import ValidationReport


class ProjectValidator:
    """
    Validates the generated ProjectContext.

    This validator DOES NOT modify the project.

    It only verifies that the analyzer
    produced a healthy context.
    """

    @staticmethod
    def validate(
        context: ProjectContext,
    ) -> ValidationReport:

        report = ValidationReport()

        # ----------------------------------
        # Framework
        # ----------------------------------

        if context.framework == "unknown":

            report.valid = False

            report.errors.append(
                "Unable to detect project framework."
            )

        # ----------------------------------
        # Root
        # ----------------------------------

        if not context.root:

            report.valid = False

            report.errors.append(
                "Project root not found."
            )

        # ----------------------------------
        # Files
        # ----------------------------------

        if len(context.files) == 0:

            report.valid = False

            report.errors.append(
                "No project files detected."
            )

        # ----------------------------------
        # File Index
        # ----------------------------------

        if len(context.file_index) == 0:

            report.warnings.append(
                "File index is empty."
            )

        # ----------------------------------
        # Module Index
        # ----------------------------------

        if len(context.module_index) == 0:

            report.warnings.append(
                "Module index is empty."
            )

        # ----------------------------------
        # Search Index
        # ----------------------------------

        if len(context.symbol_index) == 0:

            report.warnings.append(
                "Search index is empty."
            )

        # ----------------------------------
        # Dependency Graph
        # ----------------------------------

        if len(context.dependency_graph) == 0:

            report.warnings.append(
                "Dependency graph is empty."
            )

        # ----------------------------------
        # Project Graph
        # ----------------------------------

        if len(context.project_graph) == 0:

            report.warnings.append(
                "Project graph is empty."
            )

        # ----------------------------------
        # Dependencies
        # ----------------------------------

        if len(context.dependencies) == 0:

            report.warnings.append(
                "No dependencies detected."
            )

        # ----------------------------------
        # Statistics
        # ----------------------------------

        if "statistics" not in context.metadata:

            report.warnings.append(
                "Repository statistics missing."
            )

        # ----------------------------------
        # Store metadata
        # ----------------------------------

        report.metadata = {

            "framework": context.framework,

            "language": context.language,

            "files": len(context.files),

            "classes": len(context.classes),

            "functions": len(context.functions),

            "dependencies": len(context.dependencies),

        }

        return report