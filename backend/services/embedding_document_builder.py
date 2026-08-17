from __future__ import annotations

from models.embedding_vector import EmbeddingVector
from models.repository_memory import RepositoryMemory


class EmbeddingDocumentBuilder:
    """
    Converts RepositoryMemory into
    embedding-ready documents.
    """

    @staticmethod
    def build(

        memory: RepositoryMemory,

    ) -> list[EmbeddingVector]:

        vectors = []

        for chunk in memory.chunks:

            text = EmbeddingDocumentBuilder._prepare_text(

                chunk

            )

            vectors.append(

                EmbeddingVector(

                    id=chunk.id,

                    chunk_id=chunk.id,

                    file_path=chunk.file_path,

                    text=text,

                    summary=chunk.summary,

                    metadata={

                        "language": chunk.language,

                        "chunk_type": chunk.chunk_type,

                        "name": chunk.name,

                        "start": chunk.start_line,

                        "end": chunk.end_line,

                    },

                )

            )

        return vectors

    # --------------------------------------------

    @staticmethod
    def _prepare_text(

        chunk,

    ) -> str:

        """
        Text that will actually be embedded.

        IMPORTANT:
        We embed BOTH

        - summary

        - source code

        This dramatically improves
        semantic search.
        """

        return f"""

SUMMARY

{chunk.summary}

SOURCE

{chunk.source_code}

"""