from __future__ import annotations

import ollama

from services.embedding_provider import EmbeddingProvider


class OllamaEmbeddingProvider(EmbeddingProvider):
    """
    Embedding provider using a local Ollama embedding model.

    Default:
        nomic-embed-text
    """

    def __init__(
        self,
        model: str = "nomic-embed-text",
    ):
        self.model = model

    # =====================================================
    # PROVIDER NAME
    # =====================================================

    @property
    def provider_name(self) -> str:
        return f"ollama:{self.model}"

    # =====================================================
    # DIMENSION
    # =====================================================

    @property
    def dimension(self) -> int:
        """
        nomic-embed-text returns 768-dimensional embeddings.
        """
        return 768

    # =====================================================
    # SINGLE EMBEDDING
    # =====================================================

    def embed(
        self,
        text: str,
    ) -> list[float]:

        if not text:
            return []

        response = ollama.embeddings(
            model=self.model,
            prompt=text,
        )

        return response["embedding"]

    # =====================================================
    # BATCH EMBEDDING
    # =====================================================

    def embed_batch(
        self,
        texts: list[str],
    ) -> list[list[float]]:

        if not texts:
            return []

        return [
            self.embed(text)
            for text in texts
        ]