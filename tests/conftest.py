import numpy as np
import pytest
import soundfile as sf


def sine(f0, fs, seconds, peak=0.5, channels=1, phase=0.0):
    k = np.arange(int(round(seconds * fs)))
    x = peak * np.sin(2 * np.pi * f0 * k / fs + phase)
    return np.repeat(x[:, None], channels, axis=1) if channels > 1 else x


@pytest.fixture
def write(tmp_path):
    """write(name, data, fs, subtype=None) -> path of a test file in a temporary folder."""
    def _write(name, data, fs, subtype=None):
        path = tmp_path / name
        sf.write(str(path), data, fs, subtype=subtype)
        return path
    return _write


import os  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path, monkeypatch):
    """Keep QSettings of the tests away from the user's settings."""
    from PySide6.QtCore import QCoreApplication, QSettings
    # INI files in a fresh folder per test. The native format would be the registry (Windows) or a plist (macOS),
    # which setPath() cannot redirect: settings would leak from one test into the next.
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    QCoreApplication.setOrganizationName("AudioAnalyzerTests")
    QCoreApplication.setApplicationName("AudioAnalyzerTests")
