from __future__ import annotations

import openwakeword


class WakeWordDetector:
    """
    Wake word detection.
    """

    def __init__(
        self,
        wake_word: str = "loqai",
    ):

        self.wake_word = wake_word

        self.model = openwakeword.Model()

    # -----------------------------------------------------

    def detect(
        self,
        audio_chunk,
    ) -> bool:

        predictions = self.model.predict(audio_chunk)

        if self.wake_word in predictions:

            return predictions[self.wake_word] > 0.6

        return False