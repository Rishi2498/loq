"""Canonical workspace containment checks.

Generated and repaired code must never be written outside the project
workspace it was assigned to. Before this module existed the guard
lived in ``FileWriter._resolve`` only, and the writer that Coder and
Fixer actually use (``SmartFileWriter``) had none at all -- so a
generated path such as ``../../evil.py`` or an absolute ``/etc/x`` was
written straight through.

Every writer, the project registry and the API routes resolve paths
through here so there is a single definition of "inside the
workspace".
"""

from __future__ import annotations

import os
from pathlib import Path


class PathSafetyError(ValueError):
    """Raised when a path would escape its allowed workspace."""


def _normcase(path: Path) -> str:
    """
    Comparison key that is case-insensitive on Windows.
    """

    text = str(path)

    return os.path.normcase(text) if os.name == "nt" else text


def resolve_within(root: str | Path, relative_path: str | Path) -> Path:
    """
    Resolve ``relative_path`` inside ``root`` or raise.

    Refuses absolute paths, parent traversal, and symlinks/junctions
    that point outside the workspace. The returned path is fully
    resolved, so callers can write to it directly.
    """

    root_path = Path(root).resolve()

    candidate = Path(relative_path)

    if candidate.is_absolute() or candidate.drive or candidate.root:
        raise PathSafetyError(
            f"Absolute paths are not allowed: {relative_path}"
        )

    target = (root_path / candidate).resolve()

    if not is_within(root_path, target):
        raise PathSafetyError(
            f"Path escapes the workspace: {relative_path}"
        )

    return target


def is_within(root: str | Path, target: str | Path) -> bool:
    """
    True when ``target`` is ``root`` itself or lives under it.
    """

    root_key = _normcase(Path(root).resolve())
    target_key = _normcase(Path(target).resolve())

    if target_key == root_key:
        return True

    return target_key.startswith(root_key + os.sep)


def safe_child(root: str | Path, name: str) -> Path:
    """
    Resolve a single direct child of ``root`` by name.

    Unlike :func:`resolve_within` this rejects nested paths, so a
    project id can never reach a sibling workspace or a file through
    a ``..`` segment.
    """

    candidate = Path(name)

    if candidate.is_absolute() or candidate.drive or candidate.root:
        raise PathSafetyError(
            f"Absolute paths are not allowed: {name}"
        )

    if len(candidate.parts) != 1 or candidate.parts[0] in ("", ".", ".."):
        raise PathSafetyError(
            f"Not a direct workspace name: {name}"
        )

    if candidate.parts[0] in (".loq", "projects"):
        raise PathSafetyError(f"Reserved workspace name: {name}")

    return resolve_within(root, candidate)