from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime

from agents.base_agent import BaseAgent

from services.embedding_provider import EmbeddingProvider
from models.agent_state import AgentState
from models.execution_plan import ExecutionPlan
from models.planner_validator import PlannerValidator

from utils.json_utils import safe_json_load
from services.embedding_service import EmbeddingService
from services.chroma_vector_store import ChromaVectorStore
from services.semantic_search import SemanticSearch
from services.memory_retriever import MemoryRetriever
from services.repository_context_builder import RepositoryContextBuilder
from services.sentence_transformer_provider import SentenceTransformerProvider
from agents.memory_aware_agent import MemoryAwareAgent

from services.vector_memory import VectorMemory



class PlannerAgent(MemoryAwareAgent):
    """
    Repository-aware Planner Agent.

    Responsibilities

    1. Read AgentState
    2. Retrieve repository memory
    3. Generate planning prompt
    4. Ask LLM for execution plan
    5. Validate plan
    6. Save plan
    7. Update AgentState
    """


    def __init__(
        self,
        services,
    ):
        super().__init__(
            "Planner",
            services,
        )

        


    # ---------------------------------------------------------
    start_time = datetime.now()

    def execute(
        self,
        state: AgentState,
    ) -> AgentState:

        self.logger.info(
            "Planner Agent started."
        )

        # ---------------------------------------------
        # Read State
        # ---------------------------------------------

        user_request = state.user_request

        workspace = state.metadata.get(
            "workspace"
        )
        project_context = state.project_context
        if self.vector_memory is None:

            workspace = state.metadata["workspace"]

            self.vector_memory = VectorMemory(workspace)
        if project_context is None:

            self.logger.warning(

                "ProjectContext not found."

            )

        else:

            self.logger.info(

                f"Framework: {project_context.framework}"

            )

            self.logger.info(

                f"Language: {project_context.language}"

            )

            self.logger.info(

                f"Files Indexed: {len(project_context.files)}"

            )
        project_context = state.project_context

        # ---------------------------------------------
        # Repository Context
        # ---------------------------------------------

        memory = self.memory_retriever.build_memory_package(

            query=user_request,

            top_k=8,

        )
        print("=" * 80)
        print("Planner started")

        memory = self.memory_retriever.build_memory_package(
            query=user_request,
            top_k=8,
        )

        print("Memory package created")
        print(memory)
        print("=" * 80)
        repository_context = self.context_builder.build_for_agent(
    "PlannerAgent",
    memory,
)
#         repository_context = self.get_repository_context(

#         state,

#         user_request,

