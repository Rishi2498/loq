from __future__ import annotations

import pyautogui


class MouseController:

    def move(self, x: int, y: int, duration: float = 0.2):

        pyautogui.moveTo(x, y, duration)

    # ----------------------------------------------------

    def click(self, x=None, y=None):

        pyautogui.click(x, y)

    # ----------------------------------------------------

    def double_click(self, x=None, y=None):

        pyautogui.doubleClick(x, y)

    # ----------------------------------------------------

    def right_click(self, x=None, y=None):

        pyautogui.rightClick(x, y)

    # ----------------------------------------------------

    def drag(self, x, y, duration=0.5):

        pyautogui.dragTo(x, y, duration)

    # ----------------------------------------------------

    def scroll(self, amount):

        pyautogui.scroll(amount)

    # ----------------------------------------------------

    def position(self):

        return pyautogui.position()