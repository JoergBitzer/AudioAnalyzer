"""Base class for feature lanes: one track that shows values computed from the signal over time.

A new lane is a subclass of :class:`FeatureLane` in its own module in this package, listed in ``LANES`` in
``lanes/__init__.py``. The subclass only says *what* to compute and how to label it; the base class does the rest:

* the track with the shared time axis, cursor, region and playhead, and the same mouse handling as every other
  track (zoom, pan, click selects the block, drag selects the region, Shift + click sets the cursor);
* computing in the background when a file is opened or the analysis channel changes (the window stays responsive),
  and again when the lane's own parameters change (:meth:`FeatureLane.params_changed`);
* an entry in *View* to show and hide the lane, "Hide track" in the context menu, language switching;
* an error in :meth:`FeatureLane.compute` is shown in the side panel instead of stopping the program.

Guide with a worked example: ``docs/neue_spur.md``.
"""
from __future__ import annotations

import traceback
from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QCoreApplication, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import QLabel

from ..gui.state import ViewState
from ..gui.tracks import TimeInteraction, TimePlot, TrackRow, channel_label


@dataclass
class Curve:
    """One curve of a lane. ``t`` in seconds (file time), ``y`` in the lane's unit, same length."""
    t: np.ndarray
    y: np.ndarray
    name: str = ""              # legend text (translated, e.g. ``self.tr("Clipped")``)
    colour: str = "#1f77b4"
    style: str = "line"         # "line" or "points" (one dot per value, e.g. for events)


@dataclass
class LaneResult:
    """What :meth:`FeatureLane.compute` returns: curves to draw and a text for the side panel (HTML allowed)."""
    curves: list[Curve]
    summary: str = ""


class _Signals(QObject):
    done = Signal(int, object)


class _Job(QRunnable):
    """Runs ``compute`` in a worker thread; hands back the result or the error text."""

    def __init__(self, generation, func, x, fs, signals):
        super().__init__()
        self.args = (generation, func, x, fs)
        self.signals = signals

    def run(self):
        generation, func, x, fs = self.args
        try:
            result = func(x, fs)
        except Exception:                               # noqa: BLE001 - shown in the lane, not fatal
            result = traceback.format_exc(limit=3)
        self.signals.done.emit(generation, result)


# Texts of this base class use QCoreApplication.translate("FeatureLane", ...): ``self.tr`` would look them up under
# the name of the subclass.
class FeatureLane(TrackRow):
    """A lane with one or more curves over time. Subclasses set the class attributes and implement
    :meth:`title_text` and :meth:`compute`; optional: :meth:`y_label`, :meth:`fill_menu`, :meth:`param_key`."""

    KEY = ""                 # unique name, used internally (e.g. "clipping")
    HEIGHT = 200             # pixels
    Y_RANGE: tuple[float, float] | None = None     # fixed y range, or None: fit to the data

    def __init__(self, state: ViewState, scroll):
        # subclasses: set your own parameters (attributes) *before* calling super().__init__(state, scroll)
        if not self.KEY:
            raise TypeError(f"{type(self).__name__}: set KEY")
        self.state = state
        self.plot = TimePlot(state, show_block=False)
        self.plot.getAxis("left").enableAutoSIPrefix(False)
        self.info = QLabel()
        self.info.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        super().__init__(self.title_text(), self.plot, self.info, self.HEIGHT)
        TimeInteraction(self.plot, scroll)
        self._items: list = []
        self._signals = _Signals()
        self._signals.done.connect(self._on_done)
        self._generation = 0
        self._key = None
        self.result: LaneResult | None = None
        state.audio_changed.connect(self.recompute)
        state.params_changed.connect(self.recompute)
        self.retranslate()

    # ------------------------------------------------------------------ to implement in a subclass
    def title_text(self) -> str:
        """Lane title, translated: ``return self.tr("My feature")``."""
        raise NotImplementedError

    def y_label(self) -> tuple[str, str | None]:
        """Label and unit of the y axis, e.g. ``(self.tr("Level"), "dBFS")``."""
        return "", None

    def compute(self, x: np.ndarray, fs: int) -> LaneResult:
        """Compute the curves from the analysis channel ``x`` (float32, mono: the channel chosen in
        *View → Analysis channel*) at the sampling rate ``fs``. Runs in a worker thread: do not touch widgets
        here; read parameters from ``self`` only. Put the numerics in a function in ``audioanalyzer.dsp`` and
        test it there; this method just calls it and builds the curves."""
        raise NotImplementedError

    def param_key(self) -> tuple:
        """Values of the lane's own parameters; a change triggers a new computation (see :meth:`params_changed`)."""
        return ()

    # ------------------------------------------------------------------ machinery
    def params_changed(self):
        """Call after changing one of the lane's parameters (e.g. from the context menu)."""
        self.recompute()

    def recompute(self):
        st = self.state
        self._update_title()
        if st.audio is None:
            return
        key = (st.mono_version, self.param_key())
        if key == self._key:                 # e.g. only the spectrogram parameters changed
            return
        self._key = key
        self._generation += 1
        self.info.setText(QCoreApplication.translate("FeatureLane", "computing…"))
        QThreadPool.globalInstance().start(_Job(self._generation, self.compute, st.mono, st.fs, self._signals))

    def _on_done(self, generation, result):
        if generation != self._generation:   # an older job finished after a newer one started
            return
        for item in self._items:
            self.plot.removeItem(item)
        self._items = []
        if not isinstance(result, LaneResult):
            self.result = None
            head = QCoreApplication.translate("FeatureLane", "Error in compute():")
            self.info.setText(f"<span style='color:#d62728'><b>{head}</b></span><pre>{str(result)[-1200:]}</pre>")
            return
        self.result = result
        for c in result.curves:
            if c.style == "points":
                item = pg.ScatterPlotItem(np.asarray(c.t), np.asarray(c.y), size=6, pen=None,
                                          brush=pg.mkBrush(c.colour), name=c.name)
                self.plot.addItem(item)
            else:
                item = self.plot.plot(np.asarray(c.t), np.asarray(c.y), pen=pg.mkPen(c.colour, width=1.5),
                                      name=c.name)
            self._items.append(item)
        if self.Y_RANGE is not None:
            self.plot.setYRange(*self.Y_RANGE, padding=0)
        else:
            self.plot.enableAutoRange(axis="y")
        legend = "".join(f"<span style='color:{c.colour}'>━</span> {c.name}<br>" for c in result.curves if c.name)
        self.info.setText(legend + ("<br>" if legend and result.summary else "") + result.summary)

    def _update_title(self):
        text = "<b>" + self.title_text() + "</b>"
        if self.state.audio is not None:
            channel = QCoreApplication.translate("FeatureLane", "channel: {c}")
            text += " &nbsp; " + channel.format(c=channel_label(self, self.state))
        self.title.setText(text)

    def retranslate(self):
        self._update_title()
        label, unit = self.y_label()
        self.plot.setLabel("left", label, units=unit)
        if self.result is not None:
            self._key = None                 # texts of the curves are made in compute(): build them again
            self.recompute()
