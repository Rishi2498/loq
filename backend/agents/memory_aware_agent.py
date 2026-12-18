from __future__ import annotations

from grpc import services

from agents.base_agent import BaseAgent

from services.semantic_search import SemanticSearch
from services.memory_retriever import MemoryRetriever
from services.repository_context_builder import RepositoryContextBuilder
from datetime import datetime
from models.agent_state import AgentState
from services.embedding_service import EmbeddingService
from services.chroma_vector_store import ChromaVectorStore
from services.sentence_transformer_provider import SentenceTransformerProvider


class MemoryAwareAgent(BaseAgent):
    """
    Base class for every repository-aware agent.

    Provides

    • Semantic Search
    • Memory Retrieval
    • Repository Context
    • Prompt helpers
    """

    def __init__(
    self,
    agent_name: str,
    services,
):
        super().__init__(agent_name)

        self.services = services

        # Shared services
        self.llm = services.llm
        self.semantic_search = services.semantic_search
        self.memory_retriever = services.memory_retriever
        self.repository_context = services.repository_context

        # Optional services
        self.vector_memory = getattr(
            services,
            "vector_memory",
            None,
        )

        # Reuse the RepositoryContextBuilder from ServiceContainer
        self.context_builder = self.repository_context
        # ---------------------------------------------------------

    def get_repository_memory(
        self,
        state: AgentState,
        query: str,
        top_k: int = 8,
    ) -> dict:
        """
        Retrieve repository memory for an agent.

        Every agent should call this method instead of
        accessing MemoryRetriever directly.
        """

        self.logger.info(
            f"Searching repository for: {query}"
        )

        memory = self.memory_retriever.build_memory_package(

            query=query,

            top_k=top_k,

        )
        reflection = state.metadata.get(
            "reflection",
            {}
        )

        if self.name in reflection:

            reflection[self.name][
                "repository_memory_used"
            ] = True

        return memory
    
    def get_repository_memory(
    self,
    state: AgentState,
    query: str,
    top_k: int = 8,
) -> dict:

        memory = self.memory_retriever.build_memory_package(

            query=query,

            top_k=top_k,

        )

        if memory is None:

            self.logger.warning(
                "Repository memory not found."
            )

            return {}

        return memory
    
    def get_repository_memory(
    self,
    state: AgentState,
    query: str,
    top_k: int = 8,
) -> dict:

        cache = state.metadata.setdefault(
            "repository_memory",
            {}
        )

        if query in cache:

            self.logger.info(
                "Repository memory cache hit."
            )

            return cache[query]

        memory = self.memory_retriever.build_memory_package(

            query=query,

            top_k=top_k,

        )

        cache[query] = memory

        return memory
    
    def get_repository_memory(
    self,
    state: AgentState,
    query: str,
    top_k: int = 8,
) -> dict:

        cache = state.metadata.setdefault(
            "repository_memory",
            {}
        )

        if query in cache:

            return cache[query]

        memory = self.memory_retriever.build_memory_package(

            query=query,

            top_k=top_k,

            project_id=self._project_scope(state),

        )

        cache[query] = memory

        state.metadata["last_repository_query"] = query

        state.metadata["retrieved_chunks"] = len(
            memory.get("documents", [])
        )

        return memory

    # ---------------------------------------------------------

    def _project_scope(self, state: AgentState) -> str | None:
        """
        Resolve the project id that memory access must be restricted
        to. The active project is recorded in the run metadata; without
        it, retrieval stays unscoped for backward compatibility.
        """

        metadata = getattr(state, "metadata", {}) or {}

        for key in ("project_id", "active_project_id", "project"):

            value = metadata.get(key)

            if isinstance(value, str) and value.strip():

                return value.strip()

        return None
    # ---------------------------------------------------------

    def get_repository_context(
        self,
        state: AgentState,
        query: str,
        top_k: int = 8,
    ) -> str:
        """
        Retrieve repository-aware context for any agent.

        This is the only method agents should call.
        """

        memory = self.get_repository_memory(

            state,

            query,

            top_k,

        )

        context = self.context_builder.build_for_agent(

            self.name,

            memory,

        )

        return context
    # ---------------------------------------------------------

    def get_repository_context(
    self,
    state: AgentState,
    query: str,
    top_k: int = 8,
) -> str:

        cache = state.metadata.setdefault(

            "repository_context",

            {},

        )

        key = (

            self.name,

            query,

            top_k,

        )

        if key in cache:

            self.logger.info(

                "Repository context cache hit."

            )

            return cache[key]

        memory = self.get_repository_memory(

            state,

            query,

            top_k,

        )

        context = self.context_builder.build_for_agent(

            self.name,

            memory,

        )

        cache[key] = context

        return context
        
    def get_repository_context(
        self,
        state: AgentState,
        query: str,
        top_k: int = 8,
    ) -> str:

        cache = state.metadata.setdefault(

            "repository_context",

            {},

        )

        key = (

            self.name,

            query,

            top_k,

        )

        if key in cache:

            return cache[key]

        memory = self.get_repository_memory(

            state,

            query,

            top_k,

        )

        if not memory:

            return ""

        context = self.context_builder.build_for_agent(

            self.name,

            memory,

        )

        cache[key] = context
        state.metadata["last_context"] = {

    "agent": self.name,

    "query": query,

    "top_k": top_k,

    "length": len(context),

}
        return context
    # ---------------------------------------------------------

    def build_system_prompt(
        self,
        repository_context: str,
        additional_instructions: str = "",
    ) -> str:
        """
        Creates a repository-aware system prompt
        shared by every agent.
        """

        prompt = f"""
    Repository Context

    {repository_context}

    {additional_instructions}
    """

        return prompt.strip()
    # ---------------------------------------------------------

    def build_user_prompt(
        self,
        title: str,
        content: str,
        instructions: str = "",
    ) -> str:
        """
        Builds a standardized user prompt.
        """

        return f"""
    {title}

    {content}

    Instructions

    {instructions}
    """.strip()

    # ---------------------------------------------------------

    def build_prompt(
        self,
        state: AgentState,
        query: str,
        title: str,
        content: str,
        instructions: str,
        top_k: int = 8,
    ) -> tuple[str, str]:
        """
        Builds both system and user prompts.
        """

        repository_context = self.get_repository_context(
            state,
            query,
            top_k,
        )

        system_prompt = self.build_system_prompt(
            repository_context
        )

        user_prompt = self.build_user_prompt(
            title,
            content,
            instructions,
        )

        return system_prompt, user_prompt
    # ---------------------------------------------------------

    def build_task_context(
        self,
        state: AgentState,
    ) -> dict:
        """
        Builds a normalized task context
        for every agent.
        """

        return {

            "workspace": state.metadata.get(
                "workspace"
            ),

            "project_context": state.project_context,

            "execution_plan": state.execution_plan,

            "current_phase": getattr(
                state,
                "current_phase",
                None,
            ),

            "current_task": getattr(
                state,
                "current_task",
                None,
            ),

            "metadata": state.metadata,

            "status": state.status,

        }
    
    def build_task_context(
    self,
    state: AgentState,
) -> dict:

        context = {

            "workspace": state.metadata.get(
                "workspace"
            ),

            "project_context": state.project_context,

            "execution_plan": state.execution_plan,

            "current_phase": getattr(
                state,
                "current_phase",
                None,
            ),

            "current_task": getattr(
                state,
                "current_task",
                None,
            ),

            "metadata": state.metadata,

            "status": state.status,

        }

        project = state.project_context

        if project:

            context["repository"] = {

                "framework": project.framework,

                "language": project.language,

                "files": len(project.files),

                "classes": len(project.classes),

                "functions": len(project.functions),

                "dependencies": len(
                    project.dependencies
                ),

            }

        return context
    # ---------------------------------------------------------

    def build_task_summary(
        self,
        state: AgentState,
    ) -> str:
        """
        Creates a short human-readable summary
        of the current task.
        """

        context = self.build_task_context(
            state
        )

        repository = context.get(
            "repository",
            {},
        )

        return f"""
    Framework: {repository.get("framework","Unknown")}
    Language: {repository.get("language","Unknown")}
    Files: {repository.get("files",0)}
    Classes: {repository.get("classes",0)}
    Functions: {repository.get("functions",0)}
    Current Phase: {context.get("current_phase")}
    Current Task: {context.get("current_task")}
    Status: {context.get("status")}
    """.strip()

    # ---------------------------------------------------------

    def start_reflection(
        self,
        state: AgentState,
    ) -> None:
        """
        Starts execution metrics for the current agent.
        """

        state.metadata.setdefault("reflection", {})

        state.metadata["reflection"][self.name] = {

            "started_at": datetime.now(),

            "status": "running",

            "repository_memory_used": False,

            "repository_context_used": False,

            "execution_time": None,

            "success": False,

            "error": None,

        }
        # ---------------------------------------------------------

    def finish_reflection(
        self,
        state: AgentState,
        success: bool = True,
        error: str | None = None,
        notes: str | None = None,
    ) -> None:
        """
        Finishes execution metrics.
        """

        reflection = state.metadata.get(
            "reflection",
            {}
        )

        if self.name not in reflection:
            return

        info = reflection[self.name]

        started = info["started_at"]

        elapsed = (
            datetime.now() - started
        ).total_seconds()

        info["execution_time"] = elapsed

        info["status"] = (
            "completed"
            if success
            else "failed"
        )

        info["success"] = success

        info["error"] = error

        if notes is not None:
            info["notes"] = notes

        info["finished_at"] = datetime.now()

    # ---------------------------------------------------------

    def update_statistics(
        self,
        state: AgentState,
    ) -> None:
        """
        Updates global execution statistics.
        """

        stats = state.metadata.setdefault(
            "statistics",
            {
                "executed_agents": 0,
                "successful_agents": 0,
                "failed_agents": 0,
            }
        )

        stats["executed_agents"] += 1

        reflection = state.metadata.get(
            "reflection",
            {}
        )

        info = reflection.get(
            self.name,
            {}
        )

        if info.get("success"):

            stats["successful_agents"] += 1

        else:

            stats["failed_agents"] += 1

    # ---------------------------------------------------------

    def append_history(
        self,
        state: AgentState,
    ) -> None:
        """
        Appends execution history.
        """

        history = state.metadata.setdefault(
            "agent_history",
            []
        )

        reflection = state.metadata.get(
            "reflection",
            {}
        )

        if self.name in reflection:

            history.append({

                "agent": self.name,

                **reflection[self.name]

            })
    # ---------------------------------------------------------

    def invoke_llm(
    self,
    system_prompt,
    user_prompt,
    retries: int = 2,
) -> str:

        last_error = None

        for _ in range(retries + 1):

            try:

                response = self.llm_dispatcher(

                    system_prompt,

                    user_prompt,

                )

                return self.extract_response(
                    response
                )

            except Exception as e:

                last_error = e

                self.logger.warning(
                    str(e)
                )

        raise last_error

    def invoke_llm(
    self,
    system_prompt: str,
    user_prompt: str,
):

        mapping = {

            "Planner": self.llm.planner,

            "Coder": self.llm.coder,

            "Reviewer": self.llm.reviewer,

            "Executor": self.llm.executor,

            "Fixer": self.llm.fixer,

        }

        model = mapping.get(
            self.name
        )

        if model is None:

            raise ValueError(

                f"No LLM configured for {self.name}"

            )

        return model(

            system_prompt=system_prompt,

            user_prompt=user_prompt,

        )
    def extract_response(
    self,
    response,
) -> str:

        if isinstance(response, str):

            return response

        if isinstance(response, dict):

            message = response.get(
                "message",
                {}
            )

            if isinstance(message, dict):

                return message.get(
                    "content",
                    ""
                )

        return str(response)
    
    def llm_dispatcher(
    self,
    system_prompt,
    user_prompt,
):

        mapping = {

            "Planner": self.llm.planner,

            "Coder": self.llm.coder,

            "Reviewer": self.llm.reviewer,

            "Executor": self.llm.executor,

            "Fixer": self.llm.fixer,

        }

        model = mapping[self.name]

        return model(

            system_prompt=system_prompt,

            user_prompt=user_prompt,

        )