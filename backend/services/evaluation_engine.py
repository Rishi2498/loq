"""Evaluation Engine — deterministic project quality scoring.

Reuses the evidence already stored on the AgentState by the
Validator / Tester / Executor / Reviewer agents plus the error
ledger; it never re-runs builds or tests and never duplicates
agent logic.

``evaluate_state(state_dict)`` is pure and reusable by routes,
the controller repair loop, and tests. ``EvaluationEngine``
adds persistence-aware helpers (load from ``ProjectState``,
attach latest evaluation onto project details).
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from models.agent_state import build_error_records, select_unresolved_errors


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _as_dict(report: Any) -> dict:
    return report if isinstance(report, dict) else {}


def evaluate_state(
    project_id: str,
    state: dict[str, Any] | None,
) -> dict[str, Any]:
    """Score one persisted AgentState snapshot.

    Returns a stable payload with per-dimension scores (0-100),
    an overall score, a verdict, gaps, suggestions and the
    unresolved error ledger.
    """

    state = state or {}
    metadata = _as_dict(state.get("metadata"))
    validation = _as_dict(state.get("validation_report"))
    tests = _as_dict(state.get("test_report"))
    execution_report = _as_dict(state.get("execution_report"))
    review = _as_dict(state.get("review_report"))

    fix_attempts = int(state.get("fix_attempts") or 0)
    fix_loop_exhausted = bool(metadata.get("fix_loop_exhausted"))
    review_required = bool(metadata.get("review_required"))
    validation_stale = bool(metadata.get("validation_stale"))
    tests_stale = bool(metadata.get("tests_stale"))

    gaps: list[str] = []
    suggestions: list[str] = []

    # ---- validation (0-100) ----
    if validation_stale:
        validation_score = 40
        gaps.append("validation_stale: files changed after validation")
        suggestions.append("Re-run validation after the latest repair.")
    elif validation.get("passed") is True:
        validation_score = 100
    elif validation.get("passed") is False:
        validation_score = 0
        missing = validation.get("missing_files") or []
        gaps.append(
            "validation_failed"
            + (f": missing {len(missing)} file(s)" if missing else "")
        )
        suggestions.append("Fix missing/invalid files, then re-validate.")
    else:
        validation_score = 20
        gaps.append("validation_not_run")
        suggestions.append("Run the Validator before marking this complete.")

    # ---- testing (0-100) ----
    if tests_stale:
        test_score = 40
        gaps.append("tests_stale: files changed after tests ran")
        suggestions.append("Re-run tests after the latest repair.")
    elif tests.get("passed") is True:
        test_score = 100
    elif tests.get("passed") is False:
        test_score = 0
        gaps.append(
            f"tests_failed: {tests.get('failed', '?')} failed "
            f"of {tests.get('tests_run', '?')} run"
        )
        suggestions.append("Repair failing tests, then re-run the suite.")
    elif tests.get("tests_available") is False or tests.get("tests_run", 0) == 0:
        test_score = 20
        gaps.append("no_tests_executed")
        suggestions.append("Add a test suite so regressions are caught.")
    else:
        test_score = 20
        gaps.append("test_status_unknown")
        suggestions.append("Run the Tester to establish a baseline.")

    # ---- execution (0-100) ----
    execution_success = bool(state.get("execution_success"))
    build_meta = _as_dict(metadata.get("build"))
    build_executed = bool(build_meta.get("executed"))
    build_success = build_meta.get("success")

    if execution_success and (not build_executed or build_success is not False):
        execution_score = 100
    elif execution_success and build_success is False:
        execution_score = 50
        gaps.append("build_failed_but_run_succeeded")
        suggestions.append("Fix the build step; runtime alone is not enough.")
    else:
        execution_score = 0
        failed_cmd = metadata.get("failed_command") or execution_report.get("command")
        gaps.append(
            "execution_failed" + (f": {failed_cmd}" if failed_cmd else "")
        )
        suggestions.append("Fix the runtime error, then re-execute.")

    # ---- review (0-100) ----
    needs_fix = metadata.get("needs_fix")
    review_decision = metadata.get("review_decision")
    review_confidence = review.get("confidence")

    if review_required:
        review_score = 30
        gaps.append("review_pending: repair has not been re-reviewed")
        suggestions.append("Run the Reviewer on the repaired files.")
    elif needs_fix is True or review_decision == "fix_required":
        review_score = 20
        gaps.append("reviewer_requests_fix")
        strategy = metadata.get("fix_strategy") or review.get("fix_strategy")
        suggestions.append(
            f"Apply reviewer fix strategy: {strategy}"
            if strategy
            else "Run the Fixer with the reviewer report."
        )
    elif review_decision == "clean" or review.get("root_cause") in (None, "", "none"):
        # No adverse finding recorded; distinguish "reviewed clean"
        # from "never reviewed" via the decision marker.
        if review_decision == "clean":
            review_score = 100
        elif review:
            review_score = 80
        else:
            review_score = 50
            gaps.append("review_not_run")
            suggestions.append("Run the Reviewer for a final quality gate.")
    else:
        review_score = 60

    if isinstance(review_confidence, (int, float)) and review_confidence < 0.5:
        gaps.append("review_low_confidence: needs human review")
        suggestions.append("Escalate to human review (confidence < 0.5).")

    # ---- hygiene: unresolved errors + fix-loop budget ----
    error_records = build_error_records(
        state.get("errors") or [],
        state.get("error_records") or [],
    )
    unresolved = select_unresolved_errors(error_records)
    hygiene_score = 100
    if unresolved:
        hygiene_score -= min(60, 15 * len(unresolved))
        gaps.append(f"{len(unresolved)} unresolved error(s) in ledger")
        suggestions.append("Resolve ledger errors via repair + re-evaluate.")
    if fix_attempts:
        hygiene_score -= min(20, 5 * fix_attempts)
    if fix_loop_exhausted:
        hygiene_score = min(hygiene_score, 20)
        gaps.append("fix_loop_exhausted: automated repair budget spent")
        suggestions.append("Escalate to human review; auto-repair stopped.")

    hygiene_score = max(0, hygiene_score)

    overall = round(
        0.30 * validation_score
        + 0.25 * test_score
        + 0.25 * execution_score
        + 0.10 * review_score
        + 0.10 * hygiene_score
    )

    status = str(state.get("status") or "unknown")
    terminal_bad = status in ("workflow_failed", "failed", "human_review_required")

    if terminal_bad or fix_loop_exhausted:
        verdict = "failed"
        passed = False
    elif (
        overall >= 80
        and not unresolved
        and not review_required
        and needs_fix is not True
    ):
        verdict = "pass"
        passed = True
    elif overall >= 50:
        verdict = "needs_fix"
        passed = False
    else:
        verdict = "incomplete"
        passed = False

    if needs_fix is True and verdict == "pass":
        verdict = "needs_fix"
        passed = False

    next_action = (
        "none: ship it"
        if verdict == "pass"
        else (
            "human_review"
            if verdict == "failed"
            else "repair_then_reevaluate"
        )
    )

    return {
        "project_id": project_id,
        "evaluated_at": _utc_now(),
        "overall": overall,
        "verdict": verdict,
        "passed": passed,
        "next_action": next_action,
        "scores": {
            "validation": validation_score,
            "testing": test_score,
            "execution": execution_score,
            "review": review_score,
            "hygiene": hygiene_score,
        },
        "status": status,
        "fix_attempts": fix_attempts,
        "fix_loop_exhausted": fix_loop_exhausted,
        "gaps": gaps,
        "suggestions": suggestions,
        "unresolved_errors": unresolved,
        "summary": (
            f"{verdict} ({overall}/100): "
            f"validation={validation_score} tests={test_score} "
            f"execution={execution_score} review={review_score} "
            f"hygiene={hygiene_score}"
        ),
    }


class EvaluationEngine:
    """Load persisted state and evaluate it."""

    def evaluate(self, project_id: str) -> dict[str, Any]:
        from services.project_registry import get_registry
        from services.project_state import ProjectState

        registry = get_registry()
        workspace: Path = registry.workspace_for(project_id)
        state_dict = ProjectState(workspace).load_dict()
        return evaluate_state(project_id, state_dict)

    def evaluate_dict(
        self, project_id: str, state: dict[str, Any] | None
    ) -> dict[str, Any]:
        return evaluate_state(project_id, state)


__all__ = ["EvaluationEngine", "evaluate_state"]
