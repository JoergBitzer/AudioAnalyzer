"""GUI tests (offscreen): loading, zoom/pan/scroll, block and region selection, playback through a null output,
export, language switch. Run with QT_QPA_PLATFORM=offscreen (set in conftest)."""
import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from audioanalyzer.gui.main_window import MainWindow, fmt_time
from audioanalyzer.playback import Transport
from audioanalyzer.playback.devices import NullOutput
from conftest import sine

FS = 48000


class FakeOutput:
    """Stands in for the sound card: the test renders blocks explicitly."""

    def __init__(self, data, fs):
        self.transport = Transport(data, fs)
        self.out_fs = fs
        self.resampled = False
        self.underflows = 0
        self.null = NullOutput(self.transport, 1024)
        self.closed = False

    def audible_position(self):
        return self.transport.position

    def close(self):
        self.closed = True


@pytest.fixture
def win(qtbot, write, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    w = MainWindow(output_factory=FakeOutput)
    qtbot.addWidget(w)
    w.resize(1200, 900)
    w.show()
    x = np.column_stack([sine(1000, FS, 4.0), sine(1000, FS, 4.0, peak=0.25)])
    assert w.open_file(write("test.wav", x, FS))
    QApplication.processEvents()
    return w


def wheel(widget, steps, modifiers=Qt.KeyboardModifier.NoModifier):
    pos = QPointF(widget.width() / 2, widget.height() / 2)
    ev = QWheelEvent(pos, widget.mapToGlobal(pos), QPoint(0, 0), QPoint(0, int(120 * steps)),
                     Qt.MouseButton.NoButton, modifiers, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(widget, ev)


def test_load_shows_whole_file(win):
    assert win.state.audio.n_channels == 2
    assert win.state.view == pytest.approx((0.0, 4.0))
    assert "test.wav" in win.windowTitle()


def test_ctrl_wheel_zooms_shift_wheel_pans_plain_wheel_scrolls(win):
    vp = win.rows["spectrogram"].plot.viewport()
    wheel(vp, 2, Qt.KeyboardModifier.ControlModifier)
    s, e = win.state.view
    assert e - s == pytest.approx(4.0 * 0.64, rel=1e-6)
    wheel(vp, -1, Qt.KeyboardModifier.ShiftModifier)
    s2, e2 = win.state.view
    assert s2 > s and e2 - s2 == pytest.approx(e - s)
    bar = win.scroll.verticalScrollBar()
    bar.setValue(0)
    wheel(vp, -1)
    assert bar.value() > 0 and win.state.view == (s2, e2)


def test_click_selects_block_drag_selects_region(win, qtbot):
    plot = win.rows["waveform"].plot
    vp = plot.viewport()
    x_mid = vp.width() // 2
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=QPoint(x_mid, vp.height() // 2))
    t_click = plot.time_at(QPointF(x_mid, vp.height() / 2))
    b0, b1 = win.state.block_range_s()
    assert abs((b0 + b1) / 2 - t_click) <= win.state.stft.hop / FS
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=QPoint(100, 50))
    qtbot.mouseMove(vp, QPoint(300, 50))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=QPoint(300, 50))
    a, b = win.state.region
    assert a == pytest.approx(plot.time_at(QPointF(100, 50)) * FS, abs=2)
    assert b == pytest.approx(plot.time_at(QPointF(300, 50)) * FS, abs=FS * 0.02)


def test_block_as_region_and_loop_playback(win):
    win.state.set_block(40)
    win.block_as_region()
    a, b = win.state.region
    assert (a, b) == (40 * win.state.stft.hop, 40 * win.state.stft.hop + win.state.stft.block_len)
    win.act_loop.setChecked(True)
    win.sld_gain.setValue(0)
    win.toggle_play()
    t = win.output.transport
    assert t.playing and t.loop and t.gain_db == 0
    y = win.output.null.render(3 * (b - a))
    expected = np.tile(win.state.audio.data[a:b, 0], 3)
    assert np.allclose(y[:, 0], expected, atol=1e-7)
    win._tick()
    assert win.overview.playhead.isVisible()
    win.stop_or_clear()                 # first Esc: stop
    win.output.null.render(1024)
    assert not t.playing
    win.stop_or_clear()                 # second Esc: clear region
    assert win.state.region is None


def test_channel_mode_side_and_gain(win):
    win.cmb_channel.setCurrentIndex(4)  # side
    win.toggle_play()
    t = win.output.transport
    assert t.channel_mode.value == "side"
    y = win.output.null.render(4800)
    d = win.state.audio.data
    assert np.allclose(y[:, 0], 10 ** (-12 / 20) * (d[:4800, 0] - d[:4800, 1]) / 2, atol=1e-6)


def test_spectrogram_and_block_spectrum_are_drawn(win, qtbot):
    row = win.rows["spectrogram"]
    qtbot.waitUntil(lambda: row.image.image is not None, timeout=5000)
    f, level = row.curve.getData()[1], row.curve.getData()[0]
    assert f[np.argmax(level)] == pytest.approx(1000, abs=FS / win.state.stft.block_len)
    # mono sum (0.5 + 0.25)/2; 1 kHz is not on a bin for N = 2048: Hann scalloping loss up to 1.42 dB
    assert -1.43 <= np.max(level) - 20 * np.log10(0.375) <= 0.01


def test_rms_track_and_channel_switch(win):
    _, lv = win.rows["rms"].curve.getData()
    assert np.allclose(lv, 20 * np.log10(0.375), atol=0.02)
    win.channel_actions["left"].trigger()
    _, lv = win.rows["rms"].curve.getData()
    assert np.allclose(lv, 20 * np.log10(0.5), atol=0.02)


def test_hide_track_and_export(win, tmp_path):
    win.rows["block"].hide_requested.emit()
    assert not win.rows["block"].isVisible() and not win.track_actions["block"].isChecked()
    p = win.export_png(str(tmp_path / "view.png"))
    assert (tmp_path / "view.png").stat().st_size > 10000 and p


def test_language_switch_to_german_and_back(win):
    win.set_language("de")
    assert win.menu_file.title() == "&Datei"
    assert "Spektrogramm" in win.rows["spectrogram"].title.text()
    assert fmt_time(1.5).endswith("01,500")
    win.set_language("en")
    assert win.menu_file.title() == "&File"


def test_load_error_messages(win, write):
    from audioanalyzer.audio_io import AudioLoadError, LoadErrorKind
    from pathlib import Path
    e = AudioLoadError(LoadErrorKind.TOO_LONG, Path("long.wav"), duration=700.0, limit=600.0)
    assert "700.0" in win.load_error_text(e) and "600" in win.load_error_text(e)
    assert not win.open_file(write("three.wav", np.zeros((100, 3)), FS))
    assert win.state.audio.path.name == "test.wav"      # the old file stays open


def test_cursor_keys(win, qtbot):
    st = win.state
    win.chk_follow_sel.setChecked(False)          # here only the keys move the cursor
    st.set_view(1.0, 2.0)
    st.set_block(100)
    qtbot.keyClick(win, Qt.Key.Key_2)            # no region yet: cursor stays
    assert st.cursor == 0
    st.set_region((int(2.5 * FS), int(3.0 * FS)))
    qtbot.keyClick(win, Qt.Key.Key_2)
    assert st.cursor == int(2.5 * FS)
    qtbot.keyClick(win, Qt.Key.Key_3)
    assert st.cursor == FS
    qtbot.keyClick(win, Qt.Key.Key_4)
    assert st.cursor == 100 * st.stft.hop
    qtbot.keyClick(win, Qt.Key.Key_1)
    assert st.cursor == 0
    assert win.rows["waveform"].plot.cursor.value() == 0


def test_shift_click_sets_cursor_in_track_and_overview(win, qtbot):
    plot = win.rows["waveform"].plot
    vp = plot.viewport()
    pos = QPoint(vp.width() // 3, vp.height() // 2)
    block_before = win.state.block
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, pos)
    assert win.state.cursor == pytest.approx(plot.time_at(QPointF(pos)) * FS, abs=2)
    assert win.state.block == block_before              # Shift + click does not change the block
    qtbot.mouseClick(win.overview.plot.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier,
                     _overview_point(win, 3.0, 0.5))
    assert win.state.cursor / FS == pytest.approx(3.0, abs=0.01)


def test_play_starts_at_cursor_pause_resumes_stop_returns(win):
    win.sld_gain.setValue(0)
    win.state.set_cursor(FS)                 # 1 s
    win.play()
    t = win.output.transport
    d = win.state.audio.data
    y = win.output.null.render(1000)
    assert np.allclose(y[:, 0], d[FS:FS + 1000, 0], atol=1e-7)
    win.toggle_play()                        # Space while playing: pause
    win.output.null.render(1024)
    assert t.paused and not t.playing
    win.toggle_play()                        # Space again: continue
    assert t.position == pytest.approx(FS + 1000 + 240)
    win.stop_or_clear()
    win.output.null.render(1024)
    assert t.position == FS                  # back to the cursor


def _overview_point(win, t_s, y_value):
    ov = win.overview.plot
    vb = ov.getPlotItem().vb
    scene = vb.mapViewToScene(QPointF(t_s, y_value))
    return ov.mapFromScene(scene)


def test_overview_upper_half_moves_view_lower_half_selects_block_and_region(win, qtbot):
    st = win.state
    st.set_view(0.0, 0.5)
    vp = win.overview.plot.viewport()
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=_overview_point(win, 3.0, 0.6))
    s, e = st.view
    assert (s + e) / 2 == pytest.approx(3.0, abs=0.02) and e - s == pytest.approx(0.5)
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=_overview_point(win, 1.0, -0.6))
    b0, b1 = st.block_range_s()
    assert (b0 + b1) / 2 == pytest.approx(1.0, abs=0.02)
    s, e = st.view
    assert s <= 1.0 <= e                      # the view follows to the selected block
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=_overview_point(win, 2.0, -0.6))
    qtbot.mouseMove(vp, _overview_point(win, 2.5, -0.6))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=_overview_point(win, 2.5, -0.6))
    a, b = st.region
    assert a / FS == pytest.approx(2.0, abs=0.02) and b / FS == pytest.approx(2.5, abs=0.02)


