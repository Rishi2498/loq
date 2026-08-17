from __future__ import annotations

from models.embedding_vector import EmbeddingVector
from services.embedding_provider import EmbeddingProvider


class EmbeddingService:
    """
    Responsible for generating embeddings using
    a configured EmbeddingProvider.

    This class never knows HOW embeddings are created.
    It simply delegates to the provider.
    """

    def __init__(
        self,
        provider: EmbeddingProvider,
    ):

        if provider is None:
            raise ValueError(
                "EmbeddingService requires an EmbeddingProvider."
            )

        self.provider = provider
    # ---------------------------------------------------------
    # Embed a query string
    # ---------------------------------------------------------

    def embed(
        self,
        text: str,
    ) -> list[float]:
        """
        Generates an embedding for a single text query.
        Used by SemanticSearch.
        """
        return self.provider.embed(text)
    # ---------------------------------------------------------
    # Embed a single document
    # ---------------------------------------------------------

    def embed_document(
        self,
        document: EmbeddingVector,
    ) -> EmbeddingVector:

        document.vector = self.provider.embed(
            document.text,
        )

        document.metadata["embedding_provider"] = (
            self.provider.provider_name
        )

        document.metadata["dimension"] = (
            self.provider.dimension
        )

        return document

    # ---------------------------------------------------------
    # Embed multiple documents
    # ---------------------------------------------------------

    def embed_documents(
        self,
        documents: list[EmbeddingVector],
    ) -> list[EmbeddingVector]:

        if not documents:
            return []

        texts = [
            document.text
            for document in documents
        ]

        vectors = self.provider.embed_batch(
            texts,
        )

        for document, vector in zip(
            documents,
            vectors,
        ):

            document.vector = vector

            document.metadata["embedding_provider"] = (
                self.provider.provider_name
            )

            document.metadata["dimension"] = (
                self.provider.dimension
            )

        return documents