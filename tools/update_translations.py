"""Collect texts from the code into the translation lists and compile them.

    python tools/update_translations.py

Runs ``pyside6-lupdate`` (adds new texts to every ``.ts`` file, keeps existing translations) and
``pyside6-lrelease`` (writes the ``.qm`` files the program loads). Translate new texts with Qt Linguist
(``pyside6-linguist``) or in a text editor. A new language: copy ``audioanalyzer_de.ts`` to
``audioanalyzer_<code>.ts``, set ``language="<code>"`` in its header, translate, run this script.
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "audioanalyzer"
TS_DIR = PKG / "i18n" / "translations"


def tool(name: str) -> str:
    """The PySide6 tool next to this Python (Scripts\\ on Windows, bin/ elsewhere), else from PATH."""
    import sysconfig
    return (shutil.which(name, path=sysconfig.get_path("scripts"))
            or shutil.which(name, path=str(Path(sys.executable).parent)) or shutil.which(name) or name)


def main():
    sources = sorted(str(p) for p in PKG.rglob("*.py"))
    ts_files = sorted(TS_DIR.glob("audioanalyzer_*.ts"))
    if not ts_files:
        ts_files = [TS_DIR / "audioanalyzer_de.ts"]
    for ts in ts_files:
        subprocess.run([tool("pyside6-lupdate"), *sources, "-ts", str(ts), "-no-obsolete"], check=True)
        subprocess.run([tool("pyside6-lrelease"), str(ts), "-qm", str(ts.with_suffix(".qm"))], check=True)


if __name__ == "__main__":
    main()
