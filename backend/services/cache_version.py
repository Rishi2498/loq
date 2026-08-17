from __future__ import annotations


class CacheVersion:
    """
    Central place for cache versions.

    Whenever the ProjectContext
    changes structure,
    increment SCHEMA_VERSION.

    Whenever cache format changes,
    increment CACHE_VERSION.
    """

    CACHE_VERSION = 1

    SCHEMA_VERSION = 1

    @classmethod
    def cache_version(cls):

        return cls.CACHE_VERSION

    @classmethod
    def schema_version(cls):

        return cls.SCHEMA_VERSION

    @classmethod
    def is_cache_supported(
        cls,
        version: int,
    ) -> bool:

        return version == cls.CACHE_VERSION

    @classmethod
    def is_schema_supported(
        cls,
        version: int,
    ) -> bool:

        return version == cls.SCHEMA_VERSION