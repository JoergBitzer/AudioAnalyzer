"""Screenshots for docs/anleitung.md, made offscreen (no window appears, the user's settings are not touched).

    QT_QPA_PLATFORM=offscreen .venv/bin/python tools/make_guide_screenshots.py

Writes docs/bilder/anleitung_*.png and docs/bilder/beispiel_klang.wav (the example file shown in the pictures).
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import soundfile as sf
from PySide6.QtCore import QCoreApplication, QPointF, QSettings, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "bilder"
FS = 48000


def example_signal() -> np.ndarray:
    """6 s stereo: three notes with harmonics (A3, C#4, E4), a chord, a chirp and quiet noise."""
    rng = np.random.default_rng(3)
    n = 6 * FS
    t = np.arange(n) / FS
    x = np.zeros(n)

    def note(f0, start, dur, amp):
        k = (t >= start) & (t < start + dur)
        tt = t[k] - start
        env = np.minimum(tt / 0.01, 1) * np.exp(-tt / (0.45 * dur))
        x[k] += amp * env * sum(np.sin(2 * np.pi * h * f0 * tt) / h ** 1.3 for h in range(1, 9))

    note(220.0, 0.2, 0.9, 0.35)
    note(277.18, 1.2, 0.9, 0.35)
    note(329.63, 2.2, 0.9, 0.35)
    for f in (220.0, 277.18, 329.63):
        note(f, 3.2, 1.2, 0.2)
    k = (t >= 4.6) & (t < 5.8)
    tt = t[k] - 4.6
    x[k] += 0.25 * np.sin(2 * np.pi * (100 * tt + 0.5 * (8000 - 100) / 1.2 * tt ** 2)) * np.minimum(tt / 0.02, 1)
    x += 10 ** (-66 / 20) * rng.standard_normal(n)
    left = x
    right = 0.8 * np.roll(x, 24) + 10 ** (-66 / 20) * rng.standard_normal(n)
    return np.column_stack([left, right]).astype(np.float32)


# Numbered marks on the first screenshot (window 1500 x 1000); the numbers are explained in docs/anleitung.md.
MARKS = [(1, 215, 11), (2, 1060, 42), (3, 420, 75), (4, 1225, 135), (5, 975, 241), (6, 760, 380), (7, 1248, 520),
         (8, 1440, 470), (9, 222, 577), (10, 94, 773), (11, 1440, 795), (12, 214, 969), (13, 330, 989)]


def numbered(pixmap):
    img = pixmap.toImage()
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = QFont()
    font.setPixelSize(15)
    font.setBold(True)
    p.setFont(font)
    for n, x, y in MARKS:
        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(QBrush(QColor("#d62728")))
        p.drawEllipse(QPointF(x, y), 13, 13)
        p.drawText(int(x - 13), int(y - 13), 26, 26, Qt.AlignmentFlag.AlignCenter, str(n))
    p.end()
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    wav = OUT / "beispiel_klang.wav"
    sf.write(str(wav), example_signal(), FS, subtype="PCM_16")

    settings_dir = tempfile.mkdtemp(prefix="aa_guide_")
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, settings_dir)
    app = QApplication(sys.argv)
    QCoreApplication.setOrganizationName("AudioAnalyzerGuide")
    QCoreApplication.setApplicationName("AudioAnalyzerGuide")

    sys.path.insert(0, str(ROOT / "src"))
    from audioanalyzer.gui.main_window import MainWindow

    w = MainWindow()
    w.set_language("de")
    w.resize(1500, 1000)
    w.show()
    assert w.open_file(wav)

    def settle():
        for _ in range(60):
            app.processEvents()
            QApplication.instance().thread().msleep(20)

    settle()
    st = w.state
    st.set_block_at(1.5)
    st.set_region((int(1.2 * FS), int(2.1 * FS)))
    st.set_cursor(int(1.2 * FS))
    settle()
    numbered(w.grab()).save(str(OUT / "anleitung_fenster.png"))

    # second picture: log. frequency axis 50 Hz ... 10 kHz, Welch spectrum of the region, colours fitted with Auto
    spec = w.rows["spectrogram"]
    spec.set_log_frequency(True)
    spec.set_frequency_range(50, 10000)
    spec.set_side_mode("region")
    settle()
    spec.auto_levels()
    settle()
    spec.grab().save(str(OUT / "anleitung_spektrogramm.png"))
    w.rows["rms"].grab().save(str(OUT / "anleitung_rms.png"))
    w.close()
    print("written:", *sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