def test_transport_buttons_have_icons_and_tooltips(win):
    for a in (win.act_play, win.act_pause, win.act_stop, win.act_loop, win.act_block_region):
        assert not a.icon().isNull() and a.text()


def test_spectrogram_colour_range_and_block_spectrum_follow(win):
    row = win.rows["spectrogram"]
    row.set_levels(-90, -10)
    assert row.colorbar.levels() == pytest.approx((-90, -10))
    assert row.image.levels == pytest.approx([-90, -10])
    assert row.side_plot.viewRange()[0] == pytest.approx([-90, -10])
    assert (row.spin_db_lo.value(), row.spin_db_hi.value()) == (-90, -10)
    row.spin_db_hi.setValue(0)
    assert row.colorbar.levels()[1] == pytest.approx(0)


def test_frequency_axis_log_and_zoom(win, qtbot):
    row = win.rows["spectrogram"]
    row.set_frequency_range(500, 2000)
    assert row.plot.viewRange()[1] == pytest.approx([500, 2000])
    assert row.side_plot.viewRange()[1] == pytest.approx([500, 2000])        # block spectrum follows
    row.set_log_frequency(True)
    assert row.plot.viewRange()[1] == pytest.approx(np.log10([500, 2000]))
    qtbot.waitUntil(lambda: row.image.image is not None and row.image.image.shape[0] == 768, timeout=5000)
    row.zoom_frequency(0.5, 1000)
    lo, hi = row.f_range
    assert np.log10(1000) - np.log10(lo) == pytest.approx(0.5 * np.log10(2), rel=1e-6)
    row.reset_frequency_range()
    assert row.f_range == (row.F_LOW_LOG, FS / 2)
    vp = row.side_plot.viewport()
    wheel(vp, 2)                                  # wheel over the block spectrum zooms frequency
    assert row.f_range[1] - row.f_range[0] < FS / 2 - row.F_LOW_LOG
    row.set_log_frequency(False)
    row.reset_frequency_range()
    assert row.f_range == (0.0, FS / 2)


