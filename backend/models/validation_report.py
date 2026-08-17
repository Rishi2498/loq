from dataclasses import dataclass, field

@dataclass
class ValidationReport:
    valid: bool = True
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    @property
    def success(self):
        return self.valid

    @property
    def stderr(self):
        return "\n".join(self.errors)