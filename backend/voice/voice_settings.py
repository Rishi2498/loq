from dataclasses import dataclass


@dataclass
class VoiceSettings:

    # Voice

    provider: str = "edge"

    voice: str = "en-US-JennyNeural"

    language: str = "en"

    speech_rate: float = 1.0

    volume: float = 1.0

    pitch: int = 0

    # Recording

    sample_rate: int = 16000

    channels: int = 1

    chunk_size: int = 1024

    silence_timeout: float = 2.0

    # Assistant

    wake_word: str = "Hey LOQ"
    wake_word_model: str = ""      # path to a licensed .onnx model
    push_to_talk: bool = True      # always available, no wake word needed
    local_only: bool = True        # STT/TTS/wake word never leave the machine

    auto_listen: bool = True

    interrupt_enabled: bool = True