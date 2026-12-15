"""Lane "Clipping and gaps": share of clipped samples and of digital silence per block, with a summary.

Example lane of the guide ``docs/neue_spur.md``. The numerics are in :mod:`audioanalyzer.dsp.clipping`.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

from ..dsp.clipping import detect_clipping, detect_gaps, fraction_per_block
from ..gui.tracks import fmt_num                  # number with decimal comma in German
from .base import Curve, FeatureLane, LaneResult


class ClipGapLane(FeatureLane):
    KEY = "clip_gap"
    HEIGHT = 200
    Y_RANGE = (-5.0, 105.0)                        # percent, with a small margin

    THRESHOLDS = (0.99, 0.999, 0.9999)             # |x| from which a sample counts as full scale
    MIN_GAPS_MS = (1.0, 2.0, 5.0, 20.0, 100.0)     # shortest gap that is reported
    BLOCK_S = 0.05                                 # 50 ms blocks for the curves

    def __init__(self, state, scroll):
        self.threshold = 0.999                     # own parameters: before super().__init__
        self.min_gap_ms = 2.0
        super().__init__(state, scroll)

    def title_text(self) -> str:
        return self.tr("Clipping and gaps")

    def y_label(self):
        return self.tr("Share per block"), "%"

    def param_key(self) -> tuple:
        return (self.threshold, self.min_gap_ms)

    def compute(self, x: np.ndarray, fs: int) -> LaneResult:
        clips = detect_clipping(x, self.threshold)
        gaps = detect_gaps(x, fs, self.min_gap_ms / 1000)
        block = max(1, int(round(self.BLOCK_S * fs)))
        t, clip_share = fraction_per_block(clips, len(x), block)
        _, gap_share = fraction_per_block(gaps, len(x), block)
        curves = [Curve(t / fs, 100 * clip_share, self.tr("clipped"), "#d62728"),
                  Curve(t / fs, 100 * gap_share, self.tr("gap (digital silence)"), "#1f77b4")]
        lines = [self.tr("{n} clipping events, {s} samples").format(n=len(clips), s=clips.total)]
        if len(clips):
            lines.append(self.tr("first at {t} s").format(t=fmt_num(clips.starts[0] / fs, 3)))
        lines.append(self.tr("{n} gaps ≥ {d} ms").format(n=len(gaps), d=fmt_num(self.min_gap_ms, 0)))
        if len(gaps):
            i = int(np.argmax(gaps.lengths))
            lines.append(self.tr("longest {d} ms at {t} s").format(
                d=fmt_num(gaps.lengths[i] / fs * 1000, 1), t=fmt_num(gaps.starts[i] / fs, 3)))
        lines.append(self.tr("threshold |x| ≥ {th}").format(th=fmt_num(self.threshold, 4)))
        return LaneResult(curves, "<br>".join(lines))

    def fill_menu(self, menu: QMenu):
        sub = menu.addMenu(self.tr("Clipping threshold"))
        for th in self.THRESHOLDS:
            a = QAction(fmt_num(th, 4), sub, checkable=True, checked=th == self.threshold)
            a.triggered.connect(lambda _=False, th=th: self._set(threshold=th))
            sub.addAction(a)
        sub = menu.addMenu(self.tr("Shortest gap"))
        for ms in self.MIN_GAPS_MS:
            a = QAction(f"{fmt_num(ms, 0)} ms", sub, checkable=True, checked=ms == self.min_gap_ms)
            a.triggered.connect(lambda _=False, ms=ms: self._set(min_gap_ms=ms))
            sub.addAction(a)

    def _set(self, **params):
        for name, value in params.items():
            setattr(self, name, value)
        self.params_changed()