def test_stft_controls_in_header(win):
    row = win.rows["spectrogram"]
    row.cmb_n.setCurrentIndex(row.cmb_n.findData(4096))
    row.cmb_n.activated.emit(row.cmb_n.currentIndex())
    assert win.state.stft.block_len == 4096
    win.state.set_stft(type(win.state.stft)(1024, "hamming", 0.5))
    assert row.cmb_n.currentData() == 1024 and row.cmb_win.currentData() == "hamming" and row.cmb_ov.currentData() == 0.5


def test_block_track_below_spectrogram_and_header_buttons(win):
    lay = win.track_layout
    order = [lay.itemAt(i).widget() for i in range(4)]
    assert order == [win.rows["spectrogram"], win.rows["block"], win.rows["waveform"], win.rows["rms"]]
    row = win.rows["spectrogram"]
    row.btn_block.setChecked(False)
    assert not win.rows["block"].isVisible() and not win.track_actions["block"].isChecked()
    win.track_actions["block"].setChecked(True)
    assert win.rows["block"].isVisible() and row.btn_block.isChecked()
    row.btn_spectrum.setChecked(False)
    assert not row.side_plot.isVisible() and row.side.isVisible()     # space stays: axes stay aligned
    row.btn_spectrum.setChecked(True)
    assert row.side_plot.isVisible()


