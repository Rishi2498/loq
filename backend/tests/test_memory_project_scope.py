"""Project-scoped memory (Step 3).

Memory written for one project must never appear in another project's
retrieval. These tests exercise the scoping at each layer with fakes so
no live embedding backend or Chroma server is required.
"""

import types

from services.vector_memory import VectorMemory
from services.chroma_vector_store import ChromaVectorStore
from services.semantic_search import SemanticSearch
from services.memory_retriever import MemoryRetriever
from services.repository_indexer import RepositoryIndexer
from agents.memory_aware_agent import MemoryAwareAgent


# -------------------------------------------------------------------------
# Fakes
# -------------------------------------------------------------------------


class FakeEmbedder:
    def embed(self, text):
        return [0.1, 0.2, 0.3]


class FakeCollection:
    def __init__(self):
        self.added = []
        self.queries = []

    def add(self, ids, documents, embeddings, metadatas):
        self.added.append(metadatas[0])

    def query(self, **kwargs):
        self.queries.append(kwargs)

        return {
            "ids": [[]],
            "documents": [[]],
            "metadatas": [[]],
            "distances": [[]],
        }


def make_vector_memory(project_id):
    vm = VectorMemory.__new__(VectorMemory)
    vm.project_id = project_id
    vm.embedding_provider = FakeEmbedder()
    vm.collection = FakeCollection()

    return vm


# -------------------------------------------------------------------------
# VectorMemory
# -------------------------------------------------------------------------


def test_vector_memory_stamps_project_id():
    vm = make_vector_memory("proj-a")

    vm.add("some memory")

    assert vm.collection.added[0]["project_id"] == "proj-a"


def test_vector_memory_search_filters_by_project():
    vm = make_vector_memory("proj-a")

    vm.search("query")

    assert vm.collection.queries[0]["where"] == {"project_id": "proj-a"}


def test_vector_memory_without_project_scope_does_not_filter():
    vm = make_vector_memory(None)

    vm.search("query")

    assert "where" not in vm.collection.queries[0]


def test_vector_memory_explicit_metadata_project_wins():
    vm = make_vector_memory("proj-a")

    vm.add("x", {"project_id": "explicit"})

    assert vm.collection.added[0]["project_id"] == "explicit"


# -------------------------------------------------------------------------
# ChromaVectorStore / SemanticSearch
# -------------------------------------------------------------------------


def test_chroma_store_search_passes_where():
    store = ChromaVectorStore.__new__(ChromaVectorStore)
    store.collection = FakeCollection()

    store.search([0.1], 3, where={"project_id": "proj-a"})

    assert store.collection.queries[0]["where"] == {"project_id": "proj-a"}


def test_semantic_search_forwards_project_id():
    captured = {}

    class FakeStore:
        def search(self, embedding, top_k, where=None):
            captured["where"] = where
            return []

    class FakeEmbedding:
        def embed(self, query):
            return [0.1]

    searcher = SemanticSearch(FakeEmbedding(), FakeStore())

    searcher.search("q", project_id="proj-a")

    assert captured["where"] == {"project_id": "proj-a"}


def test_memory_retriever_forwards_project_id():
    captured = {}

    class FakeSemantic:
        def search(self, query, top_k, project_id=None):
            captured["project_id"] = project_id
            return []

    retriever = MemoryRetriever(FakeSemantic())

    retriever.build_memory_package("q", project_id="proj-a")

    assert captured["project_id"] == "proj-a"


# -------------------------------------------------------------------------
# RepositoryIndexer
# -------------------------------------------------------------------------


class RecordingStore:
    def __init__(self):
        self.vectors = []

    def upsert_vector(self, vector):
        self.vectors.append(vector)


def test_indexer_stamps_explicit_project_id(tmp_path):
    (tmp_path / "main.py").write_text("print('hi')", encoding="utf-8")

    store = RecordingStore()
    indexer = RepositoryIndexer(embedding_service=types.SimpleNamespace(
        embed_document=lambda v: None,
    ), vector_store=store)

    indexer.index_repository(tmp_path, project_id="proj-a")

    assert store.vectors
    assert store.vectors[0].metadata["project_id"] == "proj-a"


def test_indexer_defaults_scope_to_folder_name(tmp_path):
    repo = tmp_path / "20260101_000000"
    repo.mkdir()
    (repo / "app.js").write_text("console.log(1)", encoding="utf-8")

    store = RecordingStore()
    indexer = RepositoryIndexer(embedding_service=types.SimpleNamespace(
        embed_document=lambda v: None,
    ), vector_store=store)

    indexer.index_repository(repo)

    assert store.vectors[0].metadata["project_id"] == "20260101_000000"


# -------------------------------------------------------------------------
# MemoryAwareAgent scope resolution
# -------------------------------------------------------------------------


def test_project_scope_reads_metadata():
    agent = MemoryAwareAgent.__new__(MemoryAwareAgent)

    assert agent._project_scope(
        types.SimpleNamespace(metadata={"project_id": "proj-a"})
    ) == "proj-a"

    assert agent._project_scope(
        types.SimpleNamespace(metadata={"active_project_id": "proj-b"})
    ) == "proj-b"

    assert agent._project_scope(
        types.SimpleNamespace(metadata={})
    ) is None


def test_get_repository_memory_forwards_project_scope():
    captured = {}

    class FakeRetriever:
        def build_memory_package(self, query, top_k=10, max_tokens=5000,
                                 project_id=None):
            captured["project_id"] = project_id
            return {"documents": []}

    agent = MemoryAwareAgent.__new__(MemoryAwareAgent)
    agent.memory_retriever = FakeRetriever()
    agent.name = "Coder"

    state = types.SimpleNamespace(metadata={"project_id": "proj-a"})

    agent.get_repository_memory(state, "query")

    assert captured["project_id"] == "proj-a"
