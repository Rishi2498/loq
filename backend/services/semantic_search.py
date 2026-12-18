from __future__ import annotations

from models.embedding_vector import EmbeddingVector

from services.embedding_service import EmbeddingService
from services.chroma_vector_store import ChromaVectorStore


class SemanticSearch:
    """
    Performs semantic repository search.

    Workflow

    User Query
          ↓
    Embedding
          ↓
    ChromaDB
          ↓
    Ranked Results
    """

    def __init__(

        self,

        embedding_service: EmbeddingService,

        vector_store: ChromaVectorStore,

    ):

        self.embedding_service = embedding_service

        self.vector_store = vector_store

    # -----------------------------------------------------

    def search(

        self,

        query: str,

        top_k: int = 5,

        project_id: str | None = None,

    ) -> list[dict]:

        """
        Semantic repository search.

        When ``project_id`` is given the search is restricted to that
        project's indexed files.
        """

        embedding = self.embedding_service.embed(

            query

        )

        where = None

        if project_id:

            where = {"project_id": str(project_id)}

        return self.vector_store.search(

            embedding,

            top_k,

            where=where,

        )

    # -----------------------------------------------------

    def search_python(

        self,

        query: str,

        top_k: int = 5,

    ):

        embedding = self.embedding_service.provider.embed(

            query

        )

        return self.vector_store.search_by_metadata(

            embedding,

            {

                "language": "python"

            },

            top_k,

        )

    # -----------------------------------------------------

    def search_javascript(

        self,

        query: str,

        top_k: int = 5,

    ):

        embedding = self.embedding_service.provider.embed(

            query

        )

        return self.vector_store.search_by_metadata(

            embedding,

            {

                "language": "javascript"

            },

            top_k,

        )

    # -----------------------------------------------------

    def search_file(

        self,

        query: str,

        file_path: str,

        top_k: int = 5,

    ):

        embedding = self.embedding_service.provider.embed(

            query

        )

        return self.vector_store.search_by_metadata(

            embedding,

            {

                "file_path": file_path

            },

            top_k,

        )

    # -----------------------------------------------------

    def search_chunk_type(

        self,

        query: str,

        chunk_type: str,

        top_k: int = 5,

    ):

        embedding = self.embedding_service.provider.embed(

            query

        )

        return self.vector_store.search_by_metadata(

            embedding,

            {

                "chunk_type": chunk_type

            },

            top_k,

        )

    # -----------------------------------------------------

    def similar_to(

        self,

        vector: EmbeddingVector,

        top_k: int = 5,

    ):

        return self.vector_store.search(

            vector.vector,

            top_k,

        )