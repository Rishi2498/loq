from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from models.project_context import ProjectContext
from models.project_info import ProjectInfo
from models.project_manifest import ProjectManifest
from models.execution_plan import ExecutionPlan
from models.execution_report import ExecutionReport
from models.dependency_report import DependencyReport
from models.retry_info import RetryInfo
from models.error_classification import ErrorClassification
from models.decision import Decision


def resolve_stage_errors(
    records: list[dict],
    stage: str,
) -> int:
    """
    Mark earlier failures for a stage as repaired.

    Called when a later attempt of that stage succeeds: the failure
    described a condition that no longer holds, so it belongs in
    history and not in the current error list.
    """

    resolved = 0

    for record in records:
        if not isinstance(record, dict):
            continue

        if record.get("resolved"):
            continue

        if record.get("stage") != stage:
            continue

        record["resolved"] = True
        resolved += 1

    return resolved


def build_error_records(
    errors: list[str],
    records: list[dict],
) -> list[dict]:
    """
    Error ledger, backfilled from the append-only log.

    State persisted by an older build carries `errors` but no
    ledger. Those entries are added as `general` and stay
    unresolved: without provenance nothing proves they were ever
    repaired, so they must not be reported as history.
    """

    ledger = [
        record
        for record in (records or [])
        if isinstance(record, dict)
    ]

    known = {
        record.get("message") for record in ledger
    }

    for message in errors or []:
        text = str(message or "")

        if not text or text in known:
            continue

        known.add(text)

        ledger.append(
            {
                "message": text,
                "stage": "general",
                "attempt": len(ledger),
                "resolved": False,
            }
        )

    return ledger


def select_unresolved_errors(
    records: list[dict],
    stage: str | None = None,
) -> list[str]:
    """Current errors, optionally narrowed to one stage."""

    return [
        str(record.get("message"))
        for record in (records or [])
        if isinstance(record, dict)
        and not record.get("resolved")
        and (stage is None or record.get("stage") == stage)
        and str(record.get("message") or "")
    ]


