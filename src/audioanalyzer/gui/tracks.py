"""Feature tracks in the scrollable track area, and the overview.

Every time track (spectrogram, waveform, RMS) shows the visible range of :class:`ViewState`; the "selected
block" track has its own short time axis. Mouse handling is the same in all time tracks
(:class:`TimeInteraction`): Ctrl+wheel zooms, Shift+wheel pans, the plain wheel scrolls the track area,
a click selects a block, dragging selects a region.
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import (QT_TRANSLATE_NOOP, QCoreApplication, QEvent, QObject, QPointF, QRectF, QRunnable, Qt,
                            QThreadPool, Signal)
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from ..dsp import StftParams, block_samples, block_spectrum, rms_track
from ..dsp.spectrogram import n_blocks_total, spectrogram_blocks, window
from .state import ViewState

pg.setConfigOptions(imageAxisOrder="row-major", antialias=False)

SIDE_WIDTH = 230
LEVEL_RANGE = (-120.0, 0.0)
CHANNEL_COLOURS = ("#1f77b4", "#d62728")
BLOCK_BRUSH = (44, 160, 44, 45)
REGION_BRUSH = (255, 200, 0, 55)
CURSOR_PEN = pg.mkPen((230, 120, 0), width=2, style=Qt.PenStyle.DashLine)
MAX_COLUMNS = 1600


class LocaleAxis(pg.AxisItem):
    """Axis labels in the current language (decimal comma in German) and without SI prefixes on plain numbers."""

    def tickStrings(self, values, scale, spacing):
        from PySide6.QtCore import QLocale
        point = QLocale().decimalPoint()
        return [s.replace(".", point).replace("-", "−") for s in super().tickStrings(values, scale, spacing)]


def _axes() -> dict:
    return {"left": LocaleAxis("left"), "bottom": LocaleAxis("bottom")}


def _plain_plot(**kw) -> pg.PlotWidget:
    p = pg.PlotWidget(axisItems=_axes(), **kw)
    p.setBackground("w")
    p.setMenuEnabled(False)
    p.hideButtons()
    p.getPlotItem().vb.setMouseEnabled(False, False)
    p.showGrid(x=True, y=True, alpha=0.25)
    for ax in ("left", "bottom"):
        p.getAxis(ax).setPen("k")
        p.getAxis(ax).setTextPen("k")
    p.getAxis("left").setWidth(62)
    return p


class TimePlot(pg.PlotWidget):
    """Plot with the shared time axis, a playhead, the selected block and the region."""

    def __init__(self, state: ViewState, show_block: bool = True):
        super().__init__(axisItems=_axes())
        self.state = state
        self.setBackground("w")
        self.setMenuEnabled(False)
        self.hideButtons()
        self.getPlotItem().vb.setMouseEnabled(False, False)
        self.showGrid(x=True, y=True, alpha=0.25)
        for ax in ("left", "bottom"):
            self.getAxis(ax).setPen("k")
            self.getAxis(ax).setTextPen("k")
        self.getAxis("left").setWidth(62)
        self.region_item = pg.LinearRegionItem(movable=False, brush=REGION_BRUSH, pen=pg.mkPen(None))
        self.region_item.setZValue(5)
        self.region_item.hide()
        self.addItem(self.region_item, ignoreBounds=True)
        self.block_item = None
        if show_block:
            self.block_item = pg.LinearRegionItem(movable=False, brush=BLOCK_BRUSH,
                                                  pen=pg.mkPen((44, 160, 44), width=1))
            self.block_item.setZValue(6)
            self.addItem(self.block_item, ignoreBounds=True)
        self.playhead = pg.InfiniteLine(angle=90, pen=pg.mkPen((0, 0, 0), width=2))
        self.playhead.setZValue(20)
        self.playhead.hide()
        self.addItem(self.playhead, ignoreBounds=True)
        self.cursor = pg.InfiniteLine(angle=90, pen=CURSOR_PEN)
        self.cursor.setZValue(19)
        self.addItem(self.cursor, ignoreBounds=True)
        state.cursor_changed.connect(lambda s: self.cursor.setValue(s / self.state.fs))
        state.view_changed.connect(self._on_view)
        state.region_changed.connect(self._on_region)
        state.block_changed.connect(self._on_block)
        state.params_changed.connect(lambda: self._on_block(state.block))

    def time_at(self, pos) -> float:
        return self.getPlotItem().vb.mapSceneToView(self.mapToScene(pos.toPoint())).x()

    def _on_view(self, s: float, e: float):
        self.setXRange(s, e, padding=0)

    def _on_region(self, region):
        if region is None:
            self.region_item.hide()
        else:
            self.region_item.setRegion((region[0] / self.state.fs, region[1] / self.state.fs))
            self.region_item.show()

    def _on_block(self, _index: int):
        if self.block_item is not None and self.state.audio is not None:
            self.block_item.setRegion(self.state.block_range_s())

    def set_playhead(self, t: float | None):
        if t is None:
            self.playhead.hide()
        else:
            self.playhead.setValue(t)
            self.playhead.show()


class TimeInteraction(QObject):
    """Wheel and mouse handling for a time plot (installed on its viewport)."""

    DRAG_PIXELS = 4

    def __init__(self, plot: TimePlot, scroll: QScrollArea | None):
        super().__init__(plot)
        self.plot, self.scroll, self.state = plot, scroll, plot.state
        self._press = None
        self._dragging = False
        plot.viewport().installEventFilter(self)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if self.state.audio is None:
            return False
        if t == QEvent.Type.Wheel:
            d = ev.angleDelta()
            steps = (d.y() or d.x()) / 120.0
            mods = ev.modifiers()
            if mods & Qt.KeyboardModifier.ControlModifier:
                self.state.zoom(0.8 ** steps, self.plot.time_at(ev.position()))
            elif mods & Qt.KeyboardModifier.ShiftModifier:
                self.state.pan(-0.1 * steps)
            elif self.scroll is not None:
                bar = self.scroll.verticalScrollBar()
                bar.setValue(bar.value() - int(steps * bar.singleStep() * 3))
            return True
        if t == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            self._press = (ev.position(), self.plot.time_at(ev.position()))
            self._dragging = False
            return True
        if t == QEvent.Type.MouseMove and self._press is not None:
            if not self._dragging and (ev.position() - self._press[0]).manhattanLength() > self.DRAG_PIXELS:
                self._dragging = True
            if self._dragging:
                fs = self.state.fs
                self.state.set_region((self._press[1] * fs, self.plot.time_at(ev.position()) * fs))
            return True
        if t == QEvent.Type.MouseButtonRelease and self._press is not None:
            if not self._dragging:
                self.state.set_block_at(self._press[1])
            self._press = None
            self._dragging = False
            return True
        return False


class TrackRow(QWidget):
    """One row: title, main plot, side panel; context menu to hide the row and set parameters."""

    hide_requested = Signal()

    def __init__(self, title: str, main: QWidget, side: QWidget | None, height: int):
        super().__init__()
        self.title = QLabel(f"<b>{title}</b>")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(0)
        lay.addWidget(self.title)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(main, 1)
        if side is None:
            side = QWidget()
        side.setFixedWidth(SIDE_WIDTH)
        row.addWidget(side)
        lay.addLayout(row)
        self.setFixedHeight(height)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.main, self.side = main, side

    def fill_menu(self, menu: QMenu):
        """Subclasses add their parameters."""

    def _menu(self, pos):
        menu = QMenu(self)
        self.fill_menu(menu)
        if not menu.isEmpty():
            menu.addSeparator()
        menu.addAction(QCoreApplication.translate("TrackRow", "Hide track"), self.hide_requested.emit)
        menu.exec(self.mapToGlobal(pos))

    def retranslate(self):
        """Set all texts again after a language change."""


# ---------------------------------------------------------------------------------------------- spectrogram
class _SpecSignals(QObject):
    done = Signal(int, object)


class _SpecJob(QRunnable):
    def __init__(self, generation, x, fs, params, blocks, signals):
        super().__init__()
        self.args = (generation, x, fs, params, blocks)
        self.signals = signals

    def run(self):
        generation, x, fs, params, blocks = self.args
        f, t, level = spectrogram_blocks(x, fs, params, blocks)
        self.signals.done.emit(generation, (f, t, level, blocks))


class SpectrogramRow(TrackRow):
    BLOCK_LENGTHS = (256, 512, 1024, 2048, 4096, 8192, 16384)
    WINDOWS = (("hann", QT_TRANSLATE_NOOP("SpectrogramRow", "Hann")),
               ("hamming", QT_TRANSLATE_NOOP("SpectrogramRow", "Hamming")),
               ("blackmanharris", QT_TRANSLATE_NOOP("SpectrogramRow", "Blackman-Harris")),
               ("boxcar", QT_TRANSLATE_NOOP("SpectrogramRow", "Rectangular")))
    OVERLAPS = (0.5, 0.75, 0.875)

    def __init__(self, state: ViewState, scroll):
        self.state = state
        self.plot = TimePlot(state)
        self.plot.setLabel("left", self.tr("Frequency"), units="Hz")
        self.image = pg.ImageItem()
        self.image.setColorMap(pg.colormap.get("plasma"))
        self.image.setLevels(LEVEL_RANGE)
        self.plot.addItem(self.image)
        self.side_plot = _plain_plot()
        self.side_plot.setLabel("bottom", self.tr("Level"), units="dBFS")
        self.side_plot.getAxis("left").setWidth(0)
        self.side_plot.getAxis("left").setStyle(showValues=False)
        self.side_plot.setYLink(self.plot)
        self.side_plot.setXRange(*LEVEL_RANGE, padding=0)
        self.curve = self.side_plot.plot(pen=pg.mkPen("#1f77b4", width=1))
        self.log_freq = False
        super().__init__(self.tr("Spectrogram and block spectrum"), self.plot, self.side_plot, 300)
        TimeInteraction(self.plot, scroll)
        self._signals = _SpecSignals()
        self._signals.done.connect(self._on_done)
        self._generation = 0
        state.audio_changed.connect(self._on_audio)
        state.view_changed.connect(lambda s, e: self.refresh())
        state.params_changed.connect(self._on_params)
        state.block_changed.connect(self._on_block)

    def _on_audio(self):
        self.plot.setYRange(0, self.state.fs / 2, padding=0)
        self._update_title()

    def retranslate(self):
        self.plot.setLabel("left", self.tr("Frequency"), units="Hz")
        self.side_plot.setLabel("bottom", self.tr("Level"), units="dBFS")
        self._update_title()

    def _on_params(self):
        self._update_title()
        self.refresh()

    def _update_title(self):
        p = self.state.stft
        name = dict(self.WINDOWS)[p.window]
        self.title.setText("<b>" + self.tr("Spectrogram and block spectrum") + "</b> &nbsp; "
                           + self.tr("N = {n}, {window}, overlap {ov} %").format(
                               n=p.block_len, window=self.tr(name), ov=int(round(p.overlap * 100)))
                           + " &nbsp; " + self.tr("channel: {c}").format(c=channel_label(self, self.state)))

    def refresh(self):
        st = self.state
        if st.audio is None:
            return
        p = st.stft
        s, e = st.view
        first = int(np.floor((s * st.fs - p.block_len / 2) / p.hop))
        last = int(np.ceil((e * st.fs - p.block_len / 2) / p.hop)) + 1
        first, last = max(first, 0), min(last, n_blocks_total(len(st.mono), p) - 1)
        if last < first:
            self.image.clear()
            return
        step = max(1, int(np.ceil((last - first + 1) / MAX_COLUMNS)))
        blocks = np.arange(first, last + 1, step)
        self._generation += 1
        QThreadPool.globalInstance().start(_SpecJob(self._generation, st.mono, st.fs, p, blocks, self._signals))

    def _on_done(self, generation, result):
        if generation != self._generation:
            return
        f, t, level, blocks = result
        if len(t) == 0:
            self.image.clear()
            return
        p = self.state.stft
        dt = (blocks[1] - blocks[0]) * p.hop / self.state.fs if len(blocks) > 1 else p.hop / self.state.fs
        df = f[1] - f[0]
        self.image.setImage(level.T, autoLevels=False, levels=LEVEL_RANGE)
        self.image.setRect(QRectF(t[0] - dt / 2, -df / 2, dt * len(t), df * len(f)))

    def _on_block(self, index: int):
        st = self.state
        if st.audio is None:
            return
        f, level = block_spectrum(st.mono, st.fs, st.stft, index)
        self.curve.setData(level, f)

    def fill_menu(self, menu: QMenu):
        st = self.state
        sub = menu.addMenu(self.tr("Block length N"))
        g = QActionGroup(sub)
        for n in self.BLOCK_LENGTHS:
            a = QAction(str(n), sub, checkable=True, checked=(n == st.stft.block_len))
            a.triggered.connect(lambda _=False, n=n: st.set_stft(StftParams(n, st.stft.window, st.stft.overlap)))
            g.addAction(a)
            sub.addAction(a)
        sub = menu.addMenu(self.tr("Window"))
        for key, name in self.WINDOWS:
            a = QAction(self.tr(name), sub, checkable=True, checked=(key == st.stft.window))
            a.triggered.connect(lambda _=False, k=key: st.set_stft(StftParams(st.stft.block_len, k, st.stft.overlap)))
            sub.addAction(a)
        sub = menu.addMenu(self.tr("Overlap"))
        for ov in self.OVERLAPS:
            a = QAction(f"{ov * 100:g} %", sub, checkable=True, checked=abs(ov - st.stft.overlap) < 1e-9)
            a.triggered.connect(lambda _=False, o=ov: st.set_stft(StftParams(st.stft.block_len, st.stft.window, o)))
            sub.addAction(a)


def channel_label(widget: QObject, state: ViewState) -> str:
    if state.audio is None or state.audio.n_channels == 1:
        return QCoreApplication.translate("tracks", "mono")
    return {"left": QCoreApplication.translate("tracks", "L"),
            "right": QCoreApplication.translate("tracks", "R"),
            "mid": QCoreApplication.translate("tracks", "(L+R)/2")}[state.channel]


# ---------------------------------------------------------------------------------------------- waveform
class WaveformRow(TrackRow):
    def __init__(self, state: ViewState, scroll):
        self.state = state
        self.plot = TimePlot(state)
        self.plot.setLabel("left", self.tr("Amplitude"))
        self.plot.getAxis("left").enableAutoSIPrefix(False)
        self.plot.setYRange(-1.05, 1.05, padding=0)
        self.curves = []
        self.info = QLabel()
        self.info.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.info.setWordWrap(True)
        self.info.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        super().__init__(self.tr("Waveform"), self.plot, self.info, 190)
        TimeInteraction(self.plot, scroll)
        state.audio_changed.connect(self._on_audio)
        state.view_changed.connect(lambda s, e: self.refresh())
        state.block_changed.connect(lambda i: self._update_info())
        state.params_changed.connect(self._update_info)

    def _on_audio(self):
        for c in self.curves:
            self.plot.removeItem(c)
        self.curves = [self.plot.plot(pen=pg.mkPen(CHANNEL_COLOURS[i], width=1))
                       for i in range(self.state.audio.n_channels)]
        self._update_info()

    def refresh(self):
        st = self.state
        if st.audio is None:
            return
        s, e = st.view
        a, b = int(s * st.fs), int(np.ceil(e * st.fs)) + 1
        width = max(200, self.plot.width())
        for c, env in zip(self.curves, st.envelopes):
            if b - a <= 2 * width:                   # zoomed in: draw the samples themselves
                k = np.arange(max(a, 0), min(b, st.audio.n_samples))
                c.setData(k / st.fs, env.x[k], connect="all",
                          symbol="o" if b - a < width / 4 else None, symbolSize=4)
            else:                                    # min/max per pixel as vertical strokes
                lo, hi = env.query(a, b, width)
                t = np.linspace(s, e, len(lo))
                c.setData(np.repeat(t, 2), np.column_stack([lo, hi]).ravel(), connect="pairs", symbol=None)

    def retranslate(self):
        self.title.setText("<b>" + self.tr("Waveform") + "</b>")
        self.plot.setLabel("left", self.tr("Amplitude"))
        self._update_info()

    def _update_info(self):
        st = self.state
        a = st.audio
        if a is None:
            return
        b0, b1 = st.block_range_s()
        self.info.setText(
            f"<b>{a.path.name}</b><br>"
            + self.tr("{fmt} {sub}, {fs} Hz, {ch} ch").format(fmt=a.format, sub=a.subtype, fs=a.fs, ch=a.n_channels)
            + "<br>" + self.tr("Duration: {d} s").format(d=fmt_num(a.duration, 3))
            + "<br>" + self.tr("Loaded with: {l}").format(l=a.loader)
            + "<br><br>" + self.tr("Selected block {i}").format(i=st.block)
            + "<br>" + self.tr("{a} s to {b} s").format(a=fmt_num(b0, 4), b=fmt_num(b1, 4)))


def fmt_num(x: float, decimals: int) -> str:
    """Number in the current language (decimal comma in German)."""
    from PySide6.QtCore import QLocale
    return QLocale().toString(float(x), "f", decimals)


# ---------------------------------------------------------------------------------------------- selected block
class BlockRow(TrackRow):
    def __init__(self, state: ViewState):
        self.state = state
        self.plot = _plain_plot()
        self.plot.setLabel("bottom", self.tr("Time in the block"), units="s")
        self.plot.setLabel("left", self.tr("Amplitude"))
        self.plot.getAxis("left").enableAutoSIPrefix(False)
        self.curve = self.plot.plot(pen=pg.mkPen("#1f77b4", width=1))
        self.win_curve = self.plot.plot(pen=pg.mkPen((120, 120, 120), width=1, style=Qt.PenStyle.DashLine))
        self.windowed = False
        super().__init__(self.tr("Selected block"), self.plot, None, 190)
        state.block_changed.connect(lambda i: self.refresh())
        state.params_changed.connect(self.refresh)

    def retranslate(self):
        self.plot.setLabel("bottom", self.tr("Time in the block"), units="s")
        self.plot.setLabel("left", self.tr("Amplitude"))
        self.title.setText("<b>" + self.tr("Selected block") + "</b>")
        self.refresh()

    def refresh(self):
        st = self.state
        if st.audio is None:
            return
        try:
            seg = block_samples(st.mono, st.stft, st.block, windowed=self.windowed)
        except IndexError:
            return
        t = np.arange(len(seg)) / st.fs
        self.curve.setData(t, seg)
        if self.windowed:
            peak = max(float(np.max(np.abs(block_samples(st.mono, st.stft, st.block)))), 1e-12)
            self.win_curve.setData(t, peak * window(st.stft.window, st.stft.block_len))
        else:
            self.win_curve.setData([], [])
        self.title.setText("<b>" + self.tr("Selected block") + "</b> &nbsp; "
                           + (self.tr("multiplied by the window") if self.windowed else self.tr("without window")))

    def fill_menu(self, menu: QMenu):
        a = menu.addAction(self.tr("Multiply by the window"))
        a.setCheckable(True)
        a.setChecked(self.windowed)
        a.toggled.connect(self._set_windowed)

    def _set_windowed(self, on: bool):
        self.windowed = on
        self.refresh()


# ---------------------------------------------------------------------------------------------- RMS
class RmsRow(TrackRow):
    BLOCKS_S = (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0)

    def __init__(self, state: ViewState, scroll):
        self.state = state
        self.plot = TimePlot(state, show_block=False)
        self.plot.setLabel("left", self.tr("RMS"), units="dBFS")
        self.plot.setYRange(-80, 3, padding=0)
        self.curve = self.plot.plot(pen=pg.mkPen("#1f77b4", width=1.5), stepMode=None)
        super().__init__(self.tr("RMS level"), self.plot, None, 170)
        TimeInteraction(self.plot, scroll)
        state.audio_changed.connect(self.recompute)
        state.params_changed.connect(self.recompute)

    def retranslate(self):
        self.plot.setLabel("left", self.tr("RMS"), units="dBFS")
        self.title.setText("<b>" + self.tr("RMS level") + "</b>")
        self.recompute()

    def recompute(self):
        st = self.state
        if st.audio is None:
            return
        n = max(1, int(round(st.rms_block_s * st.fs)))
        t, lv = rms_track(st.mono, st.fs, n)
        self.curve.setData(t, lv)
        self.title.setText("<b>" + self.tr("RMS level") + "</b> &nbsp; "
                           + self.tr("block {b} ms, AES17 (sine with full-scale peak = 0 dBFS), channel: {c}").format(
                               b=fmt_num(st.rms_block_s * 1000, 0), c=channel_label(self, st)))

    def fill_menu(self, menu: QMenu):
        sub = menu.addMenu(self.tr("Block length"))
        for b in self.BLOCKS_S:
            a = QAction(f"{b * 1000:g} ms", sub, checkable=True, checked=abs(b - self.state.rms_block_s) < 1e-12)
            a.triggered.connect(lambda _=False, b=b: self.state.set_rms_block(b))
            sub.addAction(a)


# ---------------------------------------------------------------------------------------------- overview
class Overview(QWidget):
    """Waveform of the whole file, split into two halves.

    * Upper half (values above zero): the view. Drag the blue rectangle to move it, drag its edges to zoom,
      click elsewhere to centre the view there, wheel zooms (Shift + wheel pans).
    * Lower half (values below zero): block and region. Click selects the block, dragging selects the region
      (for the loop).
    """

    DRAG_PIXELS = 4

    def __init__(self, state: ViewState):
        super().__init__()
        self.state = state
        self.plot = _plain_plot()
        self.plot.setYRange(-1.12, 1.12, padding=0)
        self.plot.getAxis("left").setStyle(showValues=False)
        self.plot.getAxis("left").setWidth(62)
        self.plot.showGrid(x=True, y=False)
        self.curves = []
        self.plot.addItem(pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen((150, 150, 150), width=1)), ignoreBounds=True)
        self.view_item = pg.LinearRegionItem(brush=(31, 119, 180, 50), pen=pg.mkPen((31, 119, 180), width=2),
                                             span=(0.5, 1.0))
        self.view_item.setZValue(10)
        self.plot.addItem(self.view_item, ignoreBounds=True)
        self.region_item = pg.LinearRegionItem(movable=False, brush=(255, 200, 0, 110), pen=pg.mkPen(None),
                                               span=(0.0, 0.5))
        self.region_item.hide()
        self.plot.addItem(self.region_item, ignoreBounds=True)
        self.block_item = pg.LinearRegionItem(movable=False, brush=(44, 160, 44, 120),
                                              pen=pg.mkPen((44, 160, 44), width=2), span=(0.0, 0.5))
        self.plot.addItem(self.block_item, ignoreBounds=True)
        self.cursor = pg.InfiniteLine(angle=90, pen=CURSOR_PEN)
        self.cursor.setZValue(19)
        self.plot.addItem(self.cursor, ignoreBounds=True)
        self.playhead = pg.InfiniteLine(angle=90, pen=pg.mkPen((0, 0, 0), width=2))
        self.playhead.setZValue(20)
        self.playhead.hide()
        self.plot.addItem(self.playhead, ignoreBounds=True)
        self.hint_view = pg.TextItem(color=(31, 119, 180), anchor=(0, 0))
        self.hint_block = pg.TextItem(color=(60, 130, 60), anchor=(0, 1))
        for h in (self.hint_view, self.hint_block):
            h.setZValue(30)
            self.plot.addItem(h, ignoreBounds=True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4 + SIDE_WIDTH + 4, 2)
        lay.addWidget(self.plot)
        self.setFixedHeight(112)
        self._updating = False
        self._press = None
        self._dragging = False
        self.view_item.sigRegionChanged.connect(self._on_drag)
        state.audio_changed.connect(self._on_audio)
        state.view_changed.connect(self._on_view)
        state.region_changed.connect(self._on_region)
        state.block_changed.connect(self._on_block)
        state.params_changed.connect(lambda: self._on_block(state.block))
        state.cursor_changed.connect(lambda s: self.cursor.setValue(s / self.state.fs))
        self.plot.viewport().installEventFilter(self)
        self.retranslate()

    def retranslate(self):
        self.hint_view.setText(self.tr("view"))
        self.hint_block.setText(self.tr("block / region"))

    def _on_audio(self):
        st = self.state
        for c in self.curves:
            self.plot.removeItem(c)
        width = 1600
        self.curves = []
        for i, env in enumerate(st.envelopes):
            lo, hi = env.query(0, st.audio.n_samples, width)
            t = np.linspace(0, st.duration, len(lo))
            self.curves.append(self.plot.plot(np.repeat(t, 2), np.column_stack([lo, hi]).ravel(), connect="pairs",
                                              pen=pg.mkPen(CHANNEL_COLOURS[i], width=1)))
        self.plot.setXRange(0, st.duration, padding=0)
        self.view_item.setBounds((0, st.duration))
        self.hint_view.setPos(0, 1.12)
        self.hint_block.setPos(0, -1.12)

    def _on_view(self, s, e):
        self._updating = True
        self.view_item.setRegion((s, e))
        self._updating = False

    def _on_drag(self):
        if not self._updating and self.state.audio is not None:
            s, e = self.view_item.getRegion()
            self.state.set_view(s, e)

    def _on_region(self, region):
        if region is None:
            self.region_item.hide()
        else:
            self.region_item.setRegion((region[0] / self.state.fs, region[1] / self.state.fs))
            self.region_item.show()

    def _on_block(self, _index):
        if self.state.audio is not None:
            self.block_item.setRegion(self.state.block_range_s())

    def set_playhead(self, t):
        if t is None:
            self.playhead.hide()
        else:
            self.playhead.setValue(t)
            self.playhead.show()

    def _map(self, pos) -> QPointF:
        return self.plot.getPlotItem().vb.mapSceneToView(self.plot.mapToScene(pos.toPoint()))

    def eventFilter(self, obj, ev):
        st = self.state
        if st.audio is None:
            return False
        t = ev.type()
        if t == QEvent.Type.Wheel:
            d = ev.angleDelta()
            steps = (d.y() or d.x()) / 120.0
            if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                st.pan(-0.1 * steps)
            else:
                st.zoom(0.8 ** steps, self._map(ev.position()).x())
            return True
        if t == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            p = self._map(ev.position())
            if p.y() >= 0:                                   # upper half: the view
                s, e = st.view
                if s <= p.x() <= e:
                    return False                             # let the rectangle be dragged or resized
                st.set_view(p.x() - (e - s) / 2, p.x() + (e - s) / 2)
                return True
            self._press = (ev.position(), p.x())             # lower half: block or region
            self._dragging = False
            return True
        if t == QEvent.Type.MouseMove and self._press is not None:
            if not self._dragging and (ev.position() - self._press[0]).manhattanLength() > self.DRAG_PIXELS:
                self._dragging = True
            if self._dragging:
                st.set_region((self._press[1] * st.fs, self._map(ev.position()).x() * st.fs))
            return True
        if t == QEvent.Type.MouseButtonRelease and self._press is not None:
            if not self._dragging:
                st.set_block_at(self._press[1])
                s, e = st.view
                if not s <= self._press[1] <= e:             # keep the selected block visible
                    st.set_view(self._press[1] - (e - s) / 2, self._press[1] + (e - s) / 2)
            self._press = None
            self._dragging = False
            return True
        return False


__all__ = ["BlockRow", "Overview", "RmsRow", "SpectrogramRow", "TimePlot", "TrackRow", "WaveformRow", "QPointF"]
