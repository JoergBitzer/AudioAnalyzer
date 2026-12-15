"""Short-time spectra.

Framing (used everywhere, so that the spectrogram, the block spectrum and the "selected block" track agree):
block ``l`` covers the samples ``l*hop ... l*hop + N - 1``; its time stamp is the block centre
``(l*hop + N/2) / fs``. This is the framing of ``scipy.signal.stft(..., boundary=None, padded=False)``.

Level convention: amplitude spectrum in dBFS, referenced like a sine (AES17): a sine with peak value A shows
a line of ``20*lg(A)`` dB (with a window and a frequency on a bin). A full-scale sine is 0 dBFS.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal

FLOOR_DB = -200.0


@dataclass(frozen=True)
class StftParams:
    block_len: int = 2048        # N
    window: str = "hann"
    overlap: float = 0.75        # fraction of N

    @property
    def hop(self) -> int:
        return max(1, int(round(self.block_len * (1.0 - self.overlap))))


def window(name: str, n: int) -> np.ndarray:
    """Periodic window (as used for spectral analysis)."""
    return signal.get_window(name, n, fftbins=True).astype(np.float64)


def block_starts(n_samples: int, params: StftParams, first: int = 0, last: int | None = None) -> np.ndarray:
    """Start samples of all complete blocks whose index lies in [first, last)."""
    n_blocks = n_blocks_total(n_samples, params)
    last = n_blocks if last is None else min(last, n_blocks)
    return np.arange(max(first, 0), max(last, 0)) * params.hop


def n_blocks_total(n_samples: int, params: StftParams) -> int:
    if n_samples < params.block_len:
        return 0
    return (n_samples - params.block_len) // params.hop + 1


def block_index_at(sample: int, params: StftParams) -> int:
    """Index of the block whose centre is closest to ``sample``."""
    return max(0, int(round((sample - params.block_len / 2) / params.hop)))


def _to_dbfs(spec: np.ndarray, n_fft: int) -> np.ndarray:
    """One-sided amplitude spectrum (already divided by sum(window)) -> dBFS, sine referenced."""
    mag = np.abs(spec)
    mag[..., 1:] *= 2.0                       # one-sided: the negative frequencies carry the other half
    if n_fft % 2 == 0:
        mag[..., -1] /= 2.0                   # the Nyquist bin exists only once
    return 20.0 * np.log10(np.maximum(mag, 10 ** (FLOOR_DB / 20)))


def stft_complex(x: np.ndarray, params: StftParams, first_block: int = 0, last_block: int | None = None):
    """Complex STFT of a mono signal, scaled like ``scipy.signal.stft(scaling='spectrum')``.

    Returns (block start samples, X) with X of shape (blocks, N/2 + 1).
    """
    x = np.asarray(x)       # no full float64 copy: each frame is converted when it is windowed
    n = params.block_len
    starts = block_starts(len(x), params, first_block, last_block)
    if len(starts) == 0:
        return starts, np.zeros((0, n // 2 + 1), dtype=np.complex128)
    w = window(params.window, n)
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[starts]
    return starts, np.fft.rfft(frames * w, axis=-1) / np.sum(w)


def spectrogram(x: np.ndarray, fs: float, params: StftParams, first_block: int = 0,
                last_block: int | None = None):
    """Spectrogram of a mono signal in dBFS.

    Returns (f in Hz, block centre times in s, level in dBFS with shape (blocks, frequencies)).
    """
    starts, spec = stft_complex(x, params, first_block, last_block)
    f = np.fft.rfftfreq(params.block_len, 1.0 / fs)
    t = (starts + params.block_len / 2) / fs
    return f, t, _to_dbfs(spec, params.block_len)


def block_spectrum(x: np.ndarray, fs: float, params: StftParams, block: int):
    """Level spectrum (dBFS) of one block. Returns (f in Hz, level in dBFS)."""
    f, _, level = spectrogram(x, fs, params, block, block + 1)
    if level.shape[0] == 0:
        raise IndexError(f"block {block} does not exist")
    return f, level[0]


def block_samples(x: np.ndarray, params: StftParams, block: int, windowed: bool = False) -> np.ndarray:
    """The samples of one block (optionally multiplied by the window), as used in the spectrogram."""
    start = block * params.hop
    seg = np.asarray(x[start:start + params.block_len], dtype=np.float64)
    if len(seg) < params.block_len:
        raise IndexError(f"block {block} does not exist")
    return seg * window(params.window, params.block_len) if windowed else seg


def spectrogram_blocks(x: np.ndarray, fs: float, params: StftParams, blocks: np.ndarray):
    """Spectrogram for selected block indices only (e.g. every m-th block for an overview display).

    Returns (f in Hz, block centre times in s, level in dBFS with shape (len(blocks), frequencies)).
    """
    x = np.asarray(x)       # no full float64 copy: each frame is converted when it is windowed
    n = params.block_len
    blocks = np.asarray(blocks, dtype=np.int64)
    blocks = blocks[(blocks >= 0) & (blocks < n_blocks_total(len(x), params))]
    starts = blocks * params.hop
    f = np.fft.rfftfreq(n, 1.0 / fs)
    if len(starts) == 0:
        return f, np.zeros(0), np.zeros((0, n // 2 + 1))
    w = window(params.window, n)
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[starts]
    spec = np.fft.rfft(frames * w, axis=-1) / np.sum(w)
    return f, (starts + n / 2) / fs, _to_dbfs(spec, n)


def to_log_frequency(level: np.ndarray, f: np.ndarray, f_low: float, n_rows: int = 768):
    """Resample spectra (blocks, frequencies) onto a logarithmic frequency grid for display.

    Linear interpolation between neighbouring bins; the grid runs from ``f_low`` to the last bin.
    Returns (grid in Hz, level with shape (blocks, n_rows)).
    """
    df = f[1] - f[0]
    grid = np.geomspace(max(f_low, df), f[-1], n_rows)
    pos = grid / df
    i0 = np.clip(np.floor(pos).astype(np.int64), 0, len(f) - 2)
    w = (pos - i0)[None, :]
    return grid, level[:, i0] * (1.0 - w) + level[:, i0 + 1] * w


SPEC_STAT_PERCENT = {"p99": 99.0, "p95": 95.0, "p75": 75.0, "p50": 50.0, "p25": 25.0, "p5": 5.0, "p1": 1.0}


def _amplitude_factors(n_fft: int) -> np.ndarray:
    c = np.full(n_fft // 2 + 1, 2.0)
    c[0] = 1.0
    if n_fft % 2 == 0:
        c[-1] = 1.0
    return c


def welch_statistics(x: np.ndarray, fs: float, params: StftParams, start: int = 0, stop: int | None = None,
                     max_stat_blocks: int = 4000, chunk_blocks: int = 1024):
    """Spectrum of a section: Welch average plus statistics over the blocks, per frequency.

    Same framing, window and level convention as :func:`spectrogram` (a sine with peak A on a bin reads
    20*lg(A) dBFS). ``"mean"`` is the Welch periodogram: the power averaged over all blocks of the section, in dB.
    ``"max"``, ``"min"`` and the percentiles ``"p99", "p95" ... "p1"`` describe how the level of each frequency is
    distributed over the blocks. Max, min and mean use every block; the percentiles use at most
    ``max_stat_blocks`` evenly spaced blocks (all blocks if there are fewer).

    Returns (f in Hz, number of blocks, {key: level in dBFS}). Without a complete block: (f, 0, {}).
    """
    seg = np.asarray(x[start:stop])    # no float64 copy of the section; frames become float64
    n = params.block_len
    f = np.fft.rfftfreq(n, 1.0 / fs)
    nb = n_blocks_total(len(seg), params)
    if nb == 0:
        return f, 0, {}
    w = window(params.window, n)
    scale = _amplitude_factors(n) / np.sum(w)
    view = np.lib.stride_tricks.sliding_window_view(seg, n)

    def power(blocks):
        return (np.abs(np.fft.rfft(view[blocks * params.hop] * w, axis=-1)) * scale) ** 2

    acc = np.zeros(len(f))
    pmax = np.zeros(len(f))
    pmin = np.full(len(f), np.inf)
    for i in range(0, nb, chunk_blocks):
        p = power(np.arange(i, min(i + chunk_blocks, nb)))
        acc += p.sum(axis=0)
        pmax = np.maximum(pmax, p.max(axis=0))
        pmin = np.minimum(pmin, p.min(axis=0))
    out = {"mean": acc / nb, "max": pmax, "min": pmin}
    idx = np.unique(np.linspace(0, nb - 1, min(nb, max_stat_blocks)).round().astype(np.int64))
    sample = np.concatenate([power(idx[i:i + chunk_blocks]) for i in range(0, len(idx), chunk_blocks)])
    keys = list(SPEC_STAT_PERCENT)
    q = np.quantile(sample, np.array([SPEC_STAT_PERCENT[k] for k in keys]) / 100.0, axis=0)
    out.update(dict(zip(keys, q)))
    floor = 10 ** (FLOOR_DB / 10)
    return f, nb, {k: 10.0 * np.log10(np.maximum(v, floor)) for k, v in out.items()}


def auto_level_range(level: np.ndarray, step: float = 5.0, low_percentile: float = 5.0,
                     min_span: float = 20.0) -> tuple[float, float]:
    """Colour range (dB) that fits the data: top = maximum, bottom = ``low_percentile`` of all values (so the noise
    floor is visible but a few empty bins do not stretch the range); both rounded outwards to ``step`` dB."""
    v = np.asarray(level, dtype=float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        raise ValueError("no finite levels")
    hi = np.ceil(v.max() / step) * step
    lo = np.floor(np.percentile(v, low_percentile) / step) * step
    lo = min(lo, hi - min_span)
    return float(lo), float(hi)