def test_arrow_keys_step_blocks_and_view_follows(win, qtbot):
    st = win.state
    st.set_view(1.0, 1.2)
    st.set_block_at(1.1)
    b = st.block
    qtbot.keyClick(win, Qt.Key.Key_Right)
    assert st.block == b + 1
    qtbot.keyClick(win, Qt.Key.Key_Left)
    qtbot.keyClick(win, Qt.Key.Key_Left)
    assert st.block == b - 1
    for _ in range(30):
        qtbot.keyClick(win, Qt.Key.Key_Right)
    b0, b1 = st.block_range_s()
    s, e = st.view
    assert s <= b0 and b1 <= e + 1e-9 and e - s == pytest.approx(0.2)


def test_space_toggles_play_whatever_has_the_focus(win, qtbot, monkeypatch):
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: win))
    row = win.rows["spectrogram"]
    calls = []
    monkeypatch.setattr(win, "toggle_play", lambda: calls.append(1))
    for wid in (row.spin_f_lo, row.spin_db_hi, row.cmb_n, row.btn_block, win.chk_crossfade, win.sld_gain,
                win.rows["waveform"].plot):
        wid.setFocus()
        qtbot.keyClick(wid, Qt.Key.Key_Space)
    assert len(calls) == 7
    assert row.btn_block.isChecked() and not win.chk_crossfade.isChecked()   # Space did not click them


@pytest.mark.parametrize("key", ["waveform", "block", "overview"])
def test_ctrl_shift_wheel_zooms_amplitude(win, key):
    plot = win.overview.plot if key == "overview" else win.rows[key].plot
    view_before = win.state.view
    lo, hi = plot.getPlotItem().vb.viewRange()[1]
    both = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    wheel(plot.viewport(), 3, both)
    lo2, hi2 = plot.getPlotItem().vb.viewRange()[1]
    assert hi2 == pytest.approx(max(abs(lo), abs(hi)) * 0.8 ** 3, rel=1e-3) and lo2 == pytest.approx(-hi2)
    assert win.state.view == view_before            # time axis unchanged
    for _ in range(200):
        wheel(plot.viewport(), 3, both)
    assert plot.getPlotItem().vb.viewRange()[1][1] == pytest.approx(1e-5, rel=1e-3)
    for _ in range(200):
        wheel(plot.viewport(), -3, both)
    assert plot.getPlotItem().vb.viewRange()[1][1] <= 1.12 + 1e-9


