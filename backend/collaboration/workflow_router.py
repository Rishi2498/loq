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

        status = state.status

        # =====================================================
        # INITIAL
        # =====================================================

        if status in (
            None,
            "",
            "initialized",
        ):
            return "Planner"

        # =====================================================
        # PLANNER
        # =====================================================

        if status == "planning_completed":
            return "Coder"

        # =====================================================
        # CODER
        # =====================================================

        if status == "coding_completed":
            return "Executor"

        # =====================================================
        # EXECUTOR SUCCESS
        # =====================================================

        if status in (
            "execution_completed",
            "completed",
            "success",
            "workflow_completed",
        ):
            return None

        # =====================================================
        # EXECUTOR FAILURE
        # =====================================================

        if status in (
            "execution_failed",
            "retry_required",
        ):
            return "Reviewer"

        # =====================================================
        # REVIEWER
        # =====================================================

        if status == "review_completed":
            return "Fixer"

        # =====================================================
        # FIXER
        # =====================================================

        if status in (
            "fixing_completed",
            "fix_completed",
        ):
            return "Executor"

        # =====================================================
        # PARSER FAILURE
        # =====================================================

        if status == "parser_failed":
            return "Coder"

        # =====================================================
        # HUMAN REVIEW
        # =====================================================

        if status == "human_review_required":
            return None

        # =====================================================
        # TERMINAL FAILURE
        # =====================================================

        if status in (
            "failed",
            "error",
            "workflow_failed",
        ):
            return None

        # =====================================================
        # UNKNOWN STATE
        # =====================================================

        return None