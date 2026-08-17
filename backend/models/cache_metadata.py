from __future__ import annotations
from datetime import datetime, UTC

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class CacheMetadata:
    """
    Metadata stored together with every cache.

    Responsible for:

    • Cache version
    • Schema version
    • Creation time
    • Last update
    • Workspace information
    """

    cache_version: int = 1

    schema_version: int = 1

    created_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )

    updated_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat()
    )

    project_name: str = ""

    framework: str = ""

    language: str = ""

    workspace: str = ""

    total_files: int = 0

    checksum: str = ""

    def to_dict(self):

        return {

            "cache_version": self.cache_version,

            "schema_version": self.schema_version,

            "created_at": self.created_at,

            "updated_at": self.updated_at,

            "project_name": self.project_name,

            "framework": self.framework,

            "language": self.language,

            "workspace": self.workspace,

            "total_files": self.total_files,

            "checksum": self.checksum,

        }

    @classmethod
    def from_dict(
        cls,
        data: dict,
    ):

        return cls(

            cache_version=data.get(
                "cache_version",
                1,
            ),

            schema_version=data.get(
                "schema_version",
                1,
            ),

            created_at=data.get(
                "created_at",
                "",
            ),

            updated_at=data.get(
                "updated_at",
                "",
            ),

            project_name=data.get(
                "project_name",
                "",
            ),

            framework=data.get(
                "framework",
                "",
            ),

            language=data.get(
                "language",
                "",
            ),

            workspace=data.get(
                "workspace",
                "",
            ),

            total_files=data.get(
                "total_files",
                0,
            ),

            checksum=data.get(
                "checksum",
                "",
            ),
        )