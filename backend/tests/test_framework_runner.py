"""Resolution of framework executables from the active Python environment."""
import os
import sys
from types import SimpleNamespace

import pytest

from services.framework_runner import (
    _resolve_env_executable,
    FrameworkRunner,
)

default_server_port = FrameworkRunner.default_server_port


def _exe_suffix():
    return ".exe" if os.name == "nt" else ""


def _make_env(tmp_path, with_tool=True):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    py = bindir / ("python" + _exe_suffix())
    py.write_text("", encoding="utf-8")
    tool = None
    if with_tool:
        tool = bindir / ("uvicorn" + _exe_suffix())
        tool.write_text("", encoding="utf-8")
    return py, tool


def test_resolves_without_global_path(monkeypatch, tmp_path):
    """a. No global uvicorn on PATH -> still resolves from active env."""
    py, tool = _make_env(tmp_path, with_tool=True)
    monkeypatch.setattr(sys, "executable", str(py))
    monkeypatch.setenv("PATH", str(tmp_path))

    assert _resolve_env_executable("uvicorn") == str(tool)

    cmds = FrameworkRunner.get_run_commands(SimpleNamespace(framework="fastapi"))
    assert cmds[0][0] == str(tool)


def test_prefers_active_environment(monkeypatch, tmp_path):
    """b. Env executable wins over a global PATH entry."""
    py, tool = _make_env(tmp_path, with_tool=True)
    other = tmp_path / "other"
    other.mkdir()
    (other / ("uvicorn" + _exe_suffix())).write_text("", encoding="utf-8")
    monkeypatch.setattr(sys, "executable", str(py))
    monkeypatch.setenv("PATH", str(other))

    assert _resolve_env_executable("uvicorn") == str(tool)


def test_falls_back_when_missing_everywhere(monkeypatch, tmp_path):
    """c. Missing tool -> previous fallback behavior preserved."""
    py, _ = _make_env(tmp_path, with_tool=False)
    monkeypatch.setattr(sys, "executable", str(py))
    monkeypatch.setenv("PATH", str(tmp_path))

    assert _resolve_env_executable("uvicorn") is None
    cmds = FrameworkRunner.get_run_commands(SimpleNamespace(framework="fastapi"))
    assert cmds[0][0] == "uvicorn"


def test_default_server_ports():
    assert default_server_port("fastapi") == 8000
    assert default_server_port("unknown-framework") is None
