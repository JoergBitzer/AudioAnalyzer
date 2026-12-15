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
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QMenu, QScrollArea, QSizePolicy,
                               QToolButton, QVBoxLayout, QWidget)

from ..dsp import StftParams, block_samples, block_spectrum, rms_track
from ..dsp.level import STAT_KEYS, level_statistics
from ..dsp.music import note_name
from ..dsp.spectrogram import (auto_level_range, n_blocks_total, spectrogram_blocks, to_log_frequency,
                               welch_statistics, window)
from .state import ViewState

pg.setConfigOptions(imageAxisOrder="row-major", antialias=False)

SIDE_WIDTH = 300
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
        self.region_item = pg.LinearRegionItem(movable=False, brush=REGION_BRUSH,
                                               pen=pg.mkPen((230, 170, 0), width=2))   # edges: visible on the spectrogram too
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


FULL_SCALE = 1.05          # default amplitude range ±1.05 (full scale plus a margin)
MIN_AMPLITUDE = 1e-5       # deepest amplitude zoom, about -100 dBFS


def is_amplitude_zoom(ev) -> bool:
    """Ctrl + Shift + wheel zooms the amplitude axis of all waveform displays."""
    m = ev.modifiers()
    return bool(m & Qt.KeyboardModifier.ControlModifier) and bool(m & Qt.KeyboardModifier.ShiftModifier)


def zoom_amplitude(plot: pg.PlotWidget, steps: float):
    """Symmetric zoom of the amplitude axis around 0."""
    lo, hi = plot.getPlotItem().vb.viewRange()[1]
    half = float(np.clip(max(abs(lo), abs(hi)) * 0.8 ** steps, MIN_AMPLITUDE, FULL_SCALE))
    plot.setYRange(-half, half, padding=0)


def scroll_by_wheel(scroll: QScrollArea | None, steps: float):
    if scroll is not None:
        bar = scroll.verticalScrollBar()
        bar.setValue(bar.value() - int(steps * bar.singleStep() * 3))


class AmplitudeWheel(QObject):
    """Wheel handling for plots without a time axis (selected block): Ctrl+Shift zooms the amplitude,
    the plain wheel scrolls the track area."""

    def __init__(self, plot: pg.PlotWidget, scroll: QScrollArea | None):
        super().__init__(plot)
        self.plot, self.scroll = plot, scroll
        plot.viewport().installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Wheel:
            d = ev.angleDelta()
            steps = (d.y() or d.x()) / 120.0
            if is_amplitude_zoom(ev):
                zoom_amplitude(self.plot, steps)
            elif not ev.modifiers():
                scroll_by_wheel(self.scroll, steps)
            return True
        return False


class TimeInteraction(QObject):
    """Wheel and mouse handling for a time plot (installed on its viewport)."""

    DRAG_PIXELS = 4

    def __init__(self, plot: TimePlot, scroll: QScrollArea | None, axis_wheel=None, amplitude_zoom=False,
                 rect_zoom=None):
        """``axis_wheel(steps, modifiers, y_view)`` handles the wheel over the left axis (e.g. frequency zoom);
        ``amplitude_zoom``: Ctrl + Shift + wheel zooms the y axis (waveform displays);
        ``rect_zoom(t0, t1, y0, y1)``: Ctrl + drag draws a rectangle (time x y, in view coordinates) and hands it
        over on release (spectrogram: frequency limits, region and view)."""
        super().__init__(plot)
        self.plot, self.scroll, self.state = plot, scroll, plot.state
        self.axis_wheel = axis_wheel
        self.amplitude_zoom = amplitude_zoom
        self.rect_zoom = rect_zoom
        self._press = None
        self._dragging = False
        self._rect = None                    # rubber band while Ctrl + dragging
        plot.viewport().installEventFilter(self)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if self.state.audio is None:
            return False
        if t == QEvent.Type.Wheel:
            d = ev.angleDelta()
            steps = (d.y() or d.x()) / 120.0
            mods = ev.modifiers()
            if self.amplitude_zoom and is_amplitude_zoom(ev):
                zoom_amplitude(self.plot, steps)
            elif self.axis_wheel is not None and ev.position().x() < self.plot.getAxis("left").width():
                y = self.plot.getPlotItem().vb.mapSceneToView(self.plot.mapToScene(ev.position().toPoint())).y()
                self.axis_wheel(steps, mods, y)
            elif mods & Qt.KeyboardModifier.ControlModifier:
                self.state.zoom(0.8 ** steps, self.plot.time_at(ev.position()))
            elif mods & Qt.KeyboardModifier.ShiftModifier:
                self.state.pan(-0.1 * steps)
            else:
                scroll_by_wheel(self.scroll, steps)
            return True
        if t == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            mods = ev.modifiers()
            self._press = (ev.position(), self.plot.time_at(ev.position()),
                           bool(mods & Qt.KeyboardModifier.ShiftModifier),
                           self.rect_zoom is not None and bool(mods & Qt.KeyboardModifier.ControlModifier),
                           self._view_point(ev.position()))
            self._dragging = False
            return True
        if t == QEvent.Type.MouseMove and self._press is not None:
            if not self._dragging and (ev.position() - self._press[0]).manhattanLength() > self.DRAG_PIXELS:
                self._dragging = True
            if self._dragging and self._press[3]:          # Ctrl: rectangle in time and frequency
                self._draw_rect(self._press[4], self._view_point(ev.position()))
            elif self._dragging:
                fs = self.state.fs
                self.state.set_region((self._press[1] * fs, self.plot.time_at(ev.position()) * fs))
            return True
        if t == QEvent.Type.MouseButtonRelease and self._press is not None:
            if self._dragging and self._press[3]:
                p0, p1 = self._press[4], self._view_point(ev.position())
                self._remove_rect()
                self._press = None
                self._dragging = False
                self.rect_zoom(min(p0.x(), p1.x()), max(p0.x(), p1.x()), min(p0.y(), p1.y()), max(p0.y(), p1.y()))
                return True
            if not self._dragging:
                if self._press[2]:                          # Shift + click: cursor
                    self.state.set_cursor(int(round(self._press[1] * self.state.fs)))
                else:
                    self.state.set_block_at(self._press[1])
            self._press = None
            self._dragging = False
            return True
        return False

    def _view_point(self, pos) -> QPointF:
        return self.plot.getPlotItem().vb.mapSceneToView(self.plot.mapToScene(pos.toPoint()))

    def _draw_rect(self, p0: QPointF, p1: QPointF):
        from PySide6.QtWidgets import QGraphicsRectItem
        if self._rect is None:
            self._rect = QGraphicsRectItem()
            self._rect.setPen(pg.mkPen((255, 255, 255), width=2, style=Qt.PenStyle.DashLine))
            self._rect.setBrush(pg.mkBrush(255, 255, 255, 40))
            self._rect.setZValue(50)
            self.plot.addItem(self._rect, ignoreBounds=True)
        self._rect.setRect(QRectF(p0, p1).normalized())

    def _remove_rect(self):
        if self._rect is not None:
            self.plot.removeItem(self._rect)
            self._rect = None


class TrackRow(QWidget):
    """One row: title, main plot, side panel; context menu to hide the row and set parameters."""

    hide_requested = Signal()

    def __init__(self, title: str, main: QWidget, side: QWidget | None, height: int):
        super().__init__()
        self.title = QLabel(f"<b>{title}</b>")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(0)
        self.header = QHBoxLayout()
        self.header.setSpacing(6)
        self.header.addWidget(self.title)
        self.header.addStretch(1)
        lay.addLayout(self.header)
        self.header2 = QHBoxLayout()          # optional second line for controls (stays empty if unused)
        self.header2.setSpacing(6)
        lay.addLayout(self.header2)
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


