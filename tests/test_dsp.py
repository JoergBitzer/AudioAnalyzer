"""F4-F7: spectrogram/block spectrum, waveform peak, block boundaries, RMS level conventions."""
import numpy as np
import pytest
from scipy import signal

from audioanalyzer.dsp import EnvelopePyramid, StftParams, block_samples, block_spectrum, minmax, rms_track, spectrogram
from audioanalyzer.dsp.level import peak_dbfs, rms_dbfs
from audioanalyzer.dsp.spectrogram import block_index_at, n_blocks_total, stft_complex
from conftest import sine

FS = 48000
DB_SINE_M6 = 20 * np.log10(0.5)     # -6.02 dB


def test_f4_sine_line_at_1khz_minus_6_dbfs():
    # N = 1536: bin spacing 31.25 Hz, 1 kHz lies exactly on bin 32
    p = StftParams(block_len=1536, window="hann", overlap=0.5)
    x = sine(1000, FS, 1.0)
    f, level = block_spectrum(x, FS, p, block=10)
    i = int(np.argmax(level))
    assert f[i] == pytest.approx(1000.0)
    assert level[i] == pytest.approx(DB_SINE_M6, abs=0.01)


@pytest.mark.parametrize("window", ["hann", "hamming", "blackmanharris", "boxcar"])
def test_f4_equals_scipy_stft(window):
    p = StftParams(block_len=1024, window=window, overlap=0.75)
    x = np.random.default_rng(1).normal(0, 0.1, 20000)
    starts, X = stft_complex(x, p)
    _, t, Z = signal.stft(x, FS, window=window, nperseg=1024, noverlap=1024 - p.hop, boundary=None,
                          padded=False, scaling="spectrum")
    assert X.shape == Z.T.shape
    assert np.max(np.abs(X - Z.T)) < 1e-12
    f, tt, _ = spectrogram(x, FS, p)
    assert np.allclose(tt, t)


def test_f4_block_range_matches_full_spectrogram():
    p = StftParams(block_len=512, overlap=0.5)
    x = np.random.default_rng(2).normal(0, 0.1, 10000)
    _, t_all, l_all = spectrogram(x, FS, p)
    _, t_part, l_part = spectrogram(x, FS, p, first_block=5, last_block=9)
    assert np.allclose(t_part, t_all[5:9]) and np.allclose(l_part, l_all[5:9])


def test_f5_waveform_peak_of_minus_6_dbfs_sine():
    x = sine(997, FS, 1.0)
    lo, hi = minmax(x, 800)
    assert hi.max() == pytest.approx(0.5, abs=1e-4) and lo.min() == pytest.approx(-0.5, abs=1e-4)
    assert peak_dbfs(x) == pytest.approx(DB_SINE_M6, abs=0.01)


def test_envelope_pyramid_matches_exact_minmax():
    x = np.random.default_rng(3).normal(0, 0.3, 600_000)
    pyr = EnvelopePyramid(x, base=64)
    for start, stop, bins in [(0, len(x), 1000), (12345, 400000, 700), (100, 2000, 500)]:
        lo, hi = pyr.query(start, stop, bins)
        assert len(lo) == bins
        # the pyramid aligns bins to its blocks: each bin may differ from the exact bin by up to one block,
        # so it must lie within the exact extremes of its neighbours (on the block-aligned range)
        size = 64 * 2 ** int(np.floor(np.log2((stop - start) / bins / 64))) if (stop - start) / bins >= 128 else 1
        a, b = start // size * size, -(-stop // size) * size
        elo, ehi = minmax(x[a:b], bins)
        for j in range(bins):
            nb = slice(max(0, j - 1), j + 2)
            assert elo[nb].min() - 1e-12 <= lo[j] and hi[j] <= ehi[nb].max() + 1e-12
    assert pyr.query(0, len(x), 1)[1][0] == x.max()