def test_rms_calibration_and_reference(win):
    st = win.state
    row = win.rows["rms"]
    win.channel_actions["left"].trigger()                    # left channel: sine with peak 0.5 = -6.02 dBFS
    _, lv = row.curve.getData()
    assert np.allclose(lv, -6.02, atol=0.02)
    # reference line in dBFS
    row.chk_ref.setChecked(True)
    row.spin_ref.setValue(-18.0)
    assert row.ref_line.isVisible() and row.ref_line.value() == pytest.approx(-18.0)
    # calibration from a region: the sine is a "calibrator" with 94 dB SPL
    st.set_region((FS, 2 * FS))
    assert "-6,0" in row.lbl_region.text().replace("−", "-") or "-6.0" in row.lbl_region.text()
    row.chk_cal.setChecked(True)
    row.spin_cal_level.setValue(94.0)
    row.btn_cal_region.click()
    assert st.cal_dbfs == pytest.approx(-6.02, abs=0.01)
    _, lv = row.curve.getData()
    assert np.allclose(lv, 94.0, atol=0.02)
    assert "dB SPL" in row.plot.getAxis("left").labelText or "dB SPL" in row.plot.getAxis("left").labelUnits
    # the reference keeps its physical level: -18 dBFS = 94 - 6.02 + ... dB SPL
    assert row.ref_line.value() == pytest.approx(-18.0 + 94.0 + 6.02, abs=0.01)
    assert row.spin_ref.suffix().strip() == "dB SPL"
    # the y range moved along with the offset
    lo, hi = row.plot.getPlotItem().vb.viewRange()[1]
    assert lo == pytest.approx(-105 + 100.02, abs=0.05) and hi == pytest.approx(3 + 100.02, abs=0.05)
    row.chk_cal.setChecked(False)
    _, lv = row.curve.getData()
    assert np.allclose(lv, -6.02, atol=0.02) and row.ref_line.value() == pytest.approx(-18.0)


def test_calibration_is_saved(win):
    from audioanalyzer.gui.state import ViewState
    win.state.set_calibration(True, dbfs=-20.0, level=94.0)
    win.state.set_reference(True, 65.0)
    other = ViewState()
    assert other.cal_on and other.cal_dbfs == -20.0 and other.cal_level == 94.0
    assert other.ref_on and other.ref_dbfs == pytest.approx(65.0 - 114.0)


def test_black_position_line_always_visible(win):
    line = win.rows["waveform"].plot.playhead
    win.state.set_cursor(FS)
    assert line.isVisible() and line.value() == pytest.approx(1.0)             # stopped: at the cursor
    win.play()
    win.output.null.render(4800)
    win._tick()
    assert line.isVisible() and line.value() == pytest.approx(1.1)             # playing: moves
    win.pause()
    win.output.null.render(1024)
    win._tick()
    assert line.isVisible() and line.value() == pytest.approx((FS + 4800 + 240) / FS)   # paused: resume point
    win.stop_or_clear()
    win.output.null.render(1024)
    win._tick()
    assert line.isVisible() and line.value() == pytest.approx(1.0)             # stopped: back at the cursor
    assert win.overview.playhead.isVisible()


def test_rms_statistics_curves_and_floor(win, qtbot):
    row = win.rows["rms"]
    win.channel_actions["left"].trigger()
    qtbot.waitUntil(lambda: row._stats is not None, timeout=5000)
    vis = {k for k, c in row.stat_curves.items() if c.isVisible()}
    assert vis == {"max", "p99", "p95", "p75", "p50", "p25", "p5", "p1", "min"}        # all shown by default
    _, mx = row.stat_curves["max"].getData()
    assert np.allclose(mx, -6.02, atol=0.02)
    _, mn = row.stat_curves["min"].getData()
    assert np.allclose(mn, -100.0)                 # minimum |x| = 0 for a sine through zero: at the floor
    row.spin_floor.setValue(-140)
    _, mn = row.stat_curves["min"].getData()
    assert np.all(mn >= -140) and np.all(mn < -100)
    row.set_statistic_visible("p1", False)
    assert not row.stat_curves["p1"].isVisible()
    legend = row.legend.text()
    assert "1 %" not in legend and "RMS" in legend and "Max" in legend and "Min" in legend
    # calibration shifts all curves and the floor
    win.state.set_calibration(True, dbfs=-20.0, level=94.0)
    _, mx = row.stat_curves["max"].getData()
    assert np.allclose(mx, -6.02 + 114.0, atol=0.02)
    assert row.spin_floor.value() == pytest.approx(-140 + 114)


