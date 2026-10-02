from __future__ import annotations

from agents.base_agent import BaseAgent
from models.agent_state import AgentState
from services.dependency_service import DependencyService
from services.framework_runner import FrameworkRunner


class InstallerAgent(BaseAgent):

    def __init__(self, services):
        super().__init__(
            name="Installer",
            llm=services.llm,
        )
        self.services = services
        self.installer = DependencyService()

    def execute(self, state: AgentState) -> AgentState:
        self.logger.info("Starting Installer Agent")

        if state.project_info is None:
            raise ValueError("Project information missing.")

        project = state.project_info
        workspace = state.metadata.get("workspace", "")

        # For React/Vite: use FrameworkRunner for npm install
        if project.framework in ("react", "vite"):
            self.logger.info(f"Installing npm dependencies for {project.framework}")
            reports = FrameworkRunner.install(project)
            success = all(r.success for r in reports)
            if success:
                state.status = "dependencies_installed"
                self.logger.info("npm dependencies installed.")

                state.resolve_errors("install")
            else:
                state.status = "dependency_install_failed"
                for r in reports:
                    if not r.success:
                        state.add_error(
                            r.stderr,
                            stage="install",
                        )
                self.logger.warning("npm install failed.")
        else:
            # For Python frameworks: use DependencyService
            report = self.installer.install(project)
            state.dependency_report = report
            if report.success:
                state.status = "dependencies_installed"
                self.logger.info("Dependencies installed.")

                state.resolve_errors("install")
            else:
                state.status = "dependency_install_failed"
                for error in report.errors:
                    state.add_error(
                        error,
                        stage="install",
                    )
                self.logger.warning("Dependency installation failed.")

        self.append_history(state)
        return state
