from __future__ import annotations

from services.schema_validator import (
    SchemaValidator,
)

from services.cache_migrator import (
    CacheMigrator,
)

from services.project_serializer import (
    ProjectSerializer,
)


class ProjectVersionManager:
    """
    Handles cache compatibility.

    Flow

    Cache

        │

        ▼

    Validate

        │

        ├──── Valid

        │

        ├──── Migrate

        │

        └──── Rebuild
    """

    @staticmethod
    def load(
        cache_data: dict,
    ):

        validation = SchemaValidator.validate(
            cache_data
        )

        # -------------------------
        # Perfect cache
        # -------------------------

        if validation.valid:

            return ProjectSerializer.deserialize(
                cache_data
            )

        # -------------------------
        # Migration
        # -------------------------

        if validation.migration_required:

            migrated = CacheMigrator.migrate(
                cache_data
            )

            return ProjectSerializer.deserialize(
                migrated
            )

        # -------------------------
        # Rebuild required
        # -------------------------

        return None