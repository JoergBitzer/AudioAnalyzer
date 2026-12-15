# PyInstaller spec: python -m PyInstaller packaging/audioanalyzer.spec  (from the repository root)
# Builds a folder dist/AudioAnalyzer/ with the program AudioAnalyzer (Linux, Windows) or AudioAnalyzer.app (macOS).
import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
PKG = ROOT / "src" / "audioanalyzer"

datas = [(str(p), "audioanalyzer/i18n/translations") for p in (PKG / "i18n" / "translations").glob("*.qm")]
datas += [(str(PKG / "resources" / "audioanalyzer.svg"), "audioanalyzer/resources")]
binaries = []
if sys.platform.startswith("linux"):
    for cand in ("/usr/lib/x86_64-linux-gnu/libportaudio.so.2", "/usr/lib64/libportaudio.so.2",
                 "/usr/lib/libportaudio.so.2", "/usr/lib/aarch64-linux-gnu/libportaudio.so.2"):
        if os.path.exists(cand):
            binaries.append((cand, "."))
            break

a = Analysis([str(ROOT / "packaging" / "launch.py")], pathex=[str(ROOT / "src")], binaries=binaries, datas=datas,
             hiddenimports=["audioanalyzer.gui.main_window"],
             runtime_hooks=[str(ROOT / "packaging" / "pyi_rth_portaudio.py")],
             excludes=["tkinter", "matplotlib", "PyQt5", "PyQt6", "IPython", "PySide6.QtQml", "PySide6.QtQuick",
                       "PySide6.QtTest", "PySide6.QtPdf", "PySide6.QtWebEngineCore", "PySide6.QtMultimedia"])
# Qt libraries that only some plugins pull in (QML, virtual keyboard, PDF image format): not needed, ~40 MB
DROP = ("Qt6Qml", "Qt6Quick", "Qt6VirtualKeyboard", "Qt6Pdf", "qtvirtualkeyboard", "libqpdf", "qpdf.dll", "Qt6Test",
        "Qt6Multimedia", "Qt6WebEngine")
a.binaries = [b for b in a.binaries if not any(d in b[0] or d in b[1] for d in DROP)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="AudioAnalyzer", console=False,
          icon=str(ROOT / "packaging" / ("audioanalyzer.ico" if sys.platform == "win32" else "audioanalyzer.icns"))
          if sys.platform in ("win32", "darwin") else None)
coll = COLLECT(exe, a.binaries, a.datas, name="AudioAnalyzer")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="AudioAnalyzer.app", icon=str(ROOT / "packaging" / "audioanalyzer.icns"),
                 bundle_identifier="de.jade-hs.audioanalyzer",
                 info_plist={"CFBundleDocumentTypes": [{
                     "CFBundleTypeName": "Audio file", "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate",
                     "LSItemContentTypes": ["com.microsoft.waveform-audio", "public.mp3", "org.xiph.flac",
                                            "org.xiph.ogg-audio", "public.audio"]}],
                     "NSHighResolutionCapable": True,
                     "NSMicrophoneUsageDescription": "AudioAnalyzer does not record audio."})
