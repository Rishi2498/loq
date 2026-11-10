"""Personal assistant package.

Provides the Personal Assistant Mode of LOQ, operating alongside the
existing Developer Mode. All assistant data is stored in a SQLite
database (``backend/memory/assistant.sqlite``) that is physically and
logically separate from the ChromaDB project memory used by Developer
Mode.
"""

__all__ = [
    "db", "models", "orchestrator", "intent_router", "conversation",
    "crud", "planning", "execution", "memory",
]
