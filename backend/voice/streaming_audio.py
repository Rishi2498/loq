from __future__ import annotations

import queue
import sounddevice as sd


class StreamingAudio:
    """
    Continuous microphone stream.
    """

    def __init__(

        self,

        sample_rate=16000,

        channels=1,

        blocksize=1024,

    ):

        self.sample_rate = sample_rate

        self.channels = channels

        self.blocksize = blocksize

        self.audio_queue = queue.Queue()

        self.stream = None

    # -----------------------------------------------------

    def _callback(

        self,

        indata,

        frames,

        time,

        status,

    ):

        if status:

            print(status)

        self.audio_queue.put(

            indata.copy()

        )

    # -----------------------------------------------------

    def start(self):

        self.stream = sd.InputStream(

            samplerate=self.sample_rate,

            channels=self.channels,

            blocksize=self.blocksize,

            callback=self._callback,

        )

        self.stream.start()

    # -----------------------------------------------------

    def stop(self):

        if self.stream:

            self.stream.stop()

            self.stream.close()

    # -----------------------------------------------------

    def read_chunk(self):

        return self.audio_queue.get()