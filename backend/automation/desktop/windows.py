from __future__ import annotations

import pygetwindow as gw


class WindowManager:

    def list_windows(self):

        return gw.getAllTitles()

    # ----------------------------------------------------

    def activate(self, title):

        window = gw.getWindowsWithTitle(title)

        if not window:

            return False

        window[0].activate()

        return True

    # ----------------------------------------------------

    def maximize(self, title):

        w = gw.getWindowsWithTitle(title)

        if w:

            w[0].maximize()

    # ----------------------------------------------------

    def minimize(self, title):

        w = gw.getWindowsWithTitle(title)

        if w:

            w[0].minimize()

    # ----------------------------------------------------

    def close(self, title):

        w = gw.getWindowsWithTitle(title)

        if w:

            w[0].close()