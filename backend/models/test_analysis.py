from __future__ import annotations

from dataclasses import dataclass, field

from models.test_failure import TestFailure


@dataclass
class TestAnalysis:

    failure: TestFailure

    root_cause: str = ""

    category: str = ""

    confidence: float = 0.0

    suggested_agent: str = "FixerAgent"

    affected_files: list[str] = field(default_factory=list)

    suggestions: list[str] = field(default_factory=list)

    metadata: dict = field(default_factory=dict)

    def to_dict(self):

        return {
            "failure": self.failure.to_dict(),
            "root_cause": self.root_cause,
            "category": self.category,
            "confidence": self.confidence,
            "suggested_agent": self.suggested_agent,
            "affected_files": self.affected_files,
            "suggestions": self.suggestions,
            "metadata": self.metadata,
        }