def test_f6_block_boundaries_equal_spectrogram():
    p = StftParams(block_len=1024, overlap=0.75)
    x = np.random.default_rng(4).normal(0, 0.1, 30000)
    starts, X = stft_complex(x, p)
    for b in (0, 7, len(starts) - 1):
        seg = block_samples(x, p, b, windowed=True)
        assert np.allclose(np.fft.rfft(seg) / np.sum(signal.get_window("hann", 1024)), X[b])
    assert n_blocks_total(len(x), p) == len(starts)
    assert block_index_at(starts[7] + 512, p) == 7


def test_f7_rms_conventions():
    x = sine(997, FS, 1.0)
    assert rms_dbfs(x, "aes17") == pytest.approx(-6.02, abs=0.01)
    assert rms_dbfs(x, "peak") == pytest.approx(-9.03, abs=0.01)
    t, lv = rms_track(x, FS, block_len=4800)          # 0.1 s blocks
    assert np.allclose(lv, -6.02, atol=0.02)
    assert t[0] == pytest.approx(0.05)
    _, lp = rms_track(x, FS, block_len=4800, convention="peak")
    assert np.allclose(lv - lp, 10 * np.log10(2), atol=1e-9)
    with pytest.raises(ValueError):
        rms_track(x, FS, 4800, convention="other")


def test_spectrogram_blocks_subset_matches_full():
    from audioanalyzer.dsp.spectrogram import spectrogram_blocks
    p = StftParams(block_len=256, overlap=0.5)
    x = np.random.default_rng(5).normal(0, 0.1, 5000)
    _, t_all, l_all = spectrogram(x, FS, p)
    idx = np.array([0, 3, 7, 10_000])           # the last one does not exist and is dropped
    _, t, lv = spectrogram_blocks(x, FS, p, idx)
    assert np.allclose(t, t_all[[0, 3, 7]]) and np.allclose(lv, l_all[[0, 3, 7]])


def test_log_frequency_grid_keeps_values_at_bins():
    from audioanalyzer.dsp.spectrogram import to_log_frequency
    f = np.arange(0, 513) * 46.875                     # fs = 48 kHz, N = 1024
    level = np.tile(np.linspace(-100, 0, 513), (3, 1))   # level rises linearly with the bin index
    grid, lv = to_log_frequency(level, f, 20.0, 400)
    assert grid[0] == pytest.approx(46.875) and grid[-1] == pytest.approx(f[-1])
    assert np.allclose(np.diff(np.log(grid)), np.log(grid[1] / grid[0]))   # equal steps on a log axis
    assert np.allclose(lv[0], np.interp(grid, f, level[0]))


def test_level_statistics_of_a_sine():
    from audioanalyzer.dsp.level import level_statistics
    x = sine(1000, FS, 1.0)                      # peak 0.5, 48 samples per period
    t, st = level_statistics(x, FS, 4800)        # 0.1 s blocks = 100 periods
    assert len(t) == 10
    assert np.allclose(st["max"], 20 * np.log10(0.5), atol=0.01)
    # |sin| over a period: P(|sin| < s) = 2/pi * arcsin(s)  ->  percentile p at s = sin(p * pi/2)
    for key, p in (("p50", 0.5), ("p25", 0.25), ("p75", 0.75)):
        assert np.allclose(st[key], 20 * np.log10(0.5 * np.sin(p * np.pi / 2)), atol=0.15), key
    assert np.all(st["min"] < -100)                # the sine passes through zero (sample exactly 0)
    order = [st[k] for k in ("max", "p99", "p95", "p75", "p50", "p25", "p5", "p1", "min")]
    assert all(np.all(a >= b) for a, b in zip(order, order[1:]))


def test_level_statistics_chunking_gives_same_result():
    from audioanalyzer.dsp.level import level_statistics
    x = np.random.default_rng(6).normal(0, 0.1, 100_000)
    _, a = level_statistics(x, FS, 1000)
    _, b = level_statistics(x, FS, 1000, chunk_samples=3000)
    assert all(np.allclose(a[k], b[k]) for k in a)


