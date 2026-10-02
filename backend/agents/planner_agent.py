from __future__ import annotations

import sys

import json
from pathlib import Path
from datetime import datetime

from agents.base_agent import BaseAgent

from config.settings import settings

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
from services.framework_classifier import FrameworkClassifier
from models.project_manifest import ProjectManifest


def _safe_print(*args, sep=" ", end="\n"):
    """Console-safe print: never crash on cp1252/ASCII consoles."""
    text = sep.join(str(a) for a in args)
    try:
        print(text, end=end)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", "utf-8") or "utf-8"
        print(text.encode(enc, errors="replace").decode(enc), end=end)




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

    @property
    def plan_json_schema(self):
        """
        JSON Schema for ExecutionPlan, used for grammar-constrained
        decoding.

        Ollama's `format="json"` only guarantees "some valid JSON",
        which is what allowed the model to emit dict-wrapped
        scalars and phase fragments. Passing the real schema makes
        the decoder emit only conforming structures, so Pydantic
        validation is a genuine gate rather than a coin flip.
        """

        return ExecutionPlan.model_json_schema()

    def _normalize_plan_dict(self, plan_dict):
        """
        Normalize known-harmless shape drift produced by the LLM.

        This never invents plan content and never weakens validation:
        it only unwraps single-key containers and coerces primitive
        scalars into the exact types ExecutionPlan declares. Any value
        that cannot be normalized unambiguously is left untouched so
        Pydantic still rejects it.
        """

        if not isinstance(plan_dict, dict):
            return plan_dict

        normalized = dict(plan_dict)

        # Unwrap single-key wrappers such as
        # {"request_type": {"type": "internal_request"}}.
        for key in (
            "request_type",
            "summary",
            "goal",
            "workspace_action",
            "overall_complexity",
            "estimated_duration",
        ):
            value = normalized.get(key)
            if isinstance(value, dict) and len(value) == 1:
                inner = next(iter(value.values()))
                if isinstance(inner, str):
                    normalized[key] = inner

        # estimated_duration={"hours": 4} -> "4 hours".
        duration = normalized.get("estimated_duration")
        if isinstance(duration, dict):
            hours = duration.get("hours")
            minutes = duration.get("minutes")
            if isinstance(hours, (int, float)) and not isinstance(hours, bool):
                normalized["estimated_duration"] = (
                    f"{int(hours)} hours"
                    if int(hours) == hours
                    else f"{hours} hours"
                )
            elif isinstance(minutes, (int, float)) and not isinstance(minutes, bool):
                normalized["estimated_duration"] = f"{int(minutes)} minutes"

        # Unwrap single-key wrappers around list fields, e.g.
        # {"missing_information": {"notes": ["..."]}}.
        for key in ("missing_information", "assumptions", "risks"):
            value = normalized.get(key)
            if isinstance(value, dict):
                if len(value) == 1:
                    inner = next(iter(value.values()))
                    if isinstance(inner, list):
                        normalized[key] = inner
                    elif isinstance(inner, str):
                        normalized[key] = [inner]
                    elif isinstance(inner, dict):
                        normalized[key] = [
                            f"{k}: {v}" for k, v in inner.items()
                        ]
                else:
                    normalized[key] = [
                        f"{k}: {v}" for k, v in value.items()
                    ]

        # Coerce scalar booleans the LLM sometimes sends as
        # "true"/"false" strings or 1/0 ints.
        for key in (
            "requires_memory",
            "requires_browser",
            "requires_repository_scan",
            "requires_existing_code",
        ):
            if key not in normalized:
                continue
            value = normalized[key]
            if isinstance(value, bool):
                continue
            if isinstance(value, str) and value.strip().lower() in (
                "true", "false", "yes", "no",
            ):
                normalized[key] = value.strip().lower() in (
                    "true", "yes",
                )
            elif isinstance(value, int) and value in (0, 1):
                normalized[key] = bool(value)

        # Renumber phases deterministically and fill only the ordinal
        # when the model omitted or garbled it. Phase numbers are
        # structural, so deriving them from list position loses no
        # information. `name` and `tasks` are never invented: a phase
        # missing them must still fail validation.
        phases = normalized.get("phases")
        if isinstance(phases, list):
            rebuilt = []
            for index, phase in enumerate(phases, start=1):
                if not isinstance(phase, dict):
                    rebuilt.append(phase)
                    continue

                phase = dict(phase)

                number = phase.get("phase")
                if isinstance(number, bool) or not isinstance(number, int):
                    if isinstance(number, str) and number.strip().isdigit():
                        number = int(number.strip())
                    else:
                        number = index
                phase["phase"] = number

                # The LLM sometimes nests tasks under "sub_tasks".
                # Re-keying preserves the exact task objects.
                if not isinstance(phase.get("tasks"), list):
                    for alias in ("sub_tasks", "subtasks", "steps"):
                        if isinstance(phase.get(alias), list):
                            phase["tasks"] = phase[alias]
                            break

                rebuilt.append(phase)
            normalized["phases"] = rebuilt

        return normalized

    def _validate_plan_payload(self, raw):

        plan_dict = self._normalize_plan_dict(
            safe_json_load(raw)
        )

        plan = ExecutionPlan.model_validate(
            plan_dict
        )

        PlannerValidator.validate(plan)

        return plan

    def execute(
        self,
        state: AgentState,
    ) -> AgentState:

        self.logger.info(
            "Planner Agent started."
        )

        # ---------------------------------------------
        # MODE B — scheduled Planner task.
        # ---------------------------------------------
        # An execution plan already exists, so this execution is a
        # scheduled Planner-owned task from that plan, NOT initial
        # planning. Preserve the single authoritative plan object:
        # do NOT call the Planner LLM, do NOT assign
        # state.execution_plan, do NOT reset any task statuses.
        # The controller marks the current task completed through
        # the normal task-completion path.
        if state.execution_plan is not None:
            self.logger.info(
                "Scheduled Planner task: preserving existing "
                "execution plan (no replanning)."
            )
            self.update_history(state)
            return state

        # ---------------------------------------------
        # MODE A — initial planning below.
        # ---------------------------------------------

        # ---------------------------------------------
        # Read State
        # ---------------------------------------------

        user_request = state.user_request

        workspace = state.metadata.get(
            "workspace"
        )
        project_context = state.project_context

        # ---------------------------------------------
        # Edit mode
        #
        # A follow-up request targets a workspace that already
        # contains code. Without this the plan is written as a
        # greenfield build and every file is regenerated,
        # discarding unrelated work in the project.
        # ---------------------------------------------

        edit_mode = bool(
            state.metadata.get("edit_mode")
        )

        if edit_mode:

            self.logger.info(
                "Edit mode: planning a modification of "
                f"existing project "
                f"{state.metadata.get('project_id')}"
            )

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
        # Framework Classification & Project Manifest
        # ---------------------------------------------
        workspace_files = []
        if project_context and project_context.files:
            workspace_files = project_context.files

        manifest = FrameworkClassifier.classify(
            user_request,
            workspace_files,
        )

        state.project_manifest = manifest

        _safe_print(f"Framework detected: {manifest.framework}")
        _safe_print(f"Project type: {manifest.project_type}")
        _safe_print(f"Language: {manifest.language}")
        _safe_print(f"Files to create: {manifest.files}")

        self.logger.info(
            f"ProjectManifest: framework={manifest.framework} "
            f"type={manifest.project_type} "
            f"language={manifest.language}"
        )

        # ---------------------------------------------
        # Repository Context
        # ---------------------------------------------

        memory = self.memory_retriever.build_memory_package(

            query=user_request,

            top_k=8,

        )
        _safe_print("=" * 80)
        _safe_print("Planner started")

        memory = self.memory_retriever.build_memory_package(
            query=user_request,
            top_k=8,
        )

        _safe_print("Memory package created")
        _safe_print(memory)
        _safe_print("=" * 80)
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

        # Explicit, non-negotiable guidance when the request is a
        # follow-up on an existing project.
        edit_instructions = ""

        if edit_mode:

            edit_instructions = f"""

====================
EDIT MODE - EXISTING PROJECT
====================

This is a FOLLOW-UP change to an existing, working project that
already lives in the workspace. The project is:
  id: {state.metadata.get("project_id")}

You MUST plan a modification, not a rebuild:

- Set "workspace_action" to "modify_project".
- Set "requires_existing_code" to true.
- Set "requires_repository_scan" to true.
- Plan only the phases and tasks needed for THIS change.
- Do NOT plan scaffolding, package manifests, or entry points that
  the project already has.
- Prefer tasks that edit specific existing files over tasks that
  create whole directories of new files.
- "required_files" MUST list only the files this change touches.
  Every other existing file must stay out of every task, so it is
  left untouched and unrelated work is preserved.
- Files the request does not mention MUST be left untouched, so
  unrelated existing work is preserved.

====================
"""

        user_prompt = f"""
{edit_instructions}User Request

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
- FORBIDDEN: dynamic keys such as phase_1, phase_2, task_1, task_2
  at any level. `phases` must be a JSON array, never an object.
- Each phase must be an object with exactly: phase, name, tasks.
- `tasks` must be a JSON array inside its phase object, never an object.
- Each task must be an object with exactly: id, title, description,
  objective, agent, action, priority, complexity, estimated_duration,
  depends_on, required_context, required_files, required_tools,
  validation, expected_output, failure_recovery, success_criteria.
- Top-level fields must be exactly: request_type, summary, goal,
  overall_complexity, estimated_duration, requires_memory,
  requires_browser, requires_repository_scan, requires_existing_code,
  missing_information, assumptions, risks, phases.
- FORBIDDEN top-level keys: intent, framework, project_type,
  requires_workspace_scan.
- NEVER return a phase fragment, task fragment, explanation, Markdown,
  or alternate structure. Always return the COMPLETE ExecutionPlan
  object above with every required top-level field present.
"""

        self.logger.info(
            "Generating execution plan..."
        )

        # ---------------------------------------------
        # LLM
        # ---------------------------------------------
        _safe_print("=" * 80)
        _safe_print("PLANNER PROMPT")
        _safe_print("=" * 80)
        _safe_print(system_prompt)
        _safe_print(user_prompt)
        _safe_print("=" * 80)
        response = self.llm.planner(

            system_prompt=system_prompt,

            user_prompt=user_prompt,

            json_schema=self.plan_json_schema,

        )

        raw = response
        _safe_print("=" * 80)
        _safe_print("PLANNER PROMPT")
        _safe_print("=" * 80)
        _safe_print(system_prompt)
        _safe_print(user_prompt)
        _safe_print("=" * 80)

        # ---------------------------------------------
        # Parse JSON + Validate (one bounded schema correction)
        # ---------------------------------------------

        schema_correction = False

        try:

            plan = self._validate_plan_payload(raw)

        except Exception as first_error:

            self.logger.error(
                f"Planner output failed ExecutionPlan validation: {first_error}"
            )

            self.logger.error(raw)

            correction_system = (
                "You are LoqAI Planner. Your previous response was invalid "
                "because it was not a complete ExecutionPlan. Return the "
                "COMPLETE ExecutionPlan now, using the same schema from your "
                "system prompt. Do not return a phase, task, fragment, "
                "explanation, Markdown, or alternate structure. Every task "
                "must have an exact task ID; every depends_on entry must be "
                "an existing task ID, or []. Output JSON only."
            )

            correction_user = (
                "Validation error:\n"
                f"{first_error}\n\n"
                "Previous invalid response:\n"
                f"{raw}\n\n"
                "Return ONLY the corrected JSON object."
            )

            corrected_raw = self.llm.planner(
                system_prompt=correction_system,
                user_prompt=correction_user,
                json_schema=self.plan_json_schema,
            )

            try:

                plan = self._validate_plan_payload(
                    corrected_raw
                )

            except Exception as e:

                raise ValueError(
                    "Planner output failed ExecutionPlan/dependency "
                    "validation after one schema-correction attempt.\n"
                    f"{e}"
                )

            schema_correction = True

        llm_task_count = sum(
            len(ph.tasks)
            for ph in plan.phases
        )

        # Ensure every implementation plan begins with repository discovery
        plan = self._ensure_workspace_task(plan)

        # Deterministic safety net: ensure complete DAG for implementation requests
        plan = self._ensure_complete_implementation_dag(plan, state)

        PlannerValidator.validate(plan)
        
        self.logger.info(
            "Execution plan validated."
        )
        
        # ---------------------------------------------
        # Attach manifest to plan
        # ---------------------------------------------
        if state.project_manifest is not None:
            plan.project_manifest = state.project_manifest

        # ---------------------------------------------
        # Save
        # ---------------------------------------------
        self.save_plan(plan)
        
        # ---------------------------------------------
        # Update State
        # ---------------------------------------------
        state.execution_plan = plan
        _safe_print("=" * 60)
        _safe_print("Execution Plan")
        _safe_print(state.execution_plan)
        _safe_print("=" * 60)
        self.vector_memory.remember_execution_plan(
            json.dumps(
                state.execution_plan.model_dump(),
                indent=2,
            )
        )
        state.status = "planning_completed"
        self.update_history(state)
        state.metadata["planner"] = {
            "generated_at": datetime.now().isoformat(),
            "phase_count": len(plan.phases),
            "task_count": sum(len(p.tasks) for p in plan.phases),
            "llm_task_count": llm_task_count,
            "schema_correction": schema_correction,
        }
        state.metadata["planner"]["reflection"] = {
            "repository_used": True,
            "semantic_search": True,
            "memory_enabled": True,
        }
        self.logger.info("Planning completed.")
        
        start_time = datetime.now()
        elapsed = (datetime.now() - start_time).total_seconds()
        state.metadata["planner"]["execution_time"] = elapsed
        self.logger.info("Planner Finished")
        _safe_print(state.execution_plan)
        return state

    def _ensure_workspace_task(self, plan):
        """
        Ensure every implementation/project-modification plan
        begins with a repository discovery task.
        """
        from models.task import Task
        from models.execution_plan import Phase

        workspace_exists = any(
            task.agent.strip().lower() == "workspace"
            for phase in plan.phases
            for task in phase.tasks
        )

        if workspace_exists:
            return plan

        workspace_task = Task(
            id="task_workspace_scan",
            title="Scan existing workspace",
            description=(
                "Analyze the existing workspace, project structure, "
                "framework, language, dependencies, entry points, "
                "routes, services, database and reusable modules."
            ),
            objective=(
                "Determine the existing repository architecture before "
                "implementation begins."
            ),
            agent="Workspace",
            action="scan_repository",
            priority="High",
            complexity="Easy",
            estimated_duration="10 minutes",
            depends_on=[],
            required_context=["workspace_location"],
            required_files=[],
            required_tools=[],
            validation=(
                "Confirm repository structure, framework, language, "
                "dependencies and reusable components."
            ),
            expected_output="Repository analysis report",
            failure_recovery="Retry repository scan.",
            success_criteria=(
                "Repository structure and existing components are identified."
            ),
            status="pending",
        )

        plan.phases.insert(
            0,
            Phase(
                phase=1,
                name="Repository Discovery",
                tasks=[workspace_task],
            ),
        )

        for index, phase in enumerate(plan.phases, start=1):
            phase.phase = index

        for phase in plan.phases[1:]:
            for task in phase.tasks:
                if task.id != workspace_task.id:
                    if "task_workspace_scan" not in task.depends_on:
                        task.depends_on.append("task_workspace_scan")

        return plan

    def _ensure_complete_implementation_dag(self, plan, state=None):
        """
        Deterministic safety net for implementation requests.

        Only applies to implementation-like requests. Preserves all
        existing LLM tasks. Only appends missing required stages.
        Never duplicates. Never creates cycles (linear append).
        """
        from models.task import Task
        from models.execution_plan import Phase

        req = (getattr(plan, "request_type", "") or "").strip().lower()
        ws_action = (getattr(plan, "workspace_action", "") or "").strip().lower()
        impl_types = {
            "create_project",
            "modify_project",
            "create_module",
            "modify_module",
            "create_feature",
            "bug_fix",
        }
        if req not in impl_types and ws_action not in impl_types:
            return plan

        existing_agents = {
            task.agent.strip().lower()
            for phase in plan.phases
            for task in phase.tasks
            if task.agent and task.agent.strip()
        }
        existing_ids = {
            task.id
            for phase in plan.phases
            for task in phase.tasks
        }

        # Determine required files from the project manifest
        # instead of hardcoding ["main.py"]
        manifest = None
        if state is not None:
            manifest = getattr(state, "project_manifest", None)

        coder_files = list(manifest.files) if manifest and manifest.files else ["main.py"]

        # Also ensure the scaffold task includes framework
        # directories.
        scaffold_dirs = list(manifest.directories) if manifest and manifest.directories else []

        # ---------------------------------------------
        # Edit mode: never force the whole manifest.
        #
        # On a follow-up the LLM plan names the files the change
        # touches. Forcing `manifest.files` here would make the
        # Coder rewrite every file in the project, wiping unrelated
        # work. So when the plan already carries file-level tasks,
        # nothing is synthesized and no file list is imposed.
        # ---------------------------------------------

        if state is not None and (
            state.metadata or {}
        ).get("edit_mode"):

            planned_files = [
                task.required_files
                for phase in plan.phases
                for task in phase.tasks
                if getattr(task, "required_files", None)
            ]

            if planned_files:
                return plan

            coder_files = []

        specs = [
            (
                "Coder",
                "task_coder_build",
                "Implement application code",
                "Implement the application source code for the requested project.",
                "Produce working source files for the requested application.",
                "implement",
                coder_files,
            ),
            (
                "Validator",
                "task_validator_check",
                "Validate implementation against requirements",
                "Verify the implementation satisfies the user requirements.",
                "Validation report confirming requirements coverage.",
                "validate",
                [],
            ),
            (
                "Tester",
                "task_tester_run",
                "Run automated tests",
                "Execute tests to verify the implementation works correctly.",
                "Test report with passing results.",
                "test",
                [],
            ),
            (
                "Executor",
                "task_executor_run",
                "Run the application",
                "Execute the application to verify it starts and responds correctly.",
                "Successful local execution.",
                "execute",
                [],
            ),
            (
                "Reviewer",
                "task_reviewer_check",
                "Review implementation",
                "Review the final implementation for quality and completeness.",
                "Approved review report.",
                "review",
                [],
            ),
        ]

        missing = [s for s in specs if s[0].strip().lower() not in existing_agents]
        if missing:
            # Chain after the last existing task to preserve order and avoid cycles.
            last_id = None
            for phase in plan.phases:
                for task in phase.tasks:
                    last_id = task.id

            new_tasks = []
            prev_id = last_id
            for agent, base_id, title, desc, objective, action, req_files in missing:
                tid = base_id
                suffix = 2
                while tid in existing_ids:
                    tid = f"{base_id}_{suffix}"
                    suffix += 1
                existing_ids.add(tid)
                deps = [prev_id] if prev_id else []
                new_tasks.append(
                    Task(
                        id=tid,
                        title=title,
                        description=desc,
                        objective=objective,
                        agent=agent,
                        action=action,
                        priority="High",
                        complexity="Medium",
                        estimated_duration="30 minutes",
                        depends_on=deps,
                        required_context=[],
                        required_files=list(req_files),
                        required_tools=[],
                        validation=f"Confirm {agent} stage completed successfully.",
                        expected_output=objective,
                        failure_recovery=f"Retry {agent} stage.",
                        success_criteria=f"{agent} stage completed.",
                        status="pending",
                    )
                )
                prev_id = tid

            next_num = max((ph.phase for ph in plan.phases), default=0) + 1
            plan.phases.append(
                Phase(
                    phase=next_num,
                    name="Implementation Completion",
                    tasks=new_tasks,
                )
            )
        # Enforce canonical implementation order regardless of LLM task
        # placement. The LLM frequently assigns the Validator agent to
        # requirements analysis BEFORE any code exists, which makes the
        # live workflow show Workspace -> Validator -> Coder. The
        # Validator agent validates generated files, so it MUST run
        # AFTER Coder. Rewrite only inter-canonical dependencies so the
        # scheduler (which respects depends_on) yields:
        # Workspace < Coder < Validator < Tester < Executor < Reviewer.
        self._enforce_canonical_implementation_order(plan)
        return plan

    def _enforce_canonical_implementation_order(self, plan):
        """Rewrite depends_on so canonical stages run in fixed order.

        Preserves non-canonical dependencies (e.g. on Workspace or custom
        tasks) and never creates cycles. Also repairs LLM Validator tasks
        that were authored as pre-implementation requirements analysis.
        """
        canonical = ["coder", "validator", "tester", "executor", "reviewer"]
        canonical_ids: set[str] = set()
        first_id: dict[str, str] = {}
        task_by_id: dict[str, object] = {}
        ordered: list[object] = []
        for phase in plan.phases:
            for task in phase.tasks:
                task_by_id[task.id] = task
                ordered.append(task)
                key = (task.agent or "").strip().lower()
                if key in canonical and key not in first_id:
                    first_id[key] = task.id
                if key in canonical:
                    canonical_ids.add(task.id)

        # Workspace anchor: first Workspace task if present.
        workspace_id = None
        for task in ordered:
            if (task.agent or "").strip().lower() == "workspace":
                workspace_id = task.id
                break

        # Repair a misplaced pre-Coder Validator that is actually
        # requirements analysis (LLM habit: agent=Validator,
        # title like "Requirements Analysis"). It must not count as the
        # post-implementation validation stage.
        if "validator" in first_id and "coder" in first_id:
            validator_task = task_by_id.get(first_id["validator"])
            coder_task = task_by_id.get(first_id["coder"])
            if validator_task is not None and coder_task is not None:
                title = (getattr(validator_task, "title", "") or "").lower()
                desc = (getattr(validator_task, "description", "") or "").lower()
                is_requirements = (
                    "requirement" in title
                    or "requirement" in desc
                    or "analysis" in title
                )
                coder_depends_on_validator = (
                    first_id["validator"]
                    in (getattr(coder_task, "depends_on", None) or [])
                )
                # Position check: validator appears before coder.
                try:
                    v_pos = next(
                        i for i, t in enumerate(ordered)
                        if t.id == first_id["validator"]
                    )
                    c_pos = next(
                        i for i, t in enumerate(ordered)
                        if t.id == first_id["coder"]
                    )
                except StopIteration:
                    v_pos, c_pos = 0, 0
                misplaced = coder_depends_on_validator or v_pos < c_pos
                if misplaced:
                    # Repurpose in place as the real validation stage so
                    # the DAG keeps a single Validator node.
                    validator_task.title = (
                        "Validate implementation against requirements"
                    )
                    validator_task.description = (
                        "Verify the implementation satisfies the user "
                        "requirements."
                    )
                    validator_task.objective = (
                        "Validation report confirming requirements coverage."
                    )

        # Enforce linear chain: Coder -> Validator -> Tester ->
        # Executor -> Reviewer, anchored after Workspace. Minimal
        # rewrite: leave already-correct edges untouched so valid
        # DAGs pass through unchanged; only repair violations.
        prev_id = workspace_id
        for key in canonical:
            tid = first_id.get(key)
            if tid is None:
                continue
            task = task_by_id.get(tid)
            if task is None:
                continue
            old_deps = list(getattr(task, "depends_on", None) or [])
            # Keep only non-canonical, non-self deps to avoid cycles.
            kept = [
                d for d in old_deps
                if d not in canonical_ids and d != tid
            ]
            if key == "coder":
                # Coder must not depend on any later canonical stage
                # (cycle / wrong-order source). Otherwise preserve.
                if any(
                    d in canonical_ids for d in old_deps
                ):
                    new_deps = ([prev_id] if prev_id else []) + [
                        d for d in kept if d != prev_id
                    ]
                elif not kept and prev_id:
                    new_deps = [prev_id]
                else:
                    new_deps = old_deps
            else:
                if prev_id and prev_id in old_deps:
                    new_deps = old_deps
                else:
                    new_deps = ([prev_id] if prev_id else []) + [
                        d for d in kept if d != prev_id
                    ]
            # Deduplicate while preserving order.
            seen: set[str] = set()
            deduped: list[str] = []
            for d in new_deps:
                if d and d not in seen:
                    seen.add(d)
                    deduped.append(d)
            task.depends_on = deduped
            prev_id = tid

        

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

        folder = (
            Path(settings.WORKSPACE)
            / "plans"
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

        # Also record in top-level workflow_history for orchestration visibility.
        # Guard against duplicates if update_history is called more than once
        # for the same event.
        if not (
            state.workflow_history
            and state.workflow_history[-1].get("agent") == self.name
            and state.workflow_history[-1].get("status") == state.status
        ):
            state.workflow_history.append(
                {
                    "agent": self.name,
                    "status": state.status,
                }
            )
    