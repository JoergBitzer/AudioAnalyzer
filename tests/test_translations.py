"""Every translation list covers every text in the code, and every text is translated."""
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1] / "src" / "audioanalyzer"
TS = sorted((PKG / "i18n" / "translations").glob("audioanalyzer_*.ts"))


def messages(path):
    root = ET.parse(path).getroot()
    return {(c.findtext("name"), m.findtext("source")): m.find("translation")
            for c in root.findall("context") for m in c.findall("message")}


def test_there_is_a_german_list():
    assert any(p.name == "audioanalyzer_de.ts" for p in TS)


@pytest.mark.parametrize("ts", TS, ids=lambda p: p.name)
def test_all_texts_translated(ts):
    for key, tr in messages(ts).items():
        assert tr is not None and tr.get("type") not in ("unfinished", "obsolete", "vanished") and tr.text, key


@pytest.mark.parametrize("ts", TS, ids=lambda p: p.name)
def test_list_contains_all_texts_from_the_code(ts, tmp_path):
    fresh = tmp_path / "fresh.ts"
    import shutil
    import sysconfig
    lupdate = (shutil.which("pyside6-lupdate", path=sysconfig.get_path("scripts"))
               or shutil.which("pyside6-lupdate", path=str(Path(sys.executable).parent))
               or shutil.which("pyside6-lupdate"))
    assert lupdate, "pyside6-lupdate not found"
    sources = sorted(str(p) for p in PKG.rglob("*.py"))
    subprocess.run([str(lupdate), *sources, "-ts", str(fresh)], check=True, capture_output=True)
    missing = set(messages(fresh)) - set(messages(ts))
    assert not missing, f"run tools/update_translations.py and translate: {sorted(missing)}"


def test_no_literal_translation_inside_f_strings():
    """pyside6-lupdate does not see tr("...") inside an f-string; such texts would stay untranslated."""
    import re
    # a literal source text: .tr("...") or translate("context", "...") within the braces of an f-string
    pattern = re.compile(r"""f(["']).*?\{[^}]*(?:\.tr\(\s*["']|translate\(\s*["'][^"']*["']\s*,\s*["'])""")
    hits = [f"{p.name}:{i}" for p in PKG.rglob("*.py")
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if pattern.search(line)]
    assert not hits, hits


def test_settings_are_isolated_per_test(tmp_path):
    from PySide6.QtCore import QSettings
    from pathlib import Path
    ini = Path(QSettings().fileName()).resolve()        # Qt writes "/" even on Windows
    assert tmp_path.resolve() in ini.parents            # INI file in the test's own folder, on every platform


def test_qt_standard_buttons_are_translated(qapp):
    """Qt's own texts (dialog buttons) follow the language too."""
    from PySide6.QtWidgets import QDialogButtonBox

    from audioanalyzer import i18n
    i18n.install(qapp, "de")
    try:
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        assert box.button(QDialogButtonBox.StandardButton.Close).text() == "Schließen"
    finally:
        i18n.install(qapp, "en")
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    assert box.button(QDialogButtonBox.StandardButton.Close).text() == "Close"
