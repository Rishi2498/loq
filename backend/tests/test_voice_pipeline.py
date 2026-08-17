from unittest.mock import MagicMock

from voice.voice_pipeline import VoicePipeline


def test_pipeline():

    manager = MagicMock()

    conversation = MagicMock()

    manager.listen.return_value = "Hello"

    conversation.process.return_value = "Hi"

    pipeline = VoicePipeline(

        manager,

        conversation,

    )

    result = pipeline.process_once()

    assert result == "Hi"