from __future__ import annotations

from pathlib import Path

from agents.memory_aware_agent import MemoryAwareAgent
from models.agent_state import AgentState
from services.validator_service import ValidatorService


class ValidatorAgent(MemoryAwareAgent):
    """
    Validates generated implementation against requirements.

    Responsibilities
    - Validate generated files (syntax / non-empty)
    - Build validation_report
    - Never generate code
    """

    def __init__(self, services):
        super().__init__(
            "Validator",
            services,
        )

    @staticmethod
    def _missing_required_files(
        state: AgentState,
        base: Path,
    ) -> list[str]:
        """
        Report manifest files that do not exist in the workspace.

        A React project is not valid merely because App.jsx exists:
        the manifest is the authoritative file list, so every declared
        file must be present on disk.
        """
        manifest = getattr(state, "project_manifest", None)
        required = list(getattr(manifest, "files", None) or [])

        missing: list[str] = []
        for rel in required:
            path = base / rel
            if not path.is_file() or not path.stat().st_size:
                missing.append(rel)

        return missing

    def execute(self, state: AgentState) -> AgentState:
        self.start_reflection(state)
        self.logger.info("Validator Agent Started")

        workspace = state.metadata.get("workspace") or state.workspace or "workspace"
        base = Path(workspace)

        files = list(state.generated_files or [])
        details: list = []
        checked: list = []
        all_passed = True

        if not files:
            all_passed = False
            details.append("No generated files to validate.")
        else:
            for rel in files:
                checked.append(rel)
                path = base / rel if not Path(rel).is_absolute() else Path(rel)
                # `.gitkeep` is an intentional empty placeholder used to
                # track otherwise-empty directories; it is not a defect.
                if path.name == ".gitkeep":
                    try:
                        path.read_text(encoding="utf-8")
                    except Exception as exc:
                        all_passed = False
                        details.append(f"{rel}: unreadable ({exc})")
                    continue
                try:
                    text = path.read_text(encoding="utf-8") if path.exists() else ""
                except Exception as exc:
                    all_passed = False
                    details.append(f"{rel}: unreadable ({exc})")
                    continue
                if not text.strip():
                    all_passed = False
                    details.append(f"{rel}: empty file")
                    continue
                if path.suffix == ".py":
                    ok, msg = ValidatorService.validate_python(text)
                    if not ok:
                        all_passed = False
                    details.append(f"{rel}: {msg}")
                elif path.name.lower() in (
                    "requirements.txt",
                    "requirements-dev.txt",
                    "constraints.txt",
                ):
                    # A requirements manifest must actually list
                    # requirements. A non-empty check passed a
                    # requirements.txt that contained the project's
                    # Python source, so `pip install -r
                    # requirements.txt` was never going to work.
                    ok, msg = (
                        ValidatorService.validate_requirements(text)
                    )
                    if not ok:
                        all_passed = False
                    details.append(f"{rel}: {msg}")
                else:
                    ok, msg = ValidatorService.validate_non_empty(text)
                    if not ok:
                        all_passed = False
                    details.append(f"{rel}: {msg}")

        missing = self._missing_required_files(state, base)

        if missing:
            all_passed = False
            details.extend(
                f"{rel}: required file missing"
                for rel in missing
            )

        state.validation_report = {
            "passed": all_passed,
            "checked_files": checked,
            "details": details,
            "missing_files": missing,
        }

        # This validation describes the files as they are NOW, so any
        # staleness a repair introduced is retired.
        state.metadata["validation_stale"] = False

        if all_passed:
            state.status = "validation_completed"

            # Validation that now passes retires the failure a
            # previous attempt recorded for the same stage.
            state.resolve_errors("validation")
        else:
            state.status = "validation_failed"
            state.add_error(
                "Validation failed: "
                + "; ".join(
                    d for d in details
                    if "missing" in d or "empty" in d or "invalid" in d
                ),
                stage="validation",
            )

        self.finish_reflection(
            state,
            success=all_passed,
            notes=(
                "Validation completed."
                if all_passed
                else "Validation failed."
            ),
        )
        self.update_statistics(state)
        self.append_history(state)
        self.logger.info("Validator Agent Finished")
        return state
