from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EmbeddingVector:
    """
    Represents one embedded document.

    This object is stored inside the
    vector database.
    """

    id: str = ""

    chunk_id: str = ""

    file_path: str = ""

    text: str = ""

    summary: str = ""

    vector: list[float] = field(default_factory=list)

    metadata: dict = field(default_factory=dict)

    def dimension(self):

        return len(self.vector)

    def has_vector(self):

        return len(self.vector) > 0

    def to_dict(self):

        return {

            "id": self.id,

            "chunk_id": self.chunk_id,

            "file_path": self.file_path,

            "text": self.text,

            "summary": self.summary,

            "vector": self.vector,

            "metadata": self.metadata,

        }

    @classmethod
    def from_dict(

        cls,

        data: dict,

    ):

        return cls(**data)