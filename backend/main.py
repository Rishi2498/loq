"""LoqAI backend entry point.

The canonical application is ``api.server:app``. This module is a
thin re-export so that every documented import path
(``main:app``, ``api.app:app``, ``api.server:app``) resolves to the
exact same application instead of a divergent stub.
"""

from api.server import app

__all__ = ["app"]