class _WelchJob(QRunnable):
    def __init__(self, generation, x, fs, params, start, stop, signals):
        super().__init__()
        self.args = (generation, x, fs, params, start, stop)
        self.signals = signals

    def run(self):
        generation, x, fs, params, start, stop = self.args
        self.signals.done.emit(generation, welch_statistics(x, fs, params, start, stop))


class _SpecJobLog(_SpecJob):
    """Like _SpecJob, plus resampling onto a logarithmic frequency grid."""

    def __init__(self, generation, x, fs, params, blocks, signals, f_low):
        super().__init__(generation, x, fs, params, blocks, signals)
        self.f_low = f_low

    def run(self):
        generation, x, fs, params, blocks = self.args
        f, t, level = spectrogram_blocks(x, fs, params, blocks)
        if len(t):
            f, level = to_log_frequency(level, f, self.f_low)
        self.signals.done.emit(generation, (f, t, level, blocks))


def _linear_map(name: str, colours) -> pg.ColorMap:
    return pg.ColorMap(np.linspace(0.0, 1.0, len(colours)), colours, name=name)


def _binary_map() -> pg.ColorMap:
    """Black below the middle of the colour range, white above: a true two-colour map (e.g. for binary masks).
    The threshold is the middle between the two handles of the colour scale."""
    pos = np.linspace(0.0, 1.0, 512)
    colours = np.where(pos[:, None] < 0.5, [0, 0, 0, 255], [255, 255, 255, 255]).astype(np.ubyte)
    return pg.ColorMap(pos, colours, name="bw")


COLORMAPS = {   # key: (translatable name, factory)
    "plasma": (QT_TRANSLATE_NOOP("SpectrogramRow", "Plasma (default)"), lambda: pg.colormap.get("plasma")),
    "viridis": (QT_TRANSLATE_NOOP("SpectrogramRow", "Viridis"), lambda: pg.colormap.get("viridis")),
    "rainbow": (QT_TRANSLATE_NOOP("SpectrogramRow", "Rainbow (jet)"), lambda: _linear_map(
        "rainbow", [(0, 0, 128), (0, 0, 255), (0, 255, 255), (255, 255, 0), (255, 0, 0), (128, 0, 0)])),
    "hot": (QT_TRANSLATE_NOOP("SpectrogramRow", "Hot"), lambda: _linear_map(
        "hot", [(0, 0, 0), (230, 0, 0), (255, 210, 0), (255, 255, 255)])),
    "gray": (QT_TRANSLATE_NOOP("SpectrogramRow", "Gray"), lambda: _linear_map("gray", [(0, 0, 0), (255, 255, 255)])),
    "bw": (QT_TRANSLATE_NOOP("SpectrogramRow", "Black/white (binary, threshold in the middle of the range)"),
           _binary_map),
}


class ColourScale(pg.PlotWidget):
    """Colour bar on a fixed dB axis with two handles (a horizontal region): the handles are the dB values of the
    lowest and the highest colour. Dragging the middle moves both."""

    levels_changed = Signal(float, float)
    AXIS = (-160.0, 10.0)

    def __init__(self, cmap, levels):
        super().__init__(axisItems={"left": LocaleAxis("left")})
        self.setBackground("w")
        self.setMenuEnabled(False)
        self.hideButtons()
        self.getPlotItem().vb.setMouseEnabled(False, False)
        self.hideAxis("bottom")
        ax = self.getAxis("left")
        ax.setPen("k")
        ax.setTextPen("k")
        ax.setWidth(48)
        self.setXRange(0, 1, padding=0)
        self.setYRange(*self.AXIS, padding=0)
        grid = np.linspace(*self.AXIS, 512)[:, None]       # rows = dB values; shown with the same colour map
        self.bar = pg.ImageItem(grid)
        self.bar.setColorMap(cmap)
        self.bar.setRect(QRectF(0.25, self.AXIS[0], 0.5, self.AXIS[1] - self.AXIS[0]))
        self.addItem(self.bar)
        self.region = pg.LinearRegionItem(values=levels, orientation="horizontal", bounds=self.AXIS,
                                          brush=(0, 0, 0, 0), pen=pg.mkPen((0, 0, 0), width=3),
                                          hoverPen=pg.mkPen((31, 119, 180), width=4))
        self.region.setZValue(10)
        self.addItem(self.region)
        self._apply(levels)
        self.region.sigRegionChanged.connect(self._on_drag)

    def _apply(self, levels):
        self.bar.setLevels(levels)

    def setColorMap(self, cmap):
        self.bar.setColorMap(cmap)

    def _on_drag(self):
        lo, hi = self.region.getRegion()
        self._apply((lo, hi))
        self.levels_changed.emit(float(lo), float(hi))

    def levels(self) -> tuple[float, float]:
        lo, hi = self.region.getRegion()
        return float(lo), float(hi)

    def setLevels(self, levels):
        self.region.blockSignals(True)
        self.region.setRegion(levels)
        self.region.blockSignals(False)
        self._apply(levels)


LOG_TICKS = (10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000)


def _freq_label(f: float) -> str:
    return f"{f / 1000:g}k" if f >= 1000 else f"{f:g}"


def _hover_label(parent: QWidget) -> QLabel:
    lbl = QLabel(parent)
    lbl.setStyleSheet("QLabel { background: rgba(255, 255, 255, 230); color: black; border: 1px solid #333; "
                      "padding: 2px 4px; }")
    lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    lbl.hide()
    return lbl


def _small_spin(lo, hi, decimals, suffix, step) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(decimals)
    s.setSuffix(suffix)
    s.setSingleStep(step)
    s.setKeyboardTracking(False)
    s.setMaximumWidth(105)
    return s


