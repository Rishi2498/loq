import re

from routing.intents import Intent


class IntentClassifier:

    @staticmethod
    def classify(prompt: str) -> Intent:

        text = prompt.lower().strip()

        # =================================================
        # CHAT / GREETINGS
        # =================================================

        chat_patterns = [
            r"^\s*hi\s*$",
            r"^\s*hello\s*$",
            r"^\s*hey\s*$",
            r"^\s*hey hi\s*$",
            r"^\s*hi there\s*$",
            r"^\s*hello there\s*$",

            r"\bhow are you\b",
            r"\bwho are you\b",
            r"\bwhat are you\b",
            r"\btell me about yourself\b",
            r"\btell me about you\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in chat_patterns
        ):
            return Intent.CHAT

        # =================================================
        # DEBUGGING / REVIEW
        # =================================================

        debugging_patterns = [
            r"\bfix\b",
            r"\bdebug\b",
            r"\bbug\b",
            r"\berror\b",
            r"\bexception\b",
            r"\btraceback\b",
            r"\bnot working\b",
            r"\bfailed\b",
            r"\bissue\b",
            r"\breview\b",
            r"\brefactor\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in debugging_patterns
        ):
            return Intent.REVIEW

        # =================================================
        # ARCHITECTURE
        # =================================================

        architecture_patterns = [
            r"\barchitecture\b",
            r"\bsystem design\b",
            r"\bsystem architecture\b",
            r"\bmicroservice\b",
            r"\bmicroservices\b",
            r"\bworkflow design\b",
            r"\bdesign the architecture\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in architecture_patterns
        ):
            return Intent.ARCHITECTURE

        # =================================================
        # DOCUMENTATION
        # =================================================

        documentation_patterns = [
            r"\bdocumentation\b",
            r"\bdocs\b",
            r"\bdocument\b",
            r"\breadme\b",
            r"\bapi docs\b",
            r"\bexplain project\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in documentation_patterns
        ):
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

        if any(
            re.search(pattern, text)
            for pattern in execution_patterns
        ):
            return Intent.EXECUTION

        # =================================================
        # VOICE
        # =================================================

        voice_patterns = [
            r"\bvoice\b",
            r"\bspeak\b",
            r"\bspeech\b",
            r"\baudio\b",
            r"\btts\b",
            r"\bstt\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in voice_patterns
        ):
            return Intent.VOICE

        # =================================================
        # REPOSITORY
        # =================================================

        repository_patterns = [
            r"\brepository\b",
            r"\brepo\b",
            r"\bworkspace\b",
            r"\bproject structure\b",
            r"\bfolder structure\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in repository_patterns
        ):
            return Intent.REPOSITORY

        # =================================================
        # CODING
        # =================================================

        coding_patterns = [
            r"\bbuild\b",
            r"\bcreate\b",
            r"\bgenerate\b",
            r"\bimplement\b",
            r"\bdevelop\b",
            r"\bwrite code\b",
            r"\bcode\b",
            r"\bpython\b",
            r"\breact\b",
            r"\bdjango\b",
            r"\bfastapi\b",
            r"\bjavascript\b",
            r"\btypescript\b",
            r"\bbackend\b",
            r"\bfrontend\b",
            r"\bcomponent\b",
            r"\bfunction\b",
            r"\bclass\b",
            r"\bapi\b",
        ]

        if any(
            re.search(pattern, text)
            for pattern in coding_patterns
        ):
            return Intent.CODING

        # =================================================
        # DEFAULT
        # =================================================

        return Intent.CHAT