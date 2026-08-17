from __future__ import annotations

import json
import copy 

from agents.memory_aware_agent import MemoryAwareAgent
from models.agent_state import AgentState


class ReviewerAgent(MemoryAwareAgent):
    """
    Runtime Root Cause Analysis Agent

    Responsibilities

    • Analyze runtime failures
    • Analyze traceback
    • Analyze generated files
    • Analyze dependency failures
    • Analyze test failures

    Returns

    {
        root_cause,
        affected_files,
        fix_strategy,
        confidence
    }

    Does NOT generate code.
    """

    MIN_CONFIDENCE = 0.50

    def __init__(self, services):

        super().__init__(
            "Reviewer",
            services,
        )

    # ---------------------------------------------------------

    def execute(
        self,
        state: AgentState,
    ) -> AgentState:

        self.start_reflection(state)

        self.logger.info("=" * 80)
        self.logger.info("Reviewer Agent Started")
        self.logger.info("=" * 80)

        execution = state.execution_report

        if execution is None:

            raise RuntimeError(
                "Execution report not found."
            )

        # -----------------------------------------------------
        # Runtime Context
        # -----------------------------------------------------

        runtime_stdout = state.runtime_stdout or ""

        runtime_stderr = state.runtime_stderr or ""

        test_stdout = state.test_stdout or ""

        test_stderr = state.test_stderr or ""

        generated_files = "\n".join(
            state.generated_files
        )

        dependencies = "\n".join(
            state.dependencies
        )

        repository_context = self.get_repository_context(
            state,
            "Runtime Failure Analysis",
        )
        memory = self.vector_memory.search_text(

            "Review generated source code",

            top_k=5,

        )

        repository_context += "\n\nPrevious Project Knowledge\n"

        repository_context += memory
        state.metadata[
            "review_repository_context"
        ] = repository_context

        # -----------------------------------------------------
        # Prompt
        # -----------------------------------------------------

        system_prompt = """
You are the Senior Engineering Reviewer of LoqAI.

You are NOT a code generator.

You are NOT a programmer.

You perform Root Cause Analysis.

Inputs

• Generated Files
• Runtime Output
• Runtime Errors
• Python Traceback
• Test Failures
• Dependency Errors

Determine

1 Root Cause

2 Affected Files

3 Fix Strategy

4 Confidence

Return ONLY valid JSON.

Schema

{
    "root_cause":"",
    "affected_files":[],
    "fix_strategy":"",
    "confidence":0.95
}

Never generate code.

Never explain.

Never use markdown.

Never output anything except JSON.
"""

        user_prompt = f"""
User Request

{state.user_request}

Repository

{repository_context}

Generated Files

{generated_files}

Dependencies

{dependencies}

Runtime STDOUT

{runtime_stdout}

Runtime STDERR

{runtime_stderr}

Test STDOUT

{test_stdout}

Test STDERR

{test_stderr}

Execution Status

Success:

{execution.success}

Exit Code

{execution.exit_code}
"""

        # -----------------------------------------------------
        # Call LLM
        # -----------------------------------------------------

        self.logger.info(
            "Analyzing runtime failure..."
        )

        response = self.invoke_llm(

            system_prompt,

            user_prompt,

        )

        if hasattr(response, "message"):

            raw = response.message.content

        elif hasattr(response, "content"):

            raw = response.content

        else:

            raw = str(response)

        print("\n")
        print("=" * 80)
        print("ROOT CAUSE ANALYSIS")
        print("=" * 80)
        print(raw)
        print("=" * 80)

        # -----------------------------------------------------
        # Parse JSON
        # -----------------------------------------------------

        try:

            report = json.loads(raw)

        except Exception:

            try:

                report = self.parser.extract_json(raw)

            except Exception as e:

                raise RuntimeError(
                    f"Reviewer returned invalid JSON\n{e}"
                )

        # -----------------------------------------------------
        # Validate Schema
        # -----------------------------------------------------

        required = [

            "root_cause",

            "affected_files",

            "fix_strategy",

            "confidence",

        ]

        for field in required:

            if field not in report:

                raise RuntimeError(
                    f"Missing field '{field}' "
                    "from reviewer response."
                )

        confidence = float(
            report["confidence"]
        )

        if confidence < self.MIN_CONFIDENCE:

            self.logger.warning(
                f"Low confidence RCA ({confidence})"
            )

            report["needs_human_review"] = True

        else:

            report["needs_human_review"] = False

