import os

from voice.providers.whisper_provider import WhisperProvider


class ProviderFactory:

    @staticmethod
    def create_stt():
        # faster-whisper runs locally.
        return WhisperProvider()

    @staticmethod
    def create_tts():
        # Local-only by default. Cloud Edge TTS sends the text to
        # Microsoft, so it needs an explicit opt-in.
        if os.environ.get("LOQAI_ALLOW_CLOUD_TTS") == "1":
            from voice.providers.edge_provider import EdgeProvider
            return EdgeProvider()

        from voice.providers.local_xtts_provider import LocalXTTSProvider
        return LocalXTTSProvider()
