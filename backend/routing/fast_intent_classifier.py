import re

from routing.intents import Intent


class FastIntentClassifier:

    def classify(self, text: str) -> Intent:

        text = text.lower().strip()

        # =================================================
        # CHAT
        # =================================================

        chat_patterns = [
            r"^\s*hi\s*$",
            r"^\s*hello\s*$",
            r"^\s*hey\s*$",
            r"^\s*hey hi\s*$",
            r"\bhow are you\b",
            r"\bwho are you\b",
            r"\bwhat are you\b",
            r"\btell me about yourself\b",
            r"\btell me about you\b",
        ]

        for pattern in chat_patterns:

            if re.search(pattern, text):

                return Intent.CHAT

        # =================================================
        # VOICE
        # =================================================

        voice_patterns = [
            r"\bvoice\b",
            r"\bspeech\b",
            r"\baudio\b",
            r"\btts\b",
            r"\bstt\b",
        ]

        for pattern in voice_patterns:

            if re.search(pattern, text):

                return Intent.VOICE

        # =================================================
        # REVIEW
        # =================================================

        review_patterns = [
            r"\breview\b",
            r"\brefactor\b",
            r"\bdebug\b",
            r"\bbug\b",
            r"\berror\b",
            r"\bfix\b",
            r"\bissue\b",
            r"\bexception\b",
        ]

        for pattern in review_patterns:

            if re.search(pattern, text):

                return Intent.REVIEW

        # =================================================
        # ARCHITECTURE
        # =================================================

        architecture_patterns = [
            r"\barchitecture\b",
            r"\bsystem design\b",
            r"\bmicroservice\b",
            r"\bworkflow\b",
            r"\barchitecture design\b",
        ]

        for pattern in architecture_patterns:

            if re.search(pattern, text):

                return Intent.ARCHITECTURE

        # =================================================
        # DOCUMENTATION
        # =================================================

        documentation_patterns = [
            r"\bdocumentation\b",
            r"\breadme\b",
            r"\bapi docs\b",
            r"\bexplain project\b",
        ]

        for pattern in documentation_patterns:

            if re.search(pattern, text):

                return Intent.DOCUMENTATION

        # =================================================
        # EXECUTION
        # =================================================

        execution_patterns = [
            r"\brun\b",
            r"\bexecute\b",
            r"\bterminal\b",
            r"\bcommand\b",
        ]

        for pattern in execution_patterns:

            if re.search(pattern, text):

                return Intent.EXECUTION

        # =================================================
        # CODING
        # =================================================

        coding_patterns = [
            r"\bpython\b",
            r"\bjava\b",
            r"\bjavascript\b",
            r"\btypescript\b",
            r"\breact\b",
            r"\bdjango\b",
            r"\bfastapi\b",
            r"\bfunction\b",
            r"\bclass\b",
            r"\bapi\b",
            r"\bcode\b",
            r"\bbuild\b",
            r"\bcreate\b",
            r"\bimplement\b",
            r"\bdevelop\b",
            r"\bprogram\b",
        ]

        for pattern in coding_patterns:

            if re.search(pattern, text):

                return Intent.CODING

        return Intent.CHAT