from __future__ import annotations

import traceback

from models.agent_state import AgentState
from models.execution_error import ExecutionError
from models.execution_report import ExecutionReport

from services.framework_detector import FrameworkDetector
from services.execution_service import ExecutionService
from services.retry_manager import RetryManager
from services.error_classifier import ErrorClassifier
from services.decision_engine import DecisionEngine
from agents.memory_aware_agent import MemoryAwareAgent

# class ExecutorAgent(BaseAgent):
class ExecutorAgent(MemoryAwareAgent):
    """
    Executes the generated project.

    Workflow
    --------
    1. Detect project framework
    2. Execute project
    3. Generate execution report
    4. Classify runtime errors
    5. Decide recovery strategy
    6. Update retry information
    7. Update AgentState
    """


    def __init__(
        self,
        services,
    ):
        super().__init__(
            "Executor",
            services,
        )

        self.retry_manager = RetryManager()

        self.error_classifier = ErrorClassifier()

        self.decision_engine = DecisionEngine()

    # -------------------------------------------------------------

    @staticmethod
    def _error_stage(
        report,
    ) -> str:
        """
        Which stage an execution failure belongs to.

        A production build that failed is not a launch failure:
        `npm run build` exiting non-zero and `npm run dev` never
        becoming reachable are different problems, and only a
        later successful build of the same kind repairs one.
        """

        metadata = getattr(report, "metadata", None) or {}

        build = metadata.get("build")
        build = build if isinstance(build, dict) else {}

        if build.get("executed") and not build.get("success"):
            return "build"

        return "execution"

    def _record_execution_error(
        self,
        state: AgentState,
        message: str,
    ) -> None:
        """
        Record an execution failure in both the log and the ledger.

        The stage comes from the failed report so that a repair is
        matched against the failure it actually addresses.
        """

        report = getattr(state, "execution_report", None)

        stage = self._error_stage(report)

        state.errors.append(message)
        state.last_error = message

        state.record_error(
            message,
            stage=stage,
        )

    def _resolve_repaired_errors(
        self,
        state: AgentState,
    ) -> None:
        """
        A successful run retires the failures it repaired.

        This is what keeps a build that failed on the first attempt
        from being reported as an unresolved error once a later
        attempt builds cleanly.
        """

        state.resolve_errors("build")
        state.resolve_errors("execution")

    # -------------------------------------------------------------

    def execute(
    self,
    state: AgentState,
) -> AgentState:

        self.start_reflection(state)

        self.logger.info(
            "========== Executor Started =========="
        )

        workspace = state.metadata.get("workspace")

        if not workspace:
            raise ValueError("Workspace not found.")

        # ---------------------------------------------------------
        # Detect Project
        # ---------------------------------------------------------

        project = FrameworkDetector.detect(workspace)

        state.project_info = project

        repository_context = self.get_repository_context(
            state,
            "Execute the project and analyze runtime."
        )
        memory = self.vector_memory.search_text(

            "Execute the project and analyze runtime.",

            top_k=5,

        )

        repository_context += "\n\nPrevious Project Knowledge\n"

        repository_context += memory

        # =========================================================
        # Unknown Framework
        # =========================================================

        if project.framework == "unknown":

            empty_report = ExecutionService.create_empty_report()

            empty_report.success = False

            empty_report.errors.append(
                ExecutionError(
                    type="RuntimeError",
                    message="Unable to detect project type.",
                    file="",
                    line=0,
                )
            )

            state.execution_report = empty_report

            state.metadata["executor_repository_context"] = repository_context
            state.metadata["execution_framework"] = project.framework
            state.metadata["execution_success"] = empty_report.success
            state.metadata["runtime_errors"] = len(
                empty_report.errors
            )

            classification = self.error_classifier.classify(
                empty_report
            )

            decision = self.decision_engine.decide(
                classification
            )

            state.error_classification = classification
            state.decision = decision
            state.status = "execution_failed"

            self.finish_reflection(
                state,
                success=False,
                error="Unknown project framework",
            )

            self.update_statistics(state)
            self.append_history(state)

            return state

        self.logger.info(
            f"Framework detected : {project.framework}"
        )

        attempt_id = state.metadata.get(
            "attempt_id",
            ""
        )

        try:

            # =========================================================
            # Execute Project
            # =========================================================

            report = ExecutionService.execute(project)

            state.execution_report = report

            report.metadata["attempt_id"] = attempt_id

            if not report.success and (
                report.stderr
                and report.stderr.strip()
            ):

                self.vector_memory.remember_runtime_error(

                    report.stderr

                )

            state.runtime_stdout = report.stdout

            state.runtime_stderr = report.stderr

            state.test_stdout = report.test_stdout

            state.test_stderr = report.test_stderr

            state.execution_success = report.success

            # =========================================================
            # Success
            # =========================================================

            if report.success:

                self.logger.info(
                    "Project executed successfully."
                )

                state.status = "execution_completed"

                self._resolve_repaired_errors(state)

                self.finish_reflection(
                    state,
                    success=True,
                )

                self.update_statistics(state)
                self.append_history(state)

                return state

            # =========================================================
            # Failed Execution
            # =========================================================

            self.logger.warning(
                "Execution failed."
            )

            classification = self.error_classifier.classify(
                report
            )

            decision = self.decision_engine.decide(
                classification
            )

            retry = self.retry_manager.should_retry(
                state.retry_info,
                report,
            )

            self.retry_manager.register_failed_files(
                state.retry_info,
                [
                    e.file
                    for e in report.errors
                    if getattr(e, "file", "")
                ],
            )

            state.error_classification = classification
            state.decision = decision

            state.metadata["executor_summary"] = {
                "framework": project.framework,
                "decision": decision.action,
                "category": classification.category,
                "retry": retry,
            }

            state.metadata["runtime_analysis"] = {
                "framework": project.framework,
                "classification": classification.category,
                "stderr": report.stderr,
            }

            for error in report.errors:
                if isinstance(error, str):
                    self._record_execution_error(state, error)
                elif hasattr(error, "message"):
                    self._record_execution_error(
                        state,
                        error.message,
                    )
                else:
                    self._record_execution_error(
                        state,
                        str(error),
                    )

            if report.stderr:
                self._record_execution_error(
                    state,
                    report.stderr,
                )

            if retry:

                state.status = "retry_required"

                self.logger.info(
                    "Retry requested."
                )

            else:

                state.status = "execution_failed"

                self.logger.info(
                    "Retry limit reached."
                )

            self.logger.info(
                f"Category : {classification.category}"
            )

            self.logger.info(
                f"Suggested Agent : {classification.suggested_agent}"
            )

            self.logger.info(
                f"Decision : {decision.action}"
            )

            self.logger.info(
                f"Reason : {decision.reason}"
            )

            self.logger.info(
                "========== Executor Finished =========="
            )

            self.finish_reflection(
                state,
                success=False,
                error=report.stderr,
            )

            self.update_statistics(state)
            self.append_history(state)
            print(project.framework)

            print(project.root)

            print(project.run_command)
            return state

        except Exception as exc:

            # Executor must never escape with an exception: internal
            # failures are converted into a structured failed
            # ExecutionReport on AgentState so that Reviewer/Fixer can
            # always act on a failed execution.
            self.logger.exception(
                "Executor internal error; recording "
                "failed execution report."
            )

            existing = state.execution_report

            failed_report = ExecutionReport()

            failed_report.success = False
            failed_report.exit_code = -1
            failed_report.project_type = getattr(
                project,
                "framework",
                "unknown",
            )
            failed_report.stderr = (
                str(exc) or type(exc).__name__
            )
            failed_report.stdout = (
                getattr(existing, "stdout", "") or ""
                if existing
                else ""
            )
            failed_report.metadata["attempt_id"] = attempt_id

            failed_report.errors.append(
                ExecutionError(
                    type=type(exc).__name__,
                    message=str(exc) or type(exc).__name__,
                    file="",
                    line=0,
                    traceback=traceback.format_exc(),
                )
            )

            state.execution_report = failed_report
            state.execution_success = False
            state.runtime_stdout = failed_report.stdout
            state.runtime_stderr = failed_report.stderr
            state.traceback = (
                failed_report.errors[0].traceback
                if failed_report.errors
                else ""
            )
            self._record_execution_error(
                state,
                str(exc) or type(exc).__name__,
            )
            state.status = "execution_failed"

            state.metadata["executor_summary"] = {
                "framework": getattr(
                    project,
                    "framework",
                    "unknown",
                ),
                "decision": "retry",
                "category": "executor_internal_error",
                "retry": True,
            }

            state.metadata["runtime_analysis"] = {
                "framework": getattr(
                    project,
                    "framework",
                    "unknown",
                ),
                "classification": "executor_internal_error",
                "stderr": failed_report.stderr,
            }

            state.metadata["last_error"] = (
                str(exc) or type(exc).__name__
            )

            self.finish_reflection(
                state,
                success=False,
                error=str(exc) or type(exc).__name__,
            )

            self.update_statistics(state)
            self.append_history(state)

            return state
