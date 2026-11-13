from __future__ import annotations

import logging
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from assistant.telemetry import set_correlation_id, get_correlation_id, metrics

logger = logging.getLogger("LoqAI.API")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Request correlation, timing, and metrics middleware."""

    async def dispatch(self, request: Request, call_next):
        incoming_rid = request.headers.get("x-request-id")
        rid = set_correlation_id(incoming_rid)

        started = time.perf_counter()
        metrics.increment("api_requests_total")

        try:
            response = await call_next(request)
        except Exception:
            elapsed = time.perf_counter() - started
            metrics.increment("api_requests_failed")
            metrics.record_latency("api_request_duration_sec", elapsed)
            logger.exception(
                "request_id=%s %s %s failed (%.2fs)",
                rid,
                request.method,
                request.url.path,
                elapsed,
            )
            raise

        elapsed = time.perf_counter() - started
        metrics.record_latency("api_request_duration_sec", elapsed)

        status_code = response.status_code
        if 200 <= status_code < 400:
            metrics.increment("api_requests_success")
        else:
            metrics.increment("api_requests_error")

        response.headers["X-Request-ID"] = rid

        logger.info(
            "request_id=%s %s %s -> %s (%.2fs)",
            rid,
            request.method,
            request.url.path,
            status_code,
            elapsed,
        )

        return response
