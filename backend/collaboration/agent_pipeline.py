from __future__ import annotations

from typing import Dict, List

from agents.base_agent import BaseAgent

from agents.planner_agent import PlannerAgent
from agents.workspace_agent import WorkspaceAgent
from agents.coder_agent import CoderAgent
from agents.validator_agent import ValidatorAgent
from agents.tester_agent import TesterAgent
from agents.executor_agent import ExecutorAgent
from agents.reviewer_agent import ReviewerAgent
from agents.fix_agent import FixerAgent

from agents.test_fix_agent import TestFixAgent
from agents.docker_repair_agent import DockerRepairAgent
from agents.installer_agent import InstallerAgent
from agents.scaffold_agent import ScaffoldAgent
from agents.git_recovery_agent import GitRecoveryAgent

from services.agent_services import AgentServices


class AgentPipeline:
    """
    Central registry for all LoqAI agents.

    Responsibilities
    ----------------
    - Create agents
    - Register agents
    - Retrieve agents

    Does NOT:
    - Decide workflow
    - Execute agents
    - Modify AgentState
    - Handle retries
    """

    def __init__(
        self,
        services: AgentServices | None = None,
    ):

        self._agents: Dict[str, BaseAgent] = {}
        self._order: List[str] = []

        # -------------------------------------------------
        # Shared services
        # -------------------------------------------------

        self.services = services or AgentServices()

        # -------------------------------------------------
        # Register agents
        # -------------------------------------------------

        self._register_core_agents()
        self._register_recovery_agents()

    # =====================================================
    # CORE AGENTS
    # =====================================================

    def _register_core_agents(self):

        self.register(
            PlannerAgent(self.services)
        )

        self.register(
            WorkspaceAgent(self.services)
        )

        self.register(
            CoderAgent(self.services)
        )

        self.register(
            ValidatorAgent(self.services)
        )

        self.register(
            TesterAgent(self.services)
        )

        self.register(
            ReviewerAgent(self.services)
        )

        self.register(
            ExecutorAgent(self.services)
        )

        self.register(
            FixerAgent(self.services)
        )

    # =====================================================
    # RECOVERY / SUPPORT AGENTS
    # =====================================================

    def _register_recovery_agents(self):

        self.register(
            TestFixAgent(self.services)
        )

        self.register(
            DockerRepairAgent(self.services)
        )

        self.register(
            InstallerAgent(self.services)
        )

        self.register(
            ScaffoldAgent(self.services)
        )

        self.register(
            GitRecoveryAgent(self.services)
        )

    # =====================================================
    # REGISTER
    # =====================================================

    def register(
        self,
        agent: BaseAgent,
    ):

        if agent.name in self._agents:

            raise ValueError(
                f"Agent '{agent.name}' already registered."
            )

        self._agents[agent.name] = agent
        self._order.append(agent.name)

    # =====================================================
    # GET
    # =====================================================

    def get(
        self,
        name: str,
    ) -> BaseAgent:

        if name not in self._agents:

            raise KeyError(
                f"Agent '{name}' is not registered. "
                f"Available agents: {self._order}"
            )

        return self._agents[name]

    # =====================================================
    # CHECK
    # =====================================================

    def contains(
        self,
        name: str,
    ) -> bool:

        return name in self._agents

    # =====================================================
    # NAMES
    # =====================================================

    def names(self) -> List[str]:

        return list(self._order)

    # =====================================================
    # AGENTS
    # =====================================================

    def agents(self) -> List[BaseAgent]:

        return [
            self._agents[name]
            for name in self._order
        ]

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        return {
            "count": len(self._agents),
            "agents": list(self._order),
        }

    # =====================================================
    # CLEAR
    # =====================================================

    def clear(self):

        self._agents.clear()
        self._order.clear()

    # =====================================================
    # LENGTH
    # =====================================================

    def __len__(self):

        return len(self._agents)

    # =====================================================
    # ITERATOR
    # =====================================================

    def __iter__(self):

        for name in self._order:
            yield self._agents[name]