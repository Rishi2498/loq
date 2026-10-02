"""ExecutionService: finite vs long-running commands, cleanup, no orphans."""
from types import SimpleNamespace

import pytest

from models.project_info import ProjectInfo
from services import execution_service as es_module
from services.command_runner import CommandRunner
from services.execution_service import ExecutionService
from services.test_runner import TestRunner


class FakePopen:
    """Never spawns a real process."""

    def __init__(self, alive=True, returncode=0, out="", err=""):
        self._alive = alive
        self.returncode = None if alive else returncode
        self._out = out
        self._err = err
        self.args = ["fake-server"]
        self.terminated = False

    def poll(self):
        return None if self._alive else self.returncode

    def communicate(self, timeout=None):
        return self._out, self._err

    def terminate(self):
        self.terminated = True
        self._alive = False
        self.returncode = -15

    def kill(self):
        self.terminated = True
        self._alive = False
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


def _project(tmp_path):
    return ProjectInfo(framework="fastapi", root=str(tmp_path))


def _stub_tests(monkeypatch):
    monkeypatch.setattr(
        TestRunner,
        "run",
        staticmethod(
            lambda project: SimpleNamespace(
                success=True,
                exit_code=0,
                stdout="1 passed",
                stderr="",
            )
        ),
    )


def test_running_server_counts_as_success(monkeypatch, tmp_path):
    """d. A process alive after grace is a healthy launch, not a failure."""
    fake = FakePopen(alive=True)
    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "run",
        staticmethod(lambda project: fake),
    )
    _stub_tests(monkeypatch)

    report = ExecutionService.execute(_project(tmp_path))

    assert report.success is True
    assert fake.terminated is True  # e. cleaned up, no orphan


def test_missing_global_uvicorn_still_resolves(monkeypatch, tmp_path):
    """c (service level): resolution happens before spawn, no FileNotFoundError."""
    import services.framework_runner as fw

    monkeypatch.setattr(
        fw,
        "_resolve_env_executable",
        lambda name: str(tmp_path / "uvicorn"),
    )
    captured = {}

    class RecordingPopen(FakePopen):
        pass

    def fake_run(project):
        cmds = fw.FrameworkRunner.get_run_commands(project)
        captured["cmd"] = cmds[0]
        return FakePopen(alive=False, returncode=0, out="ok", err="")

    monkeypatch.setattr(fw.FrameworkRunner, "run", staticmethod(fake_run))
    _stub_tests(monkeypatch)

    report = ExecutionService.execute(_project(tmp_path))

    assert captured["cmd"][0] == str(tmp_path / "uvicorn")
    assert report.success is True


def test_finite_command_behavior_preserved(monkeypatch, tmp_path):
    """f. Finite commands still judged by exit code + captured output."""
    fake = FakePopen(alive=False, returncode=0, out="hello", err="")
    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "run",
        staticmethod(lambda project: fake),
    )
    _stub_tests(monkeypatch)

    report = ExecutionService.execute(_project(tmp_path))

    assert report.success is True
    assert report.stdout == "hello"
    assert report.exit_code == 0


def test_finite_failure_reported(monkeypatch, tmp_path):
    fake = FakePopen(alive=False, returncode=1, out="", err="boom")
    monkeypatch.setattr(
        es_module.FrameworkRunner,
        "run",
        staticmethod(lambda project: fake),
    )
    _stub_tests(monkeypatch)

    report = ExecutionService.execute(_project(tmp_path))

    assert report.success is False
    assert "boom" in report.stderr


def test_real_finite_command_still_works(tmp_path):
    """f (live): real foreground execution contract unchanged."""
    import sys

    report = CommandRunner.run(
        [sys.executable, "-c", "print('hi')"],
        cwd=str(tmp_path),
        timeout=60,
    )

    assert report.success is True
    assert "hi" in report.stdout
