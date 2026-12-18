from __future__ import annotations

from pathlib import Path

import chromadb
from chromadb.api.models.Collection import Collection

from models.embedding_vector import EmbeddingVector


class ChromaVectorStore:
    """
    Persistent Vector Database
    for LoQAI.

    Stores semantic embeddings
    generated from the repository.
    """

    DEFAULT_COLLECTION = "repository_memory"

    # ---------------------------------------------------------

    def __init__(

        self,

        workspace: str | Path,

        collection_name: str | None = None,

    ):

        workspace = Path(workspace)

        self.db_path = workspace / ".loqai_vector_db"

        self.db_path.mkdir(

            parents=True,

            exist_ok=True,

        )

        self.client = chromadb.PersistentClient(

            path=str(self.db_path)

        )

        self.collection_name = (

            collection_name

            or self.DEFAULT_COLLECTION

        )

        self.collection = self._get_collection()
        print("Database:", self.db_path)
        print("Collection:", self.collection_name)
        print("Vectors:", self.collection.count())

    # ---------------------------------------------------------

    def _get_collection(

        self,

    ) -> Collection:

        """
        Returns an existing collection
        or creates one.
        """

        try:

            return self.client.get_collection(

                self.collection_name

            )

        except Exception:

            return self.client.create_collection(

                name=self.collection_name,

                metadata={

                    "description": "LoQAI Repository Memory"

                },

            )
        # ---------------------------------------------------------

    def count(self) -> int:
        return self.collection.count()
    
        # ---------------------------------------------------------

    def reset(

        self,

    ):

        """
        Deletes all vectors.

        Useful during rebuild.
        """

        try:

            self.client.delete_collection(

                self.collection_name

            )

        except Exception:

            pass

        self.collection = self.client.create_collection(

            self.collection_name

        )
        # ---------------------------------------------------------

    def add_vector(

        self,

        vector: EmbeddingVector,

    ) -> None:
        """
        Adds a single embedding to ChromaDB.
        """

        if not vector.vector:
            return

        self.collection.add(

            ids=[vector.id],

            embeddings=[vector.vector],

            documents=[vector.text],

            metadatas=[

                {

                    **vector.metadata,

                    "chunk_id": vector.chunk_id,

                    "file_path": vector.file_path,

                    "summary": vector.summary,

                }

            ],

        )
        # ---------------------------------------------------------

    def add_vectors(

        self,

        vectors: list[EmbeddingVector],

    ) -> None:
        """
        Adds multiple vectors in one request.
        """

        vectors = [
            v
            for v in (vectors or [])
            if v.vector
        ]

        if not vectors:

            return

        self.collection.add(

            ids=[v.id for v in vectors],

            embeddings=[v.vector for v in vectors],

            documents=[v.text for v in vectors],

            metadatas=[

                {

                    **v.metadata,

                    "chunk_id": v.chunk_id,

                    "file_path": v.file_path,

                    "summary": v.summary,

                }

                for v in vectors

            ],

        )
        # ---------------------------------------------------------

    def exists(

        self,

        vector_id: str,

    ) -> bool:
        """
        Returns True if the vector exists.
        """

        result = self.collection.get(

            ids=[vector_id],

        )

        return len(result["ids"]) > 0
        # ---------------------------------------------------------

    def update_vector(

        self,

        vector: EmbeddingVector,

    ) -> None:
        """
        Updates an existing vector.
        """

        if self.exists(vector.id):

            self.collection.delete(

                ids=[vector.id]

            )

        self.add_vector(vector)
        # ---------------------------------------------------------

    def upsert_vector(

        self,

        vector: EmbeddingVector,

    ) -> None:
        """
        Insert if missing.
        Update if existing.
        """

        self.update_vector(vector)
        # ---------------------------------------------------------

    def upsert_vectors(

        self,

        vectors: list[EmbeddingVector],

    ) -> None:

        for vector in vectors:

            self.upsert_vector(

                vector

            )
        # ---------------------------------------------------------

    def search(

        self,

        query_embedding: list[float],

        top_k: int = 5,

        where: dict | None = None,

    ) -> list[dict]:
        """
        Performs semantic similarity search.

        ``where`` restricts results by metadata (for example
        ``{"project_id": "2026..."}``) so one project's repository
        memory is never returned for another project.
        """

        query_args = {

            "query_embeddings": [query_embedding],

            "n_results": top_k,

        }

        if where:

            query_args["where"] = where

        result = self.collection.query(

            **query_args

        )

        return self._format_query_result(result)
        # ---------------------------------------------------------

    def search_by_metadata(

        self,

        query_embedding: list[float],

        metadata_filter: dict,

        top_k: int = 5,

    ) -> list[dict]:

        result = self.collection.query(

            query_embeddings=[query_embedding],

            n_results=top_k,

            where=metadata_filter,

        )

        return self._format_query_result(result)
        # ---------------------------------------------------------

    def _format_query_result(

        self,

        result: dict,

    ) -> list[dict]:

        documents = []

        ids = result.get("ids", [[]])[0]

        docs = result.get("documents", [[]])[0]

        metadata = result.get("metadatas", [[]])[0]

        distances = result.get("distances", [[]])[0]

        for idx in range(len(ids)):

            documents.append(

                {

                    "id": ids[idx],

                    "document": docs[idx],

                    "metadata": metadata[idx],

                    "distance": distances[idx],

                }

            )

        return documents
        # ---------------------------------------------------------

    def delete_vector(

        self,

        vector_id: str,

    ):

        self.collection.delete(

            ids=[vector_id]

        )
        # ---------------------------------------------------------

    def delete_file_vectors(

        self,

        file_path: str,

    ):

        self.collection.delete(

            where={

                "file_path": file_path

            }

        )
        # ---------------------------------------------------------

    def delete_by_metadata(

        self,

        metadata: dict,

    ):

        self.collection.delete(

            where=metadata

        )
        # ---------------------------------------------------------

    def get(

        self,

        vector_id: str,

    ):

        return self.collection.get(

            ids=[vector_id]

        )
        # ---------------------------------------------------------

    def all(

        self,

    ):

        return self.collection.get()
        # ---------------------------------------------------------

    def statistics(
        self,
    ) -> dict:
        """
        Returns statistics about the vector store.
        """

        return {

            "collection": self.collection_name,

            "vector_count": self.collection.count(),

            "database_path": str(self.db_path),

            "provider": "ChromaDB",

        }
        # ---------------------------------------------------------

    def health_check(
        self,
    ) -> bool:
        """
        Verifies that ChromaDB is available.
        """

        try:

            self.collection.count()

            return True

        except Exception:

            return False
        # ---------------------------------------------------------

    def clear(
        self,
    ):
        """
        Removes every vector from the collection.
        """

        try:

            self.client.delete_collection(

                self.collection_name

            )

        except Exception:

            pass

        self.collection = self.client.create_collection(

            self.collection_name

        )
        # ---------------------------------------------------------

        # ---------------------------------------------------------

    def rebuild(
        self,
        vectors: list[EmbeddingVector],
    ):
        """
        Recreates the vector database.
        """

        self.clear()

        self.add_vectors(vectors)
        # ---------------------------------------------------------

    def export_metadata(
        self,
    ) -> list[dict]:

        result = self.collection.get()

        exported = []

        ids = result.get("ids", [])

        metadata = result.get("metadatas", [])

        for idx in range(len(ids)):

            exported.append(

                {

                    "id": ids[idx],

                    "metadata": metadata[idx],

                }

            )

        return exported
        # ---------------------------------------------------------

        # ---------------------------------------------------------

    def info(
        self,
    ) -> dict:

        return {

            "name": self.collection_name,

            "path": str(self.db_path),

            "count": self.collection.count(),

            "healthy": self.health_check(),

        }