from __future__ import annotations

from collections import defaultdict


class PipelineMetrics:

    """
    Collects collaboration metrics.
    """

    def __init__(self):

        self.agent_time = defaultdict(float)

        self.agent_calls = defaultdict(int)

        self.agent_failures = defaultdict(int)

        self.agent_retries = defaultdict(int)

        self.total_iterations = 0

    # -----------------------------------------------------

    def record_execution(

        self,

        agent: str,

        duration: float,

    ):

        self.agent_time[agent] += duration

        self.agent_calls[agent] += 1

        self.total_iterations += 1

    # -----------------------------------------------------

    def record_failure(

        self,

        agent: str,

    ):

        self.agent_failures[agent] += 1

    # -----------------------------------------------------

    def record_retry(

        self,

        agent: str,

    ):

        self.agent_retries[agent] += 1

    # -----------------------------------------------------

    def average_time(

        self,

        agent: str,

    ):

        calls = self.agent_calls[agent]

        if calls == 0:

            return 0

        return self.agent_time[agent] / calls

    # -----------------------------------------------------

    def summary(self):

        data = {}

        agents = set(

            list(self.agent_calls.keys())

            + list(self.agent_failures.keys())

        )

        for agent in agents:

            data[agent] = {

                "calls": self.agent_calls[agent],

                "failures": self.agent_failures[agent],

                "retries": self.agent_retries[agent],

                "total_time": round(

                    self.agent_time[agent],

                    2,

                ),

                "average_time": round(

                    self.average_time(agent),

                    2,

                ),

            }

        return {

            "iterations": self.total_iterations,

            "agents": data,

        }

    # -----------------------------------------------------

    def reset(self):

        self.__init__()