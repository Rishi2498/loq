from __future__ import annotations

from copy import deepcopy

from services.cache_version import CacheVersion


class CacheMigrator:
    """
    Migrates old cache formats
    to the newest schema.

    Future schema changes should
    only require adding a new
    migration step.
    """

    @staticmethod
    def migrate(
        cache_data: dict,
    ) -> dict:

        data = deepcopy(cache_data)

        metadata = data.setdefault(
            "cache_metadata",
            {},
        )

        version = metadata.get(
            "schema_version",
            1,
        )

        # -------------------------------
        # v1 -> v2
        # -------------------------------

        if version < 2:

            data.setdefault(
                "project_graph",
                {},
            )

            data.setdefault(
                "dependency_graph",
                {},
            )

            data.setdefault(
                "symbol_index",
                {},
            )

            data.setdefault(
                "validation_report",
                {},
            )

            metadata["schema_version"] = 2

            version = 2

        # -------------------------------
        # v2 -> v3
        # -------------------------------

        if version < 3:

            data.setdefault(
                "search_index",
                {},
            )

            data.setdefault(
                "module_index",
                {},
            )

            data.setdefault(
                "file_index",
                {},
            )

            metadata["schema_version"] = 3

            version = 3

        # -------------------------------
        # Always update versions
        # -------------------------------

        metadata["schema_version"] = (
            CacheVersion.schema_version()
        )

        metadata["cache_version"] = (
            CacheVersion.cache_version()
        )

        return data