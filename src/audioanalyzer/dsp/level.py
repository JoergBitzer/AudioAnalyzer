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
    p = float(np.mean(np.asarray(x, dtype=np.float64) ** 2))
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
    x = np.asarray(x, dtype=np.float64)
    if len(x) < block_len:
        return np.zeros(0), np.zeros(0)
    c = np.concatenate(([0.0], np.cumsum(x * x)))      # running sum: O(n) for any block length
    starts = np.arange(0, len(x) - block_len + 1, hop)
    p = (c[starts + block_len] - c[starts]) / block_len
    p = np.maximum(p, 0.0)                              # rounding in the cumulative sum
    t = (starts + block_len / 2) / fs
    return t, _db(2.0 * p if convention == "aes17" else p)
