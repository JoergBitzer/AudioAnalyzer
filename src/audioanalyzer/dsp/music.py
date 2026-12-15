"""Musical note names for frequencies (equal temperament).

Scientific pitch notation with a reference frequency for A4 (default 440 Hz): C4 is middle C, MIDI note 0 is C-1,
octaves below are C-2, C-3, ... Accidentals as usual in software: C, C#, D, Eb, E, F, F#, G, Ab, A, Bb, B.
"""
from __future__ import annotations

import math

NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")


def midi_number(f: float, a4: float = 440.0) -> float:
    """Fractional MIDI note number (A4 = 69)."""
    return 69.0 + 12.0 * math.log2(f / a4)


def note_name(f: float, a4: float = 440.0) -> tuple[str, float] | None:
    """Nearest note and the deviation in cents (-50 ... +50), e.g. (\"A4\", 0.0). None for f <= 0."""
    if not f > 0:
        return None
    m = midi_number(f, a4)
    n = int(round(m))
    cents = 100.0 * (m - n)
    octave = n // 12 - 1                       # floor division: correct for negative octaves too
    return f"{NAMES[n % 12]}{octave}", cents


def note_frequency(name_index: int, octave: int, a4: float = 440.0) -> float:
    """Frequency of a note given by its index in NAMES (C = 0) and octave."""
    n = (octave + 1) * 12 + name_index
    return a4 * 2.0 ** ((n - 69) / 12.0)
