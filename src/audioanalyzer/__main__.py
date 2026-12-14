"""Start: ``audioanalyzer [file]``."""
from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtWidgets import QApplication

    from . import i18n
    from .gui.main_window import MainWindow

    argv = sys.argv if argv is None else argv
    app = QApplication(argv)
    app.setOrganizationName("JadeHS")
    app.setApplicationName("AudioAnalyzer")
    language = i18n.install(app)
    win = MainWindow()
    win._language = language
    win.retranslate()
    win.show()
    files = [a for a in argv[1:] if not a.startswith("-")]
    if files:
        win.open_file(files[0])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
