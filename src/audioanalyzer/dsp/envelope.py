"""Min/max envelope for drawing long waveforms quickly.

For every screen pixel the waveform is drawn as a vertical line from the minimum to the maximum of the
samples that fall into this pixel. :class:`EnvelopePyramid` precomputes min/max over blocks of 2^k samples,
so that a view of any length is answered from a level with roughly the right resolution.
"""
from __future__ import annotations

import numpy as np


def minmax(x: np.ndarray, n_bins: int) -> tuple[np.ndarray, np.ndarray]:
    """Minimum and maximum of ``x`` in ``n_bins`` (almost) equal parts. Exact, but reads every sample."""
    x = np.asarray(x)
    if len(x) == 0 or n_bins <= 0:
        return np.zeros(0, x.dtype), np.zeros(0, x.dtype)
    n_bins = min(n_bins, len(x))
    edges = np.linspace(0, len(x), n_bins + 1).astype(np.int64)
    return np.minimum.reduceat(x, edges[:-1]), np.maximum.reduceat(x, edges[:-1])


class EnvelopePyramid:
    """Min/max of a mono signal over blocks of ``base * 2^k`` samples, k = 0, 1, 2, ..."""

    def __init__(self, x: np.ndarray, base: int = 64):
        self.x = np.asarray(x)
        self.base = base
        self.levels: list[tuple[np.ndarray, np.ndarray]] = []
        n = len(self.x) // base * base
        if n == 0:
            return
        blocks = self.x[:n].reshape(-1, base)
        lo, hi = blocks.min(axis=1), blocks.max(axis=1)
        rest = self.x[n:]
        if len(rest):
            lo, hi = np.append(lo, rest.min()), np.append(hi, rest.max())
        self.levels.append((lo, hi))
        while len(lo) > 1:
            m = len(lo) // 2 * 2
            lo2, hi2 = np.minimum(lo[0:m:2], lo[1:m:2]), np.maximum(hi[0:m:2], hi[1:m:2])
            if len(lo) % 2:
                lo2, hi2 = np.append(lo2, lo[-1]), np.append(hi2, hi[-1])
            lo, hi = lo2, hi2
            self.levels.append((lo, hi))

    def query(self, start: int, stop: int, n_bins: int) -> tuple[np.ndarray, np.ndarray]:
        """Min/max of ``x[start:stop]`` in ``n_bins`` parts.

        Uses the coarsest precomputed level whose block size is at most the samples per bin; the result may
        extend by up to one block at the edges (invisible at screen resolution).
        """
        start, stop = max(0, start), min(len(self.x), stop)
        if stop <= start or n_bins <= 0:
            return np.zeros(0), np.zeros(0)
        per_bin = (stop - start) / n_bins
        if per_bin < 2 * self.base or not self.levels:
            return minmax(self.x[start:stop], n_bins)
        k = min(int(np.floor(np.log2(per_bin / self.base))), len(self.levels) - 1)
        size = self.base * 2 ** k
        lo, hi = self.levels[k]
        i0, i1 = start // size, -(-stop // size)
        return minmax_pairs(lo[i0:i1], hi[i0:i1], n_bins)


def minmax_pairs(lo: np.ndarray, hi: np.ndarray, n_bins: int) -> tuple[np.ndarray, np.ndarray]:
    n_bins = min(n_bins, len(lo))
    if n_bins <= 0:
        return np.zeros(0), np.zeros(0)
    edges = np.linspace(0, len(lo), n_bins + 1).astype(np.int64)
    return np.minimum.reduceat(lo, edges[:-1]), np.maximum.reduceat(hi, edges[:-1])