def test_right_panel_region_spectrum_welch_with_statistics(win, qtbot):
    row = win.rows["spectrogram"]
    st = win.state
    win.channel_actions["left"].trigger()               # 1 kHz sine, peak 0.5
    st.set_stft(type(st.stft)(1536, "hann", 0.5))        # 1 kHz on a bin
    row.set_side_mode("region")
    assert not row.curve.isVisible() and row.welch_mean.isVisible() is not None
    qtbot.waitUntil(lambda: row._welch is not None, timeout=5000)
    f, nb, d = row._welch
    assert nb == n_blocks_whole(st)                     # no region: whole file
    lv, ff = row.welch_mean.getData()
    i = int(np.argmin(np.abs(ff - 1000)))
    assert lv[i] == pytest.approx(-6.02, abs=0.02)
    assert all(row.welch_curves[k].isVisible() for k in ("max", "p50", "min"))     # all by default
    assert "whole file" in row.lbl_side.text()
    st.set_region((FS, 2 * FS))
    qtbot.waitUntil(lambda: row._welch is not None, timeout=5000)
    assert row._welch[1] < nb and "1.00" in row.lbl_side.text().replace(",", ".")
    row.set_spectrum_statistic_visible("p1", False)
    assert not row.welch_curves["p1"].isVisible() and "1 %" not in row.side_legend.text()
    row.set_log_frequency(True)
    lv, ff = row.welch_mean.getData()
    assert ff[0] > 0                                     # no 0 Hz on the log axis
    row.set_side_mode("block")
    assert row.curve.isVisible() and not row.welch_mean.isVisible() and not row.side_legend.isVisible()


def n_blocks_whole(st):
    from audioanalyzer.dsp.spectrogram import n_blocks_total
    return n_blocks_total(st.audio.n_samples, st.stft)


@pytest.mark.parametrize("key", ["plasma", "viridis", "rainbow", "hot", "gray", "bw"])
def test_spectrogram_colour_maps(win, key):
    row = win.rows["spectrogram"]
    win.cmap_actions[key].trigger()
    assert row.colormap_key == key and win.cmap_actions[key].isChecked()
    lut = row.image.lut if row.image.lut is not None else row.image._effectiveLut
    assert lut is not None and len(lut) > 1


def test_binary_colour_map_has_two_colours_only():
    from audioanalyzer.gui.tracks import COLORMAPS
    lut = COLORMAPS["bw"][1]().getLookupTable(nPts=512, alpha=False)
    colours = {tuple(c) for c in lut}
    assert colours == {(0, 0, 0), (255, 255, 255)}
    assert tuple(lut[255]) == (0, 0, 0) and tuple(lut[256]) == (255, 255, 255)   # threshold in the middle


def test_colour_map_is_saved(win, qtbot):
    from audioanalyzer.gui.tracks import SpectrogramRow
    win.rows["spectrogram"].set_colormap("hot")
    other = SpectrogramRow(win.state, None)
    qtbot.addWidget(other)
    assert other.colormap_key == "hot"


def test_colour_map_from_context_menu_updates_view_menu(win):
    win.rows["spectrogram"].set_colormap("gray")
    assert win.cmap_actions["gray"].isChecked() and not win.cmap_actions["plasma"].isChecked()


@pytest.mark.parametrize("log", [False, True])
def test_ctrl_drag_in_spectrogram_zooms_frequency_and_sets_region_and_view(win, qtbot, log):
    row = win.rows["spectrogram"]
    row.set_log_frequency(log)
    plot = row.plot
    vb = plot.getPlotItem().vb

    def at(t_s, f_hz):
        y = np.log10(f_hz) if log else f_hz
        return plot.mapFromScene(vb.mapViewToScene(QPointF(t_s, y)))

    vp = plot.viewport()
    ctrl = Qt.KeyboardModifier.ControlModifier
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, ctrl, at(1.0, 2000))
    qtbot.mouseMove(vp, at(1.5, 1000))
    qtbot.mouseMove(vp, at(2.0, 500))
    from audioanalyzer.gui.tracks import TimeInteraction
    inter = row.plot.findChild(TimeInteraction)
    assert inter._rect is not None and inter._rect.isVisible()             # rubber band while dragging
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, ctrl, at(2.0, 500))
    lo, hi = row.f_range
    # mouse positions are whole pixels: on the linear axis one pixel is about 24 kHz / plot height
    tol = 2 * (FS / 2) / row.plot.getPlotItem().vb.height() if not log else 0.03 * 500
    assert lo == pytest.approx(500, abs=tol) and hi == pytest.approx(2000, abs=max(tol, 0.03 * 2000))
    s, e = win.state.view
    assert s == pytest.approx(1.0, abs=0.01) and e == pytest.approx(2.0, abs=0.01)
    a, b = win.state.region
    assert a / FS == pytest.approx(1.0, abs=0.01) and b / FS == pytest.approx(2.0, abs=0.01)
    assert inter._rect is None                                              # rubber band removed


