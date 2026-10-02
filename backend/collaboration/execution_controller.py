from __future__ import annotations

import time

from collaboration.agent_pipeline import AgentPipeline
from collaboration.workflow_router import WorkflowRouter
from collaboration.state_manager import StateManager
from collaboration.pipeline_events import PipelineEvents
from collaboration.pipeline_metrics import PipelineMetrics
from collaboration.task_scheduler import TaskScheduler

from services.project_state import ProjectState

from utils.logger import logger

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

        # Per-agent attempt counters: every execution attempt gets a
        # unique attempt identifier surfaced in events and metadata.
        self._attempt_counters: dict[str, int] = {}

        self.logger = logger.getChild("ExecutionController")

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
            # Terminal states (authoritative):
            #   clean  Reviewer -> workflow_completed -> END
            #   fix    Reviewer -> fix_required -> Fixer
            # `review_completed` alone NEVER routes to Fixer.
            # Legacy clean `review_completed` (needs_fix False) is
            # promoted to workflow_completed so the SSE layer emits
            # a structured completed event.
            # -------------------------------------------------

            # `validation_failed` is a genuine failure: a required
            # project file is missing or invalid. It must terminate as
            # a failure rather than letting a pending Tester/Executor
            # task route around it and report success.
            if state.status == "validation_failed":

                self.logger.info(
                    "Validation failed; terminating workflow as failed."
                )

                self.state_manager.fail(
                    "Validation failed: generated project did not "
                    "satisfy the required file contract."
                )

                return self.state_manager.state

            # `execution_completed` is deliberately NOT terminal here.
            # A successful Executor run must still route to the pending
            # Reviewer task so the workflow ends on a reviewed result.
            # When no Reviewer task is pending, the promotion block
            # below completes the workflow instead.
            if state.status in (
                "workflow_completed",
                "human_review_required",
                "workflow_failed",
                "review_completed",
            ):
                if state.status == "review_completed" and (
                    (state.metadata or {}).get("needs_fix") is False
                    or (state.metadata or {}).get("needs_fix") is None
                ) and not (state.metadata or {}).get("recovery_agent"):
                    self.logger.info(
                        "DEBUG_REVIEW_STATE: "
                        f"status={state.status} "
                        f"current_agent={state.current_agent} "
                        f"needs_fix={(state.metadata or {}).get('needs_fix')} "
                        f"fix_strategy={(state.review_report or {}).get('fix_strategy') if isinstance(state.review_report, dict) else ''!r} "
                        f"recovery_agent={(state.metadata or {}).get('recovery_agent')} "
                        "(legacy clean review promoted to workflow_completed)"
                    )
                    self.state_manager.complete()
                    return self.state_manager.state
                return state

            # -------------------------------------------------
            # Executor finished with no Reviewer task pending:
            # promote to a completed workflow and persist.
            #
            # A repair always owes a final review: while the Fixer's
            # `review_required` flag is set the workflow may never be
            # promoted, because the repaired build has not been
            # reviewed yet.
            # -------------------------------------------------

            if (
                state.status == "execution_completed"
                and (state.metadata or {}).get("review_required") is not True
                and self.router.next_agent(state) is None
            ):

                self.logger.info(
                    "Executor success promoted to workflow_completed "
                    f"(execution_success="
                    f"{getattr(state, 'execution_success', None)})"
                )

                self.state_manager.complete()

                _workspace = (
                    self.state_manager.state.metadata.get("workspace")
                    or self.state_manager.state.workspace
                )
                if _workspace:
                    try:
                        ProjectState(_workspace).save(
                            self.state_manager.state
                        )
                    except Exception as save_error:
                        self.logger.warning(
                            f"Failed to persist completed state: "
                            f"{save_error}"
                        )

                return self.state_manager.state

            # -------------------------------------------------
            # Get next agent (single authoritative routing
            # decision lives in WorkflowRouter.next_agent)
            # -------------------------------------------------

            self.logger.info(
                "DEBUG_ROUTER_INPUT: "
                f"status={state.status} "
                f"current_agent={state.current_agent} "
                f"needs_fix={(state.metadata or {}).get('needs_fix')} "
                f"recovery_agent={(state.metadata or {}).get('recovery_agent')}"
            )

            agent_name = self.router.next_agent(
                state
            )

            self.logger.info(
                f"DEBUG_ROUTER_OUTPUT: next_agent={agent_name}"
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

        attempt = (
            self._attempt_counters.get(
                agent_name,
                0
            )
            + 1
        )

        self._attempt_counters[agent_name] = attempt

        attempt_id = (
            f"{agent_name}:{attempt}"
        )

        state.metadata["attempt_id"] = attempt_id

        # Monotonic workflow step counter. The Reviewer stamps the
        # step it reviewed so any later agent execution (for example
        # a repair that was never re-reviewed) makes that review
        # detectably stale.
        state.metadata["step_sequence"] = (
            int((state.metadata or {}).get("step_sequence", 0)) + 1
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
            f"{agent_name} started "
            f"(attempt {attempt})",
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

        recovery_target = (state.metadata or {}).get("recovery_agent")
        is_recovery = (
            recovery_target is not None
            and recovery_target == agent_name
        )

        if is_recovery:
            # Explicit failure-recovery execution: the recovery agent
            # works from failure context, not from an ordinary pending
            # task. Attaching the next pending task here would pull an
            # unrelated agent's task (e.g. Tester) into recovery and
            # starve Reviewer/Fixer.
            print(
                f"Recovery -> {agent_name}"
            )
            task = None
        else:
            # Get the next eligible task from the scheduler
            task = self.scheduler.next_task(
                state
            )

        if task is not None:
            # Ensure the selected task is actually assigned to the agent the router chose.
            # If the next task is for a different agent, the router should have chosen that agent.
            # If the router chose an agent but the scheduler provides a task for someone else,
            # it means the router is ignoring the task-level orchestration.
            
            if task.agent != agent_name:
                self.logger.warning(
                    f"Router chose {agent_name}, but Scheduler provided task {task.id} for {task.agent}. "
                    f"The router should have chosen {task.agent}."
                )
                # To fix the Coder/Planner loop: if the current agent is not the one
                # assigned to the next task, we should not execute this agent.
                # Instead, we signal a failure or force the router to re-evaluate.
                # However, the cleaner fix is to ensure the router is task-aware or 
                # the controller strictly executes the agent assigned to the task.
                
                # FIX: The ExecutionController must execute the agent specified by the current task.
                # We override the router's choice with the task's agent.
                agent_name = task.agent
                agent = self.pipeline.get(agent_name)
            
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

        # Bind a guaranteed-valid state before the agent runs so the
        # fix-loop guard below can never raise UnboundLocalError when
        # an agent raises before returning an updated state.
        updated_state = state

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
                    if isinstance(report, dict):
                        success = report.get("success", False)
                        stdout = report.get("stdout", "")
                        stderr = report.get("stderr", "")
                        exit_code = report.get("exit_code", -1)
                    else:
                        success = report.success
                        stdout = report.stdout
                        stderr = report.stderr
                        exit_code = report.exit_code

                    updated_state.metadata[
                        "last_execution"
                    ] = {
                        "success": success,
                        "stdout": stdout,
                        "stderr": stderr,
                        "exit_code": exit_code,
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
                f"{agent_name} completed "
                f"(attempt {attempt})",
                duration,
            )

            # -------------------------------------------------
            # Metrics
            # -------------------------------------------------

            self.metrics.record_execution(
                agent_name,
                duration,
            )

            # Advance explicit failure recovery. Only route to Fixer when
            # the Reviewer explicitly reports that a fix is required
            # (status == fix_required AND needs_fix). A successful
            # review (workflow_completed / clean review_completed)
            # ends the workflow; it must NOT trigger Fixer.
            # This block plus WorkflowRouter.next_agent are the ONLY
            # places that may select Fixer (single authoritative
            # routing decision lives in the router).
            if agent_name == "Reviewer":
                self.logger.info(
                    "DEBUG_REVIEW_STATE: "
                    f"status={updated_state.status} "
                    f"current_agent={updated_state.current_agent} "
                    f"needs_fix={(updated_state.metadata or {}).get('needs_fix')} "
                    f"fix_strategy={(updated_state.review_report or {}).get('fix_strategy') if isinstance(updated_state.review_report, dict) else ''!r} "
                    f"recovery_agent={(updated_state.metadata or {}).get('recovery_agent')} "
                    f"workflow_history={(updated_state.metadata or {}).get('workflow_history')}"
                )
            if (updated_state.metadata or {}).get(
                "recovery_agent"
            ) == agent_name:
                if agent_name == "Reviewer":
                    if updated_state.status == "fix_required" and (
                        updated_state.metadata or {}
                    ).get("needs_fix") is True:
                        updated_state.metadata[
                            "recovery_agent"
                        ] = "Fixer"
                        self.logger.info(
                            "DEBUG_FIXER_SELECTED: "
                            "source=controller:reviewer-fix-required "
                            f"status={updated_state.status} "
                            f"needs_fix=True "
                            f"fix_strategy={(updated_state.review_report or {}).get('fix_strategy') if isinstance(updated_state.review_report, dict) else ''!r} "
                            f"recovery_agent=Fixer"
                        )
                    else:
                        updated_state.metadata[
                            "recovery_agent"
                        ] = None
                else:
                    updated_state.metadata[
                        "recovery_agent"
                    ] = None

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
            #
            # Emit exactly ONE user-visible failure event per
            # attempt (message + attempt id). The bare `failed`
            # marker event carries no message so the rendered
            # error text is never duplicated for one attempt.
            # -------------------------------------------------

            self.events.failed(
                agent_name,
                "",
            )

            self.events.add(
                agent_name,
                "error",
                f"{agent_name} failed: "
                f"{str(error)} "
                f"(attempt {attempt})",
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

        if agent_name == "Fixer":

            repair_changed = (updated_state.metadata or {}).get(
                "repair_changed"
            )
            repair_repeated = (updated_state.metadata or {}).get(
                "repair_repeated"
            )

            # A repair that changed nothing cannot converge.
            #
            # Re-executing an unchanged project produces the same
            # failure, the reviewer reports it again, and the loop
            # spends its whole budget rewriting identical bytes. The
            # historical run did exactly that five times. Stop here,
            # and stop for the truthful reason instead of exhausting
            # the counter and stopping mid-flight with the last
            # change never reviewed.
            #
            # Only an explicit `False` stops the loop, so agents that
            # predate progress accounting keep the counter behaviour.
            if repair_changed is False or repair_repeated is True:

                if repair_repeated:
                    reason = (
                        "Repair produced no change: the fix was "
                        "identical to the previous attempt."
                    )
                else:
                    reason = (
                        "Repair produced no change: the fixer "
                        "rewrote files without altering content."
                    )

                updated_state.metadata[
                    "fix_loop_exhausted"
                ] = True

                updated_state.metadata[
                    "fix_loop_stop_reason"
                ] = reason

                # The last change was never re-validated or
                # re-reviewed, so the project is not finished.
                updated_state.metadata[
                    "review_required"
                ] = True

                self.state_manager._current = updated_state

                self.state_manager.fail(reason)

                return

            if updated_state.fix_attempts >= self.max_fix_loops:

                updated_state.metadata["fix_loop_exhausted"] = True

                updated_state.metadata[
                    "fix_loop_stop_reason"
                ] = "Maximum fix attempts reached."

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

    @staticmethod
    def _failure_stage(agent_name: str) -> str:
        """
        Stage that an agent failure belongs to.

        The stage is what later retires the error: a failure
        recorded against `build` is cleared by a build that
        succeeds, not by an unrelated successful step.
        """

        stage = str(agent_name or "").strip().lower()

        if stage == "executor":
            return "execution"

        if stage == "validator":
            return "validation"

        if stage == "installer":
            return "install"

        if stage in ("scaffolder", "scaffold"):
            return "scaffold"

        if stage == "fixer":
            return "fix"

        if stage == "tester":
            return "tests"

        return stage or "general"

    def _handle_failure(
        self,
        agent_name: str,
        error: Exception,
    ):

        state = self.state_manager.state

        error_message = str(error)

        # -------------------------------------------------
        # Error information
        #
        # One error record per failed attempt: the failure is
        # re-applied AFTER rollback below, never duplicated.
        # -------------------------------------------------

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

        # Preserve the retry budget across rollback: the restored
        # snapshot predates this failure, so re-apply the counter
        # (failure info below is re-applied the same way).
        failure_retry_count = state.retry_count

        # Preserve failure artifacts across rollback. The checkpoint
        # snapshot predates the failed agent; without this re-attach,
        # a failed Executor's ExecutionReport would be lost and the
        # Reviewer would have nothing to analyze.
        preserved = {
            "execution_report": state.execution_report,
            "runtime_stdout": state.runtime_stdout,
            "runtime_stderr": state.runtime_stderr,
            "test_stdout": state.test_stdout,
            "test_stderr": state.test_stderr,
            "traceback": state.traceback,
            "execution_success": state.execution_success,
        }

        preserved_metadata = {
            key: state.metadata[key]
            for key in (
                "executor_summary",
                "runtime_analysis",
                "last_execution",
                "last_failed_agent",
                "last_error",
                "attempt_id",
            )
            if key in state.metadata
        }

        # -------------------------------------------------
        # Rollback
        # -------------------------------------------------

        try:

            self.state_manager.rollback()

        except RuntimeError:

            pass

        state = self.state_manager.state

        state.retry_count = failure_retry_count

        # Re-apply failure artifacts to the restored state.
        if preserved["execution_report"] is not None:
            state.execution_report = (
                preserved["execution_report"]
            )

        state.runtime_stdout = preserved[
            "runtime_stdout"
        ] or state.runtime_stdout

        state.runtime_stderr = preserved[
            "runtime_stderr"
        ] or state.runtime_stderr

        state.test_stdout = preserved[
            "test_stdout"
        ] or state.test_stdout

        state.test_stderr = preserved[
            "test_stderr"
        ] or state.test_stderr

        state.traceback = preserved[
            "traceback"
        ] or state.traceback

        if preserved["execution_success"]:
            state.execution_success = True

        state.metadata.update(
            preserved_metadata
        )

        # -------------------------------------------------
        # Preserve failure information
        # -------------------------------------------------

        state.add_error(
            error_message,
            stage=self._failure_stage(agent_name),
        )

        state.metadata[
            "last_failed_agent"
        ] = agent_name

        state.metadata[
            "last_error"
        ] = error_message

        # -------------------------------------------------
        # Persist the failed attempt
        #
        # The last execution attempt (including its failed
        # ExecutionReport) is written to project_state.json so
        # `/all-resources`, per-attempt tracking and crash
        # resumption always see the latest attempt.
        # -------------------------------------------------

        workspace = (
            state.metadata.get("workspace")
            or state.workspace
        )

        if workspace:

            try:

                ProjectState(
                    workspace
                ).save(
                    state
                )

            except Exception as save_error:

                self.logger.warning(
                    f"Failed to persist failed state: "
                    f"{save_error}"
                )

        # -------------------------------------------------
        # Route to recovery
        # -------------------------------------------------

        if state.retry_count <= self.max_fix_loops:

            state.status = "execution_failed"

            state.metadata["recovery_agent"] = "Reviewer"

            print(
                f"{agent_name} failed."
                " Routing to Reviewer."
            )

        else:

            state.metadata["recovery_agent"] = None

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

    def subscribe_events(self) -> "tuple[int, object]":
        """
        Register a live event subscriber.

        Returns `(subscriber_id, queue)`. Every agent event is pushed
        to the queue as it happens, which is what lets the SSE route
        stream progress during execution instead of replaying the
        whole history once the workflow has already finished.
        """

        return self.events.subscribe()

    def unsubscribe_events(self, subscriber_id: int) -> None:

        self.events.unsubscribe(subscriber_id)