class SpectrogramRow(TrackRow):
    block_row_toggled = Signal(bool)     # button "selected block" in the header
    hover_mode_changed = Signal(str)
    BASE_HEIGHT = 360
    colormap_changed = Signal(str)
    """Spectrogram, colour bar with two handles (dB range) and the block spectrum, which follows the dB range
    and the frequency axis (linear or logarithmic, zoomable)."""

    BLOCK_LENGTHS = (256, 512, 1024, 2048, 4096, 8192, 16384)
    WINDOWS = (("hann", QT_TRANSLATE_NOOP("SpectrogramRow", "Hann")),
               ("hamming", QT_TRANSLATE_NOOP("SpectrogramRow", "Hamming")),
               ("blackmanharris", QT_TRANSLATE_NOOP("SpectrogramRow", "Blackman-Harris")),
               ("boxcar", QT_TRANSLATE_NOOP("SpectrogramRow", "Rectangular")))
    OVERLAPS = (0.5, 0.75, 0.875)
    F_LOW_LOG = 10.0            # lowest frequency on the logarithmic axis

    def __init__(self, state: ViewState, scroll):
        self.state = state
        self.log_freq = False
        self.f_range = (0.0, 24000.0)
        self.plot = TimePlot(state)
        self.image = pg.ImageItem()
        from PySide6.QtCore import QSettings
        self.colormap_key = QSettings().value("spectrum/colormap", "plasma", str)
        if self.colormap_key not in COLORMAPS:
            self.colormap_key = "plasma"
        cmap = COLORMAPS[self.colormap_key][1]()
        self.image.setColorMap(cmap)
        self.image.setLevels(LEVEL_RANGE)
        self.plot.addItem(self.image)
        # side: colour bar (two handles = dB range) and block spectrum
        side = QWidget()
        sl = QHBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        self.colorbar = ColourScale(cmap, LEVEL_RANGE)
        self.colorbar.setFixedWidth(84)
        sl.addWidget(self.colorbar)
        self.side_plot = _plain_plot()
        self.side_plot.getAxis("left").setWidth(0)
        self.side_plot.getAxis("left").setStyle(showValues=False)
        self.side_plot.setXRange(*LEVEL_RANGE, padding=0)
        self.curve = self.side_plot.plot(pen=pg.mkPen("#1f77b4", width=1))
        side_right = QWidget()
        sr = QVBoxLayout(side_right)
        sr.setContentsMargins(0, 0, 0, 0)
        sr.setSpacing(0)
        sr.addWidget(self.side_plot, 1)
        self.side_legend = QLabel()
        self.side_legend.setWordWrap(True)
        self.side_legend.hide()
        sr.addWidget(self.side_legend)
        sl.addWidget(side_right, 1)
        # region spectrum (Welch) and its statistics per frequency, same colours as in the RMS track
        from PySide6.QtCore import QSettings
        hidden = QSettings().value("spectrum/hidden_statistics", "", str).split(",")
        self.visible_spec_stats = {k for k in STAT_KEYS if k not in hidden}   # new statistics: shown
        self.side_mode = "block"
        self.welch_curves = {k: self.side_plot.plot(pen=pg.mkPen(STAT_STYLE[k][0], width=1)) for k in STAT_KEYS}
        self.welch_mean = self.side_plot.plot(pen=pg.mkPen("k", width=2))
        self._welch = None
        self._welch_generation = 0
        self._welch_signals = _StatSignals()
        self._welch_signals.done.connect(self._on_welch)
        # hover display: time, frequency, note and level at the mouse
        self._spec_data = None                    # (frequencies of the rows, times of the columns, level)
        self.hover = _hover_label(self.plot)               # a plain label over the plot, placed at the mouse
        self.side_hover = _hover_label(self.side_plot)
        # same axis height below both plots, so that the frequencies line up on screen; the side plot copies the
        # frequency range of the spectrogram (a pyqtgraph link would align by pixels and change the range)
        for pl in (self.plot, self.side_plot):
            pl.getAxis("bottom").setHeight(42)
        self.plot.getPlotItem().vb.sigYRangeChanged.connect(
            lambda _vb, r: self.side_plot.setYRange(*r, padding=0))
        super().__init__(self.tr("Spectrogram and block spectrum"), self.plot, side, self.BASE_HEIGHT)
        from PySide6.QtCore import QSettings
        self.info_line = QLabel()                         # hover information "below the spectrogram"
        self.info_line.setContentsMargins(64, 0, 0, 0)
        self.layout().addWidget(self.info_line)
        self.hover_mode = "mouse"
        self.set_hover_mode(QSettings().value("spectrum/hover_mode", "mouse", str))
        self._build_controls()
        TimeInteraction(self.plot, scroll, axis_wheel=self._freq_wheel, rect_zoom=self.zoom_to_rectangle)
        self.side_plot.viewport().installEventFilter(self)
        self.plot.viewport().installEventFilter(self)
        self.plot.scene().sigMouseMoved.connect(self._on_hover)
        self.side_plot.scene().sigMouseMoved.connect(self._on_side_hover)
        self._signals = _SpecSignals()
        self._signals.done.connect(self._on_done)
        self._generation = 0
        self.colorbar.levels_changed.connect(lambda lo, hi: self._on_levels())
        state.audio_changed.connect(self._on_audio)
        state.view_changed.connect(lambda s, e: self.refresh())
        state.params_changed.connect(self._on_params)
        state.block_changed.connect(self._on_block)
        state.region_changed.connect(lambda r: self._request_welch())
        self.retranslate()

    # ------------------------------------------------------------------ controls in the header
    def _build_controls(self):
        h = self.header
        self.cmb_n = QComboBox()
        for n in self.BLOCK_LENGTHS:
            self.cmb_n.addItem(f"N = {n}", n)
        self.cmb_win = QComboBox()
        for key, _ in self.WINDOWS:
            self.cmb_win.addItem("", key)
        self.cmb_ov = QComboBox()
        for ov in self.OVERLAPS:
            self.cmb_ov.addItem(f"{ov * 100:g} %", ov)
        self.cmb_axis = QComboBox()
        self.cmb_axis.addItems(["", ""])
        self.spin_f_lo = _small_spin(0, 96000, 0, " Hz", 100)
        self.spin_f_hi = _small_spin(1, 96000, 0, " Hz", 1000)
        self.btn_f_reset = QToolButton()
        self.spin_db_lo = _small_spin(*ColourScale.AXIS, 0, " dB", 5)
        self.spin_db_hi = _small_spin(*ColourScale.AXIS, 0, " dB", 5)
        self.btn_db_reset = QToolButton()
        self.btn_db_auto = QToolButton()
        self.lbl_f = QLabel()
        self.lbl_db = QLabel()
        self.btn_block = QToolButton(checkable=True, checked=True)
        self.btn_spectrum = QToolButton(checkable=True, checked=True)
        self.cmb_side = QComboBox()
        self.cmb_side.addItems(["", ""])
        self.cmb_side.activated.connect(lambda i: self.set_side_mode("region" if i == 1 else "block"))
        self.lbl_side = QLabel()
        for w in (self.btn_block, self.btn_spectrum, self.cmb_side, self.lbl_side):
            h.addWidget(w)
        h2 = self.header2
        for w in (self.cmb_n, self.cmb_win, self.cmb_ov, QLabel("  "), self.cmb_axis, self.lbl_f, self.spin_f_lo,
                  QLabel("–"), self.spin_f_hi, self.btn_f_reset, QLabel("  "), self.lbl_db, self.spin_db_lo,
                  QLabel("–"), self.spin_db_hi, self.btn_db_auto, self.btn_db_reset):
            h2.addWidget(w)
        h2.addStretch(1)
        self._sync_stft_controls()
        self.cmb_n.activated.connect(lambda _i: self._set_stft())
        self.cmb_win.activated.connect(lambda _i: self._set_stft())
        self.cmb_ov.activated.connect(lambda _i: self._set_stft())
        self.cmb_axis.activated.connect(lambda i: self.set_log_frequency(i == 1))
        self.spin_f_lo.valueChanged.connect(lambda v: self.set_frequency_range(v, self.f_range[1]))
        self.spin_f_hi.valueChanged.connect(lambda v: self.set_frequency_range(self.f_range[0], v))
        self.btn_f_reset.clicked.connect(self.reset_frequency_range)
        self.spin_db_lo.valueChanged.connect(lambda v: self.set_levels(v, self.colorbar.levels()[1]))
        self.spin_db_hi.valueChanged.connect(lambda v: self.set_levels(self.colorbar.levels()[0], v))
        self.btn_db_reset.clicked.connect(lambda: self.set_levels(*LEVEL_RANGE))
        self.btn_db_auto.clicked.connect(self.auto_levels)
        self.btn_block.toggled.connect(self.block_row_toggled.emit)
        self.btn_spectrum.toggled.connect(self.set_block_spectrum_visible)
        self._sync_level_controls()

    def set_block_spectrum_visible(self, on: bool):
        """Show or hide the block spectrum; its space stays reserved so that the time axes stay aligned."""
        self.side_plot.setVisible(on)
        if self.btn_spectrum.isChecked() != on:
            self.btn_spectrum.setChecked(on)

    def _set_stft(self):
        self.state.set_stft(StftParams(self.cmb_n.currentData(), self.cmb_win.currentData(), self.cmb_ov.currentData()))

    def _sync_stft_controls(self):
        p = self.state.stft
        for cmb, value in ((self.cmb_n, p.block_len), (self.cmb_win, p.window), (self.cmb_ov, p.overlap)):
            cmb.blockSignals(True)
            cmb.setCurrentIndex(max(0, cmb.findData(value)))
            cmb.blockSignals(False)

    def _sync_level_controls(self):
        lo, hi = self.colorbar.levels()
        for s, v in ((self.spin_db_lo, lo), (self.spin_db_hi, hi)):
            s.blockSignals(True)
            s.setValue(v)
            s.blockSignals(False)

    def _sync_freq_controls(self):
        for s, v in ((self.spin_f_lo, self.f_range[0]), (self.spin_f_hi, self.f_range[1])):
            s.blockSignals(True)
            s.setValue(v)
            s.blockSignals(False)
        self.cmb_axis.setCurrentIndex(1 if self.log_freq else 0)

    def _set_freq_label(self):
        if self.log_freq:      # fixed ticks in Hz (100, 1k, ...): no SI prefix in the label
            self.plot.setLabel("left", self.tr("Frequency") + " (Hz)", units=None)
        else:
            self.plot.setLabel("left", self.tr("Frequency"), units="Hz")

    def retranslate(self):
        self._set_freq_label()
        self.side_plot.setLabel("bottom", self.tr("Spectrum"), units="dBFS")
        self.colorbar.setLabel("left", self.tr("dBFS"))
        for i, (_, name) in enumerate(self.WINDOWS):
            self.cmb_win.setItemText(i, self.tr(name))
        self.cmb_n.setToolTip(self.tr("Block length N"))
        self.cmb_win.setToolTip(self.tr("Window"))
        self.cmb_ov.setToolTip(self.tr("Overlap"))
        self.cmb_axis.setItemText(0, self.tr("linear"))
        self.cmb_axis.setItemText(1, self.tr("logarithmic"))
        self.cmb_axis.setToolTip(self.tr("Frequency axis"))
        self.lbl_f.setText(self.tr("f:"))
        self.btn_block.setText(self.tr("Block"))
        self.btn_block.setToolTip(self.tr("Show or hide the track \u201cselected block\u201d"))
        self.btn_spectrum.setText(self.tr("Spectrum"))
        self.btn_spectrum.setToolTip(self.tr("Show or hide the spectrum on the right"))
        self.cmb_side.setItemText(0, self.tr("of the block"))
        self.cmb_side.setItemText(1, self.tr("of the region (Welch)"))
        self.cmb_side.setToolTip(self.tr("Right panel: spectrum of the selected block, or Welch average and "
                                         "statistics per frequency over the yellow region (whole file without a "
                                         "region)"))
        self.lbl_db.setText(self.tr("Colours:"))
        self.btn_f_reset.setText("↺")
        self.btn_f_reset.setToolTip(self.tr("Whole frequency range"))
        self.btn_db_reset.setText("↺")
        self.btn_db_reset.setToolTip(self.tr("Colour range −120 … 0 dBFS"))
        self.btn_db_auto.setText(self.tr("Auto"))
        self.btn_db_auto.setToolTip(self.tr("Fit the colour range to the visible spectrogram once: top = maximum, "
                                            "bottom = 5 % percentile (noise floor); 5 dB steps"))
        tip = self.tr("Wheel over the frequency axis or the block spectrum: zoom frequency; Shift + wheel: move. "
                      "Ctrl + drag in the spectrogram: rectangle = frequency range, region and view")
        self.spin_f_lo.setToolTip(tip)
        self.spin_f_hi.setToolTip(tip)
        dtip = self.tr("Drag the two handles of the colour bar, or type the values")
        self.spin_db_lo.setToolTip(dtip)
        self.spin_db_hi.setToolTip(dtip)
        self._update_title()

    def _update_title(self):
        self.title.setText("<b>" + self.tr("Spectrogram and block spectrum") + "</b> &nbsp; "
                           + self.tr("channel: {c}").format(c=channel_label(self, self.state)))

    # ------------------------------------------------------------------ dB range (colour bar)
    def set_levels(self, lo: float, hi: float):
        lo, hi = float(lo), float(hi)
        if hi - lo < 1.0:
            return
        self.colorbar.setLevels((lo, hi))
        self._on_levels()

    def auto_levels(self) -> bool:
        """Set the colour range once from the spectrogram shown now (visible time and frequency range)."""
        data = getattr(self, "_spec_data", None)
        if data is None or self.state.audio is None:
            return False
        f, t, level = data
        rows = (f >= self.f_range[0]) & (f <= self.f_range[1])      # rows are in Hz on both axes
        view = self.state.view
        cols = (t >= view[0]) & (t <= view[1])
        part = level[np.ix_(cols, rows)] if rows.any() and cols.any() else level   # level: (time, frequency)
        try:
            lo, hi = auto_level_range(part)
        except ValueError:
            return False
        lo, hi = max(lo, ColourScale.AXIS[0]), min(hi, ColourScale.AXIS[1])
        self.set_levels(lo, hi)
        return True

    def _on_levels(self, *_):
        lo, hi = self.colorbar.levels()
        self.image.setLevels((lo, hi))
        self.side_plot.setXRange(lo, hi, padding=0)     # the block spectrum follows the colour range
        self._sync_level_controls()

    # ------------------------------------------------------------------ frequency axis
    def _nyquist(self) -> float:
        return self.state.fs / 2

    def _f_min(self) -> float:
        return self.F_LOW_LOG if self.log_freq else 0.0

    def set_log_frequency(self, on: bool):
        if on == self.log_freq:
            return
        self.log_freq = on
        self.plot.setLogMode(y=on)
        self.side_plot.setLogMode(y=on)
        self.plot.setXRange(*self.state.view, padding=0)    # setLogMode may re-enable auto range
        self.side_plot.setXRange(*self.colorbar.levels(), padding=0)
        ticks = [[(np.log10(f), _freq_label(f)) for f in LOG_TICKS]] if on else None
        for pl in (self.plot, self.side_plot):
            pl.getAxis("left").setTicks(ticks)
        self.plot.getAxis("left").enableAutoSIPrefix(not on)
        self._set_freq_label()
        lo, hi = self.f_range
        self.set_frequency_range(max(lo, self.F_LOW_LOG) if on else lo, hi)
        self.refresh()
        self._draw_side()

    def set_frequency_range(self, lo: float, hi: float):
        f_min, f_max = self._f_min(), self._nyquist()
        lo, hi = max(f_min, float(lo)), min(f_max, float(hi))
        if hi <= lo * (1.02 if self.log_freq else 1.0) + 1.0:
            return
        self.f_range = (lo, hi)
        if self.log_freq:
            self.plot.setYRange(np.log10(lo), np.log10(hi), padding=0)
        else:
            self.plot.setYRange(lo, hi, padding=0)
        self._sync_freq_controls()

    def zoom_to_rectangle(self, t0: float, t1: float, y0: float, y1: float):
        """Ctrl + drag: the rectangle becomes the frequency range, the region and the view."""
        st = self.state
        if self.log_freq:
            y0, y1 = 10 ** y0, 10 ** y1
        self.set_frequency_range(y0, y1)
        t0, t1 = max(t0, 0.0), min(t1, st.duration)
        if t1 - t0 >= st.MIN_VIEW_S:
            st.set_region((int(round(t0 * st.fs)), int(round(t1 * st.fs))))
            st.set_view(t0, t1)

    def reset_frequency_range(self):
        self.set_frequency_range(self._f_min(), self._nyquist())

    def zoom_frequency(self, factor: float, center_hz: float):
        lo, hi = self.f_range
        if self.log_freq:
            c, a, b = np.log10([center_hz, lo, hi])
            self.set_frequency_range(10 ** (c - (c - a) * factor), 10 ** (c + (b - c) * factor))
        else:
            self.set_frequency_range(center_hz - (center_hz - lo) * factor, center_hz + (hi - center_hz) * factor)

    def pan_frequency(self, fraction: float):
        lo, hi = self.f_range
        if self.log_freq:
            a, b = np.log10([lo, hi])
            d = (b - a) * fraction
            if 10 ** (a + d) >= self._f_min() and 10 ** (b + d) <= self._nyquist():
                self.set_frequency_range(10 ** (a + d), 10 ** (b + d))
        else:
            d = (hi - lo) * fraction
            if lo + d >= 0 and hi + d <= self._nyquist():
                self.set_frequency_range(lo + d, hi + d)

    def _freq_wheel(self, steps, mods, y_view):
        if mods & Qt.KeyboardModifier.ShiftModifier:
            self.pan_frequency(0.1 * steps)
        else:
            self.zoom_frequency(0.8 ** steps, 10 ** y_view if self.log_freq else y_view)

    # ------------------------------------------------------------------ hover display
    def _hover_text(self, f: float, level: float | None, t: float | None = None) -> str:
        nn = note_name(f, self.state.a4)
        note = "" if nn is None else self.tr("{n} {c} ct").format(n=nn[0], c=f"{nn[1]:+.0f}".replace("-", "−"))
        lines = []
        if t is not None:
            lines.append(self.tr("{t} s").format(t=fmt_num(t, 3)))
        lines.append(self.tr("{f} Hz").format(f=fmt_num(f, 1)) + ("   " + note if note else ""))
        if level is not None:
            lines.append(self.tr("{l} dBFS").format(l=fmt_num(level, 1).replace("-", "−")))
        return "\n".join(lines)

    @staticmethod
    def _place(label: QLabel, plot: pg.PlotWidget, scene_pos):
        """Put the label next to the mouse; on the other side if it would leave the plot."""
        label.adjustSize()
        m = plot.mapFromScene(scene_pos)
        x, y = m.x() + 14, m.y() - label.height() - 8
        if x + label.width() > plot.width():
            x = m.x() - label.width() - 10
        if y < 0:
            y = m.y() + 16
        label.move(max(0, x), max(0, y))
        label.raise_()

    HOVER_MODES = (("mouse", QT_TRANSLATE_NOOP("SpectrogramRow", "At the mouse")),
                   ("below", QT_TRANSLATE_NOOP("SpectrogramRow", "In a line below the spectrogram")),
                   ("off", QT_TRANSLATE_NOOP("SpectrogramRow", "Off")))

    def set_hover_mode(self, mode: str):
        """Where time/frequency/note/level are shown: at the mouse, in a line below the plot, or not at all."""
        from PySide6.QtCore import QSettings
        self.hover_mode = mode
        QSettings().setValue("spectrum/hover_mode", mode)
        self.hover.hide()
        self.side_hover.hide()
        self.info_line.setText("")
        self.info_line.setVisible(mode == "below")
        self.setFixedHeight(self.BASE_HEIGHT + (self.info_line.sizeHint().height() if mode == "below" else 0))
        self.hover_mode_changed.emit(mode)

    def _show_info(self, label: QLabel, plot, scene_pos, text: str):
        if self.hover_mode == "mouse":
            label.setText(text)
            self._place(label, plot, scene_pos)
            label.show()
        elif self.hover_mode == "below":
            self.info_line.setText(text.replace("\n", "    "))

    def _hide_info(self, label: QLabel):
        label.hide()
        if self.hover_mode == "below":
            self.info_line.setText("")

    def _on_hover(self, scene_pos):
        vb = self.plot.getPlotItem().vb
        if self.state.audio is None or not vb.sceneBoundingRect().contains(scene_pos):
            self._hide_info(self.hover)
            return
        p = vb.mapSceneToView(scene_pos)
        f = 10 ** p.y() if self.log_freq else p.y()
        if not 0 < f <= self._nyquist():
            self._hide_info(self.hover)
            return
        level = None
        if self._spec_data is not None:
            fr, tc, lv = self._spec_data
            if len(tc) and tc[0] - (tc[1] - tc[0] if len(tc) > 1 else 1) <= p.x() <= tc[-1] + (tc[-1] - tc[0]) / max(len(tc) - 1, 1):
                i = int(np.clip(np.searchsorted(tc, p.x()), 1, len(tc) - 1)) if len(tc) > 1 else 0
                if len(tc) > 1 and abs(tc[i - 1] - p.x()) < abs(tc[i] - p.x()):
                    i -= 1
                j = int(np.argmin(np.abs(fr - f)))
                level = float(lv[i, j])
        self._show_info(self.hover, self.plot, scene_pos, self._hover_text(f, level, p.x()))

    def _on_side_hover(self, scene_pos):
        vb = self.side_plot.getPlotItem().vb
        if self.state.audio is None or not vb.sceneBoundingRect().contains(scene_pos):
            self._hide_info(self.side_hover)
            return
        p = vb.mapSceneToView(scene_pos)
        f = 10 ** p.y() if self.log_freq else p.y()
        if not 0 < f <= self._nyquist():
            self._hide_info(self.side_hover)
            return
        curve = self.welch_mean if self.side_mode == "region" else self.curve
        xs, ys = curve.getData()
        level = None
        if xs is not None and len(xs):
            freqs = 10 ** ys if self.log_freq and curve.opts.get("logMode", [False, False])[1] else ys
            level = float(xs[int(np.argmin(np.abs(np.asarray(freqs) - f)))])
        self._show_info(self.side_hover, self.side_plot, scene_pos,
                        self.tr("Spectrum:") + " " + self._hover_text(f, level))

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Leave:
            self._hide_info(self.hover)
            self._hide_info(self.side_hover)
            return False
        if (ev.type() == QEvent.Type.Wheel and self.state.audio is not None
                and obj is self.side_plot.viewport()):                        # wheel over the block spectrum
            d = ev.angleDelta()
            y = self.side_plot.getPlotItem().vb.mapSceneToView(self.side_plot.mapToScene(ev.position().toPoint())).y()
            self._freq_wheel((d.y() or d.x()) / 120.0, ev.modifiers(), y)
            return True
        return False

    # ------------------------------------------------------------------ data
    def _on_audio(self):
        self.spin_f_lo.setMaximum(self._nyquist())
        self.spin_f_hi.setMaximum(self._nyquist())
        self.reset_frequency_range()
        self._update_title()

    def _on_params(self):
        self._sync_stft_controls()
        self._update_title()
        self.refresh()
        self._request_welch()

    # ------------------------------------------------------------------ right panel: block or region (Welch)
    def ask_a4(self):
        from PySide6.QtWidgets import QInputDialog
        hz, ok = QInputDialog.getDouble(self, self.tr("Reference pitch"),
                                        self.tr("Frequency of A4 for the note names (Hz):"), self.state.a4,
                                        380.0, 500.0, 1)
        if ok:
            self.state.set_a4(hz)

    def set_colormap(self, key: str):
        from PySide6.QtCore import QSettings
        cmap = COLORMAPS[key][1]()
        self.colormap_key = key
        self.image.setColorMap(cmap)
        self.colorbar.setColorMap(cmap)
        QSettings().setValue("spectrum/colormap", key)
        self.colormap_changed.emit(key)

    def set_side_mode(self, mode: str):
        self.side_mode = mode
        self.cmb_side.setCurrentIndex(1 if mode == "region" else 0)
        self._request_welch()
        self._draw_side()

    def set_spectrum_statistic_visible(self, key: str, on: bool):
        from PySide6.QtCore import QSettings
        (self.visible_spec_stats.add if on else self.visible_spec_stats.discard)(key)
        QSettings().setValue("spectrum/hidden_statistics",
                             ",".join(k for k in STAT_KEYS if k not in self.visible_spec_stats))
        self._draw_side()

    def _welch_range(self) -> tuple[int, int]:
        st = self.state
        return st.region if st.region is not None else (0, st.audio.n_samples)

    def _request_welch(self):
        st = self.state
        if self.side_mode != "region" or st.audio is None:
            return
        a, b = self._welch_range()
        self._welch = None
        self._welch_generation += 1
        QThreadPool.globalInstance().start(_WelchJob(self._welch_generation, st.mono, st.fs, st.stft, a, b,
                                                     self._welch_signals))
        self._update_side_label(computing=True)

    def _on_welch(self, generation, result):
        if generation == self._welch_generation:
            self._welch = result
            self._draw_side()

    def _update_side_label(self, computing=False):
        st = self.state
        if self.side_mode != "region" or st.audio is None:
            self.lbl_side.setText("")
            return
        if st.region is None:
            where = self.tr("whole file")
        else:
            a, b = (v / st.fs for v in st.region)
            where = self.tr("{a}–{b} s").format(a=fmt_num(a, 2), b=fmt_num(b, 2))
        if computing or self._welch is None:
            self.lbl_side.setText(where + ", " + self.tr("computing…"))
        else:
            self.lbl_side.setText(where + ", " + self.tr("{n} blocks").format(n=self._welch[1]))

    def _draw_side(self):
        region = self.side_mode == "region"
        self.curve.setVisible(not region)
        if not region:
            for c in list(self.welch_curves.values()) + [self.welch_mean]:
                c.hide()
            self.side_legend.hide()
            self._on_block(self.state.block)
            self._update_side_label()
            return
        self._update_side_label()
        mean_name = self.tr("Welch mean")          # not inside the f-string: lupdate would not find it
        rows = [f"<span style='color:#000000'>&#9473;</span>&nbsp;{mean_name}"]
        rows += [f"<span style='color:{STAT_STYLE[k][0]}'>&#9473;</span>&nbsp;"
                 f"{QCoreApplication.translate('RmsRow', STAT_STYLE[k][1])}"
                 for k in STAT_KEYS if k in self.visible_spec_stats]
        self.side_legend.setText("<small>" + " &nbsp;".join(rows) + "</small>")
        self.side_legend.show()
        if self._welch is None or not self._welch[2]:
            for c in list(self.welch_curves.values()) + [self.welch_mean]:
                c.setData([], [])
            return
        f, _, d = self._welch
        sl = slice(1, None) if self.log_freq else slice(None)
        self.welch_mean.setData(d["mean"][sl], f[sl])
        self.welch_mean.show()
        for k, c in self.welch_curves.items():
            if k in self.visible_spec_stats:
                c.setData(d[k][sl], f[sl])
                c.show()
            else:
                c.hide()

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
        if self.log_freq:
            job = _SpecJobLog(self._generation, st.mono, st.fs, p, blocks, self._signals, self.F_LOW_LOG)
        else:
            job = _SpecJob(self._generation, st.mono, st.fs, p, blocks, self._signals)
        QThreadPool.globalInstance().start(job)

    def _on_done(self, generation, result):
        if generation != self._generation:
            return
        f, t, level, blocks = result
        if len(t) == 0:
            self.image.clear()
            return
        p = self.state.stft
        dt = (blocks[1] - blocks[0]) * p.hop / self.state.fs if len(blocks) > 1 else p.hop / self.state.fs
        self._spec_data = (f, t, level)
        self.image.setImage(level.T, autoLevels=False, levels=self.colorbar.levels())
        if self.log_freq:                       # rows are equally spaced in log10(f)
            lf = np.log10(f)
            d = lf[1] - lf[0]
            self.image.setRect(QRectF(t[0] - dt / 2, lf[0] - d / 2, dt * len(t), d * len(f)))
        else:
            df = f[1] - f[0]
            self.image.setRect(QRectF(t[0] - dt / 2, -df / 2, dt * len(t), df * len(f)))

    def _on_block(self, index: int):
        st = self.state
        if st.audio is None or self.side_mode != "block":
            return
        f, level = block_spectrum(st.mono, st.fs, st.stft, index)
        if self.log_freq:
            f, level = f[1:], level[1:]          # no 0 Hz on a logarithmic axis
        self.curve.setData(level, f)

    def fill_menu(self, menu: QMenu):
        a = menu.addAction(self.tr("Logarithmic frequency axis"))
        a.setCheckable(True)
        a.setChecked(self.log_freq)
        a.toggled.connect(self.set_log_frequency)
        menu.addAction(self.tr("Whole frequency range"), self.reset_frequency_range)
        sub = menu.addMenu(self.tr("Mouse information (time, frequency, note, level)"))
        group = QActionGroup(sub)
        for mode, name in self.HOVER_MODES:
            act = QAction(self.tr(name), sub, checkable=True, checked=mode == self.hover_mode)
            act.triggered.connect(lambda _=False, m=mode: self.set_hover_mode(m))
            group.addAction(act)
            sub.addAction(act)
        menu.addAction(self.tr("Reference pitch A4 ({f} Hz)…").format(f=fmt_num(self.state.a4, 1)),
                       self.ask_a4)
        sub = menu.addMenu(self.tr("Colour map"))
        group = QActionGroup(sub)
        for key, (name, _) in COLORMAPS.items():
            act = QAction(self.tr(name), sub, checkable=True, checked=key == self.colormap_key)
            act.triggered.connect(lambda _=False, k=key: self.set_colormap(k))
            group.addAction(act)
            sub.addAction(act)
        sub = menu.addMenu(self.tr("Right panel"))
        for mode, text in (("block", self.tr("Spectrum of the selected block")),
                           ("region", self.tr("Spectrum of the region (Welch); whole file without a region"))):
            act = QAction(text, sub, checkable=True, checked=self.side_mode == mode)
            act.triggered.connect(lambda _=False, m=mode: self.set_side_mode(m))
            sub.addAction(act)
        sub = menu.addMenu(self.tr("Statistics per frequency (region)"))
        for k in STAT_KEYS:
            act = QAction(QCoreApplication.translate("RmsRow", STAT_STYLE[k][1]), sub, checkable=True,
                          checked=k in self.visible_spec_stats)
            act.toggled.connect(lambda on, k=k: self.set_spectrum_statistic_visible(k, on))
            sub.addAction(act)
        sub.addSeparator()
        sub.addAction(self.tr("Show all"), lambda: [self.set_spectrum_statistic_visible(k, True) for k in STAT_KEYS])
        sub.addAction(self.tr("Hide all"), lambda: [self.set_spectrum_statistic_visible(k, False) for k in STAT_KEYS])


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
        self.plot.setYRange(-FULL_SCALE, FULL_SCALE, padding=0)
        self.curves = []
        self.info = QLabel()
        self.info.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.info.setWordWrap(True)
        self.info.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        super().__init__(self.tr("Waveform"), self.plot, self.info, 190)
        TimeInteraction(self.plot, scroll, amplitude_zoom=True)
        state.audio_changed.connect(self._on_audio)
        state.view_changed.connect(lambda s, e: self.refresh())
        state.block_changed.connect(lambda i: self._update_info())
        state.params_changed.connect(self._update_info)

    def fill_menu(self, menu: QMenu):
        menu.addAction(self.tr("Amplitude: full scale (Ctrl + Shift + wheel zooms)"),
                       lambda: self.plot.setYRange(-FULL_SCALE, FULL_SCALE, padding=0))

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
    def __init__(self, state: ViewState, scroll=None):
        self.state = state
        self.plot = _plain_plot()
        self.plot.setLabel("bottom", self.tr("Time in the block"), units="s")
        self.plot.setLabel("left", self.tr("Amplitude"))
        self.plot.getAxis("left").enableAutoSIPrefix(False)
        self.curve = self.plot.plot(pen=pg.mkPen("#1f77b4", width=1))
        self.win_curve = self.plot.plot(pen=pg.mkPen((120, 120, 120), width=1, style=Qt.PenStyle.DashLine))
        self.windowed = False
        super().__init__(self.tr("Selected block"), self.plot, None, 190)
        AmplitudeWheel(self.plot, scroll)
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
        menu.addAction(self.tr("Amplitude: automatic (Ctrl + Shift + wheel zooms)"),
                       lambda: self.plot.enableAutoRange(axis="y"))
        a = menu.addAction(self.tr("Multiply by the window"))
        a.setCheckable(True)
        a.setChecked(self.windowed)
        a.toggled.connect(self._set_windowed)

    def _set_windowed(self, on: bool):
        self.windowed = on
        self.refresh()


