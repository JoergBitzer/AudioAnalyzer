"""Loading audio files.

All files are read through :func:`load`. Version 1.0 has one loader (``soundfile``/libsndfile: WAV, FLAC,
OGG, MP3); a second loader based on ffmpeg can be added later without changing the callers.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np
import soundfile as sf

MAX_DURATION_S = 600.0   # version 1.0: at most 10 minutes
MAX_CHANNELS = 2         # version 1.0: mono or stereo


class LoadErrorKind(Enum):
    UNREADABLE = "unreadable"
    EMPTY = "empty"
    TOO_LONG = "too_long"
    TOO_MANY_CHANNELS = "too_many_channels"


class AudioLoadError(Exception):
    """Raised when a file cannot be loaded. ``kind`` and ``details`` let the GUI show a translated message."""

    def __init__(self, kind: LoadErrorKind, path: Path, **details):
        self.kind = kind
        self.path = path
        self.details = details
        super().__init__(f"{kind.value}: {path} {details}")


@dataclass(frozen=True)
class Audio:
    """A loaded file. ``data`` has the shape (samples, channels) and the type float32, full scale = ±1."""

    data: np.ndarray
    fs: int
    path: Path
    format: str
    subtype: str
    loader: str

    @property
    def n_samples(self) -> int:
        return self.data.shape[0]

    @property
    def n_channels(self) -> int:
        return self.data.shape[1]

    @property
    def duration(self) -> float:
        return self.n_samples / self.fs


def load(path: str | Path, max_duration: float = MAX_DURATION_S, max_channels: int = MAX_CHANNELS) -> Audio:
    """Load an audio file as float32 with full scale ±1.

    Limits are checked before the samples are read, so an overlong file is rejected quickly.
    """
    path = Path(path)
    try:
        info = sf.info(str(path))
    except Exception as exc:  # libsndfile reports unknown formats and broken files with various exceptions
        raise AudioLoadError(LoadErrorKind.UNREADABLE, path, reason=str(exc)) from exc
    if info.channels > max_channels:
        raise AudioLoadError(LoadErrorKind.TOO_MANY_CHANNELS, path, channels=info.channels, limit=max_channels)
    if info.frames > 0 and info.frames / info.samplerate > max_duration:
        raise AudioLoadError(LoadErrorKind.TOO_LONG, path, duration=info.frames / info.samplerate,
                             limit=max_duration)
    try:
        data, fs = sf.read(str(path), dtype="float32", always_2d=True)
    except Exception as exc:
        raise AudioLoadError(LoadErrorKind.UNREADABLE, path, reason=str(exc)) from exc
    if data.shape[0] == 0:
        raise AudioLoadError(LoadErrorKind.EMPTY, path)
    if data.shape[0] / fs > max_duration:   # MP3 files may report no frame count in advance
        raise AudioLoadError(LoadErrorKind.TOO_LONG, path, duration=data.shape[0] / fs, limit=max_duration)
    return Audio(data=np.ascontiguousarray(data), fs=int(fs), path=path, format=info.format,
                 subtype=info.subtype, loader="soundfile")
