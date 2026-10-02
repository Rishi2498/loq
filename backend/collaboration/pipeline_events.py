from __future__ import annotations
from datetime import datetime, UTC
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional
from queue import Queue

import itertools
import threading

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

        # -----------------------------------------
        # Live subscribers
        #
        # `add()` is called from the synchronous agent loop running on
        # a worker thread, while SSE delivery runs on the asyncio event
        # loop. Subscribers let a live stream receive each event as it
        # happens instead of replaying history after the workflow has
        # already finished.
        #
        # The lock makes subscribe/unsubscribe safe against concurrent
        # add() calls from the workflow thread.
        # -----------------------------------------

        self._subscribers: dict[int, "queue.Queue[dict]"] = {}

        self._subscriber_ids = itertools.count(1)

        self._lock = threading.Lock()

    def subscribe(self) -> "tuple[int, Queue]":
        """
        Register a live subscriber.

        Returns (subscriber_id, queue). Every subsequent `add()` is
        pushed onto the queue as a plain dict, so a consumer never has
        to touch the shared history list.
        """

        channel: "Queue[dict]" = Queue()

        with self._lock:

            subscriber_id = next(self._subscriber_ids)

            self._subscribers[subscriber_id] = channel

        return subscriber_id, channel

    def unsubscribe(self, subscriber_id: int) -> None:
        """Stop delivering events to a subscriber."""

        with self._lock:

            self._subscribers.pop(subscriber_id, None)

    def _publish(self, payload: dict) -> None:
        """Fan an event out to every live subscriber."""

        with self._lock:

            channels = list(self._subscribers.values())

        for channel in channels:

            channel.put(payload)

    def _to_payload(self, pipeline_event: PipelineEvent) -> dict:
        return {
            "timestamp": pipeline_event.timestamp,
            "agent": pipeline_event.agent,
            "event": pipeline_event.event,
            "message": pipeline_event.message,
            "duration": pipeline_event.duration,
        }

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

        payload = self._to_payload(pipeline_event)

        # -----------------------------------------
        # Push to realtime stream
        # -----------------------------------------
        self._stream.put(payload)

        # -----------------------------------------
        # Push to every live subscriber
        #
        # A live SSE consumer must see this event while the agent is
        # still running, not after the whole workflow has completed.
        # -----------------------------------------
        self._publish(payload)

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