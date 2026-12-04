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

    # Assistant intents: handled in the same conversation as chat,
    # never by the coding pipeline.
    REMINDER = "reminder"

    MEMORY = "memory"

    RESEARCH = "research"

    INTEGRATION = "integration"

    UNKNOWN = "unknown"