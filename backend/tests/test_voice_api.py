"""Voice + core API wiring: routes mounted, lazy STT, clear TTS errors."""
import io
import wave
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from api.app import app

client = TestClient(app)


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] in ("healthy", "running")


def test_voice_health_endpoint():
    response = client.get("/voice/health")

    assert response.status_code == 200

    body = response.json()

    assert body["stt"] == "ready"
    assert body["tts_service"] in ("reachable", "unavailable")


def _silent_wav(seconds=1):
    frames = b"\x00\x00" * 16000 * seconds

    buf = io.BytesIO()

    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(frames)

    buf.seek(0)

    return buf


def test_speech_to_text_endpoint_wired():
    response = client.post(
        "/voice/speech-to-text",
        files={"audio": ("voice.wav", _silent_wav(), "audio/wav")},
    )

    assert response.status_code == 200
    assert "text" in response.json()


def test_text_to_speech_rejects_empty_text():
    response = client.post(
        "/voice/text-to-speech",
        json={"text": "   "},
    )

    assert response.status_code == 400


def test_text_to_speech_unavailable_service_is_clear(monkeypatch):
    monkeypatch.setattr(
        "api.voice.VOICE_SERVICE",
        "http://127.0.0.1:9/tts",
    )

    response = client.post(
        "/voice/text-to-speech",
        json={"text": "Hello from LoqAI"},
    )

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "Could not connect" in detail
    assert "Traceback" not in detail


def test_text_to_speech_uses_long_synthesis_timeout(monkeypatch):
    """First cold synthesis outlives the old 60s cap; the proxy must
    allow it instead of manufacturing a timeout 502."""
    import requests

    seen = {}

    class FakeResponse:
        status_code = 200
        content = b"RIFF....WAVE"

        def raise_for_status(self):
            return None

    def fake_post(url, json=None, timeout=None):
        seen["timeout"] = timeout
        assert timeout[1] > 60
        return FakeResponse()

    monkeypatch.setattr(requests, "post", fake_post)

    response = client.post(
        "/voice/text-to-speech",
        json={"text": "Hello from LoqAI"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert seen["timeout"] == (5, 300)


def test_text_to_speech_timeout_is_clear(monkeypatch):
    import requests

    def slow_post(*args, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "post", slow_post)

    response = client.post(
        "/voice/text-to-speech",
        json={"text": "Hello from LoqAI"},
    )

    assert response.status_code == 502
    assert "timed out" in response.json()["detail"].lower()


def test_text_to_speech_xtts_error_is_clear(monkeypatch):
    import requests

    def failing_post(*args, **kwargs):
        fake_resp = MagicMock()
        fake_resp.status_code = 500
        fake_resp.text = "Internal Server Error"
        raise requests.HTTPError("500 error", response=fake_resp)

    monkeypatch.setattr(requests, "post", failing_post)

    response = client.post(
        "/voice/text-to-speech",
        json={"text": "Hello from LoqAI"},
    )

    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "500" in detail
    assert "Traceback" not in detail
