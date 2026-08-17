from __future__ import annotations

from collaboration.collaboration_engine import CollaborationEngine

from models.agent_state import AgentState
from models.retry_info import RetryInfo


class ChatSession:

    """
    Interactive CLI session.
    """

    def __init__(self):

        self.engine = CollaborationEngine()

        self.workspace = None

    # -----------------------------------------------------

    def start(self):

        print()

        print("LoqAI Interactive Session")

        print("Type 'exit' to quit.")

        print()

        while True:

            try:

                prompt = input(">>> ").strip()

            except KeyboardInterrupt:

                print()

                break

            if prompt.lower() in (

                "exit",

                "quit",

            ):

                break

            if not prompt:

                continue

            state = AgentState(

                user_request=prompt,

                metadata={

                    "workspace": self.workspace,

                },

                retry_info=RetryInfo(),

            )

            try:

                result = self.engine.run(state)

                print()

                print(result.status)

                print()

            except Exception as e:

                print(e)

        print()

        print("Session Closed")