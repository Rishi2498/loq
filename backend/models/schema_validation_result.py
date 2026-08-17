from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SchemaValidationResult:
    """
    Result of validating a cached ProjectContext.

    Used by:

    - ProjectCache
    - ProjectVersionManager
    - CacheMigrator
    """

    valid: bool = True

    migration_required: bool = False

    rebuild_required: bool = False

    missing_fields: list[str] = field(default_factory=list)

    unknown_fields: list[str] = field(default_factory=list)

    incompatible_fields: list[str] = field(default_factory=list)

    messages: list[str] = field(default_factory=list)

    def add_message(
        self,
        message: str,
    ):

        self.messages.append(message)