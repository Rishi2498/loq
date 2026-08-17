from __future__ import annotations

import time

from collaboration.agent_pipeline import AgentPipeline
from collaboration.workflow_router import WorkflowRouter
from collaboration.state_manager import StateManager
from collaboration.pipeline_events import PipelineEvents
from collaboration.pipeline_metrics import PipelineMetrics
from collaboration.task_scheduler import TaskScheduler

from services.project_state import ProjectState

from models.agent_state import AgentState


class ExecutionController:
    """
    Central workflow execution engine.

    Responsibilities:
        - ask router for next agent
        - ask scheduler for next task
        - execute one agent/task
        - update AgentState
        - checkpoint before execution
        - handle failures
        - continue self-healing workflow

    Does NOT:
        - create agents
        - register agents
        - implement agent logic
        - decide architecture
    """

    def __init__(
        self,
        pipeline: AgentPipeline,
        router: WorkflowRouter,
        state_manager: StateManager,
    ):

        self.pipeline = pipeline
        self.router = router
        self.state_manager = state_manager

        self.max_iterations = 50
        self.max_fix_loops = 5

        self.events = PipelineEvents()
        self.metrics = PipelineMetrics()

        self.scheduler = TaskScheduler()

    # =====================================================
    # PUBLIC EXECUTION
    # =====================================================

    def execute(
        self,
        state: AgentState,
    ) -> AgentState:

        self.state_manager.initialize(state)

        return self._workflow_loop()

    # =====================================================
    # WORKFLOW LOOP
    # =====================================================

    def _workflow_loop(self) -> AgentState:

        while True:

            state = self.state_manager.state

            # -------------------------------------------------
            # Safety
            # -------------------------------------------------

            if (
                self.state_manager.iteration
                >= self.max_iterations
            ):

                self.state_manager.fail(
                    "Maximum workflow iterations reached."
                )

                return self.state_manager.state

            # -------------------------------------------------
            # Terminal states
            # -------------------------------------------------

            if state.status in (
                "workflow_completed",
                "human_review_required",
                "workflow_failed",
            ):

                return state

            # -------------------------------------------------
            # Get next agent
            # -------------------------------------------------

            agent_name = self.router.next_agent(
                state
            )

            # -------------------------------------------------
            # No next agent
            # -------------------------------------------------

            if agent_name is None:

                if self.scheduler.all_tasks_completed(
                    state
                ):

                    self.state_manager.complete()

                return self.state_manager.state

            # -------------------------------------------------
            # Validate agent
            # -------------------------------------------------

            if not self.pipeline.contains(
                agent_name
            ):

                self.state_manager.fail(
                    f"Agent '{agent_name}' "
                    f"is not registered."
                )

                return self.state_manager.state

            # -------------------------------------------------
            # Execute one agent
            # -------------------------------------------------

            self._execute_agent(
                agent_name
            )

            # Loop continues.
            # Router decides what happens next.

    # =====================================================
    # AGENT EXECUTION
    # =====================================================

    def _execute_agent(
        self,
        agent_name: str,
    ) -> None:

        state = self.state_manager.state

        agent = self.pipeline.get(
            agent_name
        )

        started_at = time.perf_counter()

        # -------------------------------------------------
        # Events
        # -------------------------------------------------

        self.events.started(
            agent_name
        )

        self.events.add(
            agent_name,
            "running",
            f"{agent_name} started",
        )

        print(
            f"\nExecuting -> {agent_name}"
        )

        # -------------------------------------------------
        # State
        # -------------------------------------------------

        self.state_manager.set_current_agent(
            agent_name
        )

        self.state_manager.next_iteration()

        # IMPORTANT:
        # checkpoint BEFORE execution.
        self.state_manager.checkpoint()

        # -------------------------------------------------
        # Select task
        # -------------------------------------------------

        task = None

        if agent_name not in (
            "Planner",
            "Reviewer",
            "Fixer",
        ):

            task = self.scheduler.next_task(
                state
            )

            if task is not None:

                self.scheduler.mark_running(
                    task
                )

                self.scheduler.set_current_task(
                    state,
                    task,
                )

                print(
                    f"Task -> {task.id}: "
                    f"{task.title}"
                )

        try:

            # -------------------------------------------------
            # Execute agent
            # -------------------------------------------------

            updated_state = agent.execute(
                state
            )

            if updated_state is None:

                raise RuntimeError(
                    f"{agent_name}.execute() "
                    "returned None."
                )

            # -------------------------------------------------
            # Duration
            # -------------------------------------------------

            duration = (
                time.perf_counter()
                - started_at
            )

            # -------------------------------------------------
            # Current agent
            # -------------------------------------------------

            updated_state.current_agent = (
                agent_name
            )

            updated_state.metadata[
                "current_agent"
            ] = agent_name

            # -------------------------------------------------
            # Execution report
            # -------------------------------------------------

            if hasattr(
                updated_state,
                "execution_report",
            ):

                report = (
                    updated_state.execution_report
                )

                if report:

                    updated_state.metadata[
                        "last_execution"
                    ] = {
                        "success": report.success,
                        "stdout": report.stdout,
                        "stderr": report.stderr,
                        "exit_code": report.exit_code,
                    }

            # -------------------------------------------------
            # Planner initialization
            # -------------------------------------------------

            if (
                agent_name == "Planner"
                and updated_state.execution_plan
                is not None
            ):

                plan = (
                    updated_state.execution_plan
                )

                if plan.phases:

                    first_phase = plan.phases[0]

                    updated_state.current_phase = (
                        first_phase.phase
                    )

                    first_task = (
                        self.scheduler.next_task(
                            updated_state
                        )
                    )

                    if first_task:

                        updated_state.current_task_id = (
                            first_task.id
                        )

            # -------------------------------------------------
            # Task completed
            # -------------------------------------------------

            if task is not None:

                # Only mark completed if the agent
                # actually succeeded.
                if updated_state.status not in (
                    "execution_failed",
                    "retry_required",
                    "failed",
                    "error",
                ):

                    self.scheduler.mark_completed(
                        task
                    )

            # -------------------------------------------------
            # Save state
            # -------------------------------------------------

            self.state_manager._current = (
                updated_state
            )

            workspace = (
                updated_state.metadata.get(
                    "workspace"
                )
                or updated_state.workspace
            )

            if workspace:

                ProjectState(
                    workspace
                ).save(
                    updated_state
                )

            # -------------------------------------------------
            # Workflow history
            # -------------------------------------------------

            updated_state.metadata.setdefault(
                "workflow_history",
                [],
            ).append(
                {
                    "agent": agent_name,
                    "task": (
                        task.id
                        if task
                        else None
                    ),
                    "status": updated_state.status,
                }
            )

            self.state_manager.append_history(
                agent_name
            )

            # -------------------------------------------------
            # Events
            # -------------------------------------------------

            self.events.completed(
                agent_name,
                duration,
            )

            self.events.add(
                agent_name,
                "success",
                f"{agent_name} completed",
                duration,
            )

            # -------------------------------------------------
            # Metrics
            # -------------------------------------------------

            self.metrics.record_execution(
                agent_name,
                duration,
            )

            print(
                f"{agent_name} finished"
            )

        except Exception as error:

            duration = (
                time.perf_counter()
                - started_at
            )

            # -------------------------------------------------
            # Mark task failed
            # -------------------------------------------------

            if task is not None:

                self.scheduler.mark_failed(
                    task
                )

            # -------------------------------------------------
            # Events
            # -------------------------------------------------

            self.events.failed(
                agent_name,
                str(error),
            )

            self.events.add(
                agent_name,
                "error",
                str(error),
            )

            self.metrics.record_failure(
                agent_name
            )

            # -------------------------------------------------
            # Handle failure
            # -------------------------------------------------

            self._handle_failure(
                agent_name,
                error,
            )
        # -------------------------------------------------
        # Fix loop protection
        # -------------------------------------------------

        if (
            agent_name == "Fixer"
            and updated_state.fix_attempts >= self.max_fix_loops
        ):

            updated_state.metadata["fix_loop_exhausted"] = True

            self.state_manager._current = updated_state

            self.state_manager.fail(
                "Maximum fix attempts reached."
            )

            return
            # IMPORTANT:
            #
            # Do NOT re-raise here.
            #
            # The workflow should be able to continue
            # through Reviewer/Fixer.

    # =====================================================
    # FAILURE HANDLING
    # =====================================================

    def _handle_failure(
        self,
        agent_name: str,
        error: Exception,
    ):

        state = self.state_manager.state

        error_message = str(error)

        # -------------------------------------------------
        # Error information
        # -------------------------------------------------

        state.add_error(
            error_message
        )

        state.metadata.setdefault(
            "agent_failures",
            [],
        ).append(
            {
                "agent": agent_name,
                "error": error_message,
            }
        )

        state.metadata[
            "last_failed_agent"
        ] = agent_name

        state.metadata[
            "last_error"
        ] = error_message

        # -------------------------------------------------
        # Retry count
        # -------------------------------------------------

        state.retry_count += 1

        # -------------------------------------------------
        # Rollback
        # -------------------------------------------------

        try:

            self.state_manager.rollback()

        except RuntimeError:

            pass

        state = self.state_manager.state

        # -------------------------------------------------
        # Preserve failure information
        # -------------------------------------------------

        state.add_error(
            error_message
        )

        state.metadata[
            "last_failed_agent"
        ] = agent_name

        state.metadata[
            "last_error"
        ] = error_message

        # -------------------------------------------------
        # Route to recovery
        # -------------------------------------------------

        if state.retry_count <= self.max_fix_loops:

            state.status = "execution_failed"

            print(
                f"{agent_name} failed."
                " Routing to Reviewer."
            )

        else:

            self.state_manager.fail(
                "Maximum recovery attempts exceeded."
            )

    # =====================================================
    # EVENTS
    # =====================================================

    def get_events(self):

        return self.events.summary()

    # =====================================================
    # METRICS
    # =====================================================

    def get_metrics(self):

        return self.metrics.summary()

    # =====================================================
    # STREAM
    # =====================================================

    def stream_events(self):

        for event in self.events.summary():

            yield event