from __future__ import annotations

from agents.base_agent import BaseAgent
from models.agent_state import AgentState
from services.dependency_service import DependencyService

class InstallerAgent(BaseAgent):

    def __init__(self, services):

        super().__init__(
            name="Installer",
            llm=services.llm,
        )

        self.services = services

        self.installer = DependencyService()

    def execute(
        self,
        state: AgentState,
    ) -> AgentState:

        self.logger.info(
            "Starting Installer Agent"
        )

        if state.project_info is None:

            raise ValueError(
                "Project information missing."
            )

        report = self.installer.install(
            state.project_info
        )

        state.dependency_report = report

        if report.success:

            state.status = "dependencies_installed"

            self.logger.info(
                "Dependencies installed."
            )

        else:

            state.status = "dependency_install_failed"

            state.errors.extend(report.errors)

            self.logger.warning(
                "Dependency installation failed."
            )
        memory = self.vector_memory.search_text(

            "Install project dependencies",

            top_k=5,

        )

        repository_context += "\n\nPrevious Project Knowledge\n"

        repository_context += memory
        return state