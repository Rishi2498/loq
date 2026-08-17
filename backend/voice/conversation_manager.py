from __future__ import annotations

from collaboration.collaboration_engine import CollaborationEngine
from voice.voice_memory import VoiceMemory
from voice.emotion_detector import EmotionDetector


class ConversationManager:
    """
    Handles the complete conversation lifecycle.
    """

    def __init__(
        self,
        collaboration_engine: CollaborationEngine,
        voice_memory: VoiceMemory,
        emotion_detector: EmotionDetector,
    ):

        self.engine = collaboration_engine
        self.memory = voice_memory
        self.emotion = emotion_detector

    # ---------------------------------------------------------

    def process(
        self,
        transcript: str,
    ) -> str:

        transcript = transcript.strip()

        if not transcript:
            return ""

        emotion = self.emotion.detect_text(
            transcript
        )

        response = self.engine.chat(
            transcript
        )

        self.memory.save(
            user=transcript,
            assistant=response,
        )

        return response

    # ---------------------------------------------------------

    def history(self):

        return self.memory.recent()

    # ---------------------------------------------------------

    def clear(self):

        self.memory.clear()