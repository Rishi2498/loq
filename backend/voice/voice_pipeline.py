from __future__ import annotations


class VoicePipeline:
    """
    Complete voice processing pipeline.
    """

    def __init__(
        self,
        voice_manager,
        conversation_manager,
    ):

        self.voice = voice_manager
        self.conversation = conversation_manager

    # ---------------------------------------------------------

    def process_once(self):

        transcript = self.voice.listen()

        if not transcript:
            return None

        response = self.conversation.process(
            transcript
        )

        self.voice.speak(response)

        return response

    # ---------------------------------------------------------

    def run(self):

        while True:

            self.process_once()