"""Developer Mode delegation.

Routes a request to the existing CollaborationEngine (the same path used
by ``/api/generate`` and ``/api/generate-stream``). No new agent logic is
introduced; this is a thin adapter so the AssistantOrchestrator can
invoke Developer Mode without duplicating the planner/coder/reviewer
workflow.
"""

from __future__ import annotations

from api.dependencies import get_controller
from models.agent_state import AgentState


class DeveloperMode:
    def __init__(self) -> None:
        self.controller = get_controller()

    def handle(self, user_request: str, workspace: str | None = None) -> dict:
        """Run the existing Developer Mode pipeline for ``user_request``.

        Returns a serialisable summary of the run.
        """
        state = AgentState(
            user_request=user_request,
            workspace=workspace or "workspace",
            metadata={
                "workspace": workspace or "workspace",
                "mode": "developer",
                "source": "assistant",
            },
        )

        result = self.controller.execute(state)

        return {
            "status": result.status,
            "message": (
                f"Developer Mode completed with status '{result.status}'. "
                f"Files: {list(result.generated_files or [])}"
            ),
            "mode": "developer",
            "intent": "developer",
            "generated_files": list(result.generated_files or []),
            "execution_success": bool(getattr(result, "execution_success", False)),
        }
