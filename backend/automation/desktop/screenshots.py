from __future__ import annotations

import pyautogui


class ScreenshotManager:

    def capture(self, path):

        image = pyautogui.screenshot()

        image.save(path)

        return path

    # ----------------------------------------------------

    def region(

        self,

        x,

        y,

        width,

        height,

        path,

    ):

        image = pyautogui.screenshot(

            region=(x, y, width, height)

        )

        image.save(path)

        return path