from __future__ import annotations

from collections import deque


class VoiceMemory:

    def __init__(

        self,

        max_history=20,

    ):

        self.history = deque(

            maxlen=max_history

        )

    # -----------------------------------------------------

    def save(

        self,

        user,

        assistant,

    ):

        self.history.append(

            {

                "user": user,

                "assistant": assistant,

            }

        )

    # -----------------------------------------------------

    def recent(self):

        return list(self.history)

    # -----------------------------------------------------

    def clear(self):

        self.history.clear()