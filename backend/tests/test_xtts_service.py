"""XTTS service: readiness without synthesis, eager lifespan load."""
import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

VOICE_DIR = (
    Path(__file__).resolve().parent.parent.parent / "voice_service"
)


def load_xtts_app(monkeypatch, ready=False):
    clone_stub = types.ModuleType("clone")
    clone_stub.clone_voice = MagicMock(return_value="x.wav")
    clone_stub.get_tts = MagicMock()
    clone_stub.is_model_ready = MagicMock(return_value=ready)
    monkeypatch.setitem(sys.modules, "clone", clone_stub)
    for name in [m for m in sys.modules if m.startswith("xtts_app_")]:
        del sys.modules[name]
    spec = importlib.util.spec_from_file_location(
        "xtts_app_under_test", VOICE_DIR / "app.py",
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module, clone_stub


def test_readyz_reports_starting_without_synthesis(monkeypatch):
    module, clone_stub = load_xtts_app(monkeypatch, ready=False)
    from fastapi.testclient import TestClient

    response = TestClient(module.app).get("/readyz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "starting", "model_loaded": False,
    }
    # Readiness probe must never synthesize or load the model.
    clone_stub.get_tts.assert_not_called()
    clone_stub.clone_voice.assert_not_called()


def test_readyz_reports_ready(monkeypatch):
    module, clone_stub = load_xtts_app(monkeypatch, ready=True)
    from fastapi.testclient import TestClient

    response = TestClient(module.app).get("/readyz")

    assert response.json() == {
        "status": "ready", "model_loaded": True,
    }
    clone_stub.get_tts.assert_not_called()


def test_lifespan_loads_model_once(monkeypatch):
    module, clone_stub = load_xtts_app(monkeypatch, ready=True)
    from fastapi.testclient import TestClient

    with TestClient(module.app):
        pass

    clone_stub.get_tts.assert_called_once()


def test_tts_endpoint_still_serves_audio(monkeypatch, tmp_path):
    module, clone_stub = load_xtts_app(monkeypatch, ready=True)
    wav = tmp_path / "out.wav"
    wav.write_bytes(b"RIFF....WAVE")
    clone_stub.clone_voice.return_value = str(wav)
    from fastapi.testclient import TestClient

    response = TestClient(module.app).post("/tts", json={"text": "Hi"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    clone_stub.clone_voice.assert_called_once_with("Hi")
