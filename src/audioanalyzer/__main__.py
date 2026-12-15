"""Start: ``audioanalyzer [file]``.

``audioanalyzer --self-test [file]`` opens the window (and the file), waits briefly and exits with 0 if everything
loaded; it prints the version and what was loaded. Used to check a built package without a user.
"""
from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    from pathlib import Path

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from . import __version__, i18n
    from .gui.main_window import MainWindow

    argv = sys.argv if argv is None else argv
    app = QApplication(argv)
    app.setOrganizationName("JadeHS")
    app.setApplicationName("AudioAnalyzer")
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent / "resources" / "audioanalyzer.svg")))
    self_test = "--self-test" in argv
    language = i18n.install(app)
    win = MainWindow()
    win.quiet = self_test
    win._language = language
    win.retranslate()
    win.show()
    files = [a for a in argv[1:] if not a.startswith("-")]
    ok = True
    if files:
        ok = win.open_file(files[0])
    if self_test:
        def finish():
            a = win.state.audio
            try:                                     # the audio library must load (no sound is played)
                import sounddevice
                audio = sounddevice.get_portaudio_version()[1]
            except Exception as exc:                 # noqa: BLE001 - report any reason
                audio = f"PortAudio missing ({exc})"
            print(f"{audio}; ", end="")
            print(f"AudioAnalyzer {__version__} self-test: language {language}, "
                  + (f"loaded {a.path.name}, {a.fs} Hz, {a.n_channels} ch, {a.duration:.2f} s" if a else "no file"))
            app.exit(0 if ok else 1)
        QTimer.singleShot(1500, finish)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
