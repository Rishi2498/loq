from __future__ import annotations

import os
from pathlib import Path

# The wake phrase is fixed. openWakeWord can only detect a phrase it has a
# trained model for, so detection needs a model for exactly "Hey LOQ".
WAKE_PHRASE = "Hey LOQ"
THRESHOLD = 0.6


class WakeWordDetector:
    """
    Local wake-word detection for the exact phrase "Hey LOQ".

    Requires a licensed ONNX model trained for that phrase, supplied by the
    user via the LOQAI_WAKEWORD_MODEL environment variable (or the
    `model_path` argument). No model is bundled, invented or downloaded.

    Without a usable model the detector reports `available == False` with a
    `reason` and never fires, so callers fall back to push-to-talk instead
    of silently waiting for a wake word that can never be detected.
    """

    def __init__(self, model_path: str | None = None):
        self.wake_word = WAKE_PHRASE
        self.model = None
        self.available = False
        self.reason = ""
        self._key = ""

        path = model_path or os.environ.get("LOQAI_WAKEWORD_MODEL", "")

        if not path:
            self.reason = (
                "No 'Hey LOQ' ONNX model configured. Set "
                "LOQAI_WAKEWORD_MODEL to a licensed .onnx model trained "
                "for that phrase. Use push-to-talk meanwhile."
            )
            return

        if not Path(path).is_file():
            self.reason = f"Wake-word model not found: {path}"
            return

        try:
            import openwakeword  # optional, local-only dependency
        except ImportError:
            self.reason = (
                "openwakeword is not installed (it is also missing from "
                "requirements.txt)."
            )
            return

        try:
            self.model = openwakeword.Model(
                wakeword_models=[path],
                inference_framework="onnx",
            )
        except Exception as exc:  # bad/incompatible model file
            self.reason = f"Could not load wake-word model: {exc}"
            return

        # openWakeWord keys predictions by the model file's stem.
        self._key = Path(path).stem
        self.available = True

    def detect(self, audio_chunk) -> bool:
        if not self.available:
            return False

        predictions = self.model.predict(audio_chunk)

        return predictions.get(self._key, 0.0) > THRESHOLD
