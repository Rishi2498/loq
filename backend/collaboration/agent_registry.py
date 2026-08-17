from agents.planner_agent import PlannerAgent
from agents.coder_agent import CoderAgent
from agents.reviewer_agent import ReviewerAgent
from agents.executor_agent import ExecutorAgent
from agents.fix_agent import FixerAgent

class AgentRegistry:

    def __init__(self, services):

        self.agents = {
            "Planner": PlannerAgent(services),
            "Coder": CoderAgent(services),
            "Reviewer": ReviewerAgent(services),
            "Executor": ExecutorAgent(services),
            "Fixer": FixerAgent(services),
        }

    def get(self, name):
        return self.agents[name]

    def all(self):
        return self.agents