"""Output devices for :class:`~audioanalyzer.playback.transport.Transport`.

* :class:`NullOutput` renders into an array (tests, CI without sound card).
* :class:`SoundDeviceOutput` plays through PortAudio (``sounddevice``). It opens the device at the file's
  sampling rate if possible, otherwise at the device's default rate (the transport then resamples).
"""
from __future__ import annotations

import time

import numpy as np

from .transport import Transport

BLOCK_SIZE = 2048


class NullOutput:
    """Renders the transport block by block, exactly as the audio callback would."""

    def __init__(self, transport: Transport, block_size: int = BLOCK_SIZE):
        self.transport = transport
        self.block_size = block_size

    def render(self, n_samples: int) -> np.ndarray:
        out = np.zeros((n_samples, 2), np.float32)
        buf = np.zeros((self.block_size, 2), np.float32)
        for i in range(0, n_samples, self.block_size):
            m = min(self.block_size, n_samples - i)
            self.transport.render_into(buf[:m])
            out[i:i + m] = buf[:m]
        return out


def choose_output_rate(fs: int, device=None) -> int:
    """The file's rate if the device accepts it, else the device's default rate."""
    import sounddevice as sd
    try:
        sd.check_output_settings(device=device, samplerate=fs, channels=2, dtype="float32")
        return int(fs)
    except Exception:
        return int(sd.query_devices(device, "output")["default_samplerate"])


class SoundDeviceOutput:
    """Plays a transport through PortAudio and reports the position that is audible right now."""

    def __init__(self, data: np.ndarray, fs: int, device=None, block_size: int = BLOCK_SIZE):
        import sounddevice as sd
        self.out_fs = choose_output_rate(fs, device)
        self.transport = Transport(data, fs, self.out_fs)
        self.underflows = 0
        self._stamp = (0.0, 0.0)           # (DAC time of the last buffer, file position of its first sample)
        self._stream = sd.OutputStream(samplerate=self.out_fs, blocksize=block_size, channels=2,
                                       dtype="float32", device=device, callback=self._callback)
        self._stream.start()

    @property
    def resampled(self) -> bool:
        return self.out_fs != self.transport.fs

    def _callback(self, outdata, frames, time_info, status):
        if status.output_underflow:
            self.underflows += 1
        self._stamp = (time_info.outputBufferDacTime, self.transport.position)
        self.transport.render_into(outdata)

    def audible_position(self) -> float:
        """File position (samples) that is audible now, corrected for the output latency."""
        dac_time, pos = self._stamp
        if not self.transport.playing:
            return self.transport.position
        now = self._stream.time if self._stream.active else time.monotonic()
        return pos + max(0.0, now - dac_time) * self.transport.fs

    def close(self):
        self._stream.stop()
        self._stream.close()
