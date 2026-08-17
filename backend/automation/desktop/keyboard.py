from __future__ import annotations

import pyautogui


class KeyboardController:

    def write(self, text: str):

        pyautogui.write(text)

    # ----------------------------------------------------

    def press(self, key: str):

        pyautogui.press(key)

    # ----------------------------------------------------

    def hotkey(self, *keys):

        pyautogui.hotkey(*keys)

    # ----------------------------------------------------

    def key_down(self, key):

        pyautogui.keyDown(key)

    # ----------------------------------------------------

    def key_up(self, key):

        pyautogui.keyUp(key)