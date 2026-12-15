"""Translations (Qt Linguist files).

All visible texts are written in English in the code and translated at run time. A translation is a file
``translations/audioanalyzer_<lang>.ts`` (XML, edit with Qt Linguist or a text editor); ``tools/update_translations.py``
collects new texts (``pyside6-lupdate``) and compiles the ``.qm`` files (``pyside6-lrelease``).
A new language needs only a new ``.ts`` file - no code changes.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QSettings, QTranslator

TRANSLATIONS = Path(__file__).resolve().parent / "translations"
SOURCE_LANGUAGE = "en"
_installed: list[QTranslator] = []


def available_languages() -> list[str]:
    """Language codes with a compiled translation, plus the source language English."""
    langs = {SOURCE_LANGUAGE}
    langs.update(p.stem.split("_", 1)[1] for p in TRANSLATIONS.glob("audioanalyzer_*.qm"))
    return sorted(langs)


def language_name(code: str) -> str:
    """Name of a language in that language (e.g. 'Deutsch')."""
    name = QLocale(code).nativeLanguageName()
    return name[:1].upper() + name[1:] if name else code


def preferred_language() -> str:
    """Saved choice, else the system language if available, else English."""
    saved = QSettings().value("language", "", str)
    if saved in available_languages():
        return saved
    system = QLocale.system().name().split("_")[0]
    return system if system in available_languages() else SOURCE_LANGUAGE


def install(app: QCoreApplication, language: str | None = None) -> str:
    """Install the translator for ``language`` (or the preferred one), plus Qt's own translation of standard
    texts (dialog buttons such as Close/Cancel, file dialogs) if Qt ships one. Returns the active language code."""
    language = language or preferred_language()
    while _installed:
        app.removeTranslator(_installed.pop())
    if language != SOURCE_LANGUAGE:
        tr = QTranslator(app)
        if tr.load(str(TRANSLATIONS / f"audioanalyzer_{language}.qm")):
            app.installTranslator(tr)
            _installed.append(tr)
            qt = QTranslator(app)
            if qt.load(f"qtbase_{language}", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
                app.installTranslator(qt)
                _installed.append(qt)
        else:
            language = SOURCE_LANGUAGE
    QLocale.setDefault(QLocale(language))
    return language


def save_language(language: str):
    QSettings().setValue("language", language)