#         # ---------------------------------------------------------
#         # Execution Failed
#         # ---------------------------------------------------------

#         self.logger.warning(
#             "Execution failed."
#         )

#         # ---------------------------------------------------------
#         # Error Classification
#         # ---------------------------------------------------------

#         classification = self.error_classifier.classify(
#             report
#         )

#         state.error_classification = classification
#         # ---------------------------------------------------------
#         # Retry Logic
#         # ---------------------------------------------------------

#         retry = self.retry_manager.should_retry(

#             state.retry_info,

#             report,

#         )
        
#         self.retry_manager.register_failed_files(

#             state.retry_info,

#             [

#                 error.file

#                 for error in report.errors

#                 if getattr(error, "file", "")

#             ],

#         )
#         state.metadata["executor_summary"] = {
#             "framework": project.framework,
#             "decision": decision.action,
#             "category": classification.category,
#             "retry": retry,
#         }

#         self.finish_reflection(
#             state,
#             success=False,
#             error=report.stderr,
#         )

        
#         # ---------------------------------------------------------
#         # Decision Engine
#         # ---------------------------------------------------------

#         decision = self.decision_engine.decide(
#             classification
#         )
#         state.metadata["executor_summary"] = {

#     "framework": project.framework,

#     "decision": decision.action,

