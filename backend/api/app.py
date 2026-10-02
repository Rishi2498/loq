"""Compatibility alias for the canonical LoqAI application.

The single application implementation lives in ``api.server``. This
module re-exports it so ``api.app:app`` (used by the test-suite and
by any direct importer) keeps working and can never drift from the
real application.

Previously this module defined a *second*, divergent FastAPI app
with a different ``/health`` payload and an echo ``/ws`` websocket
that nothing in the repository referenced.
"""

from api.server import app

__all__ = ["app"]
