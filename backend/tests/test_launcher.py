"""Launcher unit tests (all external processes/network mocked)."""
import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

LAUNCHER_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "launcher" / "loqai_launcher.py"
)


def load_launcher(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "loqai_launcher_under_test", LAUNCHER_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def test_ollama_already_running_is_reused(monkeypatch):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(mod, "ollama_running", lambda host: True)
    started = []
    monkeypatch.setattr(
        mod, "start_ollama_process",
        lambda path: started.append(path) or MagicMock(),
    )
    tracker = mod.ProcessTracker()
    assert mod.ensure_ollama({}, tracker, Path("/tmp")) == \
        "http://localhost:11434"
    assert started == []


def test_ollama_unavailable_starts_new_server(monkeypatch):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(mod, "ollama_running", lambda host: False)
    proc = MagicMock()
    proc.poll.return_value = None
    monkeypatch.setattr(mod, "start_ollama_process", lambda path: proc)
    monkeypatch.setattr(mod, "wait_for_http", lambda *a, **k: (True, {}))
    tracker = mod.ProcessTracker()
    mod.ensure_ollama({}, tracker, Path("/tmp"))
    assert tracker._entries == [("ollama", proc, True)]


def test_required_model_detected(monkeypatch):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(
        mod, "installed_model_names",
        lambda host: ["qwen3:8b", "qwen3", "nomic-embed-text"],
    )
    # Must not raise.
    mod.ensure_models("http://localhost:11434",
                      {"PLANNER_MODEL": "qwen3:8b"})


def test_missing_model_is_clear_error(monkeypatch, capsys):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(mod, "installed_model_names", lambda host: [])
    try:
        mod.ensure_models("http://x",
                          {"PLANNER_MODEL": "qwen3:8b"})
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("expected SystemExit")
    assert "ollama pull qwen3:8b" in capsys.readouterr().out


def test_backend_readiness_polling(monkeypatch):
    mod = load_launcher(monkeypatch)
    calls = {"n": 0}

    def flaky(url, timeout=5):
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("not up")
        return {"status": "running"}

    monkeypatch.setattr(mod, "http_get_json", flaky)
    ok, body = mod.wait_for_http("backend", "http://x/health", timeout=30)
    assert ok and body["status"] == "running"


def test_frontend_readiness_polling(monkeypatch):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(
        "urllib.request.urlopen",
        MagicMock(side_effect=ConnectionError("down")),
    )
    ok, _ = mod.wait_for_http_ok("frontend", "http://x/", timeout=3)
    assert ok is False


def _fake_project_root(monkeypatch, mod, tmp_path):
    exe = (tmp_path / "backend" / "venv" / "Scripts" / "python.exe")
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    monkeypatch.setattr(mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(
        mod, "BACKEND_DIR", tmp_path / "backend",
    )
    return exe


def test_healthy_backend_is_reused(monkeypatch, tmp_path):
    mod = load_launcher(monkeypatch)
    _fake_project_root(monkeypatch, mod, tmp_path)
    env = {"FASTAPI_PORT": "8000"}
    monkeypatch.setattr(mod, "backend_healthy", lambda port: True)
    spawned = []
    monkeypatch.setattr(
        mod, "start_backend_process",
        lambda *a, **k: spawned.append(True),
    )
    assert mod.ensure_backend(env, mod.ProcessTracker(), Path("/tmp")) == 8000
    assert spawned == []


def test_healthy_frontend_is_reused(monkeypatch):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(mod, "frontend_healthy", lambda port: True)
    spawned = []
    monkeypatch.setattr(
        mod, "start_frontend_process",
        lambda *a, **k: spawned.append(True),
    )
    assert mod.ensure_frontend({"FRONTEND_PORT": "5173"},
                               mod.ProcessTracker(), Path("/tmp")) == 5173
    assert spawned == []


def test_cleanup_only_stops_owned_processes():
    mod_path = LAUNCHER_PATH
    spec = importlib.util.spec_from_file_location("lt", mod_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    owned, foreign = MagicMock(), MagicMock()
    owned.poll.return_value = None
    tracker = mod.ProcessTracker()
    tracker.add("backend", owned, owned=True)
    tracker.add("ollama", foreign, owned=False)
    tracker.cleanup()
    assert owned.terminate.called
    assert not foreign.terminate.called


def test_partial_startup_cleanup(monkeypatch, tmp_path):
    mod = load_launcher(monkeypatch)
    _fake_project_root(monkeypatch, mod, tmp_path)
    backend_proc = MagicMock()
    backend_proc.poll.return_value = None
    monkeypatch.setattr(mod, "backend_healthy", lambda port: False)
    monkeypatch.setattr(mod, "tcp_reachable", lambda host, port: False)
    monkeypatch.setattr(
        mod, "start_backend_process",
        lambda *a, **k: backend_proc,
    )
    monkeypatch.setattr(
        mod, "wait_for_http", lambda *a, **k: (False, "never"),
    )
    tracker = mod.ProcessTracker()
    try:
        mod.ensure_backend({}, tracker, Path("/tmp"))
    except SystemExit:
        pass
    tracker.cleanup()
    assert backend_proc.terminate.called


def test_venv_python_used_without_activation(tmp_path):
    spec = importlib.util.spec_from_file_location("lt2", LAUNCHER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    exe = mod.venv_python(tmp_path)
    assert str(exe).endswith(
        str(Path("backend") / "venv" / "Scripts" / "python.exe")
    )
    assert "activate" not in str(exe).lower()

def test_env_override_wins_over_dotenv(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("lt3", LAUNCHER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("LOQAI_FASTAPI_PORT", "8010")
    assert mod.setting({"FASTAPI_PORT": "8000"}, "FASTAPI_PORT", "1") == "8010"
    monkeypatch.delenv("LOQAI_FASTAPI_PORT", raising=False)
    assert mod.setting({}, "FASTAPI_PORT", "1") == "1"


def test_occupied_non_loqai_port_fails_fast(monkeypatch, tmp_path, capsys):
    mod = load_launcher(monkeypatch)
    _fake_project_root(monkeypatch, mod, tmp_path)
    monkeypatch.setattr(mod, "backend_healthy", lambda port: False)
    monkeypatch.setattr(mod, "tcp_reachable", lambda host, port: True)
    spawned = []
    monkeypatch.setattr(
        mod, "start_backend_process",
        lambda *a, **k: spawned.append(True),
    )
    try:
        mod.ensure_backend({}, mod.ProcessTracker(), tmp_path)
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("expected SystemExit")
    assert spawned == []
    assert "already in use" in capsys.readouterr().out


def test_backend_uses_production_server_module(monkeypatch, tmp_path):
    mod = load_launcher(monkeypatch)
    _fake_project_root(monkeypatch, mod, tmp_path)
    seen = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            seen["cmd"] = cmd
            seen["cwd"] = kwargs.get("cwd")

        def poll(self):
            return None

    monkeypatch.setattr(mod.subprocess, "Popen", FakePopen)
    mod.start_backend_process(
        tmp_path / "backend" / "venv" / "Scripts" / "python.exe",
        8000,
        tmp_path,
    )
    assert "api.server:app" in seen["cmd"]
    assert seen["cmd"][1:3] == ["-m", "uvicorn"]
    assert str(seen["cwd"]).endswith("backend")


def test_describe_port_owner_free_port_never_raises():
    import subprocess
    spec = importlib.util.spec_from_file_location("lt4", LAUNCHER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    info = mod.describe_port_owner(54399)
    assert info["reachable"] is False
    assert info["pid"] is None


def test_describe_port_owner_reports_occupant():
    import socket
    import subprocess
    spec = importlib.util.spec_from_file_location("lt5", LAUNCHER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    try:
        info = mod.describe_port_owner(sock.getsockname()[1])
    finally:
        sock.close()
    assert info["reachable"] is True
    # PID/process resolution is best-effort; only type is asserted.
    assert info["pid"] is None or info["pid"].isdigit()


def test_conflict_message_names_pid_and_recovery(monkeypatch, tmp_path,
                                                 capsys):
    mod = load_launcher(monkeypatch)
    _fake_project_root(monkeypatch, mod, tmp_path)
    monkeypatch.setattr(mod, "backend_healthy", lambda port: False)
    monkeypatch.setattr(
        mod, "describe_port_owner",
        lambda port: {"reachable": True, "pid": "4242",
                      "process": "python.exe"},
    )
    spawned = []
    monkeypatch.setattr(
        mod, "start_backend_process",
        lambda *a, **k: spawned.append(True),
    )
    try:
        mod.ensure_backend({}, mod.ProcessTracker(), tmp_path)
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("expected SystemExit")
    assert spawned == []
    out = capsys.readouterr().out
    assert "4242" in out
    assert "python.exe" in out
    assert "taskkill" in out
    assert "LOQAI_FASTAPI_PORT" in out


def test_vite_receives_backend_url(monkeypatch, tmp_path):
    mod = load_launcher(monkeypatch)
    _fake_project_root(monkeypatch, mod, tmp_path)
    (tmp_path / "frontend" / "package.json").parent.mkdir(
        parents=True, exist_ok=True)
    (tmp_path / "frontend" / "package.json").write_text(
        "{}", encoding="utf-8")
    monkeypatch.setattr(mod, "FRONTEND_DIR", tmp_path / "frontend")
    monkeypatch.setattr(mod.shutil, "which", lambda name: "npm")
    seen = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            seen["env"] = kwargs.get("env", {})

        def poll(self):
            return None

    monkeypatch.setattr(mod.subprocess, "Popen", FakePopen)
    try:
        mod.start_frontend_process(5174, tmp_path)
    except TypeError:
        pass
    assert seen["env"].get("VITE_BACKEND_URL") == \
        "http://127.0.0.1:8000"


def test_vite_backend_url_follows_custom_port(monkeypatch, tmp_path):
    mod = load_launcher(monkeypatch)
    _fake_project_root(monkeypatch, mod, tmp_path)
    (tmp_path / "frontend").mkdir(parents=True, exist_ok=True)
    (tmp_path / "frontend" / "package.json").write_text(
        "{}", encoding="utf-8")
    monkeypatch.setattr(mod, "FRONTEND_DIR", tmp_path / "frontend")
    monkeypatch.setattr(mod.shutil, "which", lambda name: "npm")
    seen = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            seen["env"] = kwargs.get("env", {})

        def poll(self):
            return None

    monkeypatch.setattr(mod.subprocess, "Popen", FakePopen)
    mod.start_frontend_process(5174, tmp_path, backend_port=8010)
    assert seen["env"].get("VITE_BACKEND_URL") == \
        "http://127.0.0.1:8010"


def _fake_voice_root(monkeypatch, mod, tmp_path):
    exe = (tmp_path / "voice_service" / "vvenv" / "Scripts" / "python.exe")
    exe.parent.mkdir(parents=True)
    exe.write_text("", encoding="utf-8")
    (tmp_path / "voice_service" / "app.py").write_text(
        "", encoding="utf-8")
    monkeypatch.setattr(mod, "VOICE_DIR", tmp_path / "voice_service")
    return exe


def test_healthy_xtts_is_reused(monkeypatch, tmp_path):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(mod, "xtts_healthy", lambda: True)
    spawned = []
    monkeypatch.setattr(
        mod, "start_xtts_process",
        lambda *a, **k: spawned.append(True),
    )
    assert mod.ensure_xtts({}, mod.ProcessTracker(), tmp_path) == 8001
    assert spawned == []


def test_xtts_starts_with_exact_command(monkeypatch, tmp_path):
    mod = load_launcher(monkeypatch)
    _fake_voice_root(monkeypatch, mod, tmp_path)
    monkeypatch.setattr(mod, "xtts_healthy", lambda: False)
    monkeypatch.setattr(
        mod, "describe_port_owner",
        lambda port: {"reachable": False, "pid": None, "process": None},
    )
    monkeypatch.setattr(
        mod, "wait_for_http",
        lambda *a, **k: (True, {"status": "ready",
                                "model_loaded": True}),
    )
    seen = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            seen["cmd"] = cmd
            seen["cwd"] = kwargs.get("cwd")
            seen["proc"] = self

        def poll(self):
            return None

    monkeypatch.setattr(mod.subprocess, "Popen", FakePopen)
    tracker = mod.ProcessTracker()
    assert mod.ensure_xtts({}, tracker, tmp_path) == 8001
    exe = str(tmp_path / "voice_service" / "vvenv"
              / "Scripts" / "python.exe")
    assert seen["cmd"] == [
        exe, "-m", "uvicorn", "app:app",
        "--host", "127.0.0.1", "--port", "8001",
    ]
    assert seen["cwd"] == str(tmp_path / "voice_service")
    assert tracker._entries == [("xtts", seen["proc"], True)]


def test_xtts_child_uses_utf8_stdio(monkeypatch, tmp_path):
    """Coqui print()s synthesized sentences; cp1252 consoles crash on
    emoji (XTTS 500 -> backend 502). The child env must force UTF-8."""
    mod = load_launcher(monkeypatch)
    _fake_voice_root(monkeypatch, mod, tmp_path)
    seen = {}

    class FakePopen:
        def __init__(self, cmd, **kwargs):
            seen["env"] = kwargs.get("env", {})

        def poll(self):
            return None

    monkeypatch.setattr(mod.subprocess, "Popen", FakePopen)
    mod.start_xtts_process(tmp_path)
    assert seen["env"].get("PYTHONUTF8") == "1"
    assert seen["env"].get("PYTHONIOENCODING") == "utf-8"


def test_xtts_conflict_fails_fast_without_spawning(monkeypatch, tmp_path,
                                                   capsys):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(mod, "xtts_healthy", lambda: False)
    monkeypatch.setattr(
        mod, "describe_port_owner",
        lambda port: {"reachable": True, "pid": "4242",
                      "process": "python.exe"},
    )
    spawned = []
    monkeypatch.setattr(
        mod, "start_xtts_process",
        lambda *a, **k: spawned.append(True),
    )
    try:
        mod.ensure_xtts({}, mod.ProcessTracker(), tmp_path)
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("expected SystemExit")
    assert spawned == []
    out = capsys.readouterr().out
    assert "8001" in out
    assert "4242" in out


def test_xtts_missing_venv_is_config_error(monkeypatch, tmp_path, capsys):
    mod = load_launcher(monkeypatch)
    monkeypatch.setattr(mod, "VOICE_DIR", tmp_path / "voice_service")
    monkeypatch.setattr(mod, "xtts_healthy", lambda: False)
    monkeypatch.setattr(
        mod, "describe_port_owner",
        lambda port: {"reachable": False, "pid": None, "process": None},
    )
    try:
        mod.ensure_xtts({}, mod.ProcessTracker(), tmp_path)
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("expected SystemExit")
    assert "vvenv" in capsys.readouterr().out


def test_xtts_owned_process_cleaned_up(monkeypatch, tmp_path):
    mod = load_launcher(monkeypatch)
    _fake_voice_root(monkeypatch, mod, tmp_path)
    monkeypatch.setattr(mod, "xtts_healthy", lambda: False)
    monkeypatch.setattr(
        mod, "describe_port_owner",
        lambda port: {"reachable": False, "pid": None, "process": None},
    )
    monkeypatch.setattr(
        mod, "wait_for_http",
        lambda *a, **k: (True, {"status": "ready",
                                "model_loaded": True}),
    )
    xtts_proc = MagicMock()
    xtts_proc.poll.return_value = None
    monkeypatch.setattr(
        mod, "start_xtts_process", lambda *a, **k: xtts_proc,
    )
    foreign = MagicMock()
    tracker = mod.ProcessTracker()
    tracker.add("other", foreign, owned=False)
    mod.ensure_xtts({}, tracker, tmp_path)
    tracker.cleanup()
    assert xtts_proc.terminate.called
    assert not foreign.terminate.called


def test_xtts_waits_until_model_ready(monkeypatch, tmp_path, capsys):
    """Readiness means model-loaded, not merely process-alive."""
    mod = load_launcher(monkeypatch)
    _fake_voice_root(monkeypatch, mod, tmp_path)
    monkeypatch.setattr(mod, "xtts_healthy", lambda: False)
    monkeypatch.setattr(
        mod, "describe_port_owner",
        lambda port: {"reachable": False, "pid": None, "process": None},
    )
    xtts_proc = MagicMock()
    xtts_proc.poll.return_value = None
    monkeypatch.setattr(
        mod, "start_xtts_process", lambda *a, **k: xtts_proc,
    )
    responses = iter([
        {"status": "starting", "model_loaded": False},
        {"status": "ready", "model_loaded": True},
    ])

    def fake_get_json(url, timeout=5):
        return next(responses)

    monkeypatch.setattr(mod, "http_get_json", fake_get_json)
    assert mod.ensure_xtts({}, mod.ProcessTracker(), tmp_path) == 8001
    out = capsys.readouterr().out
    assert "XTTS ready" in out


def test_xtts_never_ready_fails_without_false_ready(monkeypatch, tmp_path,
                                                    capsys):
    mod = load_launcher(monkeypatch)
    _fake_voice_root(monkeypatch, mod, tmp_path)
    monkeypatch.setattr(mod, "xtts_healthy", lambda: False)
    monkeypatch.setattr(
        mod, "describe_port_owner",
        lambda port: {"reachable": False, "pid": None, "process": None},
    )
    monkeypatch.setattr(
        mod, "wait_for_http", lambda *a, **k: (False, "timed out"),
    )
    monkeypatch.setattr(
        mod, "start_xtts_process", lambda *a, **k: MagicMock(),
    )
    try:
        mod.ensure_xtts({}, mod.ProcessTracker(), tmp_path)
    except SystemExit as exc:
        assert exc.code == 1
    else:
        raise AssertionError("expected SystemExit")
    out = capsys.readouterr().out
    assert "did not become ready" in out
    assert "XTTS ready" not in out