###
        # -----------------------------------------------------
        # Normalize Root Cause Report
        # -----------------------------------------------------

        normalized_files = []

        for file in report["affected_files"]:

            matched = None

            for generated in state.generated_files:

                if (
                    generated == file
                    or generated.endswith(file)
                    or file.endswith(generated)
                ):

                    matched = generated
                    break

            if matched:

                normalized_files.append(matched)

            else:

                self.logger.warning(
                    f"Ignoring unknown file: {file}"
                )

        report["affected_files"] = normalized_files

        # -----------------------------------------------------
        # If reviewer cannot identify files
        # fallback to generated files
        # -----------------------------------------------------

        if not report["affected_files"]:

            report["affected_files"] = dict(
                state.generated_files
            )

        # -----------------------------------------------------
        # Normalize Root Cause
        # -----------------------------------------------------

        report["root_cause"] = (
            report["root_cause"]
            .strip()
            .replace("\n", " ")
        )

        report["fix_strategy"] = (
            report["fix_strategy"]
            .strip()
            .replace("\n", " ")
        )

        # -----------------------------------------------------
        # Save Review Report
        # -----------------------------------------------------

        state.review_report = report
        import json

        self.vector_memory.remember_review(

            json.dumps(

                report,

                indent=2,

            )

        )
        # -----------------------------------------------------
        # Metadata
        # -----------------------------------------------------

        state.metadata["review_statistics"] = {

            "confidence": confidence,

            "affected_files": len(
                report["affected_files"]
            ),

            "generated_files": len(
                state.generated_files
            ),

            "needs_human_review":
                report["needs_human_review"],

        }

        state.metadata["review_summary"] = {

            "root_cause":
                report["root_cause"],

            "fix_strategy":
                report["fix_strategy"],

            "confidence":
                confidence,

        }

        # -----------------------------------------------------
        # Logging
        # -----------------------------------------------------

        self.logger.info("=" * 80)

        self.logger.info(
            "ROOT CAUSE ANALYSIS"
        )

        self.logger.info("=" * 80)

        self.logger.info(
            f"Root Cause : {report['root_cause']}"
        )

        self.logger.info(
            f"Confidence : {confidence}"
        )

        self.logger.info(
            f"Affected Files : "
            f"{len(report['affected_files'])}"
        )

        for file in report["affected_files"]:

            self.logger.info(f"  • {file}")

        self.logger.info(
            f"Fix Strategy : "
            f"{report['fix_strategy']}"
        )

        self.logger.info("=" * 80)

        # -----------------------------------------------------
        # Decide Next Step
        # -----------------------------------------------------

        if report["needs_human_review"]:

            self.logger.warning(
                "Reviewer confidence too low."
            )

            state.status = "human_review_required"

            self.finish_reflection(
                state,
                success=False,
            )

            self.update_statistics(state)

            self.append_history(state)

            return state

        # -----------------------------------------------------
        # Prepare FixAgent
        # -----------------------------------------------------

        state.metadata["fix_context"] = {

            "root_cause":
                report["root_cause"],

            "affected_files":
                report["affected_files"],

            "fix_strategy":
                report["fix_strategy"],

            "confidence":
                confidence,

        }

        state.status = "review_completed"

        # -----------------------------------------------------
        # Reflection
        # -----------------------------------------------------

        self.finish_reflection(

            state,

            success=True,

        )

        self.update_statistics(state)

        self.append_history(state)

        self.logger.info(
            "Reviewer completed successfully."
        )

        return state