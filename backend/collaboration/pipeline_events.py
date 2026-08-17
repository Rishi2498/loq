from __future__ import annotations
from datetime import datetime, UTC
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional
from queue import Queue

# ---------------------------------------------------------
# Event
# ---------------------------------------------------------

@dataclass
class PipelineEvent:

    timestamp: str

    agent: str

    event: str

    message: str = ""

    duration: Optional[float] = None



# ---------------------------------------------------------
# Event Manager
# ---------------------------------------------------------

class PipelineEvents:

    """
    Stores every event occurring during
    agent collaboration.
    """

    def __init__(self):

        self._events: List[PipelineEvent] = []
        self._stream = Queue()
        self._queue = deque()

    # -----------------------------------------------------

    def add(
    self,
    agent: str,
    event: str,
    message: str = "",
    duration: float | None = None,
):
        """
        Add an event to the history and stream queue.
        """

        pipeline_event = PipelineEvent(
            timestamp=datetime.now(UTC).isoformat(),
            agent=agent,
            event=event,
            message=message,
            duration=duration,
        )

        # -----------------------------------------
        # Store complete history
        # -----------------------------------------
        self._events.append(pipeline_event)

        # -----------------------------------------
        # Push to realtime stream
        # -----------------------------------------
        self._stream.put(
    {
        "timestamp": pipeline_event.timestamp,
        "agent": pipeline_event.agent,
        "event": pipeline_event.event,
        "message": pipeline_event.message,
        "duration": pipeline_event.duration,
    }
)
    # -----------------------------------------------------

    def started(

        self,

        agent: str,

    ):

        self.add(

            agent,

            "started",

        )

    # -----------------------------------------------------

    def completed(

        self,

        agent: str,

        duration=None,

    ):

        self.add(

            agent,

            "completed",

            duration=duration,

        )

    # -----------------------------------------------------

    def failed(

        self,

        agent: str,

        error: str,

    ):

        self.add(

            agent,

            "failed",

            error,

        )

    # -----------------------------------------------------

    def retry(

        self,

        agent: str,

    ):

        self.add(

            agent,

            "retry",

        )

    # -----------------------------------------------------

    def rollback(

        self,

        agent: str,

    ):

        self.add(

            agent,

            "rollback",

        )

    # -----------------------------------------------------

    def all(self):

        return list(self._events)

    # -----------------------------------------------------

    def clear(self):

        self._events.clear()

    # -----------------------------------------------------

    def summary(self):

        return [

            {

                "time": e.timestamp,

                "agent": e.agent,

                "event": e.event,

                "message": e.message,

                "duration": e.duration,

            }

            for e in self._events

        ]
    def stream(self):

        while self._queue:

            yield {
                "timestamp": self._queue[0].timestamp,
                "agent": self._queue[0].agent,
                "event": self._queue[0].event,
                "message": self._queue[0].message,
                "duration": self._queue[0].duration,
            }

            self._queue.popleft()