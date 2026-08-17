from __future__ import annotations

from pathlib import Path

from models.project_context import ProjectContext


class ContextBuilder:
    """
    Builds an LLM prompt using the analyzed project context.

    Responsibilities
    ----------------
    • Describe the project
    • Describe the framework
    • Describe existing code
    • Describe dependencies
    • Include the current task
    """

    @staticmethod
    def build(
        context: ProjectContext,
        task: str,
    ) -> str:

        sections = [

            ContextBuilder._project_section(context),

            ContextBuilder._dependency_section(context),

            ContextBuilder._structure_section(context),

            ContextBuilder._code_section(context),

            ContextBuilder._task_section(task),

        ]

        return "\n\n".join(
            section
            for section in sections
            if section.strip()
        )

    # -------------------------------------------------

    @staticmethod
    def _project_section(
        context: ProjectContext,
    ) -> str:

        return f"""
PROJECT INFORMATION

Framework : {context.framework}
Language  : {context.language}
Root      : {context.root}
"""

    # -------------------------------------------------

    @staticmethod
    def _dependency_section(
        context: ProjectContext,
    ) -> str:

        if not context.dependencies:
            return ""

        deps = "\n".join(
            f"- {d}"
            for d in context.dependencies
        )

        return f"""
PROJECT DEPENDENCIES

{deps}
"""

    # -------------------------------------------------

    @staticmethod
    def _structure_section(
        context: ProjectContext,
    ) -> str:

        apps = "\n".join(
            f"- {app}"
            for app in context.apps
        )

        files = "\n".join(
            f"- {file}"
            for file in context.files[:100]
        )

        return f"""
PROJECT STRUCTURE

Applications

{apps}

Files

{files}
"""

    # -------------------------------------------------

    @staticmethod
    def _code_section(
        context: ProjectContext,
    ) -> str:

        classes = "\n".join(
            f"- {c}"
            for c in context.classes
        )

        functions = "\n".join(
            f"- {f}"
            for f in context.functions
        )

        urls = "\n".join(
            f"- {u}"
            for u in context.urls
        )

        return f"""
EXISTING CODE

Classes

{classes}

Functions

{functions}

URL Files

{urls}
"""

    # -------------------------------------------------

    @staticmethod
    def _task_section(
        task: str,
    ) -> str:

        return f"""
TASK

{task}

INSTRUCTIONS

1. Modify only the required files.
2. Reuse existing classes whenever possible.
3. Follow the detected framework conventions.
4. Return only the changed files.
"""