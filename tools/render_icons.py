"""Render the program icon (src/audioanalyzer/resources/audioanalyzer.svg) for the packages:
packaging/audioanalyzer.png (256 px), packaging/audioanalyzer.ico (Windows), packaging/audioanalyzer.icns (macOS)."""
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "src" / "audioanalyzer" / "resources" / "audioanalyzer.svg"


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    QSvgRenderer(str(SVG)).render(p)
    p.end()
    return img


def main():
    app = QGuiApplication(sys.argv[:1])  # noqa: F841 (needed for QImage writers)
    out = ROOT / "packaging"
    ok = render(256).save(str(out / "audioanalyzer.png"))
    ok &= render(256).save(str(out / "audioanalyzer.ico"))
    ok &= render(1024).save(str(out / "audioanalyzer.icns"))
    print("icons written" if ok else "some icons could not be written (image format plugin missing?)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
