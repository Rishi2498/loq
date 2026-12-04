from __future__ import annotations

from voice.microphone import Microphone
from voice.audio_player import AudioPlayer
from voice.voice_settings import VoiceSettings

from voice.streaming_audio import StreamingAudio
from voice.voice_activity import VoiceActivityDetector
from voice.wake_word import WakeWordDetector
from voice.speech_to_text import SpeechToText
from voice.text_to_speech import TextToSpeech
from voice.interruption_manager import InterruptionManager
from voice.providers.provider_factory import ProviderFactory



class VoiceManager:
    """
    Central manager for all voice components.

    Responsibilities
    ----------------
    • Listen to the microphone
    • Detect wake word
    • Convert speech → text
    • Convert text → speech
    • Play generated audio
    """

    def __init__(self, settings: VoiceSettings | None = None):

        self.settings = settings or VoiceSettings()

        # --------------------------------------------------
        # Hardware
        # --------------------------------------------------

        self.microphone = Microphone(
            sample_rate=self.settings.sample_rate
        )

        self.player = AudioPlayer()

        # --------------------------------------------------
        # Streaming
        # --------------------------------------------------

        self.streaming = StreamingAudio(
            sample_rate=self.settings.sample_rate
        )

        self.vad = VoiceActivityDetector()

        # --------------------------------------------------
        # Voice AI
        # --------------------------------------------------

        self.wake_word = WakeWordDetector()

        self.stt = ProviderFactory.create_stt()

        self.tts = ProviderFactory.create_tts()

        # --------------------------------------------------
        # Runtime
        # --------------------------------------------------

        self.interrupt = InterruptionManager()

    # --------------------------------------------------

    def register_stt(self, provider):

        self.stt = provider

    # --------------------------------------------------

    def register_tts(self, provider):

        self.tts = provider

    # --------------------------------------------------

    def start(self):

        """
        Start continuous microphone streaming.
        """

        self.streaming.start()

    # --------------------------------------------------

    def stop(self):

        """
        Stop microphone streaming.
        """

        self.streaming.stop()

    # --------------------------------------------------

    def push_to_talk(self) -> str | None:
        """
        Push-to-talk: record immediately (no wake word needed) until
        silence, then transcribe locally. Works without a wake-word model.
        """
        audio_file = self.microphone.record_until_silence()

        if not audio_file:
            return None

        return self.stt.transcribe(audio_file)

    # --------------------------------------------------
    def listen(self) -> str | None:
        """
        Wait for the wake word, record until silence,
        transcribe the speech, and return the transcript.
        """

        while True:

            # --------------------------------------------------
            # Wait for incoming audio
            # --------------------------------------------------

            chunk = self.streaming.read_chunk()

            if chunk is None:
                continue

            # --------------------------------------------------
            # Ignore background noise
            # --------------------------------------------------

            if not self.vad.contains_speech(chunk):
                continue

            # --------------------------------------------------
            # Wait for wake word
            # --------------------------------------------------

            if not self.wake_word.detect(chunk):
                continue

            print("Wake word detected. Listening...")

            # --------------------------------------------------
            # Record complete speech
            # --------------------------------------------------

            audio_file = self.microphone.record_until_silence()

            if not audio_file:
                continue

            # --------------------------------------------------
            # Speech → Text
            # --------------------------------------------------

            transcript = self.stt.transcribe(audio_file)

            if transcript is None:
                continue

            transcript = transcript.strip()

            if transcript:

                print(f"User: {transcript}")

                return transcript
    # --------------------------------------------------

    def speak(self, text: str):

        """
        Convert text to speech and play it.
        """

        if not text:
            return

        audio = self.tts.synthesize(text)

        self.player.play(audio)

    # --------------------------------------------------

    def interrupt(self):

        """
        Stop current speech playback.
        """

        self.interrupt.interrupt()

        self.player.stop()

    # --------------------------------------------------

    def reset_interrupt(self):

        self.interrupt.clear()