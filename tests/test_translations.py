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
    lupdate = Path(sys.executable).parent / "pyside6-lupdate"
    sources = sorted(str(p) for p in PKG.rglob("*.py"))
    subprocess.run([str(lupdate), *sources, "-ts", str(fresh)], check=True, capture_output=True)
    missing = set(messages(fresh)) - set(messages(ts))
    assert not missing, f"run tools/update_translations.py and translate: {sorted(missing)}"