#     "category": classification.category,

#     "retry": retry if 'retry' in locals() else False,

# }       
        
#         state.decision = decision

#         # ---------------------------------------------------------
#         # Logging
#         # ---------------------------------------------------------

#         self.logger.info(

#             f"Category : {classification.category}"

#         )

#         self.logger.info(

#             f"Suggested Agent : {classification.suggested_agent}"

#         )

#         self.logger.info(

#             f"Decision : {decision.action}"

#         )

#         self.logger.info(

#             f"Reason : {decision.reason}"

#         )
#         # Reserved for future AI-assisted runtime repair.
#         state.metadata["runtime_analysis"] = {

#             "framework": project.framework,

#             "classification": classification.category,

#             "stderr": report.stderr,

#         }

#         # ---------------------------------------------------------
#         # Store Errors
#         # ---------------------------------------------------------

#         for error in report.errors:

#             state.errors.append(

#                 error.message

#             )

#         if report.stderr:

#             state.errors.append(

#                 report.stderr

#             )

#         # ---------------------------------------------------------
#         # Final Status
#         # ---------------------------------------------------------

#         if retry:

#             state.status = "retry_required"

#             self.logger.info(

#                 "Retry requested."

#             )

#         else:

#             state.status = "execution_failed"

#             self.logger.info(

#                 "Retry limit reached."

#             )

#         self.logger.info(
#             "========== Executor Finished =========="
#         )
#         if report.success:

#             self.logger.info("Project executed successfully.")

#             state.status = "execution_completed"

#             self.finish_reflection(
#                 state,
#                 success=True,
#             )

#             self.update_statistics(state)
#             self.append_history(state)

#             return state