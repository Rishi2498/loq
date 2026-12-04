import re

from routing.intents import Intent


class FastIntentClassifier:

    # =================================================
    # SOFTWARE-GENERATION SIGNALS
    #
    # An explicit request to build/change software must enter the
    # autonomous coding workflow. These signals are checked BEFORE
    # the analysis-only intents (review/architecture/documentation)
    # because "fix the bug in my app" is a build request, not a
    # request for commentary.
    # =================================================

    # Verbs that unambiguously request software to be produced.
    STRONG_CODING_ACTIONS = (
        r"\bbuild\b", r"\bcreate\b", r"\bimplement\b",
        r"\bdevelop\b", r"\bgenerate\b", r"\bscaffold\b",
        r"\bprogram\b", r"\bcode\b", r"\bbootstrap\b",
        r"\binitialize\b", r"\bset up\b", r"\bset ?up\b",
    )

    # Verbs that request a change to existing software. These need a
    # software/framework noun as well, so that "make me a joke" and
    # "write a poem" stay conversational.
    WEAK_CODING_ACTIONS = (
        r"\badd\b", r"\bfix\b", r"\bdebug\b", r"\bwrite\b",
        r"\bupdate\b", r"\bmodify\b", r"\bremove\b",
        r"\brefactor\b", r"\binstall\b", r"\bconfigure\b",
        r"\bmigrate\b", r"\bintegrate\b", r"\bconnect\b",
        r"\bimplement\b", r"\bimprove\b", r"\boptimi[sz]e\b",
        r"\bsupport\b", r"\brename\b", r"\bclean up\b",
    )

    # Frameworks, languages and software artifacts.
    CODING_ARTIFACTS = (
        r"\breact\b", r"\breactjs\b", r"\bjsx\b", r"\btsx\b",
        r"\bvue\b", r"\bangular\b", r"\bsvelte\b",
        r"\bnext\.?js\b", r"\bnextjs\b", r"\bvite\b",
        r"\bwebpack\b", r"\btailwind\b", r"\bbootstrap\b",
        r"\bnode\.?js\b", r"\bexpress\b", r"\bdjango\b",
        r"\bflask\b", r"\bfastapi\b", r"\bpython\b",
        r"\bjava\b", r"\bkotlin\b", r"\bswift\b", r"\bgolang\b",
        r"\bgo lang\b", r"\brust\b", r"\bruby\b", r"\brails\b",
        r"\bphp\b", r"\blaravel\b", r"\btypescript\b",
        r"\bjavascript\b", r"\bdotnet\b", r"\bspring\b",
        r"\bcodebase\b", r"\brepositor(?:y|ies)\b", r"\brepo\b",
        r"\bproject\b", r"\bapplication\b", r"\bapp\b",
        r"\bbackend\b", r"\bfrontend\b", r"\bwebsite\b",
        r"\bweb ?app\b", r"\bdashboard\b", r"\bui\b",
        r"\binterface\b", r"\bcomponent\b", r"\bpage\b",
        r"\bendpoint\b", r"\broute\b", r"\bapi\b",
        r"\bserver\b", r"\bservice\b", r"\bfunction\b",
        r"\bclass\b", r"\bmethod\b", r"\bmodule\b",
        r"\bpackage\b", r"\blibrary\b", r"\bscript\b",
        r"\bdatabase\b", r"\bschema\b", r"\bmigration\b",
        r"\bauthentication\b", r"\bauth\b", r"\blogin\b",
        r"\bsign ?up\b", r"\bfeature\b", r"\bplugin\b",
        r"\btheme\b", r"\bcss\b", r"\bhtml\b", r"\bcode\b",
    )

    REMINDER_SIGNALS = (
        r"\bremind me\b", r"\bset (?:a |an )?(?:reminder|alarm|timer)\b",
        r"\b(?:create|add) (?:a |an )?reminder\b",
        r"\b(?:list|show|what are) (?:my |the )?reminders\b",
        r"\bmy reminders\b",
        r"\b(?:cancel|delete|remove) (?:my |the )?reminder\b",
    )

    MEMORY_SIGNALS = (
        r"^\s*remember\b", r"\bdon'?t forget (?:that|to)\b",
        r"\bwhat do you (?:remember|know) about me\b",
        r"\bforget (?:that|about)\b",
        r"\bdo you remember\b",
    )

    INTEGRATION_SIGNALS = (
        r"\bgmail\b", r"\binbox\b",
        r"\b(?:check|read|open|search|summari[sz]e|send|reply to)\b"
        r".{0,30}\be-?mails?\b",
        r"\bgoogle calendar\b", r"\bcalendar\b",
        r"\bmy (?:meetings?|schedule|agenda)\b",
    )

    RESEARCH_SIGNALS = (
        r"\bresearch\b", r"\blook up\b", r"\bfind out\b",
        r"\blatest news\b", r"\bsearch (?:the web|online|for)\b",
    )

    @staticmethod
    def _matches(patterns, text: str) -> bool:

        return any(
            re.search(pattern, text)
            for pattern in patterns
        )

    def classify(self, text: str) -> Intent:

        text = (text or "").lower().strip()

        # A blank request is not a conversation. Returning CHAT here
        # silently answered empty prompts with a generic greeting and
        # hid the real problem (a client sent no prompt at all).
        if not text:
            return Intent.UNKNOWN

        # =================================================
        # ASSISTANT INTENTS (one conversation, no mode switch)
        #
        # Reminders and memory use very specific phrases, so they
        # are checked first: "set up a reminder" must not hit the
        # "set up" coding verb. Research and integrations yield to
        # an explicit software request ("build an email app").
        # =================================================

        if self._matches(self.REMINDER_SIGNALS, text):
            return Intent.REMINDER

        if self._matches(self.MEMORY_SIGNALS, text):
            return Intent.MEMORY

        strong = self._matches(
            self.STRONG_CODING_ACTIONS, text
        )

        if not strong and not self._matches(
            self.CODING_ARTIFACTS, text
        ):

            if self._matches(self.INTEGRATION_SIGNALS, text):
                return Intent.INTEGRATION

            if self._matches(self.RESEARCH_SIGNALS, text):
                return Intent.RESEARCH

        # =================================================
        # CODING (software generation / modification)
        # =================================================
        weak = self._matches(
            self.WEAK_CODING_ACTIONS, text
        )
        artifact = self._matches(
            self.CODING_ARTIFACTS, text
        )

        if strong or (weak and artifact):
            return Intent.CODING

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
            r"^\s*what is\b",
            r"^\s*what are\b",
            r"\bexplain\b",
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