from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ErrorClassification:
    """
    Structured runtime error information.
    """

    category: str = "unknown"

    severity: str = "medium"

    confidence: float = 0.0

    suggested_agent: str = ""

    explanation: str = ""

    affected_files: list[str] = field(default_factory=list)

    raw_error: str = ""

    def to_dict(self):

        return {
            "category": self.category,
            "severity": self.severity,
            "confidence": self.confidence,
            "suggested_agent": self.suggested_agent,
            "explanation": self.explanation,
            "affected_files": self.affected_files,
            "raw_error": self.raw_error,
        }