# )       
        

        statistics = memory.get(

            "statistics",

            {},
        )

        # ---------------------------------------------
        # Prompt
        # ---------------------------------------------
        system_prompt = f"""
{self.prompts.planner()}

{repository_context}

Return ONLY valid JSON.

Never explain.

Never use markdown.

Never use code blocks.
"""
        user_prompt = f"""
User Request

{user_request}

Repository Information

Framework:
{project_context.framework if project_context else "Unknown"}

Language:
{project_context.language if project_context else "Unknown"}

Indexed Files:
{statistics.get("files",0)}

Indexed Chunks:
{statistics.get("chunks",0)}

========================

Return ONLY VALID JSON.

Do NOT explain.

Do NOT use markdown.

Do NOT use code blocks.

Do NOT write English paragraphs.

Return this exact schema:

{{
  "request_type": "",
  "summary": "",
  "goal": "",
  "overall_complexity": "",
  "estimated_duration": "",

  "requires_memory": true,
  "requires_browser": false,
  "requires_repository_scan": true,
  "requires_existing_code": false,

  "missing_information": [],
  "assumptions": [],
  "risks": [],

  "phases": [
    {{
      "phase": 1,
      "name": "Planning",

      "tasks": [
        {{
          "id": "task_1",
          "title": "",
          "description": "",
          "objective": "",
          "agent": "Planner",
          "priority": "High",
          "complexity": "Medium",
          "estimated_duration": "",

          "depends_on": [],

          "required_context": [],
          "required_files": [],
          "required_tools": [],

          "validation": "",
          "expected_output": "",
          "failure_recovery": "",
          "success_criteria": ""
        }}
      ]
    }}
  ]
}}
Rules

- Return ONLY valid JSON.
- Every required field must exist.
- Do not omit any field.
- Do not return null.
- phases must contain at least one phase.
- Every phase must contain at least one task.
- Every task must include all required properties.
- Do not use markdown.
- Do not explain.
"""

        self.logger.info(
            "Generating execution plan..."
        )

        # ---------------------------------------------
        # LLM
        # ---------------------------------------------
        print("=" * 80)
        print("PLANNER PROMPT")
        print("=" * 80)
        print(system_prompt)
        print(user_prompt)
        print("=" * 80)
        response = self.llm.planner(

            system_prompt=system_prompt,

            user_prompt=user_prompt,

        )

        raw = response
        print("=" * 80)
        print("PLANNER PROMPT")
        print("=" * 80)
        print(system_prompt)
        print(user_prompt)
        print("=" * 80)

        # ---------------------------------------------
        # Parse JSON
        # ---------------------------------------------

        try:

            plan_dict = safe_json_load(raw)

        except Exception as e:

            self.logger.error(raw)

            raise ValueError(

                f"Planner returned invalid JSON.\n{e}"

            )

        # ---------------------------------------------
        # Validate
        # ---------------------------------------------
        print("=" * 80)
        print("Planner JSON")
        print(json.dumps(plan_dict, indent=2))
        print("=" * 80)
        plan = ExecutionPlan.model_validate(
            plan_dict
        )

        PlannerValidator.validate(plan)

        self.logger.info(
            "Execution plan validated."
        )

        # ---------------------------------------------
        # Save
        # ---------------------------------------------

        self.save_plan(plan)

        # ---------------------------------------------
        # Update State
        # ---------------------------------------------

        state.execution_plan = plan
        print("=" * 60)
        print("Execution Plan")
        print(state.execution_plan)
        print("=" * 60)
        self.vector_memory.remember_execution_plan(

            json.dumps(

                state.execution_plan.model_dump(),

                indent=2,

            )

        )
        state.status = "planning_completed"

        self.update_history(state)

        state.metadata["planner"] = {

            "generated_at":
                datetime.now().isoformat(),

            "phase_count":
                len(plan.phases),

            "task_count":
                sum(
                    len(p.tasks)
                    for p in plan.phases
                ),

        }

        state.metadata["planner"]["reflection"] = {

    "repository_used": True,

    "semantic_search": True,

    "memory_enabled": True,

}

        self.logger.info(
            "Planning completed."
        )
        start_time = datetime.now()
        elapsed = (
        datetime.now()
        - start_time
    ).total_seconds()

        state.metadata["planner"]["execution_time"] = elapsed

        
        self.logger.info("Planner Finished")

        print(state.execution_plan)
        return state
        

    # ---------------------------------------------------------

    def build_repository_context(
        self,
        query: str,
    ) -> str:

        memory = self.memory_retriever.build_memory_package(

            query=query,

            top_k=8,

        )

        return self.context_builder.build_for_agent(

            "PlannerAgent",

            memory,

        )

    # ---------------------------------------------------------

    def save_plan(
        self,
        plan: ExecutionPlan,
    ):

        folder = Path(
            "workspace/plans"
        )

        folder.mkdir(
            parents=True,
            exist_ok=True,
        )

        filename = folder / (
            f"{datetime.now():%Y%m%d_%H%M%S}.json"
        )

        with open(
            filename,
            "w",
            encoding="utf-8",
        ) as f:

            json.dump(

                plan.model_dump(),

                f,

                indent=4,

                ensure_ascii=False,

            )

        self.logger.info(

            f"Plan saved to {filename}"

        )
    # -----------------------------------------------------

    def update_history(
        self,
        state: AgentState,
    ):

        history = state.metadata.setdefault(

            "planner_history",

            [],

        )

        history.append({

            "time":

                datetime.now().isoformat(),

            "status":

                state.status,

        })
    