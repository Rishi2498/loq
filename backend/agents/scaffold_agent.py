from __future__ import annotations

from agents.base_agent import BaseAgent
from models.agent_state import AgentState
from services.scaffold_service import ScaffoldService


class ScaffoldAgent(BaseAgent):
    """
    Creates the required project scaffold before code generation.

    Workflow
    --------
    1. Read detected project information
    2. Generate missing project structure
    3. Save scaffold report
    4. Update AgentState
    """

    def __init__(self, services):

        super().__init__(
            name="Scaffold",
            llm=services.llm,
        )

        self.services = services
        
    def execute(self, state: AgentState) -> AgentState:

        self.logger.info("Starting Scaffold Agent")

        # ----------------------------
        # Validate project info
        # ----------------------------
        if state.project_info is None:
            raise ValueError(
                "Project information not found. Run FrameworkDetector first."
            )

        workspace = state.metadata.get(
            "workspace",
            "workspace",
        )

        self.logger.info(
            f"Workspace: {workspace}"
        )

        self.logger.info(
            f"Framework: {state.project_info.framework}"
        )

        # ----------------------------
        # Create scaffold
        # ----------------------------
        report = self.scaffold.create_project(
            framework=state.project_info.framework,
            workspace=workspace,
        )

        # ----------------------------
        # Update state
        # ----------------------------
        state.scaffold_report = report

        if report.success:

            state.status = "scaffold_completed"

            self.logger.info(
                f"Created {len(report.created_files)} file(s)."
            )

        else:

            state.status = "scaffold_failed"

            state.errors.extend(report.errors)

            self.logger.warning(
                "Scaffold generation failed."
            )

        self.logger.info(
            "Scaffold Agent completed."
        )

        return state