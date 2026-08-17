from __future__ import annotations


class InterruptionManager:

    def __init__(self):

        self.interrupted = False

    # -----------------------------------------------------

    def interrupt(self):

        self.interrupted = True

    # -----------------------------------------------------

    def clear(self):

        self.interrupted = False

    # -----------------------------------------------------

    def should_interrupt(self):

        return self.interrupted