class AgentState(BaseModel):
    """
    Global state shared across every LoqAI agent.

    Planner
        ↓
    Coder
        ↓
    Executor
        ↓
    Reviewer
        ↓
    Fixer
        ↓
    TestFix
        ↓
    DockerRepair

    Every agent reads this object,
    modifies only its own fields,
    then forwards it.
    """

    # =====================================================
    # USER REQUEST
    # =====================================================

    user_request: str = ""

    project_name: str = "LoqAI"

    workspace: str = ""

    status: str = "initialized"

    current_agent: str = ""

    # =====================================================
    # PROJECT
    # =====================================================

    project_info: Optional[ProjectInfo] = None

    project_context: Optional[ProjectContext] = None

    project_manifest: Optional[ProjectManifest] = None

    repository_context: str = ""

    # =====================================================
    # PLANNER
    # =====================================================

    execution_plan: Optional[ExecutionPlan] = None

    current_phase: int = 1

    current_task_id: Optional[str] = None

    decision: Decision = Field(
        default_factory=Decision
    )

    # =====================================================
    # CODER
    # =====================================================

    raw_response: str = ""

    generated_code: str = ""

    generated_context: str = ""

    generated_files: list[str] = Field(
        default_factory=list
    )

    saved_files: list[str] = Field(
        default_factory=list
    )

    formatted_files: list[str] = Field(
        default_factory=list
    )

    validated_files: list[str] = Field(
        default_factory=list
    )

    dependencies: list[str] = Field(
        default_factory=list
    )

    dependency_report: Optional[
        DependencyReport
    ] = None

    # =====================================================
    # REVIEW
    # =====================================================

    review_report: dict[str, Any] = Field(
        default_factory=dict
    )

    validation_report: dict[str, Any] = Field(
        default_factory=dict
    )

    test_report: dict[str, Any] = Field(
        default_factory=dict
    )

    # =====================================================
    # EXECUTION / RUNTIME
    # =====================================================

    execution_report: Optional[
        ExecutionReport
    ] = None

    execution_success: bool = False

    execution_time: float = 0.0

    execution_logs: list[str] = Field(
        default_factory=list
    )

    runtime_stdout: str = ""

    runtime_stderr: str = ""

    runtime_logs: str = ""

    test_stdout: str = ""

    test_stderr: str = ""

    traceback: str = ""

    last_error: str = ""
    fix_attempts: int = 0
    retry_count: int = 0
    errors: list[str] = Field(
        default_factory=list
    )

    # -------------------------------------------------
    # Structured error ledger
    #
    # `errors` is an append-only log: every failure ever recorded
    # stays in it, even after a later attempt repaired the
    # problem. That log is correct history but it cannot say
    # which entries still describe the project as it stands.
    # This ledger keeps the same history plus the provenance
    # needed to tell resolved failures from live ones.
    # -------------------------------------------------

    error_records: list[dict[str, Any]] = Field(
        default_factory=list
    )
        # =====================================================
    # MEMORY
    # =====================================================

    memory: dict[str, Any] = Field(
        default_factory=dict
    )

    conversation_history: list[str] = Field(
        default_factory=list
    )

    semantic_context: list[str] = Field(
        default_factory=list
    )

    previous_fixes: list[str] = Field(
        default_factory=list
    )

    previous_failures: list[str] = Field(
        default_factory=list
    )

    # =====================================================
    # BROWSER
    # =====================================================

    browser_results: dict[str, Any] = Field(
        default_factory=dict
    )

    browser_logs: list[str] = Field(
        default_factory=list
    )

    browser_success: bool = False

    # =====================================================
    # FIX / SELF HEALING
    # =====================================================

    fixed_files: list[str] = Field(
        default_factory=list
    )

    failed_files: list[str] = Field(
        default_factory=list
    )

    fix_attempts: int = 0

    retry_count: int = 0

    retry_info: RetryInfo = Field(
        default_factory=RetryInfo
    )

    error_classification: ErrorClassification = Field(
        default_factory=ErrorClassification
    )

    # =====================================================
    # METADATA
    # =====================================================

    metadata: dict[str, Any] = Field(
        default_factory=dict
    )

    statistics: dict[str, Any] = Field(
        default_factory=dict
    )

    agent_statistics: dict[str, Any] = Field(
        default_factory=dict
    )

    workflow_history: list[dict[str, Any]] = Field(
        default_factory=list
    )

    # =====================================================
    # REFLECTION
    # =====================================================

    reflections: list[dict[str, Any]] = Field(
        default_factory=list
    )

    reasoning_summary: str = ""

    confidence: float = 1.0

    # =====================================================
    # HELPER METHODS
    # =====================================================

    def set_status(
        self,
        status: str,
    ) -> None:
        self.status = status

    def set_agent(
        self,
        agent: str,
    ) -> None:
        self.current_agent = agent

    def add_error(
        self,
        message: str,
        stage: str = "general",
    ) -> None:

        self.errors.append(message)
        self.last_error = message

        self.record_error(
            message,
            stage=stage,
        )

    def record_error(
        self,
        message: str,
        stage: str = "general",
    ) -> None:
        """
        Record a failure in the ledger without touching `errors`.

        Used where an agent appends directly to `errors` so the
        ledger can be backfilled for entries added by older code
        paths and by state restored from disk.
        """

        text = str(message or "")

        if not text:
            return

        for existing in self.error_records:
            if existing.get("message") == text:
                return

        self.error_records.append(
            {
                "message": text,
                "stage": str(stage or "general"),
                "attempt": len(self.error_records),
                "resolved": False,
            }
        )

    def resolve_errors(
        self,
        stage: str,
    ) -> int:
        return resolve_stage_errors(
            self.error_records,
            stage,
        )

    def unresolved_errors(
        self,
        stage: str | None = None,
    ) -> list[str]:
        """Current errors, optionally narrowed to one stage."""

        return select_unresolved_errors(
            build_error_records(
                self.errors,
                self.error_records,
            ),
            stage,
        )

    def add_generated_file(
        self,
        path: str,
    ) -> None:

        if path not in self.generated_files:
            self.generated_files.append(path)

    def add_saved_file(
        self,
        path: str,
    ) -> None:

        if path not in self.saved_files:
            self.saved_files.append(path)

    def add_fixed_file(
        self,
        path: str,
    ) -> None:

        if path not in self.fixed_files:
            self.fixed_files.append(path)

    def add_runtime_log(
        self,
        message: str,
    ) -> None:

        self.execution_logs.append(message)

    def add_browser_log(
        self,
        message: str,
    ) -> None:

        self.browser_logs.append(message)

    def remember(
        self,
        key: str,
        value: Any,
    ) -> None:

        self.memory[key] = value

    def recall(
        self,
        key: str,
        default=None,
    ):

        return self.memory.get(key, default)

    def add_reflection(
        self,
        agent: str,
        success: bool,
        notes: str = "",
    ) -> None:

        self.reflections.append(
            {
                "agent": agent,
                "success": success,
                "notes": notes,
            }
        )

    def add_workflow_step(
        self,
        agent: str,
        status: str,
    ) -> None:

        self.workflow_history.append(
            {
                "agent": agent,
                "status": status,
            }
        )

    model_config = {
        "arbitrary_types_allowed": True,
        "validate_assignment": True,
    }