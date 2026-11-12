"""Phase 3A: speech-to-text endpoint tests.

The Whisper provider is mocked everywhere — no model or microphone is
needed. Covers upload validation, size limits, provider failures and
temporary-file cleanup.
"""

import io
import os
import tempfile
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.voice import MAX_AUDIO_BYTES, router, speech_to_text  # noqa: F401


@pytest.fixture
def client(monkeypatch):
    """TestClient with only the voice router mounted."""
    app = FastAPI()
    app.include_router(router, prefix="/voice")
    return TestClient(app)


@pytest.fixture
def fake_stt(monkeypatch):
    """Replace the lazily created WhisperProvider with a stub."""
    stub = MagicMock()
    stub.transcribe = MagicMock(return_value="hello world")
    monkeypatch.setattr("api.voice.get_stt", lambda: stub)
    return stub


def _upload(client, name="voice.webm", content_type="audio/webm",
            content=b"fake-audio-bytes", fake_stt_ref=None):
    return client.post(
        "/voice/speech-to-text",
        files={"audio": (name, io.BytesIO(content), content_type)},
    )


def test_valid_upload_returns_transcript(client, fake_stt):
    r = _upload(client, fake_stt_ref=fake_stt)
    assert r.status_code == 200
    assert r.json() == {"text": "hello world"}
    fake_stt.transcribe.assert_called_once()


def test_empty_upload_rejected(client, fake_stt):
    r = _upload(client, content=b"")
    assert r.status_code == 400
    assert "Empty audio" in r.json()["detail"]
    fake_stt.assert_not_called()


def test_unsupported_file_type_rejected(client, fake_stt):
    r = _upload(client, name="notes.txt", content_type="text/plain")
    assert r.status_code == 415
    assert "Unsupported file type" in r.json()["detail"]
    fake_stt.assert_not_called()


def test_oversized_upload_rejected(client, fake_stt):
    r = _upload(
        client,
        content=b"x" * (MAX_AUDIO_BYTES + 1),
        content_type="audio/webm",
    )
    assert r.status_code == 413
    assert "too large" in r.json()["detail"]
    fake_stt.assert_not_called()


def test_stt_provider_unavailable(client, monkeypatch):
    def boom():
        raise RuntimeError("model load failed")

    monkeypatch.setattr("api.voice.get_stt", boom)
    r = _upload(client)
    assert r.status_code == 502
    assert "transcription failed" in r.json()["detail"].lower()


def test_stt_processing_failure(client, fake_stt):
    fake_stt.transcribe.side_effect = RuntimeError("corrupt audio stream")
    r = _upload(client)
    assert r.status_code == 502
    assert "transcription failed" in r.json()["detail"].lower()
    # The provider's internal error text must not leak to the client.
    assert "corrupt audio stream" not in r.json()["detail"]


def test_temp_file_cleaned_up_on_success(client, fake_stt, monkeypatch):
    created = []
    real_named = tempfile.NamedTemporaryFile

    def tracking_named(*args, **kwargs):
        handle = real_named(*args, **kwargs)
        created.append(handle.name)
        return handle

    monkeypatch.setattr("api.voice.tempfile.NamedTemporaryFile", tracking_named)
    r = _upload(client)
    assert r.status_code == 200
    assert created, "temp file should have been created"
    assert not any(os.path.exists(p) for p in created)


def test_temp_file_cleaned_up_on_failure(client, fake_stt, monkeypatch):
    created = []
    real_named = tempfile.NamedTemporaryFile

    def tracking_named(*args, **kwargs):
        handle = real_named(*args, **kwargs)
        created.append(handle.name)
        return handle

    monkeypatch.setattr("api.voice.tempfile.NamedTemporaryFile", tracking_named)
    fake_stt.transcribe.side_effect = RuntimeError("boom")
    r = _upload(client)
    assert r.status_code == 502
    assert created
    assert not any(os.path.exists(p) for p in created)


def test_transcription_requires_audio_part(client, fake_stt):
    r = client.post("/voice/speech-to-text", files={"not_audio": ("x.webm", b"xx", "audio/webm")})
    assert r.status_code in (400, 422)
