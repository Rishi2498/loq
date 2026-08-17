from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class EmbeddingDocument:
    """
    Represents one vector document.

    This object is later embedded and
    stored inside ChromaDB.
    """

    id: str = ""

    chunk_id: str = ""

    file_path: str = ""

    language: str = ""

    title: str = ""

    text: str = ""

    summary: str = ""

    embedding: list[float] = field(

        default_factory=list

    )

    metadata: dict = field(

        default_factory=dict

    )

    def has_embedding(self):

        return len(

            self.embedding

        ) > 0

    def to_dict(self):

        return {

            "id": self.id,

            "chunk_id": self.chunk_id,

            "file_path": self.file_path,

            "language": self.language,

            "title": self.title,

            "text": self.text,

            "summary": self.summary,

            "embedding": self.embedding,

            "metadata": self.metadata,

        }

    @classmethod
    def from_dict(

        cls,

        data: dict,

    ):

        return cls(**data)