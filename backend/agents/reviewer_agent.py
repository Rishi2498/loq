from __future__ import annotations

import json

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
            # Contract: Executor always attaches an ExecutionReport to
            # AgentState. If one is genuinely missing, produce a
            # structured failed execution context instead of raising.
            # This keeps the self-healing loop alive (Reviewer -> Fixer)
            # and guarantees the user sees a structured review result.
            self.logger.warning(
                "Execution report missing from state; "
                "building structured failed-execution context."
            )

            from models.execution_report import ExecutionReport

            execution = ExecutionReport()

            execution.success = False
            execution.exit_code = -1
            execution.stderr = (
                state.last_error
                or "\n".join(state.errors)
                or "Execution failed."
            )

            state.execution_report = execution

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

        # Ground the analysis in the project that actually exists.
        #
        # Without this the reviewer has no idea what stack it is
        # looking at. It then infers one from incidental wording in
        # the runner output - the historical run invented a missing
        # `package.json` "test" script for a FastAPI project purely
        # because the tester message mentioned package.json.
        project_facts = []

        manifest = getattr(state, "project_manifest", None)
        project_info = getattr(state, "project_info", None)

        language = (
            getattr(manifest, "language", None)
            or getattr(project_info, "language", None)
        )
        framework = (
            getattr(manifest, "framework", None)
            or getattr(project_info, "framework", None)
        )

        if language:
            project_facts.append(f"Language: {language}")

        if framework:
            project_facts.append(f"Framework: {framework}")

        for label, value in (
            ("Install", getattr(manifest, "install_command", None)),
            ("Build", getattr(manifest, "build_command", None)),
            ("Test", getattr(manifest, "test_command", None)),
            ("Run", getattr(manifest, "run_command", None)),
        ):
            if value:
                if isinstance(value, (list, tuple)):
                    value = " ".join(str(v) for v in value)
                project_facts.append(f"{label}: {value}")

        if project_facts:
            repository_context += (
                "\n\nActual Project Facts (authoritative)\n\n"
                + "\n".join(project_facts)
                + "\n\nOnly these commands and tools exist for this "
                "project. Never propose a file, script or tool that "
                "is not listed here and not present in Generated Files."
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

            report["affected_files"] = list(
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

            state.metadata["review_decision"] = (
                "human_review_required"
            )

            state.metadata["needs_fix"] = False

            # This review is done; nothing is owed to the
            # controller. The workflow ends on human review.
            state.metadata["review_required"] = False

            state.metadata[
                "review_sequence"
            ] = (state.metadata or {}).get("step_sequence")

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

        fix_strategy = (
            report.get("fix_strategy", "")
            .strip()
            .replace("\n", " ")
        )

        needs_fix = bool(fix_strategy) and fix_strategy.lower() not in (
            "no fix required",
            "no fix needed",
            "none",
            "",
        )

        # Contract (authoritative):
        #   CLEAN   -> status=workflow_completed, needs_fix=False,
        #              recovery_agent=None  -> router returns None, END.
        #   FIX     -> status=fix_required, needs_fix=True ->
        #              router returns Fixer.
        # `review_completed` alone NEVER implies a fix is required.
        #
        # The decision is made from STRUCTURED evidence only.
        #
        # It must never be derived from substrings in runner output.
        # The historical repair loop was driven by the single line
        # `[WinError 2] The system cannot find the file specified`:
        # pytest was not installed, so no test ran at all, yet
        # "error" appears inside "WinError". The old heuristic read
        # that as a test failure, fell through both of its branches
        # (execution succeeded AND "tests failed"), and kept the
        # LLM's speculative `fix_strategy` -- which invented a
        # missing `package.json` for a Python/FastAPI project and
        # produced five byte-identical repairs.
        execution_success = bool(
            getattr(execution, "success", False)
        )

        test_report = state.test_report or {}

        try:
            tests_run = int(test_report.get("tests_run", 0) or 0)
        except (TypeError, ValueError):
            tests_run = 0

        tests_available = bool(
            test_report.get("tests_available", False)
        )
        tests_passed = bool(test_report.get("passed", False))
        needs_tests = bool(test_report.get("needs_tests", False))

        # A failed test suite is only real evidence of a defect when
        # tests actually executed and did not pass.
        tests_failed = tests_run > 0 and not tests_passed

        # `test_exit_code < 0` is the "the test command never ran"
        # sentinel, not a failing exit status.
        test_exit_code = getattr(execution, "test_exit_code", -1)
        runner_unavailable = (
            test_exit_code is not None
            and test_exit_code < 0
            and tests_run <= 0
        )

        # No tests, or no test runner, is a COMPLETENESS gap. It is
        # reported truthfully on the Project Card, but it is not
        # evidence of a broken program and must never be handed to
        # the LLM as a defect to repair.
        missing_tests = (
            (not tests_available)
            or needs_tests
            or runner_unavailable
        )

        runtime_failed = bool(
            (state.runtime_stderr or "").strip()
            or (state.traceback or "").strip()
        )

        state.metadata["test_evidence"] = {
            "tests_run": tests_run,
            "tests_available": tests_available,
            "tests_passed": tests_passed,
            "tests_failed": tests_failed,
            "runner_unavailable": runner_unavailable,
            "missing_tests": missing_tests,
            "runtime_failed": runtime_failed,
        }

        if missing_tests:
            gaps = state.metadata.setdefault(
                "completeness_gaps",
                [],
            )
            gap = (
                "No automated tests were executed for this project."
            )
            if gap not in gaps:
                gaps.append(gap)

        if runtime_failed:
            # Output on stderr/traceback while the report claims
            # success is contradictory evidence. Surface it instead
            # of letting it start a repair loop on its own.
            gaps = state.metadata.setdefault(
                "completeness_gaps",
                [],
            )
            gap = (
                "Runtime error output was reported while execution "
                "was marked successful."
            )
            if gap not in gaps:
                gaps.append(gap)

        # Authoritative rule: a failed ExecutionReport must never be
        # completed as a successful workflow, and tests that genuinely
        # ran and failed always require a repair. Otherwise the review
        # is CLEAN. The RCA prompt is biased toward inventing a defect
        # ("analyzing runtime failure"), so a non-empty
        # `fix_strategy` cannot start a repair loop by itself.
        needs_fix = (not execution_success) or tests_failed

        state.execution_success = execution_success

        if needs_fix:
            state.status = "fix_required"
            state.metadata["needs_fix"] = True
            state.metadata["review_decision"] = "fix_required"
        else:
            state.status = "workflow_completed"
            state.metadata["needs_fix"] = False
            state.metadata["recovery_agent"] = None
            state.metadata["review_decision"] = "clean"

        # The Fixer sets `review_required` before every repair. This
        # review answers it, so the flag is cleared here: the
        # controller may now end the workflow on this decision. The
        # workflow step pins the decision to the state that produced
        # it, so a later agent run makes the review detectably stale.
        state.metadata["review_required"] = False
        state.metadata["review_sequence"] = (
            (state.metadata or {}).get("step_sequence")
        )
        state.metadata["review_fix_attempts"] = state.fix_attempts

        self.logger.info(
            "DEBUG_REVIEW_STATE: "
            f"status={state.status} "
            f"current_agent={state.current_agent} "
            f"needs_fix={state.metadata.get('needs_fix')} "
            f"fix_strategy={fix_strategy!r} "
            f"recovery_agent={state.metadata.get('recovery_agent')} "
            f"workflow_history={state.metadata.get('workflow_history')}"
        )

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

        from collaboration.task_scheduler import TaskScheduler
        scheduler = TaskScheduler()
        if state.execution_plan is not None and state.current_task_id:
            for phase in state.execution_plan.phases:
                for task in phase.tasks:
                    if task.id == state.current_task_id:
                        scheduler.mark_completed(task)
                        break

        return state