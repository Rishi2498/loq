from __future__ import annotations

from faster_whisper import WhisperModel

from voice.voice_engine import BaseSpeechToText


class SpeechToText(BaseSpeechToText):
    """
    Faster-Whisper Speech-to-Text Provider.
    """

    def __init__(
        self,
        model_name: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
    ):

        self.model = WhisperModel(
            model_name,
            device=device,
            compute_type=compute_type,
        )

    # -----------------------------------------------------

    def transcribe(
        self,
        audio_path: str,
    ) -> str:

        segments, _ = self.model.transcribe(audio_path)

        text = []

        for segment in segments:

            text.append(segment.text)

        return " ".join(text).strip()