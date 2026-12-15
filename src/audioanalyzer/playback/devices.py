"""Output devices for :class:`~audioanalyzer.playback.transport.Transport`.

* :class:`NullOutput` renders into an array (tests, CI without sound card).
* :class:`SoundDeviceOutput` plays through PortAudio (``sounddevice``). It opens the device at the file's
  sampling rate if possible, otherwise at the device's default rate (the transport then resamples).
"""
from __future__ import annotations


from collections import deque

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


def audible_position(pos: float, cb_time: float, dac_time: float, now: float, latency: float, fs: float) -> float:
    """File sample that is heard at ``now`` (all times on the stream clock, in s).

    The buffer computed at ``cb_time`` starts with file sample ``pos`` and reaches the output at ``dac_time``.
    Samples heard now are therefore ``now - dac_time`` seconds behind or ahead of ``pos``; before the buffer is
    heard this is negative (the playhead must lag the computation by the latency). If the driver reports no usable
    output time (0 or earlier than the callback, e.g. with some PulseAudio/PipeWire setups), the stream latency
    reported by PortAudio is used instead.
    """
    if not dac_time > cb_time:
        dac_time = cb_time + latency
    return max(0.0, pos + (now - dac_time) * fs)


class SoundDeviceOutput:
    """Plays a transport through PortAudio and reports the position that is audible right now."""

    def __init__(self, data: np.ndarray, fs: int, device=None, block_size: int = BLOCK_SIZE):
        import sounddevice as sd
        self.out_fs = choose_output_rate(fs, device)
        self.transport = Transport(data, fs, self.out_fs)
        self.underflows = 0
        self._stamp = (0.0, 0.0, 0.0)      # (callback time, DAC time of that buffer, its first file sample)
        self._latencies = deque(maxlen=256)  # DAC time - callback time of recent buffers (jitters per buffer)
        self._shown_latency = None
        self._stream = sd.OutputStream(samplerate=self.out_fs, blocksize=block_size, channels=2,
                                       dtype="float32", device=device, callback=self._callback)
        self._stream.start()

    @property
    def resampled(self) -> bool:
        return self.out_fs != self.transport.fs

    def _callback(self, outdata, frames, time_info, status):
        if status.output_underflow:
            self.underflows += 1
        # remember when this buffer was computed, when it will be heard, and which file sample it starts with
        self._stamp = (time_info.currentTime, time_info.outputBufferDacTime, self.transport.position)
        if time_info.outputBufferDacTime > time_info.currentTime:
            self._latencies.append(time_info.outputBufferDacTime - time_info.currentTime)
        self.transport.render_into(outdata)

    def audible_position(self) -> float:
        """File position (samples) that is audible now, corrected for the output latency."""
        if not self.transport.playing:
            return self.transport.position
        cb_time, dac_time, pos = self._stamp
        return audible_position(pos, cb_time, dac_time, self._stream.time, self._stream.latency, self.transport.fs)

    @property
    def latency_s(self) -> float:
        """Output latency for display: median over recent buffers (the per-buffer value jitters with the callback
        timing, the real latency does not), else PortAudio's estimate. Rounded to 5 ms and changed only when it
        moves by 10 ms or more, so the number stays still."""
        est = float(np.median(self._latencies)) if self._latencies else float(self._stream.latency)
        return self._steady(est)

    def _steady(self, est: float) -> float:
        rounded = round(est * 200) / 200                      # 5 ms steps
        if self._shown_latency is None or abs(rounded - self._shown_latency) >= 0.010:
            self._shown_latency = rounded
        return self._shown_latency

    def close(self):
        self._stream.stop()
        self._stream.close()
