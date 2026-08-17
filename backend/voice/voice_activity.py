from __future__ import annotations

import numpy as np

from silero_vad import (
    load_silero_vad,
    get_speech_timestamps,
)


class VoiceActivityDetector:
    """
    Voice Activity Detection using Silero VAD.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
    ):

        self.sample_rate = sample_rate

        self.model = load_silero_vad()

    # ---------------------------------------------------------

    def contains_speech(
        self,
        audio_chunk: np.ndarray,
    ) -> bool:
        """
        Returns True if speech is detected.
        """

        if audio_chunk is None:

            return False

        if len(audio_chunk) == 0:

            return False

        # Flatten stereo → mono if required
        if audio_chunk.ndim > 1:

            audio_chunk = audio_chunk[:, 0]

        timestamps = get_speech_timestamps(

            audio_chunk,

            self.model,

            sampling_rate=self.sample_rate,

        )

        return len(timestamps) > 0