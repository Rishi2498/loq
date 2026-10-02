from __future__ import annotations

import copy
import time
from pathlib import Path
from config.settings import settings
from agents.base_agent import BaseAgent
from models.agent_state import AgentState
from services.project_analyzer import ProjectAnalyzer
from services.context_builder import ContextBuilder
from services.syntax_validator import SyntaxValidator
from services.formatter_service import FormatterService
from services.import_resolver import ImportResolver
from services.smart_file_writer import SmartFileWriter
from utils.output_cleaner import clean_generated_content
from services.dependency_resolver import DependencyResolver
from services.framework_classifier import FrameworkClassifier
from services.scaffold_templates import get_scaffolding_files


MAX_PARSE_RETRIES = 3
MAX_VALIDATION_RETRIES = 2


def _safe_print(*args, sep=" ", end="\n"):
    """Console-safe print: never crash on cp1252/ASCII consoles."""
    text = sep.join(str(a) for a in args)
    try:
        print(text, end=end, flush=True)
    except Exception:
        try:
            print(text.encode("ascii", "replace").decode(), end=end, flush=True)
        except Exception:
            pass


# class CoderAgent(BaseAgent):
from agents.memory_aware_agent import MemoryAwareAgent

class CoderAgent(MemoryAwareAgent):
    """
    Advanced Production Coder Agent

    Workflow

    Project Analyzer

            ↓

    Context Builder

            ↓

    Prompt Builder

            ↓

    LLM

            ↓

    Parser

            ↓

    Import Resolver

            ↓

    Formatter

            ↓

    Syntax Validator

            ↓

    Dependency Resolver

            ↓

    Smart File Writer

            ↓

    Update Agent State
    """

    def __init__(
        self,
        services,
    ):
        super().__init__(
            "Coder",
            services,
        )
        self.syntax_validator = SyntaxValidator()

        self.formatter = FormatterService()

        self.import_resolver = ImportResolver()

        self.dependency_resolver = DependencyResolver()

        self.writer = SmartFileWriter()

    ####################################################################
    # LLM
    ####################################################################

    def _call_llm(
    self,
    system_prompt: str,
    user_prompt: str,
):
        """
        Uses MemoryAwareAgent's universal LLM invocation.
        Always returns a plain string.
        """

        self.logger.info("Calling Coder Model...")

        start = time.perf_counter()

        raw = self.invoke_llm(
            system_prompt,
            user_prompt,
        )

        duration = round(
            time.perf_counter() - start,
            2,
        )

        # -------------------------------------------------
        # Normalize response
        # -------------------------------------------------

        if isinstance(raw, dict):

            # Ollama response format
            if "message" in raw and isinstance(raw["message"], dict):
                raw = raw["message"].get("content", "")

            # Direct content response
            elif "content" in raw:
                raw = raw["content"]

            else:
                raw = str(raw)

        elif raw is None:
            raw = ""

        else:
            raw = str(raw)

        self.logger.info(
            f"LLM finished in {duration}s"
        )

        return raw, duration
    ####################################################################
    # Parser
    ####################################################################

    def _parse_response(
        self,
        raw: str,
    ):

        parsed = self.parser.parse(raw)

        if (

            parsed["type"] != "files"

            and "=====" in raw

        ):

            files = self.parser.extract_multiple_files(raw)

            if files:

                parsed = {

                    "type": "files",

                    "files": files,

                }

        return parsed

    ####################################################################
    # Project Analyzer
    ####################################################################

    def _analyze_project(
        self,
        state: AgentState,
    ):

        if state.project_context is not None:

            return state.project_context

        workspace = state.metadata["workspace"]

        self.logger.info(
            "Analyzing existing project..."
        )

        context = ProjectAnalyzer.analyze(
            workspace
        )

        state.project_context = context

        self.logger.info(
            f"Framework : {context.framework}"
        )

        self.logger.info(
            f"Language : {context.language}"
        )

        self.logger.info(
            f"Files : {len(context.files)}"
        )

        return context

    ####################################################################
    # Prompt Builder
    ####################################################################

    def _build_prompt(

    self,

    state,

    task,

    project_context,

    repository_context,

):
        
        
        system_prompt, user_prompt = self.build_prompt(

            state=state,

            query=task.description,

            title="Coding Task",

            content=f"""

            Task

            {task.description}

            Repository Context

            {repository_context}

            """,

            instructions="""
    Generate production-ready code.

    Reuse existing repository components.

    Do not duplicate existing classes.

    Follow the project architecture.
    """,

        )

        return system_prompt, user_prompt
    ####################################################################
    # Validation
    ####################################################################

    def _validate_code(
        self,
        code: str,
        language: str,
    ):

        report = self.syntax_validator.validate(

            code,

            language=language,

        )

        return report

    ####################################################################
    # Auto Repair
    ####################################################################

    def _repair_code(
        self,
        code: str,
        error: str,
        language: str,
    ):

        self.logger.warning(
            "Attempting automatic repair..."
        )

        system = (
            "You are a senior software engineer."
            "Repair the code."
            "Return ONLY corrected code."
        )

        prompt = f"""
Language:

{language}

Current Code:

{code}

Validation Error:

{error}

Return corrected code only.
"""

        repaired, _ = self._call_llm(

            system,

            prompt,

        )


        return repaired

    ####################################################################
    # Execution Plan Helper
    ####################################################################
    def _find_task(
    self,
    execution_plan,
    task_id,
):
        if execution_plan is None:
            return None

        for phase in execution_plan.phases:
            for task in phase.tasks:
                if task.id == task_id:
                    return task

        return None
        
    
    def execute(
    self,
    state: AgentState,
) -> AgentState:

        self.logger.info("=" * 80)
        self.logger.info("Starting Advanced Coder Agent")
        self.logger.info("=" * 80)

        self.start_reflection(state)

        # ==============================================================
        # 1. TRANSITION / TEST MODE
        # ==============================================================
        #
        # Some state-transition tests intentionally provide only:
        #
        #     state.status = "planning_completed"
        #
        # and no execution_plan.
        #
        # The Coder should not crash just because the full production
        # execution context is not present.
        #
        # ==============================================================

        if state.execution_plan is None:

            self.logger.warning(
                "Execution plan not found. "
                "Running Coder transition mode."
            )

            state.status = "coding_completed"

            state.metadata["coder_mode"] = "transition"

            state.add_workflow_step(
                "Coder",
                "coding_completed",
            )

            self.finish_reflection(
    state,
    success=True,
)

            self.update_statistics(state)
            self.append_history(state)

            return state

        # ==============================================================
        # 2. FIND CURRENT TASK
        # ==============================================================

        if state.current_task_id is None:

            self.logger.warning(
                "No current task selected."
            )

            # Try to find the first pending coder task.
            task = None

            for phase in state.execution_plan.phases:

                for candidate in phase.tasks:

                    if (
                        candidate.status == "pending"
                        and candidate.agent.lower() == "coder"
                    ):
                        task = candidate
                        state.current_task_id = candidate.id
                        break

                if task is not None:
                    break

            if task is None:

                self.logger.warning(
                    "No pending Coder task found."
                )

                state.status = "coding_completed"

                state.metadata["coder_mode"] = "no_task"

                state.add_workflow_step(
                    "Coder",
                    "coding_completed",
                )

                self.finish_reflection(
                    state,
                    success=True,
                    notes="No pending Coder task was found.",
                )

                return state

        else:

            task = self._find_task(
                state.execution_plan,
                state.current_task_id,
            )

        # ==============================================================
        # 3. TASK VALIDATION
        # ==============================================================

        if task is None:

            raise ValueError(
                f"Task '{state.current_task_id}' "
                "was not found in execution plan."
            )

        if task.agent.lower() != "coder":

            self.logger.info(
                f"Current task belongs to {task.agent}, "
                "not Coder."
            )

            return state

        self.logger.info(
            f"Current Task : {task.id}"
        )

        self.logger.info(
            f"Task Title   : {task.title}"
        )

        self.logger.info(
            f"Description  : {task.description}"
        )

        self.logger.info(
            f"Required Files: {task.required_files}"
        )

        # ==============================================================
        # 4. WORKSPACE
        # ==============================================================

        workspace = state.metadata.get(
            "workspace",
            state.workspace,
        )

        if not workspace:

            raise ValueError(
                "Coder workspace is not configured."
            )

        workspace = str(workspace)

        # ==============================================================
        # 5. ANALYZE PROJECT
        # ==============================================================

        project_context = self._analyze_project(
            state
        )

        # ==============================================================
        # 6. REPOSITORY CONTEXT
        # ==============================================================

        repository_context = self.get_repository_context(
            state,
            task.description,
        )

        # ==============================================================
        # 7. VECTOR MEMORY
        # ==============================================================

        try:

            memory = self.vector_memory.search_text(
                task.description,
                top_k=5,
            )

        except Exception as exc:

            self.logger.warning(
                f"Vector memory search failed: {exc}"
            )

            memory = ""

        repository_context += (
            "\n\nPrevious Project Memory\n"
        )

        repository_context += memory

        state.metadata[
            "coder_repository_context"
        ] = repository_context

        # ==============================================================
        # 8. GENERATE FILES
        # ==============================================================

        generated_files = {}

        validation_report = {}

        missing_dependencies = []

        write_reports = []

        required_files = task.required_files or []

        if not required_files:

            self.logger.warning(
                "Task has no required_files."
            )

            # Fall back to a single generated file.
            required_files = [
                "generated.py"
            ]

        # ==============================================================
        # 8a. GENERATE FRAMEWORK SCAFFOLDING (static, no LLM)
        # ==============================================================
        manifest = getattr(state, "project_manifest", None)
        framework = manifest.framework if manifest else "python"

        # In edit mode the project already exists, so static
        # scaffolding must never be re-written: overwriting
        # package.json or an entry point would discard the
        # dependencies and configuration an earlier task added.
        edit_mode = bool(
            (state.metadata or {}).get("edit_mode")
        )

        # Static scaffolding files that don't need LLM generation
        scaffolding_files = self._get_scaffolding_files(
            framework, workspace, state.user_request
        )

        if edit_mode:

            preserved = []

            for file_path in list(scaffolding_files):
                try:
                    exists = (
                        Path(workspace) / file_path
                    ).is_file()
                except Exception:
                    exists = False

                if exists:
                    preserved.append(file_path)
                    scaffolding_files.pop(file_path, None)

            if preserved:

                _safe_print(
                    "Edit mode: preserving existing files: "
                    + ", ".join(preserved)
                )

        for file_path, content in scaffolding_files.items():
            if file_path not in required_files:
                required_files.append(file_path)
            # Write scaffolding files directly
            write_report = self.writer.write(
                workspace,
                file_path,
                content,
            )
            write_reports.append(write_report)
            generated_files[file_path] = content
            validation_report[file_path] = {
                "syntax": True,
                "dependencies": [],
            }
            _safe_print(f"Scaffolding: {file_path}")

        # ==============================================================
        # 8b. GENERATE LLM FILES
        # ==============================================================

        for file_path in required_files:

            # Skip files already generated as scaffolding
            if file_path in generated_files:
                continue

            self.logger.info("=" * 60)
            self.logger.info(
                f"Generating file: {file_path}"
            )
            self.logger.info("=" * 60)

            # ----------------------------------------------------------
            # Generate
            # ----------------------------------------------------------

            code = self.generate_file(
                file_path,
                state,
            )

            if not code or not code.strip():

                raise RuntimeError(
                    f"LLM returned empty code for "
                    f"{file_path}"
                )

            code = str(code).strip()

            # ----------------------------------------------------------
            # Strip presentation formatting (fences, sibling sections)
            # ----------------------------------------------------------

            code = clean_generated_content(
                code,
                file_path,
                [
                    other
                    for other in required_files
                    if other != file_path
                ],
            )

            # ----------------------------------------------------------
            # Resolve imports
            # ----------------------------------------------------------

            code = self.import_resolver.resolve(
                code,
                project_context,
            )

            # ----------------------------------------------------------
            # Format
            # ----------------------------------------------------------

            code = self.formatter.format(
                code,
                language=project_context.language,
            )

            # ----------------------------------------------------------
            # Syntax validation (language-aware per file extension)
            # ----------------------------------------------------------

            file_language = FrameworkClassifier.get_file_language(file_path)
            # Fall back to project-level language if file extension is unknown
            if file_language == "unknown":
                file_language = project_context.language

            syntax_ok = False
            syntax_errors = ""

            for retry in range(
                1,
                MAX_VALIDATION_RETRIES + 1,
            ):

                syntax_ok, syntax_errors = (
                    self.syntax_validator.validate(
                        code,
                        language=file_language,
                    )
                )

                if syntax_ok:
                    break

                self.logger.warning(
                    f"{file_path} failed syntax validation "
                    f"(attempt {retry})."
                )

                self.logger.warning(
                    syntax_errors
                )

                if retry < MAX_VALIDATION_RETRIES:

                    code = self._repair_code(
                        code,
                        syntax_errors,
                        file_language,
                    )

                    code = code.strip()

            if not syntax_ok:

                raise RuntimeError(
                    f"Syntax validation failed for "
                    f"{file_path}:\n"
                    f"{syntax_errors}"
                )

            # ----------------------------------------------------------
            # Store generated file
            # ----------------------------------------------------------

            generated_files[file_path] = code

            # ----------------------------------------------------------
            # Dependency detection
            # ----------------------------------------------------------

            all_code = "\n".join(
                generated_files.values()
            )

            try:

                deps = self.dependency_resolver.find_missing(
                    all_code,
                    generated_files,
                    workspace,
                )

            except Exception as exc:

                self.logger.warning(
                    f"Dependency detection failed: {exc}"
                )

                deps = []

            missing_dependencies.extend(
                deps
            )

            # ----------------------------------------------------------
            # Write file
            # ----------------------------------------------------------

            write_report = self.writer.write(
                workspace,
                file_path,
                code,
            )

            write_reports.append(
                write_report
            )

            # ----------------------------------------------------------
            # Validation report
            # ----------------------------------------------------------

            validation_report[file_path] = {
                "syntax": True,
                "dependencies": deps,
            }

            self.logger.info(
                f"Generated successfully: {file_path}"
            )

        # ==============================================================
        # 9. REMOVE DUPLICATES
        # ==============================================================

        missing_dependencies = sorted(
            set(missing_dependencies)
        )

        # ==============================================================
        # 10. UPDATE AGENT STATE
        # ==============================================================

        state.generated_files = list(
            generated_files.keys()
        )

        state.generated_code = (
            "\n\n".join(
                generated_files.values()
            )
        )

        state.validation_report = (
            validation_report
        )

        state.dependencies = (
            missing_dependencies
        )

        state.metadata[
            "generated_file_count"
        ] = len(generated_files)

        state.metadata[
            "dependency_count"
        ] = len(missing_dependencies)

        state.metadata[
            "dependencies"
        ] = missing_dependencies

        state.metadata[
            "write_reports"
        ] = [
            vars(report)
            if hasattr(report, "__dict__")
            else report
            for report in write_reports
        ]

        state.metadata[
            "framework"
        ] = project_context.framework

        state.metadata[
            "language"
        ] = project_context.language

        state.metadata[
            "project_root"
        ] = project_context.root

        # ==============================================================
        # 11. COMPLETE
        # ==============================================================

        state.status = "coding_completed"

        state.add_workflow_step(
            "Coder",
            "coding_completed",
        )

        self.logger.info("=" * 80)
        self.logger.info(
            "Advanced Coder Agent completed successfully."
        )
        self.logger.info(
            f"Generated Files: {len(generated_files)}"
        )
        self.logger.info(
            f"Dependencies: {len(missing_dependencies)}"
        )
        self.logger.info("=" * 80)

        self.finish_reflection(
            state,
            success=True,
            notes="Coder completed successfully.",
        )

        self.update_statistics(state)
        self.append_history(state)

        state.metadata[
            "coder_statistics"
        ] = {
            "files": len(generated_files),
            "dependencies": len(missing_dependencies),
            "framework": project_context.framework,
            "language": project_context.language,
        }

        return state

    def _get_scaffolding_files(
        self,
        framework: str,
        workspace: str,
        user_request: str,
    ) -> dict[str, str]:
        """Return static scaffolding files for the framework."""
        return get_scaffolding_files(framework, user_request)

    @staticmethod
    def _existing_scaffold_files(
        workspace: str,
    ) -> str:
        """List files already scaffolded, so the LLM does not redo them."""
        if not workspace:
            return "(none)"
        try:
            base = Path(workspace)
            if not base.is_dir():
                return "(none)"
            names = sorted(
                str(p.relative_to(base)).replace("\\", "/")
                for p in base.rglob("*")
                if p.is_file()
                and "node_modules" not in p.parts
                and ".loq" not in p.parts
                and "dist" not in p.parts
            )
            return "\n".join(names) if names else "(none)"
        except Exception:
            return "(none)"

    def generate_file(
    self,
    file_path,
    state,
):

        manifest = getattr(state, "project_manifest", None)
        framework = getattr(manifest, "framework", "") or ""
        language = getattr(manifest, "language", "") or ""
        entrypoint = getattr(manifest, "entrypoint", "") or ""
        build_command = " ".join(getattr(manifest, "build_command", []) or [])

        workspace = state.metadata.get("workspace") or state.workspace or ""
        existing = self._existing_scaffold_files(workspace)

        edit_mode = bool(
            (state.metadata or {}).get("edit_mode")
        )

        # In edit mode the current content is shown to the model so it
        # makes a targeted change to the real file instead of
        # rewriting it from an empty template.
        current_content = ""

        if edit_mode:

            try:
                from services.path_safety import (
                    resolve_within,
                )

                target = resolve_within(workspace, file_path)

                if target.is_file():
                    current_content = (
                        target.read_text(encoding="utf-8")
                    )

            except Exception:
                current_content = ""

        edit_block = ""

        if edit_mode:

            edit_block = f"""

EXISTING CONTENT OF {file_path}

{current_content or "(this file does not exist yet)"}

========================

This is an EDIT to an existing project. Return the complete
updated content of {file_path}.

- Modify only what the request needs.
- Keep existing behaviour, structure, imports and naming that
  still apply.
- Do NOT drop unrelated features or configuration that are
  already present in the file above.

========================
"""

        prompt = f"""
    You are generating ONE file only.

    Project Request:

    {state.user_request}

    Current File

    {file_path}
{edit_block}
    Framework

    framework: {framework}
    language: {language}
    entrypoint: {entrypoint}
    build command: {build_command}

    Files already present in the project (do not regenerate them):

    {existing}

    Required files for this project:

    {list(getattr(manifest, "files", []) or [])}

    Plan task for this file:

    {getattr(state, "current_task_id", "")}

    Repository Context

    {state.metadata.get("coder_repository_context","")}

    Rules

    Generate ONLY this file.

    This file is the APPLICATION IMPLEMENTATION. It must implement the
    project request above: the branding, layout, components, styling
    hooks and interactive state that the request asks for. Do NOT emit a
    generic placeholder, template or "coming soon" page.

    Match the project's language and framework exactly. For a React or
    Vite project write valid JSX that imports React and the project's
    own stylesheet.

    Do NOT generate any other files.

    Do NOT explain.

    Do NOT use markdown.

    Do NOT use ```.

    Return ONLY raw source code.
    """

        return self.services.llm.generate(

            model=settings.CODER_MODEL,

            system_prompt="""
    You are a senior software engineer.

    Return ONLY valid source code.
    """,

            user_prompt=prompt,

        )