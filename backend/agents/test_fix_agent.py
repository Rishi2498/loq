from __future__ import annotations

import json
from pathlib import Path

from agents.memory_aware_agent import MemoryAwareAgent

from models.agent_state import AgentState

from services.vector_memory import VectorMemory
from services.syntax_validator import SyntaxValidator
from services.formatter_service import FormatterService
from services.import_resolver import ImportResolver


class TestFixAgent(MemoryAwareAgent):
    """
    Automatically repairs runtime failures after execution.

    Workflow

    Runtime Report
            ↓
    Reviewer Diagnosis
            ↓
    Repository Context
            ↓
    Previous Memory
            ↓
    Build Prompt
            ↓
    LLM
            ↓
    Parse JSON
            ↓
    Validate
            ↓
    (Part 2 continues with writing files)
    """

    def __init__(self, services):

        super().__init__(
            "TestFix",
            services,
        )

        self.validator = SyntaxValidator()

        self.formatter = FormatterService()

        self.imports = ImportResolver()

        self.vector_memory = None

    ####################################################################
    # Execute
    ####################################################################

    def execute(
        self,
        state: AgentState,
    ) -> AgentState:

        self.start_reflection(state)

        self.logger.info("=" * 80)
        self.logger.info("Starting TestFix Agent")
        self.logger.info("=" * 80)

        ####################################################################
        # Workspace
        ####################################################################

        workspace = Path(
            state.metadata["workspace"]
        )

        ####################################################################
        # Vector Memory
        ####################################################################

        if self.vector_memory is None:

            self.vector_memory = VectorMemory(
                workspace
            )

        ####################################################################
        # Runtime Report
        ####################################################################

        execution = getattr(
            state,
            "execution_report",
            None,
        )

        if execution is None:

            raise RuntimeError(
                "Execution report not available."
            )

        ####################################################################
        # Reviewer Diagnosis
        ####################################################################

        diagnosis = getattr(
            state,
            "review_report",
            {},
        )

        ####################################################################
        # Read Generated Files
        ####################################################################

        generated_files = []

        for path in state.generated_files:

            code = self.files.read_file(path)

            generated_files.append(

                f"""
===== {path} =====

{code}
"""

            )

        source_code = "\n".join(
            generated_files
        )

        ####################################################################
        # Repository Context
        ####################################################################

        repository_context = self.get_repository_context(

            state,

            "Repair runtime failures.",

        )

        ####################################################################
        # Previous Memory
        ####################################################################

        memory = self.vector_memory.search(

            "runtime repair",

            top_k=5,

        )

        if memory:

            repository_context += (
                "\n\nPrevious Knowledge\n"
            )

            repository_context += "\n".join(memory)

        ####################################################################
        # Runtime Context
        ####################################################################

        runtime_context = f"""

Exit Code

{execution.exit_code}

STDOUT

{execution.stdout}

STDERR

{execution.stderr}

"""

        ####################################################################
        # Build Prompt
        ####################################################################

        system_prompt, user_prompt = self.build_prompt(

            state=state,

            query="Repair runtime failure",

            title="Runtime Failure",

            content=f"""

Repository Context

{repository_context}

Reviewer Diagnosis

{json.dumps(diagnosis, indent=2)}

Runtime Report

{runtime_context}

Generated Files

{source_code}

""",

            instructions="""
Only modify files listed in
affected_files.

Never rewrite unrelated files.

Fix only the runtime issue.

Return ONLY JSON.

Schema:

{
    "files":[
        {
            "path":"",
            "content":""
        }
    ]
}
""",

        )

        ####################################################################
        # Call LLM
        ####################################################################

        raw = self.invoke_llm(

            system_prompt,

            user_prompt,

        )

        self.logger.info(
            "Runtime repair generated."
        )

        ####################################################################
        # Parse JSON
        ####################################################################

        try:

            repair = self.parser.extract_json(
                raw
            )

        except Exception as e:

            raise RuntimeError(

                f"Invalid TestFix JSON\n{e}"

            )

        ####################################################################
        # Validate JSON
        ####################################################################

        if "files" not in repair:

            raise RuntimeError(
                "Missing 'files' key."
            )

        if not isinstance(
            repair["files"],
            list,
        ):

            raise RuntimeError(
                "'files' must be a list."
            )

        ####################################################################
        # Store for Part 2
        ####################################################################

        fixed_files = repair["files"]
        ####################################################################
        # No Fixes
        ####################################################################

        if len(fixed_files) == 0:

            self.logger.info(
                "No runtime fixes required."
            )

            state.status = "test_fix_completed"

            state.metadata["runtime_fix_count"] = 0

            self.finish_reflection(
                state,
                success=True,
            )

            self.update_statistics(state)

            self.append_history(state)

            return state

        ####################################################################
        # Apply Runtime Fixes
        ####################################################################

        updated_files = []

        validation_report = {}

        for file in fixed_files:

            path = file.get("path", "").strip()

            code = file.get("content", "").strip()

            if not path:

                self.logger.warning(
                    "Skipping unnamed file."
                )

                continue

            self.logger.info(
                f"Repairing {path}"
            )

            ############################################################
            # Resolve Imports
            ############################################################

            code = self.imports.resolve(

                code,

                state.project_context,

            )

            ############################################################
            # Format
            ############################################################

            code = self.formatter.format(

                code,

                language=state.project_context.language,

            )

            ############################################################
            # Syntax Validation
            ############################################################

            ok, errors = self.validator.validate(

                code,

                language=state.project_context.language,

            )

            if not ok:

                raise RuntimeError(

                    f"""

Syntax validation failed.

File

{path}

Errors

{errors}

"""

                )

            ############################################################
            # Write File
            ############################################################

            absolute_path = workspace / path

            absolute_path.parent.mkdir(

                parents=True,

                exist_ok=True,

            )

            absolute_path.write_text(

                code,

                encoding="utf-8",

            )

            updated_files.append(path)

            validation_report[path] = {

                "syntax": True,

                "imports": True,

            }

            ############################################################
            # Save Into Memory
            ############################################################

            try:

                self.vector_memory.add(

                    f"""

Runtime Repair

File

{path}

Reason

{diagnosis.get('root_cause','')}

Strategy

{diagnosis.get('fix_strategy','')}

"""

                )

            except Exception:

                pass

        ####################################################################
        # Update Generated Files
        ####################################################################

        state.generated_files = list(

            sorted(

                set(

                    state.generated_files +

                    updated_files

                )

            )

        )

        ####################################################################
        # Save Validation
        ####################################################################

        state.validation_report = validation_report

        ####################################################################
        # Metadata
        ####################################################################

        state.metadata["runtime_fix_summary"] = {

            "fixed_files": updated_files,

            "count": len(updated_files),

            "root_cause": diagnosis.get(

                "root_cause",

                "",

            ),

            "strategy": diagnosis.get(

                "fix_strategy",

                "",

            ),

            "confidence": diagnosis.get(

                "confidence",

                0,

            ),

        }

        state.metadata["runtime_fix_statistics"] = {

            "fixed_files": len(updated_files),

            "validated_files": len(validation_report),

            "workspace": str(workspace),

        }

        ####################################################################
        # Status
        ####################################################################

        state.status = "test_fix_completed"

        ####################################################################
        # Logging
        ####################################################################

        self.logger.info("=" * 80)

        self.logger.info("Runtime Repair Summary")

        self.logger.info("=" * 80)

        self.logger.info(

            f"Files Fixed : {len(updated_files)}"

        )

        for path in updated_files:

            self.logger.info(

                f"  ✓ {path}"

            )

        self.logger.info("=" * 80)

        ####################################################################
        # Reflection
        ####################################################################

        self.finish_reflection(

            state,

            success=True,

        )

        ####################################################################
        # Statistics
        ####################################################################

        self.update_statistics(state)

        self.append_history(state)

        ####################################################################
        # Return
        ####################################################################

        return state