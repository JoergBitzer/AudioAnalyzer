"""Playback logic without a sound card.

:class:`Transport` turns the loaded samples into output blocks: position, region, loop, crossfade at the
loop boundary, channel matrix, gain, and a short fade-out on pause/stop. It knows nothing about audio
devices; :mod:`audioanalyzer.playback.devices` calls :meth:`Transport.render` from the audio callback, and the
tests call it directly (null device).

Units: positions and regions in the public API are **file samples**. If the sound card cannot run at the
file's sampling rate, the samples are resampled once for playback (``out_fs``); the display always uses the
original data.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import gcd

import numpy as np
from scipy import signal

GAIN_MIN_DB = -40.0
GAIN_MAX_DB = 0.0
GAIN_DEFAULT_DB = -12.0
CROSSFADE_S = 0.005
STOP_FADE_S = 0.005


class ChannelMode(Enum):
    STEREO = "stereo"
    LEFT = "left"
    RIGHT = "right"
    MID = "mid"      # (L + R) / 2 on both outputs
    SIDE = "side"    # (L - R) / 2 on both outputs


class LoopTransition(Enum):
    HARD = "hard"            # the loop is exactly the periodic continuation of the region
    CROSSFADE = "crossfade"  # 5 ms raised-cosine crossfade; the loop period stays the region length


@dataclass(frozen=True)
class Region:
    start: int   # first sample (inclusive)
    end: int     # last sample + 1 (exclusive)

    def __post_init__(self):
        if self.end <= self.start:
            raise ValueError("region must contain at least one sample")

    @property
    def length(self) -> int:
        return self.end - self.start


def channel_matrix(mode: ChannelMode, n_in: int) -> np.ndarray:
    """Matrix M with output = input @ M; input has ``n_in`` channels (1 or 2), output always 2."""
    if n_in == 1:
        return np.zeros((1, 2), np.float32) if mode is ChannelMode.SIDE else np.ones((1, 2), np.float32)
    m = {ChannelMode.STEREO: [[1, 0], [0, 1]],
         ChannelMode.LEFT: [[1, 1], [0, 0]],
         ChannelMode.RIGHT: [[0, 0], [1, 1]],
         ChannelMode.MID: [[0.5, 0.5], [0.5, 0.5]],
         ChannelMode.SIDE: [[0.5, 0.5], [-0.5, -0.5]]}[mode]
    return np.asarray(m, np.float32)


def resample_for_output(data: np.ndarray, fs: int, out_fs: int) -> np.ndarray:
    """Polyphase resampling (with anti-imaging/anti-aliasing low-pass) along the time axis."""
    if out_fs == fs:
        return data
    g = gcd(int(out_fs), int(fs))
    return signal.resample_poly(data, int(out_fs) // g, int(fs) // g, axis=0).astype(np.float32)


class Transport:
    def __init__(self, data: np.ndarray, fs: int, out_fs: int | None = None):
        data = np.asarray(data, np.float32)
        if data.ndim == 1:
            data = data[:, None]
        self.fs = int(fs)
        self.out_fs = int(out_fs or fs)
        self.n_file = data.shape[0]
        self._ratio = self.out_fs / self.fs
        self._play = np.ascontiguousarray(resample_for_output(data, self.fs, self.out_fs))
        self._n_in = self._play.shape[1]
        self._pos = 0                       # in output samples
        self._start_pos = 0
        self._playing = False
        self._paused = False
        self.loop = False
        self.transition = LoopTransition.HARD
        self._region: Region | None = None  # in output samples
        self._pending: tuple[Region | None] | None = None
        self.gain_db = GAIN_DEFAULT_DB
        self.channel_mode = ChannelMode.STEREO
        self._xfade_len = max(1, int(round(CROSSFADE_S * self.out_fs)))
        self._xfade_left = 0
        self._xfade_src = 0
        self._fade_len = max(1, int(round(STOP_FADE_S * self.out_fs)))
        self._fade_left = 0
        self._after_fade: str | None = None

    # ------------------------------------------------------------------ conversion
    def _to_out(self, file_sample: float) -> int:
        return int(round(file_sample * self._ratio))

    def _to_file(self, out_sample: float) -> float:
        return out_sample / self._ratio

    # ------------------------------------------------------------------ properties
    @property
    def playing(self) -> bool:
        return self._playing

    @property
    def position(self) -> float:
        """Current position in file samples (start of the next output block)."""
        return self._to_file(self._pos)

    @property
    def region(self) -> Region | None:
        r = self._region
        return None if r is None else Region(int(round(self._to_file(r.start))), int(round(self._to_file(r.end))))

    @property
    def gain_db(self) -> float:
        return self._gain_db

    @gain_db.setter
    def gain_db(self, value: float):
        self._gain_db = float(np.clip(value, GAIN_MIN_DB, GAIN_MAX_DB))
        self._gain = np.float32(10 ** (self._gain_db / 20))

    @property
    def channel_mode(self) -> ChannelMode:
        return self._mode

    @channel_mode.setter
    def channel_mode(self, mode: ChannelMode):
        self._mode = mode
        self._matrix = channel_matrix(mode, self._n_in)

    # ------------------------------------------------------------------ control (GUI thread)
    @property
    def paused(self) -> bool:
        return self._paused

    def set_position(self, file_sample: float):
        """Move to ``file_sample`` (the cursor); stop returns here. Cancels a pause."""
        self._pos = int(np.clip(self._to_out(file_sample), 0, len(self._play)))
        self._start_pos = self._pos
        self._paused = False

    def jump_to(self, file_sample: float):
        """Continue playing at ``file_sample`` right away (e.g. the next block was selected). A region change that
        waits for the next loop pass is applied now; stop returns to this position."""
        if self._pending is not None:
            self._region = self._pending[0]
            self._pending = None
        self._pos = int(np.clip(self._to_out(file_sample), 0, len(self._play)))
        self._start_pos = self._pos
        self._xfade_left = 0

    def set_region(self, start: int | None, end: int | None = None):
        """Select a region (file samples) or clear it with ``set_region(None)``.

        While a loop is playing, the new region takes effect at the next pass through the loop boundary.
        """
        if start is None:
            new = None
        else:
            s = int(np.clip(self._to_out(start), 0, len(self._play) - 1))
            e = int(np.clip(self._to_out(end), s + 1, len(self._play)))
            new = Region(s, e)
        if self._playing and self.loop and self._region is not None:
            self._pending = (new,)
        else:
            self._region = new
            self._pending = None

    def play(self):
        """Start at the current position (the cursor, or where playback was paused).

        With loop on and a region selected, playback stays in the region: it starts at the position if that
        lies inside the region, otherwise at the region start. With loop off the region is ignored.
        """
        if self._playing and self._fade_left == 0:
            return
        r = self._region
        if self.loop and r is not None and not r.start <= self._pos < r.end:
            self._pos = r.start
        elif self._pos >= len(self._play):
            self._pos = 0
        if not self._paused:
            self._start_pos = self._pos
        self._paused = False
        self._fade_left = 0
        self._after_fade = None
        self._playing = True

    def pause(self):
        """Fade out over 5 ms, keep the position."""
        if self._playing:
            self._fade_left, self._after_fade = self._fade_len, "pause"
            self._paused = True

    def stop(self):
        """Fade out over 5 ms, then return to the start position of this playback."""
        self._paused = False
        if self._playing:
            self._fade_left, self._after_fade = self._fade_len, "stop"
        else:
            self._pos = self._start_pos

    # ------------------------------------------------------------------ rendering (audio thread)
    def render(self, n: int) -> np.ndarray:
        out = np.zeros((n, 2), np.float32)
        self.render_into(out)
        return out

    def render_into(self, out: np.ndarray):
        """Fill ``out`` (shape (n, 2), float32) with the next ``n`` output samples."""
        out[:] = 0.0
        n = out.shape[0]
        if self._fade_left > 0:        # while fading out, advance only until the fade ends
            n = min(n, self._fade_left)
        i = 0
        while i < n and self._playing:
            region = self._region
            looping = self.loop and region is not None
            seg_end = region.end if looping else len(self._play)
            if self._pos >= seg_end:
                if looping:
                    self._wrap()
                    continue
                self._playing = False
                break
            m = min(n - i, seg_end - self._pos)
            block = self._play[self._pos:self._pos + m].copy()
            if self._xfade_left > 0:
                self._apply_crossfade(block)
            out[i:i + m] = block @ self._matrix
            self._pos += m
            i += m
        out *= self._gain
        if self._fade_left > 0:
            self._apply_fade_out(out[:n])

    def _wrap(self):
        old_end = self._pos
        if self._pending is not None:
            self._region = self._pending[0]
            self._pending = None
        if self._region is None:          # region was cleared: continue to the end of the file
            return
        self._pos = self._region.start
        if self.transition is LoopTransition.CROSSFADE:
            self._xfade_left = self._xfade_len
            self._xfade_src = old_end

    def _apply_crossfade(self, block: np.ndarray):
        """Fade in the new pass while the old pass continues behind the region end and fades out."""
        k = min(len(block), self._xfade_left)
        done = self._xfade_len - self._xfade_left
        idx = np.arange(done, done + k)
        r = (np.sin(0.5 * np.pi * (idx + 0.5) / self._xfade_len) ** 2).astype(np.float32)[:, None]
        old = np.zeros((k, self._n_in), np.float32)
        avail = max(0, min(k, len(self._play) - self._xfade_src))
        old[:avail] = self._play[self._xfade_src:self._xfade_src + avail]
        block[:k] = block[:k] * r + old * (1.0 - r)
        self._xfade_src += k
        self._xfade_left -= k

    def _apply_fade_out(self, out: np.ndarray):
        n = out.shape[0]
        k = min(n, self._fade_left)
        done = self._fade_len - self._fade_left
        g = (1.0 - (np.arange(done, done + k) + 1) / self._fade_len).astype(np.float32)[:, None]
        out[:k] *= g
        self._fade_left -= k
        if not self._playing:              # reached the end of the file during the fade
            self._fade_left = 0
        if self._fade_left == 0:
            self._playing = False
            # the position stays where the fade ended (pause) or returns to the start (stop)
            if self._after_fade == "stop":
                self._pos = self._start_pos
            self._after_fade = None
