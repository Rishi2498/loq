from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from models.code_chunk import CodeChunk
from models.embedding_document import EmbeddingDocument


@dataclass
class RepositoryMemory:
    """
    Complete semantic memory of the repository.

    Stores:

    • Semantic code chunks
    • Embedding documents
    • Repository metadata
    • Lightweight runtime key-value memory
    """

    project_name: str = ""

    framework: str = ""

    language: str = ""

    chunks: list[CodeChunk] = field(
        default_factory=list
    )

    documents: list[EmbeddingDocument] = field(
        default_factory=list
    )

    metadata: dict[str, Any] = field(
        default_factory=dict
    )

    # Runtime key-value memory
    kv_memory: dict[str, Any] = field(
        default_factory=dict
    )

    # ---------------------------------------------------------
    # Statistics
    # ---------------------------------------------------------

    def total_chunks(self) -> int:
        return len(self.chunks)

    def total_documents(self) -> int:
        return len(self.documents)

    # ---------------------------------------------------------
    # Semantic Memory
    # ---------------------------------------------------------

    def add_chunk(
        self,
        chunk: CodeChunk,
    ) -> None:

        self.chunks.append(chunk)

    def add_document(
        self,
        document: EmbeddingDocument,
    ) -> None:

        self.documents.append(document)

    # ---------------------------------------------------------
    # Runtime Memory
    # ---------------------------------------------------------

    def store(
        self,
        key: str,
        value: Any,
    ) -> None:
        """
        Store arbitrary runtime values.

        Used mainly by tests and lightweight
        session memory.
        """

        self.kv_memory[key] = value

    def search(
        self,
        key: str,
    ) -> Any:
        """
        Retrieve a value stored with store().
        """

        return self.kv_memory.get(key)

    def delete(
        self,
        key: str,
    ) -> None:

        self.kv_memory.pop(key, None)

    def clear_runtime_memory(self) -> None:

        self.kv_memory.clear()

    # ---------------------------------------------------------
    # Serialization
    # ---------------------------------------------------------

    def to_dict(self) -> dict:

        return {

            "project_name": self.project_name,

            "framework": self.framework,

            "language": self.language,

            "chunks": [
                c.to_dict()
                for c in self.chunks
            ],

            "documents": [
                d.to_dict()
                for d in self.documents
            ],

            "metadata": self.metadata,

            "kv_memory": self.kv_memory,
        }

    @classmethod
    def from_dict(
        cls,
        data: dict,
    ) -> "RepositoryMemory":

        memory = cls(

            project_name=data.get(
                "project_name",
                "",
            ),

            framework=data.get(
                "framework",
                "",
            ),

            language=data.get(
                "language",
                "",
            ),

            metadata=data.get(
                "metadata",
                {},
            ),

        )

        memory.chunks = [

            CodeChunk.from_dict(c)

            for c in data.get(
                "chunks",
                [],
            )

        ]

        memory.documents = [

            EmbeddingDocument.from_dict(d)

            for d in data.get(
                "documents",
                [],
            )

        ]

        memory.kv_memory = data.get(
            "kv_memory",
            {},
        )

        return memory