def test_hover_display_shows_time_frequency_note_and_level(win, qtbot):
    row = win.rows["spectrogram"]
    st = win.state
    win.channel_actions["left"].trigger()                        # 1 kHz sine, peak 0.5
    st.set_stft(type(st.stft)(1536, "hann", 0.5))                 # 1 kHz on a bin
    qtbot.waitUntil(lambda: row._spec_data is not None and row._spec_data[2].shape[1] == 769, timeout=5000)
    vb = row.plot.getPlotItem().vb
    s, e = st.view
    scene = vb.mapViewToScene(QPointF((s + e) / 2, 1000.0))
    row._on_hover(scene)
    assert row.hover.isVisible()
    text = row.hover.text()
    assert "1000" in text.replace(".", "").replace(",", "") and "B5" in text      # 1 kHz is about B5 + 21 ct
    assert "+21 ct" in text and "dBFS" in text and "−6" in text
    st.set_a4(415.0)                                              # baroque pitch: 1 kHz is a different note
    row._on_hover(scene)
    assert "C6" in row.hover.text() or "B5" in row.hover.text()
    row._on_hover(QPointF(-1000, -1000))                          # outside the plot: hidden
    assert not row.hover.isVisible()
    row._on_side_hover(row.side_plot.getPlotItem().vb.mapViewToScene(QPointF(-50, 1000.0)))
    assert row.side_hover.isVisible() and "Hz" in row.side_hover.text()


def test_reference_pitch_is_saved(win):
    from audioanalyzer.gui.state import ViewState
    win.state.set_a4(442.0)
    assert ViewState().a4 == 442.0
    assert "442" in win.act_a4.text()


def test_side_hover_in_log_mode_finds_the_level(win, qtbot):
    row = win.rows["spectrogram"]
    st = win.state
    win.channel_actions["left"].trigger()
    st.set_stft(type(st.stft)(1536, "hann", 0.5))
    row.set_log_frequency(True)
    row._on_side_hover(row.side_plot.getPlotItem().vb.mapViewToScene(QPointF(-50, np.log10(1000.0))))
    text = row.side_hover.text()
    assert "B5" in text and "−6" in text, text


def test_recent_files_menu(win, write):
    first = win.state.audio.path
    other = write("other.wav", sine(500, FS, 0.5), FS)
    assert win.open_file(other)
    assert win.recent_files()[:2] == [str(other.resolve()), str(first.resolve())]
    win.open_file(first)                                  # opening again moves it to the top, no duplicate
    assert win.recent_files()[:2] == [str(first.resolve()), str(other.resolve())]
    win._fill_recent()
    names = [a.text() for a in win.menu_recent.actions()]
    assert "test.wav" in names[0] and "other.wav" in names[1]
    win.menu_recent.actions()[1].trigger()                # open from the menu
    assert win.state.audio.path.name == "other.wav"
    other.unlink()
    win._fill_recent()
    missing = [a for a in win.menu_recent.actions() if "other.wav" in a.text()][0]
    assert not missing.isEnabled()
    [a for a in win.menu_recent.actions() if a.text() in ("Clear list", "Liste leeren")][0].trigger()
    assert win.recent_files() == []


def test_hover_modes_mouse_below_off(win, qtbot):
    row = win.rows["spectrogram"]
    st = win.state
    qtbot.waitUntil(lambda: row._spec_data is not None, timeout=5000)
    scene = row.plot.getPlotItem().vb.mapViewToScene(QPointF(sum(st.view) / 2, 1000.0))
    assert row.hover_mode == "mouse" and not row.info_line.isVisible()
    win.hover_actions["below"].trigger()
    h0 = row.height()
    row._on_hover(scene)
    assert row.info_line.isVisible() and "Hz" in row.info_line.text() and not row.hover.isVisible()
    assert "\n" not in row.info_line.text()
    row._hide_info(row.hover)
    assert row.info_line.text() == ""
    row.set_hover_mode("off")
    assert win.hover_actions["off"].isChecked()
    row._on_hover(scene)
    assert not row.hover.isVisible() and not row.info_line.isVisible() and row.height() < h0
    from audioanalyzer.gui.tracks import SpectrogramRow
    other = SpectrogramRow(st, None)                 # the choice is saved
    qtbot.addWidget(other)
    assert other.hover_mode == "off"


