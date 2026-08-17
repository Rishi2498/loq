from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CodeChunk:
    """
    Represents one semantic chunk of code.

    Examples

    • One class

    • One function

    • Part of a very large file
    """

    id: str = ""

    file_path: str = ""

    language: str = ""

    chunk_type: str = ""

    name: str = ""

    start_line: int = 0

    end_line: int = 0

    source_code: str = ""

    summary: str = ""

    imports: list[str] = field(default_factory=list)

    classes: list[str] = field(default_factory=list)

    functions: list[str] = field(default_factory=list)

    metadata: dict = field(default_factory=dict)

    def line_count(self):

        return max(

            0,

            self.end_line - self.start_line + 1,

        )

    def to_dict(self):

        return {

            "id": self.id,

            "file_path": self.file_path,

            "language": self.language,

            "chunk_type": self.chunk_type,

            "name": self.name,

            "start_line": self.start_line,

            "end_line": self.end_line,

            "source_code": self.source_code,

            "summary": self.summary,

            "imports": self.imports,

            "classes": self.classes,

            "functions": self.functions,

            "metadata": self.metadata,

        }

    @classmethod
    def from_dict(

        cls,

        data: dict,

    ):

        return cls(**data)