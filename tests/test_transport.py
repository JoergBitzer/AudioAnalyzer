"""F12-F15: transport logic through the null device."""
import numpy as np
import pytest

from audioanalyzer.playback import ChannelMode, LoopTransition, Transport
from audioanalyzer.playback.devices import NullOutput
from audioanalyzer.playback.transport import GAIN_DEFAULT_DB
from conftest import sine

FS = 48000


def unity(t: Transport) -> Transport:
    t.gain_db = 0.0
    return t


def test_default_gain_is_minus_12_db_and_clamped():
    t = Transport(np.zeros(100), FS)
    assert t.gain_db == GAIN_DEFAULT_DB == -12.0
    t.gain_db = 6.0
    assert t.gain_db == 0.0
    t.gain_db = -100
    assert t.gain_db == -40.0


def test_plays_to_end_and_stops():
    x = np.random.default_rng(0).uniform(-1, 1, 10000).astype(np.float32)
    t = unity(Transport(x, FS))
    t.play()
    y = NullOutput(t, 2048).render(12000)
    assert np.array_equal(y[:10000, 0], x) and np.array_equal(y[:10000, 1], x)
    assert not t.playing and np.all(y[10000:] == 0)


def test_f12_without_loop_the_region_is_ignored():
    x = np.arange(1000, dtype=np.float32) / 1000
    t = unity(Transport(x, FS))
    t.set_region(200, 300)
    t.set_position(100)
    t.play()
    y = NullOutput(t, 64).render(1000)
    assert np.array_equal(y[:900, 0], x[100:]) and not t.playing


def test_f12_loop_starts_at_cursor_inside_region_else_at_region_start():
    x = np.arange(1000, dtype=np.float32) / 1000
    for cursor, first in ((250, 250), (50, 200), (600, 200)):
        t = unity(Transport(x, FS))
        t.loop = True
        t.set_region(200, 300)
        t.set_position(cursor)
        t.play()
        y = NullOutput(t, 64).render(10)
        assert y[0, 0] == x[first]


def test_pause_resumes_stop_returns_to_cursor():
    x = np.arange(48000, dtype=np.float32) / 48000
    t = unity(Transport(x, FS))
    t.set_position(1000)
    t.play()
    out = NullOutput(t, 500)
    out.render(1000)
    t.pause()
    out.render(500)
    assert t.paused and t.position == 1000 + 1000 + 240
    t.play()
    y = out.render(10)
    assert y[0, 0] == x[2240]
    t.stop()
    out.render(500)
    assert t.position == 1000 and not t.paused


def test_f13_hard_loop_is_tiled_region():
    x = np.random.default_rng(1).uniform(-1, 1, 20000).astype(np.float32)
    t = unity(Transport(x, FS))
    t.loop = True
    t.set_region(1000, 1777)
    t.play()
    y = NullOutput(t, 2048).render(10 * 777 + 123)
    expected = np.tile(x[1000:1777], 11)[:len(y)]
    assert np.array_equal(y[:, 0], expected)


def _max_jump(y):
    return np.max(np.abs(np.diff(y)))


def test_f13_sine_10_periods_no_jump_10_5_periods_jump():
    x = sine(1000, FS, 0.5)
    for periods, has_jump in ((10, False), (10.5, True)):
        t = unity(Transport(x, FS))
        t.loop = True
        # start at the sine's maximum (quarter period after 4800): after 10.5 periods the end is at the
        # minimum, so the loop jumps by the full peak-to-peak value. (From a zero crossing, 10.5 periods
        # give only a kink, no jump.)
        t.set_region(4812, 4812 + int(periods * 48))
        t.play()
        y = NullOutput(t).render(20 * 480)[:, 0]
        smooth = 2 * np.pi * 1000 / FS * 0.5 * 1.01        # largest step of the sine itself
        assert bool(_max_jump(y) > 5 * smooth) == has_jump


def test_f13_crossfade_keeps_period_and_removes_jump():
    x = sine(1000, FS, 0.5)
    t = unity(Transport(x, FS))
    t.loop = True
    t.transition = LoopTransition.CROSSFADE
    t.set_region(4800, 4800 + 504)                 # 10.5 periods
    t.play()
    y = NullOutput(t).render(10 * 504)[:, 0]
    smooth = 2 * np.pi * 1000 / FS * 0.5
    assert _max_jump(y) < 3 * smooth
    # after the 5 ms (240 samples) crossfade every pass equals the region again: period unchanged
    for k in range(1, 9):
        assert np.allclose(y[k * 504 + 240:(k + 1) * 504], x[4800 + 240:4800 + 504])


def test_f13_new_region_applies_at_next_pass():
    x = np.random.default_rng(2).uniform(-1, 1, 20000).astype(np.float32)
    t = unity(Transport(x, FS))
    t.loop = True
    t.set_region(0, 1000)
    t.play()
    out = NullOutput(t, 100)
    a = out.render(500)
    t.set_region(5000, 5300)
    b = out.render(500 + 300)
    assert np.array_equal(a[:, 0], x[:500])
    assert np.array_equal(b[:500, 0], x[500:1000]) and np.array_equal(b[500:, 0], x[5000:5300])


