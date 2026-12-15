"""The lane interface (audioanalyzer.lanes): a subclass of FeatureLane appears as a track and computes in the
background."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from audioanalyzer import lanes
from audioanalyzer.gui.main_window import MainWindow
from audioanalyzer.lanes import Curve, FeatureLane, LaneResult
from conftest import sine

FS = 48000


class PeakLane(FeatureLane):
    """Test lane: peak of |x| per 0.1 s block; parameter: a factor."""
    KEY = "test_peak"
    Y_RANGE = (0.0, 2.0)

    def __init__(self, state, scroll):
        self.factor = 1.0
        self.calls = 0
        super().__init__(state, scroll)

    def title_text(self):
        return self.tr("Peak test")

    def y_label(self):
        return self.tr("Peak"), None

    def param_key(self):
        return (self.factor,)

    def compute(self, x, fs):
        self.calls += 1
        n = fs // 10
        m = len(x) // n
        peak = np.abs(x[:m * n]).reshape(m, n).max(axis=1) * self.factor
        t = (np.arange(m) + 0.5) * n / fs
        return LaneResult([Curve(t, peak, "peak")], summary=f"max {peak.max():.2f}")


class BrokenLane(FeatureLane):
    KEY = "test_broken"

    def title_text(self):
        return "Broken"

    def compute(self, x, fs):
        raise RuntimeError("deliberate")


@pytest.fixture
def win(qtbot, write, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    monkeypatch.setattr(lanes, "LANES", [PeakLane, BrokenLane])
    w = MainWindow()
    qtbot.addWidget(w)
    w.resize(1200, 900)
    w.show()
    x = np.column_stack([sine(1000, FS, 2.0, peak=0.5), sine(1000, FS, 2.0, peak=0.25)])
    assert w.open_file(write("test.wav", x, FS))
    QApplication.processEvents()
    return w


def test_lane_appears_computes_and_draws(win, qtbot):
    lane = win.rows["test_peak"]
    assert win.track_actions["test_peak"].text() == "Peak test"
    qtbot.waitUntil(lambda: lane.result is not None, timeout=5000)
    (curve,) = lane.result.curves
    assert len(curve.t) == 20
    assert curve.y == pytest.approx(0.375, abs=1e-3)          # mono sum (0.5 + 0.25) / 2
    assert "max 0.38" in lane.info.text() and "peak" in lane.info.text()
    assert lane.plot.viewRange()[1] == pytest.approx([0.0, 2.0])


def test_lane_follows_channel_and_own_parameters_but_not_other_parameters(win, qtbot):
    lane = win.rows["test_peak"]
    qtbot.waitUntil(lambda: lane.result is not None, timeout=5000)
    win.state.set_channel("left")
    qtbot.waitUntil(lambda: lane.result.curves[0].y[0] == pytest.approx(0.5, abs=1e-3), timeout=5000)
    calls = lane.calls
    win.state.set_rms_block(0.2)                              # not this lane's business: no new computation
    QApplication.processEvents()
    assert lane.calls == calls
    lane.factor = 2.0
    lane.params_changed()
    qtbot.waitUntil(lambda: lane.result.curves[0].y[0] == pytest.approx(1.0, abs=1e-3), timeout=5000)


def test_error_in_compute_is_shown_not_raised(win, qtbot):
    lane = win.rows["test_broken"]
    qtbot.waitUntil(lambda: "deliberate" in lane.info.text(), timeout=5000)
    assert lane.result is None


def test_lane_can_be_hidden_and_gets_the_playhead(win):
    win._set_track_visible("test_peak", False)
    assert not win.rows["test_peak"].isVisible() and not win.track_actions["test_peak"].isChecked()
    win._set_playheads(0.5)
    assert win.rows["test_peak"].plot.playhead.value() == pytest.approx(0.5)


def test_lane_without_key_is_rejected():
    class NoKey(FeatureLane):
        pass
    with pytest.raises(TypeError):
        NoKey(None, None)


def test_duplicate_lane_key_is_rejected(qtbot, monkeypatch):
    class Again(PeakLane):
        KEY = "rms"
    monkeypatch.setattr(lanes, "LANES", [Again])
    with pytest.raises(ValueError):
        MainWindow()
