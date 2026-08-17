from __future__ import annotations

from datetime import datetime, UTC
from typing import List, Optional

from models.agent_state import AgentState


class StateManager:
    """
    Owns the lifecycle of AgentState.

    Responsibilities:
        - initialize workflow
        - track current agent
        - track iterations
        - checkpoint state
        - rollback state
        - update workflow status
        - maintain execution history
    """

    def __init__(self):

        self._history: List[AgentState] = []

        self._current: Optional[AgentState] = None

        self._iterations = 0

    # =====================================================
    # INITIALIZATION
    # =====================================================

    def initialize(
        self,
        state: AgentState,
    ) -> AgentState:

        self._current = state

        self._iterations = 0

        self._history.clear()

        self.checkpoint()

        return self._current

    # =====================================================
    # CURRENT STATE
    # =====================================================

    @property
    def state(self) -> AgentState:

        if self._current is None:
            raise RuntimeError(
                "StateManager not initialized."
            )

        return self._current

    # =====================================================
    # CURRENT AGENT
    # =====================================================

    def set_current_agent(
        self,
        agent_name: str,
    ) -> None:

        self.state.current_agent = agent_name

        self.state.metadata[
            "current_agent"
        ] = agent_name

    def get_current_agent(self) -> str:

        return self.state.current_agent

    # =====================================================
    # STATUS
    # =====================================================

    def update_status(
        self,
        status: str,
    ) -> None:

        self.state.status = status

        self.state.metadata[
            "last_updated"
        ] = datetime.now(UTC).isoformat()

    # =====================================================
    # ITERATION
    # =====================================================

    def next_iteration(self) -> int:

        self._iterations += 1

        self.state.metadata[
            "iteration"
        ] = self._iterations

        return self._iterations

    @property
    def iteration(self) -> int:

        return self._iterations

    # =====================================================
    # CHECKPOINT
    # =====================================================

    def checkpoint(self) -> AgentState:

        if self._current is None:
            raise RuntimeError(
                "Cannot checkpoint before initialization."
            )

        # IMPORTANT:
        # deep=True prevents nested lists/dicts/models
        # from being shared between snapshots.
        snapshot = self._current.model_copy(
            deep=True
        )

        self._history.append(snapshot)

        return snapshot

    # =====================================================
    # ROLLBACK
    # =====================================================

    def rollback(self) -> AgentState:

        if len(self._history) <= 1:
            raise RuntimeError(
                "No previous checkpoint available."
            )

        # Remove failed/current snapshot.
        self._history.pop()

        # Restore a completely independent copy.
        self._current = self._history[-1].model_copy(
            deep=True
        )

        return self._current

    # =====================================================
    # HISTORY
    # =====================================================

    def append_history(
        self,
        agent_name: str,
    ) -> None:

        history = self.state.metadata.setdefault(
            "agent_history",
            [],
        )

        history.append(
            {
                "agent": agent_name,
                "status": self.state.status,
                "time": datetime.now(
                    UTC
                ).isoformat(),
            }
        )

    # =====================================================
    # COMPLETE
    # =====================================================

    def complete(self) -> None:

        self.update_status(
            "workflow_completed"
        )

        self.state.metadata[
            "completed"
        ] = True

        self.state.metadata[
            "completed_at"
        ] = datetime.now(
            UTC
        ).isoformat()

    # =====================================================
    # FAIL
    # =====================================================

    def fail(
        self,
        reason: str,
    ) -> None:

        self.update_status(
            "workflow_failed"
        )

        self.state.add_error(reason)

    # =====================================================
    # SUMMARY
    # =====================================================

    def summary(self):

        return {
            "status": self.state.status,
            "iterations": self._iterations,
            "history": len(self._history),
            "current_agent": self.get_current_agent(),
        }