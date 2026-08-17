from __future__ import annotations

import asyncio
import tempfile

import edge_tts

from voice.voice_engine import BaseTextToSpeech

class EdgeProvider(BaseTextToSpeech):

    DEFAULT_VOICE = "en-US-JennyNeural"

    def __init__(
        self,
        voice: str = DEFAULT_VOICE,
    ):
        self.voice = voice

    async def _generate(
        self,
        text: str,
        output: str,
    ):
        communicate = edge_tts.Communicate(
            text,
            self.voice,
        )

        await communicate.save(output)

    # -------------------------------
    # NEW METHOD
    # -------------------------------

    def generate(
        self,
        text: str,
    ) -> str:

        return self.synthesize(text)

    # -------------------------------

    def synthesize(
        self,
        text: str,
    ) -> str:

        temp = tempfile.NamedTemporaryFile(
            suffix=".mp3",
            delete=False,
        )

        asyncio.run(
            self._generate(
                text,
                temp.name,
            )
        )

        return temp.name

    def speak(
        self,
        text: str,
    ):

        return self.synthesize(text)

    async def save(
        self,
        text,
        output_file,
    ):

        communicate = edge_tts.Communicate(
            text,
            self.voice,
        )

        await communicate.save(output_file)

        return output_file