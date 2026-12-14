"""F1: loading WAV (16/24/32 bit, float), FLAC, OGG, MP3; mono and stereo; limits of version 1.0."""
import numpy as np
import pytest

from audioanalyzer.audio_io import AudioLoadError, LoadErrorKind, load
from conftest import sine

FS = 48000


@pytest.mark.parametrize("name, subtype, tol", [
    ("pcm16.wav", "PCM_16", 2 ** -15),
    ("pcm24.wav", "PCM_24", 2 ** -23),
    ("pcm32.wav", "PCM_32", 1e-7),
    ("float.wav", "FLOAT", 1e-7),
    ("pcm16.flac", "PCM_16", 2 ** -15),
    ("pcm24.flac", "PCM_24", 2 ** -23),
])
@pytest.mark.parametrize("channels", [1, 2])
def test_lossless_formats(write, name, subtype, tol, channels):
    x = sine(1000, FS, 0.5, channels=channels)
    a = load(write(name, x, FS, subtype))
    assert a.fs == FS and a.n_channels == channels and a.n_samples == len(x)
    assert a.data.dtype == np.float32 and a.loader == "soundfile" and a.subtype == subtype
    assert np.max(np.abs(a.data - x.reshape(len(x), -1))) <= tol


@pytest.mark.parametrize("name", ["test.ogg", "test.mp3"])
def test_lossy_formats(write, name):
    x = sine(1000, FS, 1.0, channels=2)
    a = load(write(name, x, FS))
    assert a.fs == FS and a.n_channels == 2
    assert a.format in ("OGG", "MP3")
    # same length as the original and no offset (libsndfile compensates the encoder delay)
    assert abs(a.n_samples - len(x)) <= 1
    c = np.correlate(a.data[2000:6000, 0], x[2000:6000, 0], "full")
    assert abs(int(np.argmax(c)) - (4000 - 1)) <= 1
    assert a.duration == pytest.approx(1.0, abs=1e-3)


def test_too_many_channels(write):
    with pytest.raises(AudioLoadError) as e:
        load(write("three.wav", np.zeros((100, 3)), FS))
    assert e.value.kind is LoadErrorKind.TOO_MANY_CHANNELS and e.value.details["channels"] == 3


def test_too_long(write):
    path = write("long.wav", np.zeros(601 * 100), 100)     # 601 s at 100 Hz: small file, too long
    with pytest.raises(AudioLoadError) as e:
        load(path)
    assert e.value.kind is LoadErrorKind.TOO_LONG
    assert load(path, max_duration=700).duration == pytest.approx(601)


def test_unreadable(tmp_path):
    p = tmp_path / "noaudio.wav"
    p.write_text("this is not audio")
    with pytest.raises(AudioLoadError) as e:
        load(p)
    assert e.value.kind is LoadErrorKind.UNREADABLE
    with pytest.raises(AudioLoadError):
        load(tmp_path / "missing.wav")
