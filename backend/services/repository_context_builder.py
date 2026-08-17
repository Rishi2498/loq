from __future__ import annotations

from services.memory_retriever import MemoryRetriever


class RepositoryContextBuilder:
    """
    Builds repository context for LLM agents.

    Input:
        Memory Package

    Output:
        Optimized repository prompt
    """

    def __init__(

        self,

        retriever: MemoryRetriever,

    ):

        self.retriever = retriever

    # -----------------------------------------------------

    def build(

        self,

        query: str,

        top_k: int = 10,

        max_tokens: int = 5000,

    ) -> str:

        """
        Build repository context.
        """

        memory = self.retriever.build_memory_package(

            query=query,

            top_k=top_k,

            max_tokens=max_tokens,

        )

        return self.build_from_memory(

            memory

        )

    # -----------------------------------------------------

    def build_from_memory(

        self,

        memory: dict,

    ) -> str:

        context = []

        context.append(

            "# Repository Context"

        )

        context.append("")

        context.append(

            self._repository_summary(

                memory

            )

        )

        context.append("")

        context.append(

            self._relevant_files(

                memory

            )

        )

        context.append("")

        context.append(

            self._relevant_code(

                memory

            )

        )

        return "\n".join(

            context

        )
        # -----------------------------------------------------

    @staticmethod
    def _repository_summary(

        memory: dict,

    ) -> str:

        summary = memory.get(

            "repository_summary",

            "",

        )

        return f"""## Repository Summary

        {summary}
        """
        # -----------------------------------------------------

    @staticmethod
    def _relevant_files(

        memory: dict,

    ) -> str:

        files = memory.get(

            "relevant_files",

            [],

        )

        lines = [

            "## Relevant Files",

            "",

        ]

        for file in files:

            lines.append(

                f"- {file}"

            )

        return "\n".join(

            lines

        )
        # -----------------------------------------------------

        # -----------------------------------------------------

    def _relevant_code(
        self,
        memory: dict,
    ) -> str:

        chunks = memory.get(

            "relevant_chunks",

            [],

        )

        chunks = self._remove_duplicate_chunks(

            chunks

        )

        grouped = self._group_chunks_by_file(

            chunks

        )

        grouped = self._limit_chunks_per_file(

            grouped

        )

        lines = [

            "## Relevant Code",

            "",

        ]

        for file_path, file_chunks in grouped.items():

            lines.append(

                f"### {file_path}"

            )

            lines.append("")

            for chunk in file_chunks:

                lines.append("```")

                lines.append(

                    chunk.get(

                        "document",

                        "",

                    )

                )

                lines.append("```")

                lines.append("")

        return "\n".join(lines)
        # -----------------------------------------------------

    @staticmethod
    def _group_chunks_by_file(
        chunks: list[dict],
    ) -> dict:

        grouped = {}

        for chunk in chunks:

            metadata = chunk.get("metadata", {})

            file_path = metadata.get(

                "file_path",

                "Unknown",

            )

            grouped.setdefault(

                file_path,

                [],

            ).append(chunk)

        return grouped
        # -----------------------------------------------------

    @staticmethod
    def _remove_duplicate_chunks(
        chunks: list[dict],
    ) -> list[dict]:

        unique = []

        seen = set()

        for chunk in chunks:

            document = chunk.get(

                "document",

                "",

            ).strip()

            if document in seen:

                continue

            seen.add(document)

            unique.append(chunk)

        return unique
        # -----------------------------------------------------

    @staticmethod
    def _limit_chunks_per_file(
        grouped: dict,
        max_chunks: int = 3,
    ) -> dict:

        limited = {}

        for file_path, chunks in grouped.items():

            limited[file_path] = chunks[:max_chunks]

        return limited
        # -----------------------------------------------------

    @staticmethod
    def _statistics(
        memory: dict,
    ) -> str:

        stats = memory.get(

            "statistics",

            {},

        )

        return f"""## Repository Statistics

        Files Retrieved: {stats.get('files',0)}

        Chunks Retrieved: {stats.get('chunks',0)}
        """
    
    def build_from_memory(
        self,
        memory: dict,
    ) -> str:

        sections = [

            "# Repository Context",

            "",

            self._statistics(memory),

            "",

            self._repository_summary(memory),

            "",

            self._relevant_files(memory),

            "",

            self._relevant_code(memory),

        ]

        return "\n".join(sections)
        # -----------------------------------------------------

    def build_planner_context(

        self,

        memory: dict,

    ) -> str:

        context = [

            "# Planner Context",

            "",

            self._statistics(memory),

            "",

            self._repository_summary(memory),

            "",

            self._relevant_files(memory),

        ]

        return "\n".join(context)
        # -----------------------------------------------------

    def build_coder_context(

        self,

        memory: dict,

    ) -> str:

        context = [

            "# Coder Context",

            "",

            self._repository_summary(memory),

            "",

            self._relevant_files(memory),

            "",

            self._relevant_code(memory),

        ]

        return "\n".join(context)
        # -----------------------------------------------------

    def build_reviewer_context(

        self,

        memory: dict,

    ) -> str:

        context = [

            "# Reviewer Context",

            "",

            self._repository_summary(memory),

            "",

            self._relevant_code(memory),

        ]

        return "\n".join(context)
        # -----------------------------------------------------

    def build_fixer_context(

        self,

        memory: dict,

    ) -> str:

        context = [

            "# Fixer Context",

            "",

            self._repository_summary(memory),

            "",

            self._relevant_files(memory),

            "",

            self._relevant_code(memory),

        ]

        return "\n".join(context)
        # -----------------------------------------------------

    def build_executor_context(

        self,

        memory: dict,

    ) -> str:

        context = [

            "# Executor Context",

            "",

            self._statistics(memory),

            "",

            self._relevant_files(memory),

        ]

        return "\n".join(context)
        # -----------------------------------------------------

    def build_for_agent(

        self,

        agent_name: str,

        memory: dict,

    ) -> str:

        mapping = {

            "PlannerAgent": self.build_planner_context,

            "CoderAgent": self.build_coder_context,

            "ReviewerAgent": self.build_reviewer_context,

            "FixerAgent": self.build_fixer_context,

            "ExecutorAgent": self.build_executor_context,

        }

        builder = mapping.get(

            agent_name,

            self.build_from_memory,

        )

        context = builder(memory)

        print("=" * 60)
        print("Repository Context")
        print(context[:1000])
        print("=" * 60)

        return context
        # -----------------------------------------------------

    @staticmethod
    def estimate_prompt_tokens(
        prompt: str,
    ) -> int:
        """
        Rough prompt token estimation.
        """

        if not prompt:
            return 0

        return max(1, len(prompt) // 4)
        # -----------------------------------------------------

    def optimize_prompt(
        self,
        prompt: str,
        max_tokens: int = 6000,
    ) -> str:
        """
        Trims the prompt to fit within the
        maximum token budget.
        """

        estimated = self.estimate_prompt_tokens(prompt)

        if estimated <= max_tokens:
            return prompt

        max_chars = max_tokens * 4

        return (
            prompt[:max_chars]
            + "\n\n...[Context Truncated]..."
        )
        # -----------------------------------------------------

    @staticmethod
    def build_history(
        history: list[str] | None,
    ) -> str:

        if not history:
            return ""

        lines = [

            "# Previous Reasoning",

            "",

        ]

        for step in history:

            lines.append(f"- {step}")

        return "\n".join(lines)
        # -----------------------------------------------------

    def build_prompt(
        self,
        agent_name: str,
        memory: dict,
        user_request: str,
        history: list[str] | None = None,
    ) -> str:

        context = self.build_for_agent(

            agent_name,

            memory,

        )

        previous = self.build_history(

            history,

        )

        prompt = f"""
You are {agent_name}.

{previous}

{context}

# User Request

{user_request}

Follow the repository conventions.
Never invent APIs.
Reuse existing project architecture.
"""

        return self.optimize_prompt(prompt)
        # -----------------------------------------------------

    def build_prompt_from_query(
        self,
        agent_name: str,
        query: str,
        history: list[str] | None = None,
    ) -> str:

        memory = self.retriever.build_memory_package(

            query=query,

        )

        return self.build_prompt(

            agent_name,

            memory,

            query,

            history,

        )
        # -----------------------------------------------------

    @staticmethod
    def validate_context(
        prompt: str,
    ) -> bool:

        return bool(prompt and prompt.strip())