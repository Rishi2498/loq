"""Workspace (project) API.

Thin HTTP layer over the existing workspace implementation
(``ProjectRegistry`` + ``ProjectState`` + ``WorkspaceService``).
This router is NOT another execution controller: it only exposes
safe workspace operations, project discovery/selection, VS Code
inspection, and evaluation. Generation still flows through
``/api/generate`` + ``ExecutionController``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from api.auth_deps import DEV_USER_ID, get_generate_user_id
from api.security import confirmation_required
from config.settings import settings
from models.agent_state import build_error_records, select_unresolved_errors
from services.active_project import get_active_store
from services.evaluation_engine import EvaluationEngine
from services.project_registry import (
    ProjectNotFound,
    ProjectPathError,
    get_registry,
)
from services.project_state import ProjectState
from services.workspace_opener import VSCodeUnavailable, get_opener
from services.workspace_service import WorkspaceService


router = APIRouter(prefix="/api/workspaces", tags=["Workspaces"])

workspace_service = WorkspaceService()
evaluation_engine = EvaluationEngine()


# ---------------------------------------------------------
# helpers
# ---------------------------------------------------------

def _registry():
    registry = get_registry()
    registry.backfill()
    return registry


def _http_not_found(exc: Exception) -> HTTPException:
    return HTTPException(status_code=404, detail=str(exc))


def _summary_payload(record) -> dict:
    return {
        "project_id": record.id,
        "project_name": record.name,
        "workspace_path": record.workspace,
        "project_type": record.project_type,
        "framework": record.framework,
        "language": record.language,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "last_task": record.last_task,
        "last_status": record.status,
    }


def _is_owned_by(record, current_user: str) -> bool:
    owner_id = record.owner_id if record is not None else ""
    return (owner_id or DEV_USER_ID) == current_user


def _require_owned_project(
    registry,
    project_id: str,
    current_user: str,
    *,
    validate_workspace: bool = False,
):
    if validate_workspace:
        try:
            registry.workspace_for(project_id)
        except ProjectPathError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ProjectNotFound as exc:
            raise _http_not_found(exc) from exc

    record = registry.get(project_id)
    if record is None:
        raise _http_not_found(f"Project '{project_id}' not found.")
    if not _is_owned_by(record, current_user):
        raise HTTPException(
            status_code=403,
            detail=f"Project '{project_id}' is not owned by the current user.",
        )
    return record


def _resolve_or_active(
    project_id: str | None = None,
    reference: str | None = None,
    current_user: str = DEV_USER_ID,
) -> tuple[str, str]:
    """Resolve (project_id, mode) using explicit id, name reference,
    or the active project. Raises HTTPException 409 when ambiguous.
    """

    registry = _registry()

    if project_id:
        _require_owned_project(registry, project_id, current_user)
        registry.assert_editable(project_id)
        return project_id, "explicit"

    ref = str(reference or "").strip()
    if ref:
        record, candidates = registry.resolve(ref, owner_id=current_user)
        if record is not None and _is_owned_by(record, current_user):
            return record.id, "reference"
        owned_candidates = [c for c in candidates if _is_owned_by(c, current_user)]
        if len(owned_candidates) == 1:
            return owned_candidates[0].id, "reference"
        if owned_candidates:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "selection_required",
                    "message": (
                        f"'{ref}' matches more than one project. "
                        "Select the project first."
                    ),
                    "candidates": [_summary_payload(c) for c in owned_candidates[:10]],
                },
            )
        raise _http_not_found(f"No project matches '{ref}'.")

    active = get_active_store().get()
    if active:
        pid = str(active.get("project_id") or "")
        active_record = registry.get(pid)
        if active_record is not None and _is_owned_by(active_record, current_user):
            return pid, "active"

    records = [r for r in registry.list() if _is_owned_by(r, current_user)]
    if len(records) == 1:
        return records[0].id, "single"
    if len(records) > 1:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "selection_required",
                "message": (
                    "More than one project exists and no active project "
                    "is selected. Select the project first."
                ),
                "candidates": [_summary_payload(c) for c in records[:10]],
            },
        )
    raise _http_not_found("No projects exist yet.")


def _project_details(project_id: str, current_user: str) -> dict:
    registry = _registry()
    record = _require_owned_project(
        registry, project_id, current_user, validate_workspace=True
    )
    workspace = registry.workspace_for(project_id)

    state: dict = ProjectState(workspace).load_dict()

    try:
        files = workspace_service.list_files(project_id)
    except (ProjectNotFound, ProjectPathError):
        files = []

    try:
        evaluation = evaluation_engine.evaluate(project_id)
    except (ProjectNotFound, ProjectPathError):
        evaluation = None

    error_records = build_error_records(
        (state.get("errors") or []) if state else [],
        (state.get("error_records") or []) if state else [],
    )
    unresolved = select_unresolved_errors(error_records)

    execution_report = (state.get("execution_report") or {}) if state else {}
    recent_execution = {
        "success": bool(state.get("execution_success", False)) if state else False,
        "status": (state.get("status") or record.status) if state else record.status,
        "execution_report": execution_report,
        "last_error": (state.get("last_error") if state else None),
        "fix_attempts": (state.get("fix_attempts", 0) if state else 0),
    }

    active = get_active_store().get()
    is_active = bool(active and active.get("project_id") == project_id)

    return {
        "project_id": record.id,
        "project_name": record.name,
        "workspace_path": record.workspace,
        "workspace_exists": workspace.is_dir(),
        "project_type": record.project_type,
        "framework": record.framework,
        "language": record.language,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "last_task": record.last_task,
        "last_status": record.status,
        "current_status": recent_execution["status"],
        "is_active": is_active,
        "files": [f["path"] for f in files],
        "file_count": len(files),
        "recent_execution": recent_execution,
        "latest_evaluation": evaluation,
        "unresolved_errors": unresolved,
        "history": [e.model_dump(mode="json") for e in record.history[-10:]],
    }


# ---------------------------------------------------------
# Project discovery
# ---------------------------------------------------------

@router.get("", summary="List available LoqAI projects")
def list_workspaces(current_user: str = Depends(get_generate_user_id)):
    registry = _registry()
    records = [r for r in registry.list() if _is_owned_by(r, current_user)]
    active = get_active_store().get()
    if active:
        active_record = registry.get(str(active.get("project_id") or ""))
        if active_record is None or not _is_owned_by(active_record, current_user):
            active = None
    return {
        "projects": [_summary_payload(r) for r in records],
        "count": len(records),
        "workspace_root": str(registry.root),
        "active": active,
    }


@router.post("", summary="Create a project workspace (no codegen)")
def create_workspace(
    data: dict | None = None,
    current_user: str = Depends(get_generate_user_id),
):
    """Allocate a workspace dir + registry record using the existing
    workspace implementation. Code generation still goes through
    ``/api/generate`` with ``project_id``.
    """

    data = data or {}
    registry = _registry()

    base = Path(settings.WORKSPACE) / datetime.now().strftime("%Y%m%d_%H%M%S")
    workspace = base
    suffix = 1
    while workspace.exists():
        workspace = Path(f"{base}_{suffix}")
        suffix += 1
    workspace.mkdir(parents=True, exist_ok=True)

    project_id = workspace.name
    record = registry.register(
        project_id,
        workspace,
        owner_id=current_user,
        name=str(data.get("project_name") or data.get("name") or "Untitled Project"),
        project_type=str(data.get("project_type") or ""),
        framework=str(data.get("framework") or ""),
        language=str(data.get("language") or ""),
        status="created",
        last_task=str(data.get("last_task") or ""),
    )

    get_active_store().set(project_id, reason="created")

    return {
        "success": True,
        "project_id": record.id,
        "project_name": record.name,
        "workspace_path": record.workspace,
        "mode": "create",
    }


# ---------------------------------------------------------
# Active / current project
# ---------------------------------------------------------

@router.get("/active/current", summary="Get the active project")
def get_active_workspace(current_user: str = Depends(get_generate_user_id)):
    active = get_active_store().get()
    if active is None:
        return {"active": None, "project": None}

    registry = _registry()
    record = registry.get(str(active.get("project_id") or ""))
    if record is None:
        return {"active": active, "project": None, "stale": True}
    if not _is_owned_by(record, current_user):
        return {"active": None, "project": None}

    return {"active": active, "project": _summary_payload(record)}


@router.post("/active/select", summary="Set the active project")
def select_active_workspace(
    data: dict,
    current_user: str = Depends(get_generate_user_id),
):
    project_id = str((data or {}).get("project_id") or "").strip()
    if not project_id:
        raise HTTPException(status_code=400, detail="project_id is required.")

    registry = _registry()
    record = _require_owned_project(registry, project_id, current_user)
    registry.assert_editable(project_id)

    active = get_active_store().set(project_id, reason="selected")
    return {"success": True, "active": active, "project": _summary_payload(record)}


@router.delete("/active/current", summary="Clear the active project")
def clear_active_workspace(current_user: str = Depends(get_generate_user_id)):
    active = get_active_store().get()
    if active:
        registry = _registry()
        pid = str(active.get("project_id") or "")
        record = registry.get(pid)
        if record is not None and not _is_owned_by(record, current_user):
            raise HTTPException(
                status_code=403,
                detail=f"Project '{pid}' is not owned by the current user.",
            )
    get_active_store().clear()
    return {"success": True, "active": None}


@router.post("/resolve", summary="Resolve a follow-up to one project")
def resolve_workspace(
    data: dict | None = None,
    current_user: str = Depends(get_generate_user_id),
):
    """Resolve "modify this project" style follow-ups.

    Body: ``{"project_id"?, "reference"?}``. Falls back to the
    active project, then to the single project when only one
    exists. Returns 409 ``selection_required`` when ambiguous.
    """

    data = data or {}
    project_id, mode = _resolve_or_active(
        project_id=str(data.get("project_id") or "").strip() or None,
        reference=str(data.get("reference") or data.get("project_reference") or ""),
        current_user=current_user,
    )
    return {"project_id": project_id, "mode": mode}


# ---------------------------------------------------------
# Project details
# ---------------------------------------------------------

@router.get("/{project_id}", summary="Project metadata + status + evaluation")
def get_workspace(
    project_id: str,
    current_user: str = Depends(get_generate_user_id),
):
    return _project_details(project_id, current_user)


# ---------------------------------------------------------
# File tree + inspect
# ---------------------------------------------------------

@router.get("/{project_id}/files", summary="Safe project-relative file tree")
def get_workspace_files(
    project_id: str,
    tree: bool = False,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(
        _registry(), project_id, current_user, validate_workspace=True
    )
    try:
        files = workspace_service.list_files(project_id)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc

    payload: dict = {
        "project_id": project_id,
        "files": [f["path"] for f in files],
        "details": files,
        "count": len(files),
    }
    if tree:
        try:
            payload["tree"] = workspace_service.file_tree(project_id)
        except (ProjectNotFound, ProjectPathError) as exc:
            raise _http_not_found(exc) from exc
    return payload


@router.get("/{project_id}/inspect", summary="Inspect one directory level")
def inspect_workspace(
    project_id: str,
    path: str = "",
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(
        _registry(), project_id, current_user, validate_workspace=True
    )
    try:
        return workspace_service.inspect_directory(project_id, path)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise _http_not_found(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------
# Safe file operations (all workspace-relative)
# ---------------------------------------------------------

@router.get("/{project_id}/files/{file_path:path}", summary="Read a file")
def read_workspace_file(
    project_id: str,
    file_path: str,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(
        _registry(), project_id, current_user, validate_workspace=True
    )
    try:
        return workspace_service.read_file(project_id, file_path)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc
    except FileNotFoundError as exc:
        raise _http_not_found(f"File not found: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc


@router.post(
    "/{project_id}/files",
    summary="Create a file (fails if exists)",
    dependencies=[Depends(confirmation_required("create-file"))],
)
def create_workspace_file(
    project_id: str,
    data: dict,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(_registry(), project_id, current_user)
    rel = str((data or {}).get("path") or "").strip()
    content = str((data or {}).get("content") or "")
    if not rel:
        raise HTTPException(status_code=400, detail="path is required.")
    try:
        return workspace_service.create_file(project_id, rel, content)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=f"File exists: {exc}") from exc


@router.put(
    "/{project_id}/files/{file_path:path}",
    summary="Write a file",
    dependencies=[Depends(confirmation_required("write-file"))],
)
def write_workspace_file(
    project_id: str,
    file_path: str,
    data: dict,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(_registry(), project_id, current_user)
    content = str((data or {}).get("content") or "")
    try:
        return workspace_service.write_file(project_id, file_path, content)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc


@router.patch(
    "/{project_id}/files/{file_path:path}",
    summary="Patch a file",
    dependencies=[Depends(confirmation_required("patch-file"))],
)
def patch_workspace_file(
    project_id: str,
    file_path: str,
    data: dict,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(_registry(), project_id, current_user)
    data = data or {}
    old = str(data.get("old") or "")
    new = str(data.get("new") or "")
    replace_all = bool(data.get("replace_all", False))
    try:
        return workspace_service.patch_file(
            project_id, file_path, old, new, replace_all=replace_all
        )
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc
    except FileNotFoundError as exc:
        raise _http_not_found(f"File not found: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.delete(
    "/{project_id}/files/{file_path:path}",
    summary="Delete a file",
    dependencies=[Depends(confirmation_required("delete-file"))],
)
def delete_workspace_file(
    project_id: str,
    file_path: str,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(_registry(), project_id, current_user)
    try:
        return workspace_service.delete_file(project_id, file_path)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc
    except FileNotFoundError as exc:
        raise _http_not_found(f"File not found: {exc}") from exc


@router.post(
    "/{project_id}/files-move",
    summary="Move / rename a file",
    dependencies=[Depends(confirmation_required("move-file"))],
)
def move_workspace_file(
    project_id: str,
    data: dict,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(_registry(), project_id, current_user)
    data = data or {}
    src = str(data.get("source") or data.get("src") or "").strip()
    dest = str(data.get("destination") or data.get("dest") or "").strip()
    if not src or not dest:
        raise HTTPException(
            status_code=400, detail="source and destination are required."
        )
    try:
        return workspace_service.move_file(
            project_id, src, dest, overwrite=bool(data.get("overwrite", False))
        )
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc
    except FileNotFoundError as exc:
        raise _http_not_found(f"File not found: {exc}") from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=f"Exists: {exc}") from exc


# ---------------------------------------------------------
# Evaluation
# ---------------------------------------------------------

@router.get("/{project_id}/evaluation", summary="Latest evaluation (no re-run)")
def get_evaluation(
    project_id: str,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(
        _registry(), project_id, current_user, validate_workspace=True
    )
    try:
        return evaluation_engine.evaluate(project_id)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc


@router.post("/{project_id}/evaluate", summary="Evaluate now (no re-run)")
def run_evaluation(
    project_id: str,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(_registry(), project_id, current_user)
    try:
        result = evaluation_engine.evaluate(project_id)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc
    return {"success": result["passed"], **result}


@router.post(
    "/{project_id}/repair",
    summary="Evaluate + recommend repair",
    dependencies=[Depends(confirmation_required("repair-project"))],
)
def repair_advice(
    project_id: str,
    data: dict | None = None,
    current_user: str = Depends(get_generate_user_id),
):
    """Evaluate → repair → re-evaluate helper.

    Does not duplicate the execution controller: it evaluates the
    persisted state, and when a fix is needed returns the exact
    ``/api/generate-stream`` payload the client should submit to
    run the Planner→Coder→Executor→Reviewer→Fixer loop against
    this project, followed by a re-evaluation.
    """

    _require_owned_project(
        _registry(), project_id, current_user, validate_workspace=True
    )
    try:
        result = evaluation_engine.evaluate(project_id)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc

    if result["passed"]:
        return {
            "success": True,
            "evaluation": result,
            "repair_needed": False,
            "message": "Project already passes evaluation.",
        }

    hint = (data or {}).get("request") or "; ".join(result["gaps"][:5])
    repair_prompt = (
        f"Fix project '{project_id}': {hint}. "
        "Repair only the failing files, preserve unrelated files, "
        "then re-run validation and tests."
    )
    return {
        "success": True,
        "evaluation": result,
        "repair_needed": True,
        "next_action": result["next_action"],
        "repair_request": {
            "endpoint": "/api/generate-stream",
            "method": "POST",
            "body": {"project_id": project_id, "prompt": repair_prompt},
        },
        "reevaluate": {
            "endpoint": f"/api/workspaces/{project_id}/evaluation",
            "method": "GET",
        },
    }


# ---------------------------------------------------------
# VS Code integration (inspect + open, scoped to the project)
# ---------------------------------------------------------

@router.get("/{project_id}/vscode", summary="VS Code + workspace inspection")
def inspect_vscode(
    project_id: str,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(
        _registry(), project_id, current_user, validate_workspace=True
    )
    opener = get_opener()
    try:
        return opener.inspect(project_id)
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc


@router.post("/{project_id}/vscode/open", summary="Open project in VS Code")
def open_workspace_vscode(
    project_id: str,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(
        _registry(), project_id, current_user, validate_workspace=True
    )
    opener = get_opener()
    try:
        return opener.open(project_id)
    except VSCodeUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "vscode_unavailable",
                "message": str(exc),
                **opener.availability(),
            },
        ) from exc
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc


@router.post("/{project_id}/vscode/open-file", summary="Open a file in VS Code")
def open_file_vscode(
    project_id: str,
    data: dict,
    current_user: str = Depends(get_generate_user_id),
):
    _require_owned_project(
        _registry(), project_id, current_user, validate_workspace=True
    )
    rel = str((data or {}).get("path") or "").strip()
    if not rel:
        raise HTTPException(status_code=400, detail="path is required.")
    opener = get_opener()
    try:
        return opener.open_file(project_id, rel)
    except VSCodeUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "vscode_unavailable",
                "message": str(exc),
                **opener.availability(),
            },
        ) from exc
    except ProjectPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProjectNotFound as exc:
        raise _http_not_found(exc) from exc
