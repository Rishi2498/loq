from __future__ import annotations

from models.project_context import ProjectContext


class RepositoryStatistics:
    """
    Computes repository statistics from ProjectContext.

    NOTE:
    This class never scans the filesystem.
    It only analyzes the already-built ProjectContext.
    """

    @staticmethod
    def build(
        context: ProjectContext,
    ) -> ProjectContext:

        stats = {}

        # ----------------------------------------
        # Files
        # ----------------------------------------

        stats["total_files"] = len(context.files)

        stats["python_files"] = sum(
            1
            for file in context.files
            if file.endswith(".py")
        )

        stats["javascript_files"] = sum(
            1
            for file in context.files
            if file.endswith(
                (
                    ".js",
                    ".jsx",
                    ".ts",
                    ".tsx",
                )
            )
        )

        # ----------------------------------------
        # Directories
        # ----------------------------------------

        stats["directories"] = len(
            context.directories
        )

        # ----------------------------------------
        # Django Apps
        # ----------------------------------------

        stats["apps"] = len(
            context.apps
        )

        # ----------------------------------------
        # Classes
        # ----------------------------------------

        stats["classes"] = len(
            context.classes
        )

        # ----------------------------------------
        # Functions
        # ----------------------------------------

        stats["functions"] = len(
            context.functions
        )

        # ----------------------------------------
        # Dependencies
        # ----------------------------------------

        stats["dependencies"] = len(
            context.dependencies
        )

        # ----------------------------------------
        # Indexed Modules
        # ----------------------------------------

        stats["modules"] = len(
            context.module_index
        )

        # ----------------------------------------
        # Store statistics
        # ----------------------------------------

        context.metadata["statistics"] = stats

        return context