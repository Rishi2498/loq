from __future__ import annotations

from models.project_context import ProjectContext


class ProjectGraphBuilder:
    """
    Builds a dependency graph of the repository.

    Graph format

    file
        ├── imports
        ├── classes
        ├── functions
    """

    @staticmethod
    def build(
        context: ProjectContext,
    ) -> ProjectContext:

        graph = {}

        for file, info in context.file_index.items():

            graph[file] = {

                "imports": info.get(
                    "imports",
                    [],
                ),

                "classes": info.get(
                    "classes",
                    [],
                ),

                "functions": info.get(
                    "functions",
                    [],
                ),

            }

        context.project_graph = graph

        return context