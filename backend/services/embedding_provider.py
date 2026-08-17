from __future__ import annotations

from abc import ABC, abstractmethod


class EmbeddingProvider(ABC):
    """
    Base interface for embedding providers.

    Every embedding model must implement this interface.

    Examples

    - Ollama
    - SentenceTransformer
    - OpenAI
    - Gemini
    """

    @abstractmethod
    def embed(
        self,
        text: str,
    ) -> list[float]:
        """
        Generate embedding for a single text.
        """
        raise NotImplementedError

    # ---------------------------------------------------------

    def embed_batch(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        """
        Default batch implementation.

        Providers may override for efficiency.
        """

        vectors = []

        for text in texts:

            vectors.append(

                self.embed(text)

            )

        return vectors

    # ---------------------------------------------------------

    @property
    @abstractmethod
    def dimension(
        self,
    ) -> int:
        """
        Returns embedding dimension.

        Example

        768

        1024

        1536
        """
        raise NotImplementedError

    # ---------------------------------------------------------

    @property
    @abstractmethod
    def provider_name(
        self,
    ) -> str:

        raise NotImplementedError