def test_welch_mean_equals_scipy_and_sine_level():
    from audioanalyzer.dsp.spectrogram import welch_statistics
    p = StftParams(block_len=1536, window="hann", overlap=0.5)
    rng = np.random.default_rng(7)
    x = sine(1000, FS, 2.0) + 0.01 * rng.normal(size=2 * FS)
    f, nb, st = welch_statistics(x, FS, p, start=4800, stop=4800 + FS)
    assert nb == n_blocks_total(FS, p)
    fw, pxx = signal.welch(x[4800:4800 + FS], FS, window="hann", nperseg=1536, noverlap=768, detrend=False,
                           scaling="spectrum")
    # scipy: power of the sine = A^2/2; here sine referenced: 20 lg A -> +3.01 dB (DC and Nyquist excluded)
    assert np.allclose(st["mean"][1:-1], 10 * np.log10(2 * pxx[1:-1]), atol=1e-9)
    i = int(np.argmin(np.abs(f - 1000)))
    assert st["mean"][i] == pytest.approx(DB_SINE_M6, abs=0.01)
    for k in ("max", "p99", "p95", "p75", "p50", "p25", "p5", "p1", "min"):     # a steady sine: all statistics equal
        assert st[k][i] == pytest.approx(DB_SINE_M6, abs=0.05), k
    order = [st[k] for k in ("max", "p99", "p95", "p75", "p50", "p25", "p5", "p1", "min")]
    assert all(np.all(a >= b - 1e-9) for a, b in zip(order, order[1:]))


def test_welch_percentiles_use_a_subset_for_many_blocks_and_chunks_agree():
    from audioanalyzer.dsp.spectrogram import welch_statistics
    p = StftParams(block_len=256, overlap=0.5)
    x = np.random.default_rng(8).normal(0, 0.1, 200_000)
    _, nb, a = welch_statistics(x, FS, p)
    _, _, b = welch_statistics(x, FS, p, chunk_blocks=37)
    assert nb > 1000 and all(np.allclose(a[k], b[k]) for k in a)
    _, _, c = welch_statistics(x, FS, p, max_stat_blocks=400)
    assert np.allclose(c["mean"], a["mean"]) and np.allclose(c["max"], a["max"])
    assert np.max(np.abs(c["p50"] - a["p50"])) < 1.5            # estimate from 400 of 1561 blocks
    assert welch_statistics(x[:100], FS, p)[1] == 0


def test_level_statistics_p95():
    from audioanalyzer.dsp.level import level_statistics
    x = sine(1000, FS, 1.0)
    _, st = level_statistics(x, FS, 4800)
    assert np.allclose(st["p95"], 20 * np.log10(0.5 * np.sin(0.95 * np.pi / 2)), atol=0.1)
    assert np.all(st["p99"] >= st["p95"]) and np.all(st["p95"] >= st["p75"])


def test_rms_track_fast_path_equals_running_sum():
    x = np.random.default_rng(9).normal(0, 0.2, 100_000).astype(np.float32)
    t1, a = rms_track(x, FS, 1000)                 # side by side: fast path
    t2, b = rms_track(x, FS, 1000, hop=999)        # overlapping path, then compare the common blocks
    ref = 10 * np.log10(2 * np.mean(x[:1000].astype(np.float64) ** 2))
    assert a[0] == pytest.approx(ref, abs=1e-9) and b[0] == pytest.approx(ref, abs=1e-6)
    assert len(t1) == 100


def test_auto_level_range_fits_maximum_and_noise_floor():
    from audioanalyzer.dsp.spectrogram import auto_level_range
    rng = np.random.default_rng(1)
    level = rng.normal(-130, 3, (200, 300))       # noise floor near -130 dB
    level[50, :] = -12.3                          # one tone
    level[0, 0] = -np.inf                         # empty bin: ignored
    lo, hi = auto_level_range(level)
    assert hi == -10                              # maximum rounded up to 5 dB
    assert -145 <= lo <= -130 and lo % 5 == 0     # 5 % percentile of the floor, rounded down
    assert auto_level_range(np.full((4, 4), -50.0)) == (-70.0, -50.0)   # minimum span 20 dB
    with pytest.raises(ValueError):
        auto_level_range(np.full(3, np.nan))
