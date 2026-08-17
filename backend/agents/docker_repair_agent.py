from __future__ import annotations

import json
from pathlib import Path

from agents.memory_aware_agent import MemoryAwareAgent

from models.agent_state import AgentState

from services.vector_memory import VectorMemory
from services.syntax_validator import SyntaxValidator
from services.formatter_service import FormatterService
from services.import_resolver import ImportResolver


class DockerRepairAgent(MemoryAwareAgent):
    """
    Repairs Docker build failures automatically.

    Workflow

    Docker Build
          ↓
    Runtime Logs
          ↓
    Repository Context
          ↓
    Previous Memory
          ↓
    LLM
          ↓
    JSON
          ↓
    Validation
          ↓
    Write Files
    """

    def __init__(self, services):

        super().__init__(
            "DockerRepair",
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
        self.logger.info("Starting DockerRepairAgent")
        self.logger.info("=" * 80)

        workspace = Path(
            state.metadata["workspace"]
        )

        ###############################################################
        # Vector Memory
        ###############################################################

        if self.vector_memory is None:

            self.vector_memory = VectorMemory(
                workspace
            )

        ###############################################################
        # Docker Report
        ###############################################################

        docker_report = getattr(

            state,

            "docker_report",

            None,

        )

        if docker_report is None:

            raise RuntimeError(

                "Docker report not found."

            )

        ###############################################################
        # Reviewer
        ###############################################################

        review = getattr(

            state,

            "review_report",

            {},

        )
                ###############################################################
        # Read Generated Files
        ###############################################################

        generated = []

        for path in state.generated_files:

            code = self.files.read_file(path)

            generated.append(

                f"""
===== {path} =====

{code}
"""

            )

        source_code = "\n".join(

            generated

        )

        ###############################################################
        # Repository Context
        ###############################################################

        repository_context = self.get_repository_context(

            state,

            "Repair Docker build failure.",

        )

        ###############################################################
        # Previous Memory
        ###############################################################

        memory = self.vector_memory.search_text(

            "docker repair",

            top_k=5,

        )

        if memory:

            repository_context += "\n\n"

            repository_context += "Previous Repairs\n\n"

            repository_context += "\n".join(

                memory

            )
                ###############################################################
        # Docker Logs
        ###############################################################

        docker_logs = f"""

Exit Code

{docker_report.exit_code}

STDOUT

{docker_report.stdout}

STDERR

{docker_report.stderr}

"""

        ###############################################################
        # Build Prompt
        ###############################################################

        system_prompt, user_prompt = self.build_prompt(

            state=state,

            query="Repair Docker project",

            title="Docker Failure",

            content=f"""

Repository

{repository_context}

Docker Logs

{docker_logs}

Reviewer

{json.dumps(review, indent=2)}

Generated Files

{source_code}

""",

            instructions="""
Only repair Docker related files.

Never rewrite the project.

Modify only affected files.

Return ONLY JSON.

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
                ###############################################################
        # LLM
        ###############################################################

        raw = self.invoke_llm(

            system_prompt,

            user_prompt,

        )

        ###############################################################
        # Parse JSON
        ###############################################################

        try:

            repair = self.parser.extract_json(

                raw

            )

        except Exception as e:

            raise RuntimeError(

                f"Invalid DockerRepair JSON\n{e}"

            )

        ###############################################################
        # Validate
        ###############################################################

        if "files" not in repair:

            raise RuntimeError(

                "Missing files."

            )

        if not isinstance(

            repair["files"],

            list,

        ):

            raise RuntimeError(

                "files must be list."

            )

        fixed_files = repair["files"]
                ####################################################################
        # Nothing To Fix
        ####################################################################

        if len(fixed_files) == 0:

            self.logger.info(
                "No Docker fixes required."
            )

            state.status = "docker_fix_completed"

            state.metadata["docker_fix_count"] = 0

            self.finish_reflection(
                state,
                success=True,
            )

            self.update_statistics(state)

            self.append_history(state)

            return state

        ####################################################################
        # Apply Docker Fixes
        ####################################################################

        updated_files = []

        validation_report = {}

        for file in fixed_files:

            path = file.get(
                "path",
                "",
            ).strip()

            code = file.get(
                "content",
                "",
            ).strip()

            if not path:

                continue

            self.logger.info(
                f"Updating {path}"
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
            # Validate
            ############################################################

            ok, errors = self.validator.validate(

                code,

                language=state.project_context.language,

            )

            if not ok:

                raise RuntimeError(

                    f"""

Docker repair produced invalid code.

File

{path}

Errors

{errors}

"""

                )
                        ############################################################
            # Write File
            ############################################################

            absolute = workspace / path

            absolute.parent.mkdir(

                parents=True,

                exist_ok=True,

            )

            absolute.write_text(

                code,

                encoding="utf-8",

            )

            updated_files.append(path)

            validation_report[path] = {

                "syntax": True,

                "docker": True,

            }

            ############################################################
            # Save Memory
            ############################################################

            try:

                self.vector_memory.remember(

                    f"""

Docker Repair

File

{path}

Docker Error

{docker_report.stderr}

"""

                )

            except Exception:

                pass
                    ####################################################################
        # Update State
        ####################################################################

        state.generated_files = list(

            sorted(

                set(

                    state.generated_files +

                    updated_files

                )

            )

        )

        state.validation_report = validation_report

        state.metadata["docker_fix_summary"] = {

            "fixed_files": updated_files,

            "count": len(updated_files),

            "exit_code": docker_report.exit_code,

        }

        state.metadata["docker_statistics"] = {

            "updated_files": len(updated_files),

            "validated": len(validation_report),

        }

        state.status = "docker_fix_completed"
                ####################################################################
        # Logging
        ####################################################################

        self.logger.info("=" * 80)

        self.logger.info(
            "Docker Repair Summary"
        )

        self.logger.info("=" * 80)

        self.logger.info(

            f"Files Updated : {len(updated_files)}"

        )

        for path in updated_files:

            self.logger.info(

                f"✓ {path}"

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