from __future__ import annotations

import subprocess
from pathlib import Path

from agents.memory_aware_agent import MemoryAwareAgent
from models.agent_state import AgentState


class GitRecoveryAgent(MemoryAwareAgent):
    """
    Restores the workspace after a failed generation.

    Responsibilities

    • git restore
    • git checkout
    • git clean
    """

    def __init__(self, services):

        super().__init__(

            "GitRecoveryAgent",

            services,

        )

    # -----------------------------------------------------

    def execute(self, state: AgentState):

        self.start_reflection(state)

        workspace = Path(state.workspace)

        report = {

            "success": False,

            "actions": [],

            "errors": [],

        }

        try:

            if not (workspace / ".git").exists():

                report["errors"].append(

                    "No git repository."

                )

                state.metadata["git_recovery"] = report

                return state

            commands = [

                ["git", "restore", "."],

                ["git", "clean", "-fd"],

            ]

            for command in commands:

                result = subprocess.run(

                    command,

                    cwd=workspace,

                    capture_output=True,

                    text=True,

                )

                report["actions"].append(

                    {

                        "command": " ".join(command),

                        "returncode": result.returncode,

                        "stdout": result.stdout,

                        "stderr": result.stderr,

                    }

                )

            report["success"] = True

        except Exception as e:

            report["errors"].append(str(e))

        state.metadata["git_recovery"] = report

        self.finish_reflection(

            state,

            success=report["success"],

        )

        self.update_statistics(state)

        self.append_history(state)

        return state