# ---------------------------------------------------------------------------------------------- RMS
class _StatSignals(QObject):
    done = Signal(int, object)


class _StatJob(QRunnable):
    def __init__(self, generation, x, fs, block_len, signals):
        super().__init__()
        self.args = (generation, x, fs, block_len)
        self.signals = signals

    def run(self):
        generation, x, fs, block_len = self.args
        self.signals.done.emit(generation, level_statistics(x, fs, block_len))


STAT_STYLE = {   # key: (colour, translatable name)
    "max": ("#d62728", QT_TRANSLATE_NOOP("RmsRow", "Max")),
    "p99": ("#ff7f0e", QT_TRANSLATE_NOOP("RmsRow", "99 %")),
    "p95": ("#8c564b", QT_TRANSLATE_NOOP("RmsRow", "95 %")),
    "p75": ("#bcbd22", QT_TRANSLATE_NOOP("RmsRow", "75 %")),
    "p50": ("#2ca02c", QT_TRANSLATE_NOOP("RmsRow", "50 % (median)")),
    "p25": ("#17becf", QT_TRANSLATE_NOOP("RmsRow", "25 %")),
    "p5": ("#1f77b4", QT_TRANSLATE_NOOP("RmsRow", "5 %")),
    "p1": ("#9467bd", QT_TRANSLATE_NOOP("RmsRow", "1 %")),
    "min": ("#7f7f7f", QT_TRANSLATE_NOOP("RmsRow", "Min")),
}


