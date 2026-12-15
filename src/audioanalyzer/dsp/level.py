"""Levels in dBFS.

Two conventions exist for the RMS level of a digital signal:

* ``"aes17"`` (default): the RMS value is multiplied by sqrt(2), so that a full-scale sine reads 0 dBFS
  (AES17). A sine with peak value 0.5 reads -6.02 dBFS.
* ``"peak"``: the RMS value is referenced to the peak value 1. A sine with peak value 0.5 reads -9.03 dB.

The difference is always 3.01 dB. The GUI shows which convention is used.
"""
from __future__ import annotations

import numpy as np

FLOOR_DB = -200.0
CONVENTIONS = ("aes17", "peak")


def _db(power: np.ndarray | float) -> np.ndarray:
    return 10.0 * np.log10(np.maximum(power, 10 ** (FLOOR_DB / 10)))


def rms_dbfs(x: np.ndarray, convention: str = "aes17") -> float:
    """RMS level of a whole signal (mono, or the mean power of all channels)."""
    if convention not in CONVENTIONS:
        raise ValueError(f"unknown convention {convention!r}")
    x = np.asarray(x).ravel()
    p = float(np.einsum("i,i->", x, x, dtype=np.float64)) / max(len(x), 1)   # no float64 copy
    return float(_db(2.0 * p if convention == "aes17" else p))


def peak_dbfs(x: np.ndarray) -> float:
    return float(20.0 * np.log10(max(float(np.max(np.abs(x))), 10 ** (FLOOR_DB / 20))))


def rms_track(x: np.ndarray, fs: float, block_len: int, hop: int | None = None, convention: str = "aes17"):
    """RMS level per block (framing as in :mod:`audioanalyzer.dsp.spectrogram`, rectangular window).

    Returns (block centre times in s, level in dBFS).
    """
    if convention not in CONVENTIONS:
        raise ValueError(f"unknown convention {convention!r}")
    hop = block_len if hop is None else hop
    x = np.asarray(x)
    if len(x) < block_len:
        return np.zeros(0), np.zeros(0)
    starts = np.arange(0, len(x) - block_len + 1, hop)
    if hop == block_len:                                # blocks side by side: sum of squares per row (fast)
        b = x[:len(starts) * block_len].reshape(-1, block_len)
        p = np.einsum("ij,ij->i", b, b, dtype=np.float64) / block_len
    else:                                               # overlapping blocks: running sum, O(n)
        x = x.astype(np.float64)
        c = np.concatenate(([0.0], np.cumsum(x * x)))
        p = np.maximum((c[starts + block_len] - c[starts]) / block_len, 0.0)   # rounding in the running sum
    t = (starts + block_len / 2) / fs
    return t, _db(2.0 * p if convention == "aes17" else p)


# Statistics of the instantaneous magnitude |x(k)| per block, as levels 20*lg|x| in dBFS. A full-scale sine has
# a maximum of 0 dBFS, matching the AES17 RMS level. Percentile p: p % of the samples in the block are smaller.
STAT_KEYS = ("max", "p99", "p95", "p75", "p50", "p25", "p5", "p1", "min")
STAT_PERCENT = {"p99": 99.0, "p95": 95.0, "p75": 75.0, "p50": 50.0, "p25": 25.0, "p5": 5.0, "p1": 1.0}


def level_statistics(x: np.ndarray, fs: float, block_len: int, hop: int | None = None,
                     keys=STAT_KEYS, chunk_samples: int = 4_000_000):
    """Maximum, percentiles and minimum of |x| per block in dBFS (framing as in :func:`rms_track`).

    Returns (block centre times in s, {key: level in dBFS}); a magnitude of 0 gives ``FLOOR_DB``.
    Works in chunks, so that long files need little extra memory.
    """
    hop = block_len if hop is None else hop
    x = np.asarray(x, dtype=np.float32)
    if len(x) < block_len:
        return np.zeros(0), {k: np.zeros(0) for k in keys}
    starts = np.arange(0, len(x) - block_len + 1, hop)
    view = np.lib.stride_tricks.sliding_window_view(x, block_len)
    qkeys = [k for k in keys if k in STAT_PERCENT]
    qs = np.array([STAT_PERCENT[k] for k in qkeys]) / 100.0
    out = {k: np.empty(len(starts)) for k in keys}
    per_chunk = max(1, chunk_samples // block_len)
    for i in range(0, len(starts), per_chunk):
        a = np.abs(view[starts[i:i + per_chunk]])
        sl = slice(i, i + len(a))
        if "max" in out:
            out["max"][sl] = a.max(axis=1)
        if "min" in out:
            out["min"][sl] = a.min(axis=1)
        if qkeys:
            q = np.quantile(a, qs, axis=1)
            for k, row in zip(qkeys, q):
                out[k][sl] = row
    floor = 10 ** (FLOOR_DB / 20)
    t = (starts + block_len / 2) / fs
    return t, {k: 20.0 * np.log10(np.maximum(v, floor)) for k, v in out.items()}
