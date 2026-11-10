"""Personal long-term memory package.

Keeps personal user facts/preferences in the assistant SQLite database,
logically and physically separate from Developer Mode project memory
(ChromaDB ``project_memory`` collection).
"""

from assistant.memory.extraction import MemoryExtractionService
from assistant.memory.retrieval import MemoryRetrievalService

__all__ = ["MemoryExtractionService", "MemoryRetrievalService"]