def test_play_follows_selection_not_block(win, qtbot):
    st = win.state
    hop, n = st.stft.hop, st.stft.block_len
    st.set_block(50)
    assert st.cursor == 0                                   # a block alone does not move the cursor
    win.sld_gain.setValue(0)
    win.block_as_region()                                   # block as selection
    qtbot.waitUntil(lambda: st.cursor == 50 * hop, timeout=1000)
    win.act_loop.setChecked(True)
    win.play()
    out = win.output
    out.null.render(3000)
    qtbot.keyClick(win, Qt.Key.Key_Right)                   # next block: the selection moves, playback follows
    assert st.region == (51 * hop, 51 * hop + n)
    qtbot.waitUntil(lambda: st.cursor == 51 * hop, timeout=1000)
    y = out.null.render(2 * n)
    d = st.audio.data[:, 0]
    assert np.allclose(y[:n, 0], d[51 * hop:51 * hop + n], atol=1e-7)          # jumped at once
    assert np.allclose(y[n:, 0], d[51 * hop:51 * hop + n], atol=1e-7)          # and loops the new block
    st.set_region((2 * FS, 3 * FS))                         # any new selection: cursor and playback follow
    qtbot.waitUntil(lambda: st.cursor == 2 * FS, timeout=1000)
    win.chk_follow_sel.setChecked(False)
    qtbot.keyClick(win, Qt.Key.Key_Right)
    st.set_region((FS, int(1.5 * FS)))
    qtbot.wait(300)
    assert st.cursor == 2 * FS                              # switched off: nothing follows


def test_transport_jump_to_applies_pending_region():
    x = np.arange(10000, dtype=np.float32)
    t = Transport(x, FS)
    t.gain_db = 0
    t.loop = True
    t.set_region(0, 100)
    t.play()
    NullOutput(t, 10).render(30)
    t.set_region(5000, 5100)                                # pending until the next pass ...
    t.jump_to(5000)                                         # ... but a jump applies it at once
    y = NullOutput(t, 50).render(150)
    assert np.array_equal(y[:, 0], np.tile(x[5000:5100], 2)[:150])


def test_playhead_delay_setting(win):
    win.sld_gain.setValue(0)
    win.state.set_cursor(FS)
    win.play()
    win.output.null.render(9600)                            # 0.2 s played
    win._tick()
    assert win.overview.playhead.value() == pytest.approx(1.2)
    win.playhead_delay_ms = 150.0
    win._tick()
    assert win.overview.playhead.value() == pytest.approx(1.05)


def test_help_shortcuts_dialog_lists_every_menu_shortcut_and_follows_language(win):
    """F1 opens the keyboard-and-mouse overview; every key bound in the menus appears in it."""
    win.act_shortcuts.trigger()
    dlg = win.shortcuts_dialog
    assert dlg.isVisible()
    text = dlg.browser.toPlainText()
    keys = {"Esc", "L", "B", "1", "2", "3", "4", "←", "→", "F1"}
    for k in keys:
        assert k in text, k
    assert win.act_shortcuts.shortcut().toString() == "F1"
    win.set_language("de")
    assert "Tastatur und Maus" in dlg.browser.toPlainText() and "Umschalt" in dlg.browser.toPlainText()
    win.set_language("en")
    assert "Keyboard and mouse" in dlg.browser.toPlainText()
    win.act_shortcuts.trigger()                     # second call reuses the window
    assert win.shortcuts_dialog is dlg


def test_auto_colour_range_from_the_visible_spectrogram(win, qtbot):
    row = win.rows["spectrogram"]
    qtbot.waitUntil(lambda: getattr(row, "_spec_data", None) is not None, timeout=5000)
    row.btn_db_auto.click()
    lo, hi = row.colorbar.levels()
    assert hi == pytest.approx(np.ceil(np.nanmax(row._spec_data[2]) / 5) * 5)
    assert hi - lo >= 20 and lo % 5 == 0
    assert (row.spin_db_lo.value(), row.spin_db_hi.value()) == (lo, hi)
    row.btn_db_reset.click()
    assert row.colorbar.levels() == pytest.approx((-120, 0))
