from __future__ import annotations

from agents.base_agent import BaseAgent

from models.execution_report import ExecutionReport
from models.agent_state import AgentState
from models.execution_error import ExecutionError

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

            empty_report["success"] = False

            empty_report["errors"].append({
                "type": "RuntimeError",
                "message": "Unable to detect project type.",
                "file": "",
                "line": 0,
            })

            state.execution_report = empty_report

            state.metadata["executor_repository_context"] = repository_context
            state.metadata["execution_framework"] = project.framework
            state.metadata["execution_success"] = empty_report["success"]
            state.metadata["runtime_errors"] = len(
                empty_report["errors"]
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

        # =========================================================
        # Execute Project
        # =========================================================

        report = ExecutionService.execute(project)

        state.execution_report = report
        if not report.success:

            self.vector_memory.remember_runtime_error(

                report.stderr

            )

        state.runtime_stdout = report.stdout

        state.runtime_stderr = report.stderr

        state.test_stdout = report.test_stdout

        state.test_stderr = report.test_stderr

        state.execution_report = report.to_dict()

        # =========================================================
        # Success
        # =========================================================

        if report.success:

            self.logger.info(
                "Project executed successfully."
            )

            state.status = "execution_completed"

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
                error.file
                for e in report["errors"]
                if getattr(error, "file", "")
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
            state.errors.append(error.message)

        if report.stderr:
            state.errors.append(report.stderr)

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