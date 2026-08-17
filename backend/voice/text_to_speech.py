from __future__ import annotations

from voice.voice_engine import BaseTextToSpeech


class TextToSpeech(BaseTextToSpeech):
    """
    Wrapper around different TTS providers.
    """

    def __init__(
        self,
        provider: BaseTextToSpeech,
    ):

        self.provider = provider

    # -----------------------------------------------------

    def speak(
        self,
        text: str,
    ):

        self.provider.speak(text)

    # -----------------------------------------------------

    def save(
        self,
        text: str,
        path: str,
    ):

        self.provider.save(
            text,
            path,
        )