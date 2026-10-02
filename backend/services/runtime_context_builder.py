from __future__ import annotations

from models.agent_state import AgentState


class RuntimeContextBuilder:
    """
    Builds runtime debugging context for the Fixer Agent.

    Sources:
        • Project Analyzer
        • Execution Report
        • Reviewer Report
        • Retry History
        • Current Task
    """

    @staticmethod
    def build(state: AgentState) -> str:

        project = state.project_context

        execution = state.execution_report

        review = state.review_report or {}

        retry = state.retry_info

        context = []

        context.append("# Runtime Context")

        context.append(f"Framework: {project.framework}")
        context.append(f"Language: {project.language}")

        context.append("")

        context.append("## Dependencies")

        for dep in project.dependencies:
            context.append(f"- {dep}")

        context.append("")

        context.append("## Project Files")

        for file in project.files:
            context.append(f"- {file}")

        context.append("")

        context.append("## Execution")

        if isinstance(execution, dict):
            context.append(
                f"Success : {execution.get('success')}"
            )

            context.append(
                f"Command : {execution.get('command')}"
            )

            context.append(
                f"Exit Code : {execution.get('exit_code')}"
            )

            context.append("")

            context.append("### stderr")

            context.append(
                execution.get("stderr", "")
            )

            context.append("")

            context.append("### stdout")

            context.append(
                execution.get("stdout", "")
            )
        else:
            context.append(
                f"Success : {execution.success}"
            )

            context.append(
                f"Command : {execution.command}"
            )

            context.append(
                f"Exit Code : {execution.exit_code}"
            )

            context.append("")

            context.append("### stderr")

            context.append(
                execution.stderr
            )

            context.append("")

            context.append("### stdout")

            context.append(
                execution.stdout
            )

        context.append("")

        context.append("## Reviewer")

        context.append(str(review))

        context.append("")

        context.append("## Retry History")

        for item in retry.retry_history:
            context.append(item)

        context.append("")

        context.append("## Failed Files")

        for file in retry.failed_files:
            context.append(file)

        context.append("")

        context.append("## Fixed Files")

        for file in retry.fixed_files:
            context.append(file)

        return "\n".join(context)