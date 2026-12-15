"""dsp.clipping: clipping and gaps, checked with signals whose answer is known."""
import numpy as np
import pytest

from audioanalyzer.dsp.clipping import detect_clipping, detect_gaps, find_runs, fraction_per_block
from conftest import sine

FS = 48000


def test_find_runs_starts_lengths_and_minimum_length():
    r = find_runs(np.array([0, 1, 1, 0, 1, 0, 0, 1, 1, 1], bool))
    assert r.starts.tolist() == [1, 4, 7] and r.lengths.tolist() == [2, 1, 3]
    r = find_runs(np.array([0, 1, 1, 0, 1, 0, 0, 1, 1, 1], bool), min_length=2)
    assert r.starts.tolist() == [1, 7] and r.total == 5
    assert len(find_runs(np.zeros(5, bool))) == 0


def test_clipped_sine_gives_one_run_per_half_wave():
    x = np.clip(sine(100, FS, 0.1, peak=2.0), -1, 1)  # 0.1 s of 100 Hz, 6 dB too loud: 20 half waves clipped
    r = detect_clipping(x)
    assert len(r) == 20
    # |2 sin| >= 1 for a third of each period: 160 samples per half wave (2 x 80)
    assert r.lengths == pytest.approx(160, abs=2)


def test_full_scale_peak_of_an_unclipped_sine_is_not_clipping():
    x = sine(1000, FS, 0.1, peak=1.0, phase=np.pi / 2)   # touches 1.0, but only one sample per peak
    assert len(detect_clipping(x, threshold=0.99999, min_run=2)) == 0


def test_gap_of_exact_zeros_is_found_but_not_short_zero_crossings():
    x = sine(440, FS, 1.0)
    x[24000:24480] = 0.0                               # 10 ms dropout
    r = detect_gaps(x, FS, min_duration=0.002)
    assert r.starts.tolist() == [24000] and r.lengths.tolist() == [480]
    assert len(detect_gaps(sine(440, FS, 1.0), FS)) == 0   # isolated zeros of the sine: no gap


def test_tolerance_finds_near_silence():
    x = sine(440, FS, 0.5)
    x[1000:2000] = 1e-6
    assert len(detect_gaps(x, FS)) == 0
    assert detect_gaps(x, FS, tolerance=1e-5).lengths.tolist() == [1000]


def test_fraction_per_block():
    x = np.ones(1000)
    x[100:300] = 0
    t, frac = fraction_per_block(detect_gaps(x, 1000, min_duration=0.01), len(x), 400)
    assert t.tolist() == [200, 600, 900]             # last block is 200 samples long
    assert frac.tolist() == [0.5, 0.0, 0.0]


def test_clip_gap_lane_in_the_window(qtbot, write, monkeypatch):
    """The lane appears, finds the clipped half waves and the gap, and follows its own parameters."""
    from PySide6.QtWidgets import QMessageBox

    from audioanalyzer.gui.main_window import MainWindow
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    w = MainWindow()
    qtbot.addWidget(w)
    x = np.clip(sine(100, FS, 1.0, peak=2.0), -1, 1).astype(np.float32)   # 100 clipped half waves
    x[24000:24480] = 0                                                   # 10 ms gap
    assert w.open_file(write("clip.wav", x, FS, subtype="FLOAT"))
    lane = w.rows["clip_gap"]
    qtbot.waitUntil(lambda: lane.result is not None, timeout=5000)
    clip, gap = lane.result.curves
    assert np.max(gap.y) == pytest.approx(100 * 480 / 2400)               # 10 ms in a 50 ms block
    assert gap.t[np.argmax(gap.y)] == pytest.approx(0.525)
    assert np.mean(clip.y) == pytest.approx(100 * 2 / 3, abs=1)          # a 2/3 of the time at full scale
    from audioanalyzer.gui.tracks import fmt_num                         # decimal point or comma, as the system
    assert "1 gaps ≥ 2 ms" in lane.info.text()
    assert f"longest {fmt_num(10, 1)} ms at {fmt_num(0.5, 3)} s" in lane.info.text()
    assert "198 clipping events" in lane.info.text()                     # the gap removed one period (2 half waves)
    lane._set(min_gap_ms=20.0)                                           # 10 ms gap no longer counts
    qtbot.waitUntil(lambda: "0 gaps ≥ 20 ms" in lane.info.text(), timeout=5000)
