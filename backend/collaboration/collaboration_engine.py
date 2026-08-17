from __future__ import annotations

from collaboration.agent_pipeline import AgentPipeline
from collaboration.execution_controller import ExecutionController
from collaboration.workflow_router import WorkflowRouter
from collaboration.state_manager import StateManager

from services.service_container import get_services

from models.agent_state import AgentState


class CollaborationEngine:
    """
    Top-level orchestrator for LoqAI.

    Responsibilities
    ----------------
    - Create shared services
    - Create AgentPipeline
    - Create WorkflowRouter
    - Create StateManager
    - Create ExecutionController
    - Start workflow execution

    Does NOT:
    - Classify intents
    - Execute individual agents
    - Decide the next agent
    - Register agents manually
    """

    def __init__(self):

        # =================================================
        # SHARED SERVICES
        # =================================================

        self.services = get_services()

        # =================================================
        # AGENT PIPELINE
        # =================================================

        self.pipeline = AgentPipeline(
            services=self.services
        )

        # =================================================
        # WORKFLOW ROUTER
        # =================================================

        self.router = WorkflowRouter()

        # =================================================
        # STATE MANAGER
        # =================================================

        self.state_manager = StateManager()

        # =================================================
        # EXECUTION CONTROLLER
        # =================================================

        self.controller = ExecutionController(
            pipeline=self.pipeline,
            router=self.router,
            state_manager=self.state_manager,
        )

    # =====================================================
    # RUN
    # =====================================================

    def run(
        self,
        state: AgentState,
    ) -> AgentState:

        return self.controller.execute(
            state
        )

    # =====================================================
    # METRICS
    # =====================================================

    def metrics(self):

        return self.controller.get_metrics()

    # =====================================================
    # EVENTS
    # =====================================================

    def events(self):

        return self.controller.get_events()

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        return {
            "pipeline": self.pipeline.summary(),
            "metrics": self.metrics(),
            "events": self.events(),
        }