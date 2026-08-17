from __future__ import annotations

from models.project_context import ProjectContext


class SearchIndexBuilder:
    """
    Builds a fast lookup index
    for symbols.

    Used by

    Planner

    Coder

    Fixer

    Reviewer

    Semantic Search
    """

    @staticmethod
    def build(
        context: ProjectContext,
    ) -> ProjectContext:

        index = {}

        for file, info in context.file_index.items():

            # ------------------------
            # Classes
            # ------------------------

            for cls in info.get(
                "classes",
                [],
            ):

                index[cls] = {

                    "type": "class",

                    "file": file,

                }

            # ------------------------
            # Functions
            # ------------------------

            for fn in info.get(
                "functions",
                [],
            ):

                index[fn] = {

                    "type": "function",

                    "file": file,

                }

        context.symbol_index = index

        return context