from __future__ import annotations

import hashlib
import json
from pathlib import Path

from agents.memory_aware_agent import MemoryAwareAgent
from models.agent_state import AgentState

from services.syntax_validator import SyntaxValidator
from services.formatter_service import FormatterService
from services.import_resolver import ImportResolver
from services.smart_file_writer import SmartFileWriter
from services.dependency_resolver import DependencyResolver


class FixerAgent(MemoryAwareAgent):
    """
    LoqAI Fixer Agent.

    Responsibilities
    -----------------
    1. Read reviewer diagnosis.
    2. Read execution/runtime information.
    3. Read affected files.
    4. Ask the coding model for a targeted fix.
    5. Parse the returned JSON.
    6. Validate the fixed source.
    7. Write only approved files.
    8. Record fix information in AgentState.
    9. Request re-execution.

    Workflow

        Executor
           ↓
        Reviewer
           ↓
        Fixer
           ↓
        Executor
           ↓
        Reviewer
           ↓
        Success / Fixer
    """

    def __init__(self, services):

        super().__init__(
            "Fixer",
            services,
        )

        # ---------------------------------------------------------
        # Local services
        # ---------------------------------------------------------

        self.syntax_validator = SyntaxValidator()

        self.formatter = FormatterService()

        self.import_resolver = ImportResolver()

        self.writer = SmartFileWriter()

        self.dependency_resolver = DependencyResolver()

    # =============================================================
    # RESPONSE NORMALIZATION
    # =============================================================

    def _normalize_llm_response(self, response) -> str:
        """
        Normalize Ollama / service responses to plain text.
        """

        if response is None:
            return ""

        if isinstance(response, dict):

            if (
                "message" in response
                and isinstance(
                    response["message"],
                    dict,
                )
            ):
                return str(
                    response["message"].get(
                        "content",
                        "",
                    )
                )

            if "content" in response:
                return str(
                    response["content"]
                )

            return json.dumps(
                response,
                ensure_ascii=False,
            )

        if hasattr(response, "message"):

            message = response.message

            if hasattr(message, "content"):
                return str(
                    message.content
                )

        if hasattr(response, "content"):
            return str(
                response.content
            )

        return str(response)

    # =============================================================
    # TRANSITION MODE
    # =============================================================

    def _transition_mode(
        self,
        state: AgentState,
    ) -> AgentState:
        """
        Lightweight mode used when the Fixer is tested with
        review_context but without a real execution report.

        This prevents state-transition tests from requiring the
        entire production executor pipeline.
        """

        self.logger.warning(
            "Execution report not found. "
            "Running Fixer transition mode."
        )

        state.status = "fixing_completed"

        state.metadata[
            "fixer_mode"
        ] = "transition_unverified"

        state.metadata[
            "needs_reexecution"
        ] = True

        state.metadata[
            "review_required"
        ] = True

        state.add_error(
            "Fixer ran without an execution report; "
            "the fix could not be verified.",
            stage="fix",
        )

        state.add_workflow_step(
            "Fixer",
            "fixing_completed",
        )

        self.finish_reflection(
            state,
            success=False,
        )

        self.update_statistics(state)

        self.append_history(state)

        return state

    # =============================================================
    # READ FILE
    # =============================================================

    def _read_file(
        self,
        workspace: str,
        file_path: str,
    ) -> str:
        """
        Read a project file safely.
        """

        path = Path(file_path)

        if not path.is_absolute():
            path = Path(workspace) / path

        if not path.exists():

            raise FileNotFoundError(
                f"Fixer could not find file: {path}"
            )

        return path.read_text(
            encoding="utf-8"
        )

    # =============================================================
    # FIND ACTUAL FILE
    # =============================================================

    def _resolve_file_path(
        self,
        workspace: str,
        requested_path: str,
        generated_files: list[str],
    ) -> str:
        """
        Resolve a reviewer filename against generated files.
        """

        requested = Path(
            requested_path
        )

        # Exact generated path
        for generated in generated_files:

            generated_path = Path(
                generated
            )

            if str(generated_path) == str(
                requested
            ):
                return str(
                    generated_path
                )

        # Filename-only match
        for generated in generated_files:

            if (
                Path(generated).name
                == requested.name
            ):
                return str(
                    Path(generated)
                )

        # Otherwise use requested path
        return str(requested)

    # =============================================================
    # CHECK REVIEWER FILE
    # =============================================================

    def _is_allowed_file(
        self,
        actual_path: str,
        reviewer_files: list[str],
    ) -> bool:
        """
        Never allow Fixer to modify unrelated files.
        """

        if not reviewer_files:
            return True

        actual_name = Path(
            actual_path
        ).name

        for reviewer_file in reviewer_files:

            if (
                Path(reviewer_file).name
                == actual_name
            ):
                return True

        return False

    # =============================================================
    # EXECUTION CONTEXT
    # =============================================================

    def _execution_value(
        self,
        execution,
        name: str,
    ) -> str:
        """
        Safely extract execution-report fields.

        Supports both Pydantic models and dictionaries.
        """

        if execution is None:
            return ""

        if isinstance(execution, dict):

            value = execution.get(
                name,
                "",
            )

        else:

            value = getattr(
                execution,
                name,
                "",
            )

        if value is None:
            return ""

        return str(value)

    # =============================================================
    # BUILD PROMPT
    # =============================================================

    def _build_prompts(
        self,
        state: AgentState,
        review: dict,
        execution,
        repository_context: str,
        source_code: str,
    ):
        """
        Build the Fixer system/user prompts.
        """

        runtime_stdout = (
            state.runtime_stdout or ""
        )

        runtime_stderr = (
            state.runtime_stderr or ""
        )

        traceback_text = (
            self._execution_value(
                execution,
                "stderr",
            )
        )

        test_stdout = (
            state.test_stdout or ""
        )

        test_stderr = (
            state.test_stderr or ""
        )

        dependencies = "\n".join(
            state.dependencies or []
        )

        system_prompt = """
You are LoqAI Fixer Agent.

You repair existing software.

Rules:

1. Fix the root cause identified by the Reviewer.
2. Do not redesign the application.
3. Do not rewrite unrelated code.
4. Modify ONLY affected files.
5. Preserve existing APIs.
6. Preserve architecture.
7. Preserve imports unless they are part of the fix.
8. Return ONLY valid JSON.
9. Do not use Markdown.
10. Do not use code fences.
11. Do not explain your answer.

Required JSON schema:

{
    "files": [
        {
            "path": "relative/path/to/file",
            "content": "complete corrected source code"
        }
    ]
}
"""

        user_prompt = f"""
USER REQUEST
------------
{state.user_request}

REPOSITORY CONTEXT
------------------
{repository_context}

EXECUTION PLAN
--------------
{state.execution_plan}

REVIEWER DIAGNOSIS
------------------
Root Cause:
{review.get("root_cause", "")}

Fix Strategy:
{review.get("fix_strategy", "")}

Confidence:
{review.get("confidence", 0.0)}

Affected Files:
{review.get("affected_files", [])}

DEPENDENCIES
------------
{dependencies}

RUNTIME STDOUT
--------------
{runtime_stdout}

RUNTIME STDERR
--------------
{runtime_stderr}

TRACEBACK
--------
{traceback_text}

TEST STDOUT
-----------
{test_stdout}

TEST STDERR
-----------
{test_stderr}

CURRENT SOURCE
--------------
{source_code}

TASK
----
Fix ONLY the diagnosed problem.

Return the complete corrected content of ONLY the affected files.

Return ONLY JSON.
"""

        return (
            system_prompt,
            user_prompt,
        )

    # =============================================================
    # PARSE FIX RESPONSE
    # =============================================================

    def _parse_fix_response(
        self,
        raw: str,
    ) -> dict:
        """
        Parse and validate the Fixer JSON response.
        """

        if not raw.strip():

            raise RuntimeError(
                "FixAgent returned an empty response."
            )

        try:

            fix_data = (
                self.parser.extract_json(
                    raw
                )
            )

        except Exception as exc:

            raise RuntimeError(
                "FixAgent returned invalid JSON: "
                f"{exc}"
            ) from exc

        if not isinstance(
            fix_data,
            dict,
        ):

            raise RuntimeError(
                "FixAgent JSON must be an object."
            )

        # ---------------------------------------------------------
        # IMPORTANT:
        #
        # Your old code incorrectly checked:
        #
        #     if "files" not in report:
        #
        # `report` did not exist.
        #
        # The correct variable is `fix_data`.
        # ---------------------------------------------------------

        if "files" not in fix_data:

            raise RuntimeError(
                "FixAgent response missing 'files'."
            )

        if not isinstance(
            fix_data["files"],
            list,
        ):

            raise RuntimeError(
                "'files' must be a list."
            )

        for index, file_data in enumerate(
            fix_data["files"]
        ):

            if not isinstance(
                file_data,
                dict,
            ):

                raise RuntimeError(
                    f"files[{index}] must be an object."
                )

            if not file_data.get(
                "path"
            ):

                raise RuntimeError(
                    f"files[{index}] missing 'path'."
                )

            if (
                "content"
                not in file_data
            ):

                raise RuntimeError(
                    f"files[{index}] missing 'content'."
                )

        return fix_data

    # =============================================================
    # VALIDATE AND WRITE FILE
    # =============================================================

    def _apply_file_fix(
        self,
        state: AgentState,
        actual_path: str,
        new_code: str,
    ):
        """
        Format, resolve imports, validate and write one file.
        """

        project_context = (
            state.project_context
        )

        if project_context is None:

            raise RuntimeError(
                "Project context not available."
            )

        language = (
            project_context.language
        )

        # ---------------------------------------------------------
        # Format
        # ---------------------------------------------------------

        new_code = self.formatter.format(
            new_code,
            language=language,
        )

        # ---------------------------------------------------------
        # Resolve imports
        # ---------------------------------------------------------

        new_code = (
            self.import_resolver.resolve(
                new_code,
                project_context,
            )
        )

        # ---------------------------------------------------------
        # Syntax validation
        # ---------------------------------------------------------

        syntax_ok, syntax_error = (
            self.syntax_validator.validate(
                new_code,
                language=language,
            )
        )

        if not syntax_ok:

            raise RuntimeError(
                "Syntax validation failed\n"
                f"File: {actual_path}\n"
                f"{syntax_error}"
            )

        # ---------------------------------------------------------
        # Write
        # ---------------------------------------------------------

        workspace = state.metadata.get(
            "workspace",
            state.workspace,
        )

        if not workspace:

            raise RuntimeError(
                "Fixer workspace is not configured."
            )

        write_report = self.writer.write(
            workspace,
            actual_path,
            new_code,
        )

        # Did this repair actually change anything?
        #
        # A repair that rewrites a file with identical content is not
        # progress. The historical run performed five such repairs:
        # each reported success, incremented `fix_attempts`, and
        # produced a byte-identical file, so nothing could ever
        # resolve. Comparing the content actually written against the
        # content that was already there makes that measurable.
        try:
            existing = Path(workspace) / actual_path
            before = (
                existing.read_text(encoding="utf-8")
                if existing.exists()
                else ""
            )
        except Exception:
            before = None

        if isinstance(write_report, dict):
            write_report["changed"] = (
                before is None or before != new_code
            )

        return (
            new_code,
            write_report,
        )

    # =============================================================
    # MAIN EXECUTE
    # =============================================================

    def execute(
        self,
        state: AgentState,
    ) -> AgentState:

        self.start_reflection(state)

        self.logger.info("=" * 80)
        self.logger.info(
            "Fixer Agent Started"
        )
        self.logger.info("=" * 80)

        # =========================================================
        # 1. REVIEW REPORT
        # =========================================================

        if state.review_report is None:

            state.review_report = {}

        review = state.review_report

        # =========================================================
        # 2. TRANSITION MODE
        # =========================================================

        if state.execution_report is None:

            return self._transition_mode(
                state
            )

        execution = (
            state.execution_report
        )

        # =========================================================
        # 3. PROJECT CONTEXT
        # =========================================================

        if state.project_context is None:

            self.logger.warning(
                "Project context missing."
            )

            state.metadata[
                "fixer_context_warning"
            ] = (
                "Project context was unavailable."
            )

        # =========================================================
        # 4. REPOSITORY CONTEXT
        # =========================================================

        try:

            repository_context = (
                self.get_repository_context(
                    state,
                    "Fix runtime failures",
                )
            )

        except Exception as exc:

            self.logger.warning(
                f"Repository context failed: {exc}"
            )

            repository_context = ""

        # =========================================================
        # 5. VECTOR MEMORY
        # =========================================================

        try:

            memory = (
                self.vector_memory.search_text(
                    "Fix runtime and review issues.",
                    top_k=5,
                )
            )

        except Exception as exc:

            self.logger.warning(
                f"Vector memory failed: {exc}"
            )

            memory = ""

        repository_context += (
            "\n\nPrevious Project Knowledge\n"
        )

        repository_context += memory

        state.metadata[
            "fix_repository_context"
        ] = repository_context

        # =========================================================
        # 6. AFFECTED FILES
        # =========================================================

        affected_files = review.get(
            "affected_files",
            [],
        )

        if not affected_files:

            affected_files = (
                state.generated_files
                or []
            )

        if not affected_files:

            raise RuntimeError(
                "Fixer has no affected files to repair."
            )

        # =========================================================
        # 7. WORKSPACE
        # =========================================================

        workspace = state.metadata.get(
            "workspace",
            state.workspace,
        )

        if not workspace:

            raise RuntimeError(
                "Fixer workspace is not configured."
            )

        workspace = str(
            workspace
        )

        # =========================================================
        # 8. READ SOURCE
        # =========================================================

        project_files = {}

        combined_source = []

        for file_path in affected_files:

            actual_path = (
                self._resolve_file_path(
                    workspace,
                    file_path,
                    state.generated_files or [],
                )
            )

            self.logger.info(
                f"Reading affected file: "
                f"{actual_path}"
            )

            code = self._read_file(
                workspace,
                actual_path,
            )

            project_files[
                actual_path
            ] = code

            combined_source.append(
                "\n".join(
                    [
                        "=" * 60,
                        "FILE",
                        actual_path,
                        "=" * 60,
                        code,
                    ]
                )
            )

        source_code = "\n\n".join(
            combined_source
        )

        # =========================================================
        # 9. BUILD PROMPT
        # =========================================================

        system_prompt, user_prompt = (
            self._build_prompts(
                state=state,
                review=review,
                execution=execution,
                repository_context=repository_context,
                source_code=source_code,
            )
        )

        # =========================================================
        # 10. CALL LLM
        # =========================================================

        self.logger.info(
            "Generating fixes..."
        )

        response = self.invoke_llm(
            system_prompt,
            user_prompt,
        )

        raw = (
            self._normalize_llm_response(
                response
            )
        )

        self.logger.info(
            f"Fixer response length: "
            f"{len(raw)} characters"
        )

        # =========================================================
        # 11. PARSE
        # =========================================================

        fix_data = (
            self._parse_fix_response(
                raw
            )
        )

        self.logger.info(
            f"Received "
            f"{len(fix_data['files'])} "
            f"patched file(s)."
        )

        # =========================================================
        # 12. APPLY FIXES
        # =========================================================

        fixed_files = []

        skipped_files = []

        fixed_source = []

        changed_files = []

        reviewer_files = review.get(
            "affected_files",
            [],
        )

        generated_files = (
            state.generated_files
            or []
        )

        for file_data in (
            fix_data["files"]
        ):

            filename = str(
                file_data["path"]
            ).strip()

            new_code = str(
                file_data["content"]
            )

            if not filename:

                continue

            actual_path = (
                self._resolve_file_path(
                    workspace,
                    filename,
                    generated_files,
                )
            )

            # -----------------------------------------------------
            # Safety check
            # -----------------------------------------------------

            if not self._is_allowed_file(
                actual_path,
                reviewer_files,
            ):

                self.logger.warning(
                    "Skipping unrelated file: "
                    f"{actual_path}"
                )

                skipped_files.append(
                    actual_path
                )

                continue

            # -----------------------------------------------------
            # Apply
            # -----------------------------------------------------

            self.logger.info(
                f"Applying fix: "
                f"{actual_path}"
            )

            fixed_code, write_report = (
                self._apply_file_fix(
                    state,
                    actual_path,
                    new_code,
                )
            )

            fixed_files.append(
                actual_path
            )

            if not (
                isinstance(write_report, dict)
                and write_report.get("changed") is False
            ):
                changed_files.append(
                    actual_path
                )

            fixed_source.append(
                fixed_code
            )

        # =========================================================
        # 13. DEPENDENCY CHECK
        # =========================================================

        combined_fixed_code = (
            "\n".join(
                fixed_source
            )
        )

        try:

            dependency_report = (
                self.dependency_resolver.find_missing(
                    combined_fixed_code,
                    {
                        path: source
                        for path, source
                        in zip(
                            fixed_files,
                            fixed_source,
                        )
                    },
                    workspace,
                )
            )

        except Exception as exc:

            self.logger.warning(
                f"Dependency analysis failed: "
                f"{exc}"
            )

            dependency_report = []

        # =========================================================
        # 14. REMEMBER FIX
        # =========================================================

        try:

            self.vector_memory.remember_fix(
                json.dumps(
                    {
                        "files": fixed_files,
                        "review": review,
                        "dependency_report":
                            dependency_report,
                    },
                    indent=2,
                    default=str,
                )
            )

        except Exception as exc:

            self.logger.warning(
                f"Unable to save fix memory: "
                f"{exc}"
            )

        # =========================================================
        # 15. UPDATE STATE
        # =========================================================

        state.fixed_files = fixed_files

        state.generated_code = (
            "\n\n".join(
                fixed_source
            )
        )

        state.metadata[
            "fix_report"
        ] = fix_data

        state.metadata[
            "fix_root_cause"
        ] = review.get(
            "root_cause",
            "",
        )

        state.metadata[
            "fix_strategy"
        ] = review.get(
            "fix_strategy",
            "",
        )

        state.metadata[
            "fixed_files"
        ] = fixed_files

        state.metadata[
            "skipped_files"
        ] = skipped_files

        state.metadata[
            "dependency_report"
        ] = dependency_report

        state.metadata[
            "runtime_error"
        ] = self._execution_value(
            execution,
            "stderr",
        )

        state.metadata[
            "traceback"
        ] = self._execution_value(
            execution,
            "stderr",
        )

        # =========================================================
        # 16. STATISTICS
        # =========================================================

        state.metadata[
            "fix_statistics"
        ] = {
            "requested_files": len(
                reviewer_files
            ),
            "fixed_files": len(
                fixed_files
            ),
            "skipped_files": len(
                skipped_files
            ),
            "dependency_issues": len(
                dependency_report
            ),
            "confidence": review.get(
                "confidence",
                0.0,
            ),
        }

        # =========================================================
        # 17. WORKFLOW FLAGS
        # =========================================================

        state.fix_attempts += 1

        state.metadata[
            "fix_attempt"
        ] = state.fix_attempts

        state.metadata[
            "needs_reexecution"
        ] = True

        state.metadata[
            "review_required"
        ] = True

        # =========================================================
        # 18. PROGRESS ACCOUNTING
        # =========================================================

        # `repair_changed` is the fact the controller uses to stop a
        # loop that cannot converge. A repair that rewrote files but
        # changed no content, or that is byte-identical to the
        # previous attempt, will never fix anything: repeating it just
        # burns the attempt budget and ends on an unreviewed state.
        state.metadata[
            "repair_changed"
        ] = bool(changed_files)

        state.metadata[
            "repair_changed_files"
        ] = list(changed_files)

        fingerprint = hashlib.sha256(
            "\n".join(
                f"{path}:{content}"
                for path, content in zip(
                    fixed_files,
                    fixed_source,
                )
            ).encode("utf-8")
        ).hexdigest()

        previous_fingerprint = state.metadata.get(
            "repair_fingerprint"
        )

        state.metadata[
            "repair_fingerprint"
        ] = fingerprint

        state.metadata[
            "repair_repeated"
        ] = bool(
            fingerprint
            and fingerprint == previous_fingerprint
        )

        # Validation and test results describe the files that existed
        # when they ran. A repair that changed the files invalidates
        # them, so they are marked stale instead of being reported as
        # a passing validation of code that no longer exists.
        if changed_files:

            state.metadata[
                "validation_stale"
            ] = True

            state.metadata[
                "tests_stale"
            ] = True

        self.logger.info(
            "Repair progress: "
            f"changed={bool(changed_files)} "
            f"changed_files={changed_files} "
            f"repeated={state.metadata['repair_repeated']}"
        )

        # =========================================================
        # 19. STATUS
        # =========================================================

        state.status = (
            "fixing_completed"
        )

        state.add_workflow_step(
            "Fixer",
            "fixing_completed",
        )

        # =========================================================
        # 19. LOGGING
        # =========================================================

        self.logger.info("=" * 80)
        self.logger.info(
            "Fix Summary"
        )
        self.logger.info("=" * 80)

        self.logger.info(
            "Root Cause: "
            f"{review.get('root_cause', 'Unknown')}"
        )

        self.logger.info(
            f"Files Fixed: "
            f"{len(fixed_files)}"
        )

        self.logger.info(
            f"Files Skipped: "
            f"{len(skipped_files)}"
        )

        self.logger.info(
            f"Dependency Issues: "
            f"{len(dependency_report)}"
        )

        self.logger.info("=" * 80)

        # =========================================================
        # 20. REFLECTION
        # =========================================================

        self.finish_reflection(
            state,
            success=True,
            notes=(
                "Fixer repaired affected files "
                "and requested re-execution."
            ),
        )

        self.update_statistics(
            state
        )

        self.append_history(
            state
        )

        return state