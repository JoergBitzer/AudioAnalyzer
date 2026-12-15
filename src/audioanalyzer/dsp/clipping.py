"""Clipping and gaps (digital silence) in a signal.

* **Clipping:** at least ``min_run`` consecutive samples with ``|x| >= threshold``. A single sample at full scale
  can be a legal peak; a run of equal full-scale samples is the flat top of a clipped wave.
* **Gap:** at least ``min_duration`` seconds in which ``|x| <= tolerance`` (with tolerance 0: exactly zero). Real
  recordings always contain some noise; a long run of exact zeros is a dropout, a cut, or an edited-in silence.

Both return the runs as start indices and lengths (in samples), so the caller can count events, measure the longest
one, or turn them into a fraction per block for a display (:func:`fraction_per_block`).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Runs:
    """Runs of samples: ``starts[i]`` is the first sample of run i, ``lengths[i]`` its number of samples."""
    starts: np.ndarray
    lengths: np.ndarray

    def __len__(self) -> int:
        return len(self.starts)

    @property
    def total(self) -> int:
        """Number of samples in all runs together."""
        return int(self.lengths.sum())


def find_runs(mask: np.ndarray, min_length: int = 1) -> Runs:
    """Runs of ``True`` in a boolean array that are at least ``min_length`` samples long."""
    m = np.asarray(mask, dtype=bool).ravel()
    edges = np.diff(np.concatenate(([0], m.view(np.int8), [0])))   # +1: a run starts, -1: a run has ended
    starts = np.flatnonzero(edges == 1)
    lengths = np.flatnonzero(edges == -1) - starts
    keep = lengths >= max(1, int(min_length))
    return Runs(starts[keep], lengths[keep])


def detect_clipping(x: np.ndarray, threshold: float = 0.999, min_run: int = 2) -> Runs:
    """Runs of at least ``min_run`` samples with ``|x| >= threshold`` (``x`` normalised to full scale ±1)."""
    return find_runs(np.abs(x) >= threshold, min_run)


def detect_gaps(x: np.ndarray, fs: float, min_duration: float = 0.002, tolerance: float = 0.0) -> Runs:
    """Runs of at least ``min_duration`` seconds with ``|x| <= tolerance``."""
    return find_runs(np.abs(x) <= tolerance, int(np.ceil(min_duration * fs)))


def fraction_per_block(runs: Runs, n_samples: int, block_len: int) -> tuple[np.ndarray, np.ndarray]:
    """Share of samples (0 … 1) per block of ``block_len`` samples that lie in one of the runs.

    Returns the block centres (in samples) and the shares; the last block may be shorter."""
    d = np.zeros(n_samples + 1, dtype=np.int32)     # +1 where a run starts, -1 after it ends: no Python loop
    np.add.at(d, runs.starts, 1)
    np.add.at(d, runs.starts + runs.lengths, -1)
    mask = np.cumsum(d[:-1]) > 0
    starts = np.arange(0, n_samples, block_len)
    counts = np.add.reduceat(mask, starts) if n_samples else np.zeros(0)
    sizes = np.minimum(starts + block_len, n_samples) - starts
    return starts + sizes / 2, counts / sizes
