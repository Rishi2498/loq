from __future__ import annotations

import os
import tempfile

from voice.voice_engine import BaseTextToSpeech

VOICE_SERVICE = os.environ.get(
    "LOQAI_VOICE_SERVICE",
    "http://127.0.0.1:8001/tts",
)


class LocalXTTSProvider(BaseTextToSpeech):
    """Local-only TTS: talks to the XTTS service on this machine."""

    def __init__(self, url: str = VOICE_SERVICE):
        self.url = url

    def save(self, text: str, path: str):
        import requests

        response = requests.post(
            self.url, json={"text": text}, timeout=(5, 300)
        )
        response.raise_for_status()

        with open(path, "wb") as f:
            f.write(response.content)

        return path

    def speak(self, text: str):
        temp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        temp.close()

        return self.save(text, temp.name)
