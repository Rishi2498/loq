from __future__ import annotations

from pathlib import Path

from application.cli.parser import CLIArguments

from collaboration.collaboration_engine import CollaborationEngine

from models.agent_state import AgentState
from models.retry_info import RetryInfo

from application.cli.output import ConsoleOutput
from application.cli.session import ChatSession

class CommandDispatcher:
    """
    Dispatches CLI commands.

    This is the ONLY class that talks to
    CollaborationEngine.
    """

    def __init__(self):

        self.engine = CollaborationEngine()

        self.output = ConsoleOutput()

    # ---------------------------------------------------------

    def dispatch(
        self,
        args: CLIArguments,
    ) -> int:

        command = args.command.lower()

        mapping = {

            "generate": self.generate,

            "review": self.review,

            "fix": self.fix,

            "run": self.run_project,

            "metrics": self.metrics,

            "history": self.history,

            "status": self.status,

            "memory": self.memory,

            "analyze": self.analyze,

            "chat": self.chat,

            "reset": self.reset,

        }

        handler = mapping.get(command)

        if handler is None:

            print(f"Unknown command: {command}")

            return 1

        return handler(args)

    # =========================================================
    # Generate
    # =========================================================

    def generate(
        self,
        args: CLIArguments,
    ) -> int:

        if not args.prompt:

            print("Prompt required.")

            return 1

        workspace = args.workspace or str(Path.cwd())

        state = AgentState(

            user_request=args.prompt,

            metadata={

                "workspace": workspace,

            },

            retry_info=RetryInfo(),

        )

        self.output.banner()

        self.output.info("Starting autonomous execution...")

        final_state = self.engine.run(state)

        self.output.success("Execution Finished")

        self.output.print_summary(final_state)

        return 0

    # =========================================================

    def review(self, args):

        print("Review command not implemented yet.")

        return 0

    # =========================================================

    def fix(self, args):

        print("Fix command not implemented yet.")

        return 0

    # =========================================================

    def run_project(self, args):

        print("Run command not implemented yet.")

        return 0

    # =========================================================

    def metrics(self, args):

        self.output.print_metrics(

            self.engine.metrics()

        )

        return 0

    # =========================================================

    def history(self, args):

        print("History command coming soon.")

        return 0

    # =========================================================

    def status(self, args):

        self.output.print_status(

            self.engine.summary()

        )

        return 0

    # =========================================================

    def memory(self, args):

        print("Repository memory viewer coming soon.")

        return 0

    # =========================================================

    def analyze(self, args):

        print("Project analyzer coming soon.")

        return 0

    # =========================================================

    def chat(self, args):

        session = ChatSession()

        session.start()

        return 0

    # =========================================================

    def reset(self, args):

        print("Session reset.")

        return 0
    
    