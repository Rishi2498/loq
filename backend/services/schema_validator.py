from __future__ import annotations

from dataclasses import fields

from models.project_context import ProjectContext
from models.schema_validation_result import (
    SchemaValidationResult,
)
from services.cache_version import CacheVersion


class SchemaValidator:
    """
    Validates cached ProjectContext data
    against the current ProjectContext schema.
    """

    @staticmethod
    def validate(
        cached_data: dict,
    ) -> SchemaValidationResult:

        result = SchemaValidationResult()

        # ----------------------------------------
        # Validate schema version
        # ----------------------------------------

        metadata = cached_data.get(
            "cache_metadata",
            {},
        )

        schema_version = metadata.get(
            "schema_version",
            0,
        )

        if not CacheVersion.is_schema_supported(
            schema_version,
        ):

            result.valid = False

            result.migration_required = True

            result.add_message(

                f"Schema mismatch "
                f"(cached={schema_version}, "
                f"current={CacheVersion.SCHEMA_VERSION})"

            )

        # ----------------------------------------
        # Compare dataclass fields
        # ----------------------------------------

        expected_fields = {

            field.name

            for field in fields(
                ProjectContext
            )

        }

        cached_fields = set(
            cached_data.keys()
        )

        # Missing fields

        missing = expected_fields - cached_fields

        if missing:

            result.missing_fields.extend(
                sorted(missing)
            )

            result.valid = False

            result.migration_required = True

        # Unknown fields

        unknown = cached_fields - expected_fields

        if unknown:

            result.unknown_fields.extend(
                sorted(unknown)
            )

        # ----------------------------------------
        # Determine rebuild
        # ----------------------------------------

        if not result.valid:

            if len(result.missing_fields) > 10:

                result.rebuild_required = True

                result.migration_required = False

                result.add_message(

                    "Too many schema changes. "
                    "Full rebuild required."

                )

        return result