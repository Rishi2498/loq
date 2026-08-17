from enum import Enum


class AgentType(str, Enum):
    PLANNER = "Planner"
    CODER = "Coder"
    REVIEWER = "Reviewer"
    VALIDATOR = "Validator"
    TESTER = "Tester"
    BROWSER = "Browser"
    MEMORY = "Memory"
    DOCKER = "Docker"
    GIT = "Git"


class Priority(str, Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class Complexity(str, Enum):
    VERY_EASY = "Very Easy"
    EASY = "Easy"
    MEDIUM = "Medium"
    HARD = "Hard"
    VERY_HARD = "Very Hard"