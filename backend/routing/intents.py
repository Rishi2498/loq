from enum import Enum


class Intent(str, Enum):

    CHAT = "chat"

    CODING = "coding"

    REVIEW = "review"

    EXECUTION = "execution"

    VOICE = "voice"

    DOCUMENTATION = "documentation"

    REPOSITORY = "repository"

    ARCHITECTURE = "architecture"

    UNKNOWN = "unknown"