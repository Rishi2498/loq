from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Decision:

    next_agent: str = ""

    action: str = ""

    reason: str = ""

    retry_execution: bool = False

    stop_pipeline: bool = False

    confidence: float = 0.0