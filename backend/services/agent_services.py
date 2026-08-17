from services.service_container import get_services


def AgentServices():
    return get_services()
# from services.service_container import ServiceContainer

# AgentServices = ServiceContainer

# from __future__ import annotations

# from services.llm_service import LLMService
# from services.prompt_service import PromptService
# from services.parser_service import ParserService
# from services.validator_service import ValidatorService
# from services.file_service import FileService

# from services.vector_memory import VectorMemory
# from services.memory_retriever import MemoryRetriever
# from services.repository_context_builder import RepositoryContextBuilder
# from pathlib import Path
# import tempfile
# from services.semantic_search import SemanticSearch
# from services.embedding_service import EmbeddingService
# from services.sentence_transformer_provider import SentenceTransformerProvider
# from services.chroma_vector_store import ChromaVectorStore


# class AgentServices:

#     def __init__(self):

#         self.llm = LLMService()

#         self.prompts = PromptService()

#         self.parser = ParserService()

#         self.validator = ValidatorService()

#         self.files = FileService()

#         workspace = Path(tempfile.mkdtemp())

#         provider = SentenceTransformerProvider()

#         embedding = EmbeddingService(provider)

#         vector_store = ChromaVectorStore(workspace)

#         self.semantic_search = SemanticSearch(
#             embedding,
#             vector_store,
#         )

#         self.embedding_service = embedding

#         self.vector_store = vector_store

#         self.memory_retriever = MemoryRetriever(
#             self.semantic_search
#         )

#         self.repository_context = RepositoryContextBuilder(
#             self.memory_retriever
#         )

#         self.vector_memory = vector_store
#     # -----------------------------------------------------

#     def initialize_workspace(
#         self,
#         workspace: str,
#     ):

#         self.vector_memory = VectorMemory(workspace)

#         self.memory_retriever = MemoryRetriever(
#             self.vector_memory
#         )
#         # Backward compatibility
#         self.semantic_search = self.memory_retriever
#         self.repository_context = RepositoryContextBuilder(
#             self.memory_retriever
#         )