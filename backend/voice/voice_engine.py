from __future__ import annotations

from abc import ABC, abstractmethod


class BaseSpeechToText(ABC):

    @abstractmethod
    def transcribe(
        self,
        audio_path: str,
    ) -> str:
        ...


class BaseTextToSpeech(ABC):

    @abstractmethod
    def speak(
        self,
        text: str,
    ):
        ...

    @abstractmethod
    def save(
        self,
        text: str,
        path: str,
    ):
        ...