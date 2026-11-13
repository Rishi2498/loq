"""Lightweight operational telemetry, request correlation, and in-memory metrics.
"""

from __future__ import annotations

import contextvars
import time
import uuid
from typing import Any, Optional

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")


def get_correlation_id() -> str:
    rid = request_id_var.get()
    if not rid:
        rid = f"req-{uuid.uuid4().hex[:12]}"
        request_id_var.set(rid)
    return rid


def set_correlation_id(rid: Optional[str]) -> str:
    clean = str(rid or "").strip()
    if not clean or len(clean) > 64:
        clean = f"req-{uuid.uuid4().hex[:12]}"
    request_id_var.set(clean)
    return clean


class MetricsRegistry:
    def __init__(self) -> None:
        self.counters: dict[str, int] = {}
        self.latencies: dict[str, list[float]] = {}

    def increment(self, metric: str, amount: int = 1) -> None:
        self.counters[metric] = self.counters.get(metric, 0) + amount

    def record_latency(self, metric: str, duration_sec: float) -> None:
        if metric not in self.latencies:
            self.latencies[metric] = []
        lst = self.latencies[metric]
        lst.append(duration_sec)
        if len(lst) > 100:
            lst.pop(0)

    def snapshot(self) -> dict[str, Any]:
        avg_latencies = {}
        for k, v in self.latencies.items():
            avg_latencies[k] = sum(v) / len(v) if v else 0.0
        return {
            "counters": dict(self.counters),
            "average_latencies_sec": avg_latencies,
        }


metrics = MetricsRegistry()
