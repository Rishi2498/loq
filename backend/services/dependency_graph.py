from __future__ import annotations

from models.project_context import ProjectContext


class DependencyGraph:
    """
    Builds dependency relationships
    between project modules.

    Example

    accounts/views.py

        ├── accounts/models.py

        ├── accounts/serializers.py

        └── django.shortcuts
    """

    @staticmethod
    def build(
        context: ProjectContext,
    ) -> ProjectContext:

        graph = {}

        modules = context.module_index

        for file, info in context.file_index.items():

            imports = info.get(
                "imports",
                [],
            )

            dependencies = []

            for module in imports:

                if module in modules:

                    dependencies.append(

                        modules[module]

                    )

            graph[file] = dependencies

        context.dependency_graph = graph

        return context