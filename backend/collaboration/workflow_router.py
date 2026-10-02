from __future__ import annotations

from typing import Optional

from models.agent_state import AgentState


class WorkflowRouter:
    """
    Determines which agent executes next.

    The router only decides the next workflow step.
    It does not execute agents, call LLMs, or modify state.

    Main workflow:

        INITIAL
          ↓
        Planner
          ↓
        Coder
          ↓
        Executor
          ↓
       success → DONE
          ↓
       failure
          ↓
       Reviewer
          ↓
        Fixer
          ↓
       Executor
          ↓
       success → DONE
    """

    def next_agent(
        self,
        state: AgentState,
    ) -> Optional[str]:
        import logging

        _log = logging.getLogger("LoqAI.WorkflowRouter")

        # -------------------------------------------------
        # Temporary runtime debugging (Step 3): log exact
        # router inputs on every decision.
        # -------------------------------------------------
        _log.info(
            "DEBUG_ROUTER_INPUT: "
            f"status={state.status} "
            f"current_agent={state.current_agent} "
            f"needs_fix={(state.metadata or {}).get('needs_fix')} "
            f"recovery_agent={(state.metadata or {}).get('recovery_agent')}"
        )

        def _decided(next_agent: Optional[str], source: str) -> Optional[str]:
            _log.info(
                f"DEBUG_ROUTER_OUTPUT: next_agent={next_agent} source={source}"
            )
            if next_agent == "Fixer":
                _log.info(
                    "DEBUG_FIXER_SELECTED: "
                    f"source={source} "
                    f"status={state.status} "
                    f"needs_fix={(state.metadata or {}).get('needs_fix')} "
                    f"fix_strategy={(state.review_report or {}).get('fix_strategy') if isinstance(state.review_report, dict) else ''} "
                    f"recovery_agent={(state.metadata or {}).get('recovery_agent')}"
                )
            return next_agent

        # -------------------------------------------------
        # Terminal status check (highest priority)
        # -------------------------------------------------
        # If the workflow has already reached a terminal status,
        # return the appropriate result regardless of pending tasks
        # or recovery agents. NOTE: `review_completed` alone NEVER
        # implies a fix is required and must NOT route to Fixer.
        status = state.status

        if status == "review_completed":
            return _decided(None, "terminal:review_completed")

        if status in (
            "workflow_completed",
            "human_review_required",
            "workflow_failed",
        ):
            return _decided(None, f"terminal:{status}")

        # -------------------------------------------------
        # Explicit failure recovery (highest priority)
        # -------------------------------------------------
        # While a failure-recovery cycle is active, the recovery
        # agent must run next. Ordinary pending-task priority must
        # NOT override it (otherwise a pending Tester task would
        # starve Reviewer/Fixer forever).
        # Guard: a stale recovery_agent=Fixer must never fire when
        # the review explicitly reports no fix is needed.
        recovery = (state.metadata or {}).get("recovery_agent")
        needs_fix = (state.metadata or {}).get("needs_fix")
        if recovery == "Fixer" and needs_fix is False:
            _log.info(
                "DEBUG_FIXER_SELECTED: "
                "source=recovery-guard-blocked "
                f"status={status} needs_fix=False recovery_agent=Fixer "
                "(stale recovery ignored; terminating)"
            )
            return _decided(None, "recovery-guard:stale-fixer-blocked")

        # Repair requires generated files. If the run produced none
        # (e.g. the Planner never returned a valid plan, so Coder
        # never ran), there is nothing for the Fixer to repair.
        # Routing there only produces "Fixer has no affected files to
        # repair", which loops back to Reviewer forever. Terminate
        # instead so the original error reaches the user.
        #
        # Only the Fixer is guarded. The Reviewer must still run
        # without files so it can diagnose the original failure.
        if recovery == "Fixer" and not (state.generated_files or []):
            _log.info(
                "DEBUG_ROUTER_OUTPUT: "
                "next_agent=None "
                "source=recovery-guard:no-generated-files "
                f"status={status} recovery_agent={recovery} "
                "(no files to repair; terminating with the "
                "original error)"
            )
            return _decided(
                None,
                "recovery-guard:no-generated-files",
            )

        if recovery:
            return _decided(recovery, f"recovery:{recovery}")

        # -------------------------------------------------
        # Mandatory final review (after a repair)
        # -------------------------------------------------
        # The Fixer always requests a review of the repaired
        # project (`review_required`). Without this gate a
        # successful Executor run was promoted straight to a
        # completed workflow and the repaired build was never
        # reviewed. ReviewerAgent clears the flag, so the gate
        # fires exactly once per repair.
        if (
            status == "execution_completed"
            and (state.metadata or {}).get("review_required") is True
        ):
            return _decided(
                "Reviewer",
                "status:execution_completed-awaiting-review",
            )

        # -------------------------------------------------
        # Task-Based Routing (Highest Priority)
        # -------------------------------------------------
        # If there is an execution plan and a pending task,
        # the agent assigned to that task MUST go next.
        
        if state.execution_plan is not None:
            from collaboration.task_scheduler import TaskScheduler
            scheduler = TaskScheduler()
            next_task = scheduler.next_task(state)
            if next_task is not None:
                # A scheduled Fixer task must never fire when the
                # review explicitly reports no fix is needed.
                if (
                    next_task.agent == "Fixer"
                    and (state.metadata or {}).get("needs_fix") is False
                ):
                    _log.info(
                        "DEBUG_FIXER_SELECTED: "
                        "source=task-guard-blocked "
                        f"status={status} needs_fix=False "
                        "(scheduled Fixer task ignored; terminating)"
                    )
                    return _decided(None, "task-guard:fixer-blocked")
                return _decided(next_task.agent, f"task:{next_task.id}")

        # -------------------------------------------------
        # Post-repair re-verification
        # -------------------------------------------------
        # A repair produces new code, so validation and test results
        # that describe the pre-repair files are stale and must not be
        # reused. The historical run re-ran neither after any of its
        # five repairs: the Project Card reported a passing
        # validation from before the first edit.
        #
        # These agents only run from the plan DAG on the initial pass,
        # and the router has no status branch for `validation_*` or
        # `testing_completed`. After a repair the chain is therefore
        # driven here: Validator -> Tester -> Executor -> Reviewer.
        #
        # Gated on a recorded repair (`repair_changed` is set by the
        # Fixer) so the initial pipeline is unaffected.
        if (state.metadata or {}).get("repair_changed") is not None:

            if status in (
                "fixing_completed",
                "fix_completed",
            ):
                return _decided(
                    "Validator",
                    "status:post-repair-validation",
                )

            if status == "validation_completed":
                return _decided(
                    "Tester",
                    "status:post-repair-testing",
                )

            if status == "validation_failed":
                return _decided(
                    "Reviewer",
                    "status:post-repair-validation-failed",
                )

            if status == "testing_completed":
                return _decided(
                    "Executor",
                    "status:post-repair-execution",
                )

        status = state.status

        # =====================================================
        # INITIAL
        # =====================================================

        if status in (
            None,
            "",
            "initialized",
        ):
            return _decided("Planner", "status:initialized")

        # =====================================================
        # PLANNER
        # =====================================================

        if status == "planning_completed":
            return _decided("Coder", "status:planning_completed")

        # =====================================================
        # CODER
        # =====================================================

        if status == "coding_completed":
            return _decided("Executor", "status:coding_completed")

        # =====================================================
        # EXECUTOR SUCCESS
        # =====================================================

        if status in (
            "execution_completed",
            "completed",
            "success",
            "workflow_completed",
        ):
            return _decided(None, f"terminal:{status}")

        # =====================================================
        # EXECUTOR FAILURE
        # =====================================================

        if status in (
            "execution_failed",
            "retry_required",
        ):
            return _decided("Reviewer", f"status:{status}")

        # =====================================================
        # REVIEWER (legacy): review_completed alone NEVER routes
        # to Fixer. Only fix_required + needs_fix may select Fixer.
        # =====================================================

        if status == "review_completed":
            return _decided(None, "terminal:review_completed(legacy)")

        # =====================================================
        # FIX REQUIRED (authoritative Fixer path)
        # =====================================================

        if status == "fix_required":
            return _decided("Fixer", "status:fix_required")

        # =====================================================
        # FIXER
        # =====================================================

        if status in (
            "fixing_completed",
            "fix_completed",
        ):
            return _decided("Executor", f"status:{status}")

        # =====================================================
        # PARSER FAILURE
        # =====================================================

        if status == "parser_failed":
            return _decided("Coder", "status:parser_failed")

        # =====================================================
        # HUMAN REVIEW
        # =====================================================

        if status == "human_review_required":
            return _decided(None, "terminal:human_review_required")

        # =====================================================
        # TERMINAL FAILURE
        # =====================================================

        if status in (
            "failed",
            "error",
            "workflow_failed",
        ):
            return _decided(None, f"terminal:{status}")

        # =====================================================
        # UNKNOWN STATE
        # =====================================================

        return _decided(None, "unknown")