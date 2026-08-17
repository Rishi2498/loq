from __future__ import annotations

from typing import Optional

from sentence_transformers import SentenceTransformer


class SentenceTransformerProvider:
    """
    Lazy SentenceTransformer provider.

    The model is NOT loaded when the service container starts.
    It is loaded only when embeddings are actually requested.
    """

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
    ):
        self.model_name = model_name
        self._model: Optional[SentenceTransformer] = None

    @property
    def model(self) -> SentenceTransformer:
        """
        Load the embedding model only when needed.
        """

        if self._model is None:

            self._model = SentenceTransformer(
                self.model_name
            )

        return self._model

    def embed(
        self,
        text: str,
    ) -> list[float]:

        if not text:
            return []

        vector = self.model.encode(
            text,
            convert_to_numpy=True,
        )

        return vector.tolist()

    def embed_many(
        self,
        texts: list[str],
    ) -> list[list[float]]:

        if not texts:
            return []

        vectors = self.model.encode(
            texts,
            convert_to_numpy=True,
        )

        return vectors.tolist()