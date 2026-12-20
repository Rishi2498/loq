from __future__ import annotations

import subprocess
from pathlib import Path

from services.project_registry import (
    ProjectRegistry,
    ProjectNotFound,
    ProjectPathError,
    get_registry,
)
from services.path_safety import resolve_within


class WorkspaceService:
    """
    Safe project workspace API.

    All filesystem operations are scoped to a registered
    LoqAI project. Every path is workspace-relative and resolved
    through ``resolve_within`` so ``..`` traversal and absolute
    paths are rejected before touching the disk.
    """

    EXCLUDED_DIRS = {
        ".git",
        ".loq",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
    }

    #: Refuse to inline files larger than this into API responses.
    MAX_READ_BYTES = 512 * 1024

    def __init__(
        self,
        registry: ProjectRegistry | None = None,
    ):
        self.registry = registry or get_registry()

    # ---------------------------------------------------------
    # Project
    # ---------------------------------------------------------

    def workspace(self, project_id: str) -> Path:
        return self.registry.workspace_for(project_id)

    # ---------------------------------------------------------
    # File path
    # ---------------------------------------------------------

    def file_path(
        self,
        project_id: str,
        relative_path: str,
    ) -> Path:

        workspace = self.registry.workspace_for(project_id)

        try:
            return resolve_within(
                workspace,
                relative_path,
            )

        except Exception as exc:
            raise ProjectPathError(
                f"Invalid file path: {relative_path}"
            ) from exc

    # ---------------------------------------------------------
    # List
    # ---------------------------------------------------------

    def list_files(
        self,
        project_id: str,
    ) -> list[dict]:

        workspace = self.workspace(project_id)

        files = []

        for path in sorted(workspace.rglob("*")):

            if not path.is_file():
                continue

            relative = path.relative_to(workspace)

            if any(
                part in self.EXCLUDED_DIRS
                for part in relative.parts
            ):
                continue

            files.append(
                {
                    "path": relative.as_posix(),
                    "name": path.name,
                    "size": path.stat().st_size,
                }
            )

        return files

    # ---------------------------------------------------------
    # Read
    # ---------------------------------------------------------

    def read_file(
        self,
        project_id: str,
        relative_path: str,
        max_bytes: int | None = None,
    ) -> dict:

        path = self.file_path(
            project_id,
            relative_path,
        )

        if not path.is_file():
            raise FileNotFoundError(
                relative_path
            )

        size = path.stat().st_size
        limit = max_bytes or self.MAX_READ_BYTES

        if size > limit:
            raise ValueError(
                f"File '{relative_path}' is {size} bytes; "
                f"limit is {limit} bytes. Narrow the path."
            )

        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"File '{relative_path}' is not UTF-8 text."
            ) from exc

        return {
            "project_id": project_id,
            "path": relative_path,
            "content": content,
            "size": len(content.encode("utf-8")),
        }

    # ---------------------------------------------------------
    # File tree (safe, project-relative, nested)
    # ---------------------------------------------------------

    def file_tree(
        self,
        project_id: str,
    ) -> dict:
        """Nested tree of project-relative paths.

        Never exposes absolute filesystem paths. Excluded dirs
        (``.loq``, ``node_modules``, ...) are pruned.
        """

        workspace = self.workspace(project_id)

        root: dict = {
            "name": workspace.name,
            "path": "",
            "type": "directory",
            "children": [],
        }

        # path -> node for O(n) tree construction.
        nodes: dict[str, dict] = {"": root}

        for entry in sorted(self.list_files(project_id), key=lambda f: f["path"]):
            rel = entry["path"]
            parts = rel.split("/")
            parent_key = ""

            for depth, part in enumerate(parts):
                is_file = depth == len(parts) - 1
                key = "/".join(parts[: depth + 1])
                parent = nodes[parent_key]

                existing = next(
                    (c for c in parent["children"] if c["name"] == part),
                    None,
                )

                if existing is None:
                    existing = {
                        "name": part,
                        "path": key,
                        "type": "file" if is_file else "directory",
                        "size": entry["size"] if is_file else 0,
                        **({} if is_file else {"children": []}),
                    }
                    parent["children"].append(existing)
                    if not is_file:
                        nodes[key] = existing

                parent_key = key

        return root

    # ---------------------------------------------------------
    # Inspect directory (safe listing of one level)
    # ---------------------------------------------------------

    def inspect_directory(
        self,
        project_id: str,
        relative_path: str = "",
    ) -> dict:
        """List one directory level inside the workspace."""

        workspace = self.workspace(project_id)

        if not relative_path or relative_path in (".", "./"):
            target = workspace
            rel_posix = ""
        else:
            target = self.file_path(project_id, relative_path)
            rel_posix = Path(relative_path).as_posix()

        if not target.exists():
            raise FileNotFoundError(relative_path or ".")

        if not target.is_dir():
            raise ValueError(f"'{relative_path}' is not a directory.")

        entries = []

        for child in sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
            if child.name in self.EXCLUDED_DIRS:
                continue

            entries.append(
                {
                    "name": child.name,
                    "path": (
                        f"{rel_posix}/{child.name}".lstrip("/")
                        if rel_posix
                        else child.name
                    ),
                    "type": "file" if child.is_file() else "directory",
                    "size": child.stat().st_size if child.is_file() else 0,
                }
            )

        return {
            "project_id": project_id,
            "path": rel_posix,
            "entries": entries,
            "count": len(entries),
        }

    # ---------------------------------------------------------
    # Write
    # ---------------------------------------------------------

    def write_file(
        self,
        project_id: str,
        relative_path: str,
        content: str,
    ) -> dict:

        self.registry.assert_editable(project_id)

        path = self.file_path(
            project_id,
            relative_path,
        )

        existed = path.exists()

        if existed:
            backup_dir = (
                path.parent.parent
                / ".loq"
                / "backups"
            )

            backup_dir.mkdir(
                parents=True,
                exist_ok=True,
            )

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        path.write_text(
            content,
            encoding="utf-8",
        )

        return {
            "project_id": project_id,
            "path": relative_path,
            "created": not existed,
            "updated": existed,
            "size": path.stat().st_size,
        }

    # ---------------------------------------------------------
    # Create (fails when the file already exists -- preserves
    # user-created files instead of silently overwriting them)
    # ---------------------------------------------------------

    def create_file(
        self,
        project_id: str,
        relative_path: str,
        content: str = "",
    ) -> dict:

        self.registry.assert_editable(project_id)

        path = self.file_path(
            project_id,
            relative_path,
        )

        if path.exists():
            raise FileExistsError(relative_path)

        path.parent.mkdir(parents=True, exist_ok=True)

        path.write_text(content, encoding="utf-8")

        return {
            "project_id": project_id,
            "path": relative_path,
            "created": True,
            "updated": False,
            "size": path.stat().st_size,
        }

    # ---------------------------------------------------------
    # Patch (anchored string replacement; fails when the anchor
    # is missing or ambiguous so edits never apply blindly)
    # ---------------------------------------------------------

    def patch_file(
        self,
        project_id: str,
        relative_path: str,
        old: str,
        new: str,
        replace_all: bool = False,
    ) -> dict:

        self.registry.assert_editable(project_id)

        path = self.file_path(
            project_id,
            relative_path,
        )

        if not path.is_file():
            raise FileNotFoundError(relative_path)

        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"File '{relative_path}' is not UTF-8 text."
            ) from exc

        if not old:
            raise ValueError("Patch anchor 'old' must not be empty.")

        occurrences = content.count(old)

        if occurrences == 0:
            raise ValueError(
                f"Anchor not found in '{relative_path}'."
            )

        if occurrences > 1 and not replace_all:
            raise ValueError(
                f"Anchor matches {occurrences} locations in "
                f"'{relative_path}'; pass replace_all=true or "
                "narrow the anchor."
            )

        updated = (
            content.replace(old, new)
            if replace_all
            else content.replace(old, new, 1)
        )

        path.write_text(updated, encoding="utf-8")

        return {
            "project_id": project_id,
            "path": relative_path,
            "patched": True,
            "replacements": occurrences if replace_all else 1,
            "size": path.stat().st_size,
        }

    # ---------------------------------------------------------
    # Move / rename (both ends stay inside the workspace)
    # ---------------------------------------------------------

    def move_file(
        self,
        project_id: str,
        source: str,
        destination: str,
        overwrite: bool = False,
    ) -> dict:

        self.registry.assert_editable(project_id)

        src = self.file_path(project_id, source)
        dest = self.file_path(project_id, destination)

        if not src.exists():
            raise FileNotFoundError(source)

        if dest.exists() and not overwrite:
            raise FileExistsError(destination)

        dest.parent.mkdir(parents=True, exist_ok=True)
        src.replace(dest)

        return {
            "project_id": project_id,
            "source": source,
            "destination": destination,
            "moved": True,
        }

    # ---------------------------------------------------------
    # Delete
    # ---------------------------------------------------------

    def delete_file(
        self,
        project_id: str,
        relative_path: str,
    ) -> dict:

        self.registry.assert_editable(project_id)

        path = self.file_path(
            project_id,
            relative_path,
        )

        if not path.exists():
            raise FileNotFoundError(
                relative_path
            )

        path.unlink()

        return {
            "project_id": project_id,
            "path": relative_path,
            "deleted": True,
        }

    # ---------------------------------------------------------
    # Git diff
    # ---------------------------------------------------------

    def diff(
        self,
        project_id: str,
    ) -> dict:

        workspace = self.workspace(project_id)

        result = subprocess.run(
            [
                "git",
                "diff",
                "--",
                ".",
            ],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=30,
        )

        return {
            "project_id": project_id,
            "diff": result.stdout,
            "stderr": result.stderr,
            "exit_code": result.returncode,
        }