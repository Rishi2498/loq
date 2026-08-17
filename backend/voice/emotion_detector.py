from __future__ import annotations

from textblob import TextBlob


class EmotionDetector:

    """
    Lightweight emotion detector.

    Uses sentiment until an audio model
    is integrated.
    """

    def detect_text(

        self,

        text,

    ):

        polarity = TextBlob(

            text

        ).sentiment.polarity

        if polarity > 0.4:

            return "happy"

        if polarity < -0.4:

            return "sad"

        return "neutral"