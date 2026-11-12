"""Phase 3B: text-to-speech endpoint tests.

``requests.post`` to the XTTS voice service is mocked everywhere — no
model is loaded and no audio is synthesized in these tests.
"""

from unittest.mock import MagicMock

import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.voice import MAX_TTS_CHARS, router


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router, prefix="/voice")
    return TestClient(app)


@pytest.fixture
def xtts(monkeypatch):
    """Fake voice-service HTTP client returning a WAV payload."""
    fake_response = MagicMock()
    fake_response.content = b"RIFF....WAVDATA"
    fake_response.raise_for_status = MagicMock()
    poster = MagicMock(return_value=fake_response)
    monkeypatch.setattr("api.voice.requests.post", poster)
    return poster


def _tts(client, text="hello there", **extra):
    payload = {"text": text, **extra}
    return client.post("/voice/text-to-speech", json=payload)


def test_valid_text_returns_wav_audio(client, xtts):
    r = _tts(client, "what tasks do I have today")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("audio/wav")
    assert r.content == b"RIFF....WAVDATA"
    # Only the text reaches the voice service.
    assert xtts.call_args.kwargs["json"] == {
        "text": "what tasks do I have today"
    }


def test_empty_text_rejected(client, xtts):
    r = _tts(client, "   ")
    assert r.status_code == 400
    assert "Missing 'text'" in r.json()["detail"]
    xtts.assert_not_called()


def test_oversized_text_rejected(client, xtts):
    r = _tts(client, "a" * (MAX_TTS_CHARS + 1))
    assert r.status_code == 400
    assert "too long" in r.json()["detail"]
    xtts.assert_not_called()


def test_invalid_voice_option_not_forwarded(client, xtts):
    """The contract is text-only: client-sent voice/model fields are
    never forwarded to the voice service (server-side voice config)."""
    r = _tts(client, "hi", voice="../../etc/passwd", model="evil")
    assert r.status_code == 200
    assert xtts.call_args.kwargs["json"] == {"text": "hi"}


def test_tts_service_unavailable(client, monkeypatch):
    monkeypatch.setattr(
        "api.voice.requests.post",
        MagicMock(side_effect=requests.ConnectionError("refused")),
    )
    r = _tts(client)
    assert r.status_code == 502
    assert "Could not connect" in r.json()["detail"]


def test_tts_timeout(client, monkeypatch):
    monkeypatch.setattr(
        "api.voice.requests.post",
        MagicMock(side_effect=requests.Timeout("timed out")),
    )
    r = _tts(client)
    assert r.status_code == 502
    assert "timed out" in r.json()["detail"].lower()


def test_tts_provider_failure(client, xtts):
    error_response = MagicMock()
    error_response.status_code = 500
    error_response.text = "CUDA out of memory"
    error = requests.HTTPError("500", response=error_response)
    xtts.side_effect = error
    r = _tts(client)
    assert r.status_code == 502
    # Internal provider errors must not leak raw details to clients.
    assert "CUDA" not in r.json()["detail"]


def test_no_audio_written_to_backend_disk(client, xtts, tmp_path, monkeypatch):
    """The route streams bytes through; it must not persist audio."""
    monkeypatch.chdir(tmp_path)
    r = _tts(client, "streamed straight through")
    assert r.status_code == 200
    assert list(tmp_path.iterdir()) == []
