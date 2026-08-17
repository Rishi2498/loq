from voice.providers.edge_provider import EdgeProvider
from voice.providers.whisper_provider import WhisperProvider


class ProviderFactory:

    @staticmethod
    def create_stt():

        return WhisperProvider()

    @staticmethod
    def create_tts():

        return EdgeProvider()