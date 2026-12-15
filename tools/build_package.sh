#!/usr/bin/env bash
# Builds the program package for the current platform with PyInstaller and checks it with --self-test.
#   Linux:   dist/AudioAnalyzer-<version>-linux-x86_64.tar.gz  (folder with program, .desktop file, install script)
#   macOS:   dist/AudioAnalyzer.app (zipped by the CI)        Windows: dist/AudioAnalyzer/ (installer by the CI)
# Run from the repository root with the project environment active (python, pip install -e ".[test]" pyinstaller).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python}
VERSION=$($PY -c "import audioanalyzer; print(audioanalyzer.__version__)")
$PY tools/update_translations.py >/dev/null
$PY tools/render_icons.py
$PY -m PyInstaller --noconfirm --clean packaging/audioanalyzer.spec
# self-test of the built program: open a short test file, load the audio library, exit
mkdir -p build                       # relative path: valid for bash and for Windows programs alike
TEST=build/selftest.wav
$PY -c "import numpy as np, soundfile as sf; sf.write('$TEST', 0.3*np.sin(2*np.pi*440*np.arange(48000)/48000), 48000)"
case "$(uname -s)" in
  Linux)
    QT_QPA_PLATFORM=offscreen dist/AudioAnalyzer/AudioAnalyzer --self-test "$TEST"
    cp packaging/linux/audioanalyzer.desktop packaging/linux/install_desktop_entry.sh \
       src/audioanalyzer/resources/audioanalyzer.svg dist/AudioAnalyzer/
    ARCH=$(uname -m)
    tar -C dist -czf "dist/AudioAnalyzer-$VERSION-linux-$ARCH.tar.gz" AudioAnalyzer
    echo "dist/AudioAnalyzer-$VERSION-linux-$ARCH.tar.gz"
    ;;
  Darwin)
    QT_QPA_PLATFORM=offscreen dist/AudioAnalyzer.app/Contents/MacOS/AudioAnalyzer --self-test "$TEST"
    ;;
  *)
    QT_QPA_PLATFORM=offscreen dist/AudioAnalyzer/AudioAnalyzer.exe --self-test "$TEST"
    ;;
esac