class RmsRow(TrackRow):
    """RMS level over time (AES17), plus statistics of |x| per block (max, percentiles, min) as extra curves.
    Optional calibration (a dBFS value corresponds to a level in dB SPL) and a reference line. Levels below the
    adjustable display floor are drawn at the floor (the minimum of |x| is often 0, i.e. minus infinity dB)."""

    BLOCKS_S = (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0)
    RANGE_DBFS = (-105.0, 3.0)

    def __init__(self, state: ViewState, scroll):
        from PySide6.QtCore import QSettings
        self.state = state
        s = QSettings()
        self.floor_dbfs = s.value("rms/floor_dbfs", -100.0, float)
        hidden = s.value("rms/hidden_statistics", "", str).split(",")
        self.visible_stats = {k for k in STAT_KEYS if k not in hidden}        # new statistics: shown
        self.plot = TimePlot(state, show_block=False)
        self.plot.getAxis("left").enableAutoSIPrefix(False)
        self.legend = QLabel()                       # legend in the side panel, not over the curves
        self.legend.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.stat_curves = {}
        for k in STAT_KEYS:
            self.stat_curves[k] = self.plot.plot(pen=pg.mkPen(STAT_STYLE[k][0], width=1), name=k)
        self.curve = self.plot.plot(pen=pg.mkPen("k", width=2), name="RMS")
        self._stat_signals = _StatSignals()
        self._stat_signals.done.connect(self._on_stats)
        self._stat_generation = 0
        self._stats = None
        self._rms = None
        self._rms_key = None
        self.ref_line = pg.InfiniteLine(angle=0, pen=pg.mkPen((214, 39, 40), width=1.5, style=Qt.PenStyle.DashLine),
                                        label="", labelOpts={"position": 0.02, "color": (214, 39, 40),
                                                             "anchors": [(0, 1), (0, 1)]})
        self.ref_line.setZValue(15)
        self.plot.addItem(self.ref_line, ignoreBounds=True)
        super().__init__(self.tr("RMS level"), self.plot, self.legend, 230)
        self._offset_shown = state.level_offset
        self.plot.setYRange(*(np.array(self.RANGE_DBFS) + self._offset_shown), padding=0)
        self._build_controls()
        TimeInteraction(self.plot, scroll)
        state.audio_changed.connect(self.recompute)
        state.params_changed.connect(self.recompute)
        state.levels_changed.connect(self._on_levels)
        state.region_changed.connect(lambda r: self._update_region_label())
        self._on_levels()

    # ------------------------------------------------------------------ controls
    def _build_controls(self):
        h = self.header
        self.cmb_block = QComboBox()
        for b in self.BLOCKS_S:
            self.cmb_block.addItem(f"{b * 1000:g} ms", b)
        self.cmb_block.setCurrentIndex(max(0, self.cmb_block.findData(self.state.rms_block_s)))
        self.cmb_block.activated.connect(lambda _i: self.state.set_rms_block(self.cmb_block.currentData()))
        self.chk_ref = QToolButton(checkable=True)
        self.spin_ref = _small_spin(-200, 200, 1, "", 1)
        self.chk_cal = QToolButton(checkable=True)
        self.spin_cal_dbfs = _small_spin(-200, 20, 2, " dBFS", 1)
        self.spin_cal_level = _small_spin(-50, 200, 1, " dB SPL", 1)
        self.btn_cal_region = QToolButton()
        self.lbl_corr = QLabel("≙")
        self.lbl_region = QLabel()
        self.lbl_floor = QLabel()
        self.spin_floor = _small_spin(-300, 200, 0, "", 10)
        self.spin_floor.valueChanged.connect(lambda v: self.set_floor(v - self.state.level_offset))
        h.addWidget(self.lbl_region)
        for w in (self.cmb_block, QLabel("  "), self.lbl_floor, self.spin_floor,
                  QLabel("  "), self.chk_ref, self.spin_ref,
                  QLabel("  "), self.chk_cal, self.spin_cal_dbfs, self.lbl_corr, self.spin_cal_level,
                  self.btn_cal_region):
            self.header2.addWidget(w)
        self.header2.addStretch(1)
        st = self.state
        self.chk_ref.toggled.connect(lambda on: st.set_reference(on))
        self.spin_ref.valueChanged.connect(lambda v: st.set_reference(True, v))
        self.chk_cal.toggled.connect(lambda on: st.set_calibration(on))
        self.spin_cal_dbfs.valueChanged.connect(lambda v: st.set_calibration(st.cal_on, dbfs=v))
        self.spin_cal_level.valueChanged.connect(lambda v: st.set_calibration(st.cal_on, level=v))
        self.btn_cal_region.clicked.connect(self.calibrate_from_region)

    def calibrate_from_region(self):
        """The RMS of the region (e.g. a calibrator tone) corresponds to the entered dB SPL value."""
        lv = self.state.region_rms_dbfs()
        if lv is not None:
            self.state.set_calibration(True, dbfs=lv)

    def _sync_controls(self):
        st = self.state
        pairs = ((self.chk_ref, st.ref_on), (self.chk_cal, st.cal_on))
        for w, v in pairs:
            w.blockSignals(True)
            w.setChecked(v)
            w.blockSignals(False)
        for w, v in ((self.spin_ref, st.ref_dbfs + st.level_offset), (self.spin_cal_dbfs, st.cal_dbfs),
                     (self.spin_cal_level, st.cal_level), (self.spin_floor, self.floor_dbfs + st.level_offset)):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)
        self.spin_ref.setSuffix(" " + st.level_unit)
        self.spin_floor.setSuffix(" " + st.level_unit)
        self.spin_ref.setEnabled(st.ref_on)
        for w in (self.spin_cal_dbfs, self.spin_cal_level, self.lbl_corr, self.btn_cal_region):
            w.setEnabled(st.cal_on)
        self.btn_cal_region.setEnabled(st.cal_on and st.region is not None)

    def _on_levels(self):
        st = self.state
        off = st.level_offset
        lo, hi = self.plot.getPlotItem().vb.viewRange()[1]
        self.plot.setYRange(lo + off - self._offset_shown, hi + off - self._offset_shown, padding=0)
        self._offset_shown = off
        self.ref_line.setValue(st.ref_dbfs + off)
        self.ref_line.setVisible(st.ref_on)
        self.ref_line.label.setFormat(self.tr("reference {v} {u}").format(v=fmt_num(st.ref_dbfs + off, 1),
                                                                         u=st.level_unit))
        self.plot.setLabel("left", self.tr("Level") + f" ({st.level_unit})")
        self._sync_controls()
        self.recompute()

    def _update_region_label(self):
        st = self.state
        lv = st.region_rms_dbfs()
        if lv is None:
            self.lbl_region.setText("")
        else:
            text = self.tr("region: {v} dBFS").format(v=fmt_num(lv, 1))
            if st.cal_on:
                text += " ≙ " + fmt_num(lv + st.level_offset, 1) + " dB SPL"
            self.lbl_region.setText(text)
        self.btn_cal_region.setEnabled(st.cal_on and st.region is not None)

    def retranslate(self):
        self.chk_ref.setText(self.tr("Reference"))
        self.chk_ref.setToolTip(self.tr("Show a reference line, e.g. a target level"))
        self.chk_cal.setText(self.tr("Calibration"))
        self.chk_cal.setToolTip(self.tr("Show levels in dB SPL: the entered dBFS value (RMS, AES17) corresponds "
                                        "to the entered sound pressure level"))
        self.btn_cal_region.setText(self.tr("from region"))
        self.btn_cal_region.setToolTip(self.tr("Use the RMS of the region (e.g. a recorded calibrator tone) as the "
                                               "dBFS value"))
        self.cmb_block.setToolTip(self.tr("Block length"))
        self.lbl_floor.setText(self.tr("Floor:"))
        self.spin_floor.setToolTip(self.tr("Lowest level shown; lower values (e.g. a minimum of 0, i.e. minus "
                                           "infinity dB) are drawn at this floor"))
        self._update_legend()
        self._on_levels()

    def _update_legend(self):
        rms_name = self.tr("RMS")                  # not inside the f-string: lupdate would not find it
        rows = [f"<span style='color:#000000'>&#9473;&#9473;</span> <b>{rms_name}</b>"]
        for k in STAT_KEYS:
            if k in self.visible_stats:
                rows.append(f"<span style='color:{STAT_STYLE[k][0]}'>&#9473;&#9473;</span> "
                            f"{self.tr(STAT_STYLE[k][1])}")
        self.legend.setText("<br>".join(rows) + "<br><small>" + self.tr("statistics of |x| per block; "
                                                                        "right-click to choose") + "</small>")

    def set_floor(self, floor_dbfs: float):
        from PySide6.QtCore import QSettings
        self.floor_dbfs = float(floor_dbfs)
        QSettings().setValue("rms/floor_dbfs", self.floor_dbfs)
        self._draw()

    def set_statistic_visible(self, key: str, on: bool):
        from PySide6.QtCore import QSettings
        if on:
            self.visible_stats.add(key)
        else:
            self.visible_stats.discard(key)
        QSettings().setValue("rms/hidden_statistics", ",".join(k for k in STAT_KEYS if k not in self.visible_stats))
        self._update_legend()
        self._draw()

    def _on_stats(self, generation, result):
        if generation == self._stat_generation:
            self._stats = result
            self._draw()

    def _draw(self):
        """Draw RMS and statistics in the display unit, clipped at the floor."""
        st = self.state
        off = st.level_offset
        floor = self.floor_dbfs
        if self._rms is not None:
            t, lv = self._rms
            self.curve.setData(t, np.maximum(lv, floor) + off)
        for k, c in self.stat_curves.items():
            if self._stats is not None and k in self.visible_stats:
                t, d = self._stats
                c.setData(t, np.maximum(d[k], floor) + off)
                c.show()
            else:
                c.hide()

    def recompute(self):
        st = self.state
        self._update_region_label()
        if st.audio is None:
            self.title.setText("<b>" + self.tr("RMS level") + "</b>")
            return
        n = max(1, int(round(st.rms_block_s * st.fs)))
        key = (st.mono_version, n)
        if self._rms_key != key:        # recompute only if the data or the block changed
            self._rms_key = key
            self._rms = rms_track(st.mono, st.fs, n)
            self._stats = None
            self._stat_generation += 1
            QThreadPool.globalInstance().start(_StatJob(self._stat_generation, st.mono, st.fs, n,
                                                        self._stat_signals))
        self._draw()
        self.cmb_block.setCurrentIndex(max(0, self.cmb_block.findData(st.rms_block_s)))
        self.title.setText("<b>" + self.tr("RMS level") + "</b> &nbsp; "
                           + self.tr("AES17, channel: {c}").format(c=channel_label(self, st)))

    def fill_menu(self, menu: QMenu):
        sub = menu.addMenu(self.tr("Statistics of |x| per block"))
        for k in STAT_KEYS:
            a = QAction(self.tr(STAT_STYLE[k][1]), sub, checkable=True, checked=k in self.visible_stats)
            a.toggled.connect(lambda on, k=k: self.set_statistic_visible(k, on))
            sub.addAction(a)
        sub.addSeparator()
        sub.addAction(self.tr("Show all"), lambda: [self.set_statistic_visible(k, True) for k in STAT_KEYS])
        sub.addAction(self.tr("Hide all"), lambda: [self.set_statistic_visible(k, False) for k in STAT_KEYS])
        sub = menu.addMenu(self.tr("Block length"))
        for b in self.BLOCKS_S:
            a = QAction(f"{b * 1000:g} ms", sub, checkable=True, checked=abs(b - self.state.rms_block_s) < 1e-12)
            a.triggered.connect(lambda _=False, b=b: self.state.set_rms_block(b))
            sub.addAction(a)
        menu.addAction(self.tr("Level axis: default range"), lambda: self.plot.setYRange(
            *(np.array(self.RANGE_DBFS) + self.state.level_offset), padding=0))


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
        self.plot.getPlotItem().vb.sigYRangeChanged.connect(lambda _vb, r: self._place_hints())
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
        self._place_hints()

    def _place_hints(self):
        lo, hi = self.plot.getPlotItem().vb.viewRange()[1]
        self.hint_view.setPos(0, hi)
        self.hint_block.setPos(0, lo)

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
            if is_amplitude_zoom(ev):
                lo, hi = self.plot.getPlotItem().vb.viewRange()[1]
                half = float(np.clip(hi * 0.8 ** steps, MIN_AMPLITUDE, 1.12))
                self.plot.setYRange(-half, half, padding=0)
            elif ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                st.pan(-0.1 * steps)
            else:
                st.zoom(0.8 ** steps, self._map(ev.position()).x())
            return True
        if t == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            p = self._map(ev.position())
            if ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:     # Shift + click: cursor (both halves)
                st.set_cursor(int(round(p.x() * st.fs)))
                return True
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