@pytest.mark.parametrize("mode, expected", [
    (ChannelMode.STEREO, lambda l, r: (l, r)),
    (ChannelMode.LEFT, lambda l, r: (l, l)),
    (ChannelMode.RIGHT, lambda l, r: (r, r)),
    (ChannelMode.MID, lambda l, r: ((l + r) / 2, (l + r) / 2)),
    (ChannelMode.SIDE, lambda l, r: ((l - r) / 2, (l - r) / 2)),
])
def test_f14_channel_modes(mode, expected):
    rng = np.random.default_rng(3)
    x = rng.uniform(-1, 1, (3000, 2)).astype(np.float32)
    t = unity(Transport(x, FS))
    t.channel_mode = mode
    t.play()
    y = NullOutput(t).render(3000)
    el, er = expected(x[:, 0], x[:, 1])
    assert np.allclose(y[:, 0], el, atol=1e-7) and np.allclose(y[:, 1], er, atol=1e-7)


def test_f14_side_of_identical_channels_is_exactly_zero_and_unity_gain_is_transparent():
    s = sine(440, FS, 0.2, channels=2).astype(np.float32)
    t = unity(Transport(s, FS))
    t.channel_mode = ChannelMode.SIDE
    t.play()
    assert np.all(NullOutput(t).render(len(s)) == 0.0)
    t2 = unity(Transport(s, FS))
    t2.play()
    assert np.array_equal(NullOutput(t2).render(len(s)), s)


def test_f14_gain():
    x = np.full(1000, 0.5, np.float32)
    t = Transport(x, FS)
    t.gain_db = -20
    t.play()
    assert np.allclose(NullOutput(t).render(1000), 0.05, atol=1e-7)


def test_pause_fades_out_in_5ms_and_keeps_position_stop_returns_to_cursor():
    x = np.ones(48000, np.float32)
    t = unity(Transport(x, FS))
    t.set_position(1000)
    t.play()
    out = NullOutput(t, 256)
    out.render(1024)
    t.pause()
    y = out.render(1024)
    assert y[0, 0] < 1.0 and np.all(np.diff(y[:240, 0]) < 0) and np.all(y[240:] == 0)
    assert not t.playing and t.position == 1000 + 1024 + 240
    t.play()
    out.render(512)
    t.stop()
    out.render(1024)
    assert t.position == 1000          # stop returns to the cursor, not to the pause position


def test_f15_resampling_8khz_file_on_48khz_device():
    x = sine(1000, 8000, 2.0, peak=0.5)
    t = unity(Transport(x, 8000, out_fs=48000))
    t.play()
    y = NullOutput(t).render(96000)[:, 0]
    seg = y[24000:72000] * np.hanning(48000)
    spec = 20 * np.log10(np.abs(np.fft.rfft(seg)) + 1e-20)
    f = np.fft.rfftfreq(48000, 1 / 48000)
    ref = spec.max()
    assert f[np.argmax(spec)] == pytest.approx(1000, abs=1)
    for image in (7000, 9000, 15000, 17000):
        i = np.argmin(np.abs(f - image))
        assert spec[i - 3:i + 4].max() - ref < -60
    # positions and regions stay in file samples
    t.set_position(4000)
    assert t.position == pytest.approx(4000)
    t.set_region(800, 1600)
    assert (t.region.start, t.region.end) == (800, 1600)


def test_audible_position_lags_by_the_output_latency():
    from audioanalyzer.playback.devices import audible_position
    # buffer computed at t = 10.000 s starts with sample 48000 and is heard at 10.200 s (200 ms latency)
    assert audible_position(48000, 10.0, 10.2, 10.0, 0.0, FS) == pytest.approx(48000 - 0.2 * FS)
    assert audible_position(48000, 10.0, 10.2, 10.2, 0.0, FS) == pytest.approx(48000)
    assert audible_position(48000, 10.0, 10.2, 10.25, 0.0, FS) == pytest.approx(48000 + 0.05 * FS)
    # no usable DAC time from the driver: use the reported stream latency
    assert audible_position(48000, 10.0, 0.0, 10.0, 0.15, FS) == pytest.approx(48000 - 0.15 * FS)
    assert audible_position(100, 10.0, 10.2, 10.0, 0.0, FS) == 0.0          # not before the file start


def test_displayed_latency_is_steady():
    from audioanalyzer.playback.devices import SoundDeviceOutput
    out = SoundDeviceOutput.__new__(SoundDeviceOutput)      # no sound card: test the display logic only
    out._shown_latency = None
    rng = np.random.default_rng(0)
    shown = {out._steady(0.180 + rng.uniform(-0.004, 0.004)) for _ in range(200)}
    assert len(shown) == 1 and abs(shown.pop() - 0.180) <= 0.005
    assert out._steady(0.230) == pytest.approx(0.230)       # a real change of 50 ms is shown
