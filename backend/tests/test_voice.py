from voice.providers.edge_provider import EdgeProvider
from voice.providers.whisper_provider import WhisperProvider


def test_voice_providers():

    stt = WhisperProvider()

    tts = EdgeProvider()

    assert stt is not None

    assert tts is not None