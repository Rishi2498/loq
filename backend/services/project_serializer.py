from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from models.cache_metadata import CacheMetadata
from models.project_context import ProjectContext


class ProjectSerializer:

    @staticmethod
    def serialize(
        context: ProjectContext,
    ) -> dict:

        data = asdict(context)

        data["cache_metadata"] = (
            context.cache_metadata.to_dict()
        )

        # Convert Path objects to strings
        for key, value in data.items():

            if isinstance(value, Path):

                data[key] = str(value)

        return data

    @staticmethod
    def deserialize(
        data: dict,
    ) -> ProjectContext:

        metadata = CacheMetadata.from_dict(
            data.get(
                "cache_metadata",
                {},
            )
        )

        data["cache_metadata"] = metadata

        return ProjectContext(
            **data
        )