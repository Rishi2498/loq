from __future__ import annotations

from agents.executor_agent import ExecutorAgent
from agents.fix_agent import FixerAgent
from agents.installer_agent import InstallerAgent
from agents.scaffold_agent import ScaffoldAgent

# Future
# from agents.test_fix_agent import TestFixAgent

from models.agent_state import AgentState


class SelfHealingController:
    """
    Orchestrates the complete self-healing execution loop.

    Flow
    ----
    Executor
        ↓
    Error Classifier
        ↓
    Decision Engine
        ↓
    Selected Repair Agent
        ↓
    Retry Execution
    """

    def __init__(self):

        self.executor = ExecutorAgent()

        self.fixer = FixerAgent()

        self.installer = InstallerAgent()

        self.scaffold = ScaffoldAgent()

        # Future
        # self.test_fixer = TestFixAgent()

        self.agent_registry = {
            "FixerAgent": self.fixer,
            "DependencyInstallerAgent": self.installer,
            "ScaffoldAgent": self.scaffold,
            # "TestFixAgent": self.test_fixer,
        }

    # ---------------------------------------------------------
    # Execute the selected repair agent
    # ---------------------------------------------------------

    def execute_agent(
        self,
        state: AgentState,
    ) -> AgentState:

        decision = state.decision

        if decision is None:
            return state

        agent = self.agent_registry.get(
            decision.next_agent
        )

        if agent is None:
            return state

        return agent.execute(state)

    # ---------------------------------------------------------
    # Main Self-Healing Loop
    # ---------------------------------------------------------

    def execute(
        self,
        state: AgentState,
    ) -> AgentState:

        while True:

            # ---------------------------------------------
            # Execute Project
            # ---------------------------------------------

            state = self.executor.execute(state)

            report = state.execution_report

            # ---------------------------------------------
            # Success
            # ---------------------------------------------

            if report.get("success", False):

                state.status = "completed"

                break

            # ---------------------------------------------
            # Stop requested
            # ---------------------------------------------

            if state.decision and state.decision.stop_pipeline:

                state.status = "failed"

                break

            # ---------------------------------------------
            # Retry limit reached
            # ---------------------------------------------

            if not state.retry_info.retry_required:

                state.status = "failed"

                break

            # ---------------------------------------------
            # Execute repair agent
            # ---------------------------------------------

            state = self.execute_agent(state)

        return state