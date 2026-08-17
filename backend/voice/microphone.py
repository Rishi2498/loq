from __future__ import annotations

import tempfile

import numpy as np

import sounddevice as sd
import soundfile as sf

from voice.voice_activity import VoiceActivityDetector


class Microphone:
    """
    Records audio from the microphone.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
        block_size: int = 1024,
        silence_seconds: float = 2.0,
    ):

        self.sample_rate = sample_rate

        self.channels = channels

        self.block_size = block_size

        self.silence_seconds = silence_seconds

        self.vad = VoiceActivityDetector(sample_rate)

    # ---------------------------------------------------------

    def record_until_silence(self) -> str:
        """
        Record until silence is detected.

        Returns
        -------
        Path to temporary WAV file.
        """

        frames = []

        silence_counter = 0

        max_silence_blocks = int(

            (self.sample_rate * self.silence_seconds)

            / self.block_size

        )

        with sd.InputStream(

            samplerate=self.sample_rate,

            channels=self.channels,

            dtype="float32",

            blocksize=self.block_size,

        ) as stream:

            while True:

                audio, _ = stream.read(

                    self.block_size

                )

                frames.append(audio.copy())

                if self.vad.contains_speech(audio):

                    silence_counter = 0

                else:

                    silence_counter += 1

                if silence_counter >= max_silence_blocks:

                    break

        recording = np.concatenate(

            frames,

            axis=0,

        )

        temp = tempfile.NamedTemporaryFile(

            suffix=".wav",

            delete=False,

        )

        sf.write(

            temp.name,

            recording,

            self.sample_rate,

        )

        return temp.name