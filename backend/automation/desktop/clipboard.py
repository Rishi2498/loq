from __future__ import annotations

import pyperclip


class ClipboardManager:

    def copy(self, text):

        pyperclip.copy(text)

    # ----------------------------------------------------

    def paste(self):

        return pyperclip.paste()

    # ----------------------------------------------------

    def clear(self):

        pyperclip.copy("")