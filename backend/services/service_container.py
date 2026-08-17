from __future__ import annotations

from pathlib import Path

from config.settings import settings

from services.repository_indexer import RepositoryIndexer
from services.llm_service import LLMService
from services.file_writer import FileWriter

from services.embedding_service import EmbeddingService
from services.ollama_embedding_provider import OllamaEmbeddingProvider
from services.chroma_vector_store import ChromaVectorStore

from services.semantic_search import SemanticSearch
from services.vector_memory import VectorMemory
from services.memory_retriever import MemoryRetriever
from services.repository_context_builder import RepositoryContextBuilder


class ServiceContainer:
    """
    Central dependency container.

    Every shared service is created exactly once here
    and injected into every agent.
    """

    def __init__(
        self,
        workspace: str | Path | None = None,
    ):

        # =================================================
        # WORKSPACE
        # =================================================

        if workspace is None:
            workspace = settings.WORKSPACE

        self.workspace = Path(workspace)

        # =================================================
        # FILE WRITER
        # =================================================

        self.file_writer = FileWriter(
            settings.WORKSPACE
        )

        # =================================================
        # EMBEDDINGS
        # =================================================

        self.embedding_provider = OllamaEmbeddingProvider(
            model=settings.EMBEDDING_MODEL
        )

        self.embedding_service = EmbeddingService(
            self.embedding_provider
        )

        # =================================================
        # VECTOR STORE
        # =================================================

        self.vector_store = ChromaVectorStore(
            self.workspace
        )

        # =================================================
        # REPOSITORY INDEXER
        # =================================================

        self.repository_indexer = RepositoryIndexer(
            self.embedding_service,
            self.vector_store,
        )

        # =================================================
        # SEMANTIC SEARCH
        # =================================================

        self.semantic_search = SemanticSearch(
            self.embedding_service,
            self.vector_store,
        )

        # =================================================
        # VECTOR MEMORY
        # =================================================

        self.vector_memory = VectorMemory(
            self.workspace
        )

        # =================================================
        # MEMORY RETRIEVER
        # =================================================

        self.memory_retriever = MemoryRetriever(
            self.semantic_search
        )

        # =================================================
        # REPOSITORY CONTEXT
        # =================================================

        self.repository_context = RepositoryContextBuilder(
            self.memory_retriever
        )

        # =================================================
        # LLM
        # =================================================

        self.llm = LLMService()

        # =================================================
        # DEBUG INFO
        # =================================================

        print("=" * 60)
        print("LoqAI Service Container")
        print("Workspace       :", self.workspace)
        print("Embedding       :", self.embedding_provider.provider_name)
        print("Embedding Dim   :", self.embedding_provider.dimension)
        print("Vector DB       :", self.vector_store.db_path)
        print("Vector Count    :", self.vector_store.count())
        print("=" * 60)


# =========================================================
# SINGLETON SERVICE CONTAINER
# =========================================================

_container: ServiceContainer | None = None


def get_services() -> ServiceContainer:

    global _container

    if _container is None:
        _container = ServiceContainer()

    return _container