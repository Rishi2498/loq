from __future__ import annotations

import logging
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger("LoqAI.API")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Minimal request/response timing log. Pass-through otherwise."""

    async def dispatch(self, request: Request, call_next):
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "%s %s failed",
                request.method,
                request.url.path,
            )
            raise

        elapsed = time.perf_counter() - started

        logger.info(
            "%s %s -> %s (%.2fs)",
            request.method,
            request.url.path,
            response.status_code,
            elapsed,
        )

        return response
