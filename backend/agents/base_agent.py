from __future__ import annotations
from typing import Optional

import time
from abc import ABC
from typing import Any
from services.llm_service import LLMService
from services.prompt_service import PromptService
from services.parser_service import ParserService
from services.validator_service import ValidatorService
from services.file_service import FileService
from services.prompt_service import PromptService
from utils.logger import LoggerService
from utils.logger import logger
from services.vector_memory import VectorMemory
from services.service_container import get_services

class BaseAgent(ABC):
    """
    Base class for all LoqAI agents.

    Responsibilities
    ----------------
    - Initialize shared services
    - Execute LLM requests
    - Log execution
    - Measure execution time
    - Provide common utilities

    Child agents should focus only on their own domain logic.
    """

    def __init__(
    self,
    name: str,
    services=None,
    llm=None,
):

        self.name = name
        self.logger = logger.getChild(name)

        # -------------------------------------------------
        # Standalone Mode (testing)
        # -------------------------------------------------

        if services is None:

            services = get_services()

            self.llm = llm if llm is not None else services.llm

            self.prompts = PromptService()
            self.parser = ParserService()
            self.validator = ValidatorService()
            self.files = FileService()

            self.embedding_service = None
            self.embedding_provider = None
            self.vector_store = None

            self.semantic_search = None
            self.vector_memory = None
            self.memory_retriever = None
            self.repository_context = None

            self.workspace = None

        # -------------------------------------------------
        # Dependency Injection Mode
        # -------------------------------------------------

        else:

            self.services = services

            self.llm = services.llm

            self.prompts = getattr(services, "prompts", PromptService())
            self.parser = getattr(services, "parser", ParserService())
            self.validator = getattr(services, "validator", ValidatorService())
            self.files = getattr(services, "files", FileService())

            self.embedding_provider = getattr(
                services,
                "embedding_provider",
                None,
            )

            self.embedding_service = getattr(
                services,
                "embedding_service",
                None,
            )

            self.vector_store = getattr(
                services,
                "vector_store",
                None,
            )

            self.semantic_search = getattr(
                services,
                "semantic_search",
                None,
            )

            self.vector_memory = getattr(
                services,
                "vector_memory",
                None,
            )

            self.memory_retriever = getattr(
                services,
                "memory_retriever",
                None,
            )

            self.repository_context = getattr(
                services,
                "repository_context",
                None,
            )

            self.workspace = getattr(
                services,
                "workspace",
                None,
            )
    # ----------------------------------------
    # Logging Helpers
    # ----------------------------------------

    def info(self, message: str):

        self.logger.info(message)

    def warning(self, message: str):

        self.logger.warning(message)

    def error(self, message: str):

        self.logger.error(message)

    # ----------------------------------------
    # Timing Wrapper
    # ----------------------------------------

    def timed_call(
        self,
        fn,
        *args,
        **kwargs
    ) -> Any:

        start = time.perf_counter()

        result = fn(*args, **kwargs)

        duration = round(time.perf_counter() - start, 2)

        self.logger.info(
            f"Completed in {duration}s"
        )

        return result

    # ----------------------------------------
    # Generic LLM Wrapper
    # ----------------------------------------

    def call_llm(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        stream: bool = False,
        history: list | None = None,
    ):

        self.logger.info(
            f"Calling model: {model}"
        )

        return self.timed_call(
            self.llm.generate,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            stream=stream,
            history=history,
        )
    # ----------------------------------------
    # Repository Context
    # ----------------------------------------

    def get_repository_context(
        self,
        query: str,
    ) -> str:

        if self.repository_context is None:

            return ""

        return self.repository_context.build(query)