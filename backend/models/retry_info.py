from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RetryInfo:
    """
    Stores retry history for the self-healing pipeline.
    """

    max_retries: int = 5

    current_retry: int = 0

    retry_required: bool = False

    retry_reason: str = ""

    retry_history: list[str] = field(default_factory=list)

    failed_files: list[str] = field(default_factory=list)

    fixed_files: list[str] = field(default_factory=list)

    last_error: str = ""

    started_at: str = field(
        default_factory=lambda: datetime.now().isoformat()
    )

    def can_retry(self) -> bool:
        return self.current_retry < self.max_retries

    def next_retry(self):

        self.current_retry += 1

        self.retry_required = True

    def stop(self):

        self.retry_required = False

    def add_history(self, message: str):

        self.retry_history.append(
            f"[Retry {self.current_retry}] {message}"
        )

    def to_dict(self):

        return {
            "max_retries": self.max_retries,
            "current_retry": self.current_retry,
            "retry_required": self.retry_required,
            "retry_reason": self.retry_reason,
            "retry_history": self.retry_history,
            "failed_files": self.failed_files,
            "fixed_files": self.fixed_files,
            "last_error": self.last_error,
            "started_at": self.started_at,
        }