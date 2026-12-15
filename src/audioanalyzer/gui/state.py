"""Shared view state: visible time range, selected block, region, analysis parameters.

All widgets read from and write to one :class:`ViewState`; its signals keep the overview, the tracks and the
transport in step. Times are in seconds, regions in file samples.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QObject, QSettings, Signal

from ..audio_io import Audio
from ..dsp import EnvelopePyramid, StftParams


class AnalysisChannel:
    LEFT = "left"
    RIGHT = "right"
    MID = "mid"


class ViewState(QObject):
    audio_changed = Signal()
    view_changed = Signal(float, float)          # visible start, end in s
    block_changed = Signal(int)                  # selected block index
    region_changed = Signal(object)              # (start, end) in samples, or None
    cursor_changed = Signal(int)                 # cursor (playback start) in samples
    params_changed = Signal()                    # STFT/RMS parameters or analysis channel
    levels_changed = Signal()                    # calibration or reference level
    a4_changed = Signal(float)                   # reference frequency of A4 for note names

    MIN_VIEW_S = 0.002

    def __init__(self):
        super().__init__()
        self.audio: Audio | None = None
        self.mono: np.ndarray = np.zeros(0, np.float32)
        self.envelopes: list[EnvelopePyramid] = []
        self.stft = StftParams()
        self.rms_block_s = 0.1
        self.channel = AnalysisChannel.MID
        self.block = 0
        self.region: tuple[int, int] | None = None
        self.cursor = 0
        self.view = (0.0, 1.0)
        # calibration: a level of cal_dbfs (RMS, AES17) corresponds to cal_level in dB SPL (e.g. a calibrator
        # with 94 dB SPL recorded at -20 dBFS). Saved, because it belongs to the measurement setup.
        s = QSettings()
        self.cal_on = s.value("calibration/on", False, bool)
        self.cal_dbfs = s.value("calibration/dbfs", -20.0, float)
        self.cal_level = s.value("calibration/level", 94.0, float)
        self.ref_on = s.value("reference/on", False, bool)
        self.ref_dbfs = s.value("reference/dbfs", -18.0, float)     # stored in dBFS, shown in the display unit
        self.a4 = s.value("music/a4", 440.0, float)                  # reference pitch for note names

    # ------------------------------------------------------------------ levels: calibration and reference
    @property
    def level_offset(self) -> float:
        """Add to a level in dBFS to get the displayed level (dB SPL when calibrated)."""
        return self.cal_level - self.cal_dbfs if self.cal_on else 0.0

    @property
    def level_unit(self) -> str:
        return "dB SPL" if self.cal_on else "dBFS"

    def set_calibration(self, on: bool, dbfs: float | None = None, level: float | None = None):
        self.cal_on = bool(on)
        if dbfs is not None:
            self.cal_dbfs = float(dbfs)
        if level is not None:
            self.cal_level = float(level)
        s = QSettings()
        s.setValue("calibration/on", self.cal_on)
        s.setValue("calibration/dbfs", self.cal_dbfs)
        s.setValue("calibration/level", self.cal_level)
        self.levels_changed.emit()

    def set_reference(self, on: bool, display_level: float | None = None):
        """Reference line; ``display_level`` in the current display unit (dBFS or dB SPL)."""
        self.ref_on = bool(on)
        if display_level is not None:
            self.ref_dbfs = float(display_level) - self.level_offset
        s = QSettings()
        s.setValue("reference/on", self.ref_on)
        s.setValue("reference/dbfs", self.ref_dbfs)
        self.levels_changed.emit()

    def region_rms_dbfs(self) -> float | None:
        """RMS level (AES17) of the analysis channel in the region, or None without a region."""
        if self.audio is None or self.region is None:
            return None
        from ..dsp.level import rms_dbfs
        a, b = self.region
        return rms_dbfs(self.mono[a:b])

    # ------------------------------------------------------------------ audio
    def set_audio(self, audio: Audio):
        self.audio = audio
        self.envelopes = [EnvelopePyramid(audio.data[:, c]) for c in range(audio.n_channels)]
        self._update_mono()
        self.region = None
        self.cursor = 0
        self.view = (0.0, audio.duration)
        self.block = 0
        self.audio_changed.emit()
        self.view_changed.emit(*self.view)
        self.region_changed.emit(None)
        self.cursor_changed.emit(0)
        self.set_block_at(audio.duration / 2)

    def _update_mono(self):
        self.mono_version = getattr(self, "mono_version", 0) + 1     # lets tracks cache results per signal
        d = self.audio.data
        if d.shape[1] == 1:
            self.mono = d[:, 0]
        elif self.channel == AnalysisChannel.LEFT:
            self.mono = d[:, 0]
        elif self.channel == AnalysisChannel.RIGHT:
            self.mono = d[:, 1]
        else:                                    # (L + R) / 2 without a second temporary copy of the file
            mono = np.add(d[:, 0], d[:, 1])
            mono *= 0.5
            self.mono = mono

    @property
    def fs(self) -> int:
        return self.audio.fs if self.audio else 48000

    @property
    def duration(self) -> float:
        return self.audio.duration if self.audio else 1.0

    # ------------------------------------------------------------------ view
    def set_view(self, start: float, end: float):
        dur = self.duration
        width = min(max(end - start, self.MIN_VIEW_S), dur)
        start = min(max(start, 0.0), dur - width)
        new = (start, start + width)
        if np.allclose(new, self.view, rtol=0, atol=1e-9):
            return
        self.view = new
        self.view_changed.emit(*new)

    def zoom(self, factor: float, center: float):
        """factor < 1 zooms in. ``center`` (s) stays at the same place on screen."""
        s, e = self.view
        self.set_view(center - (center - s) * factor, center + (e - center) * factor)

    def pan(self, fraction: float):
        s, e = self.view
        d = (e - s) * fraction
        self.set_view(s + d, e + d)

    # ------------------------------------------------------------------ block, region, parameters
    def n_blocks(self) -> int:
        from ..dsp.spectrogram import n_blocks_total
        return n_blocks_total(len(self.mono), self.stft)

    def set_block(self, index: int):
        n = self.n_blocks()
        if n == 0:
            return
        index = int(np.clip(index, 0, n - 1))
        self.block = index
        self.block_changed.emit(index)

    def step_block(self, delta: int):
        """Next/previous block; the view moves along if the block leaves it."""
        self.set_block(self.block + delta)
        b0, b1 = self.block_range_s()
        s, e = self.view
        if b0 < s:
            self.set_view(b0, b0 + (e - s))
        elif b1 > e:
            self.set_view(b1 - (e - s), b1)

    def set_block_at(self, t: float):
        from ..dsp.spectrogram import block_index_at
        self.set_block(block_index_at(int(round(t * self.fs)), self.stft))

    def block_range_s(self, index: int | None = None) -> tuple[float, float]:
        index = self.block if index is None else index
        start = index * self.stft.hop
        return start / self.fs, (start + self.stft.block_len) / self.fs

    def set_region(self, region: tuple[int, int] | None):
        if region is not None:
            a, b = sorted(int(v) for v in region)
            n = self.audio.n_samples if self.audio else 0
            a, b = max(0, a), min(n, b)
            region = (a, b) if b - a >= 2 else None
        self.region = region
        self.region_changed.emit(region)

    def set_cursor(self, sample: int):
        n = self.audio.n_samples if self.audio else 0
        self.cursor = int(min(max(sample, 0), max(n - 1, 0)))
        self.cursor_changed.emit(self.cursor)

    def cursor_to_file_start(self):
        self.set_cursor(0)

    def cursor_to_region_start(self):
        if self.region is not None:
            self.set_cursor(self.region[0])

    def cursor_to_block_start(self):
        self.set_cursor(self.block * self.stft.hop)

    def cursor_to_view_start(self):
        self.set_cursor(int(round(self.view[0] * self.fs)))

    def set_stft(self, params: StftParams):
        t_mid = sum(self.block_range_s()) / 2
        self.stft = params
        self.params_changed.emit()
        self.set_block_at(t_mid)

    def set_rms_block(self, seconds: float):
        self.rms_block_s = seconds
        self.params_changed.emit()

    def set_a4(self, hz: float):
        self.a4 = float(hz)
        QSettings().setValue("music/a4", self.a4)
        self.a4_changed.emit(self.a4)

    def set_channel(self, channel: str):
        self.channel = channel
        if self.audio is not None:
            self._update_mono()
        self.params_changed.emit()
        self.set_block(self.block)
