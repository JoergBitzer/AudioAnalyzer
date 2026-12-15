#!/usr/bin/env bash
# Linux: build the package (tools/build_package.sh) and install or update it for the current user:
#   ~/.local/opt/AudioAnalyzer  (program)    ~/.local/bin/audioanalyzer  (command)
# The menu entry / "Open with" is added once with ~/.local/opt/AudioAnalyzer/install_desktop_entry.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-python}
VERSION=$($PY -c "import audioanalyzer; print(audioanalyzer.__version__)")
PYTHON=$PY tools/build_package.sh > /dev/null
PKG="dist/AudioAnalyzer-$VERSION-linux-$(uname -m).tar.gz"
DEST="$HOME/.local/opt"
mkdir -p "$DEST" "$HOME/.local/bin"
NEW=$(mktemp -d "$DEST/.AudioAnalyzer-new-XXXXXX")
tar -C "$NEW" -xzf "$PKG"
if [ -d "$DEST/AudioAnalyzer" ]; then
  mv "$DEST/AudioAnalyzer" "$NEW/old"            # swap first, delete the old version afterwards
fi
mv "$NEW/AudioAnalyzer" "$DEST/AudioAnalyzer"
rm -rf "$NEW"
ln -sfn "$DEST/AudioAnalyzer/AudioAnalyzer" "$HOME/.local/bin/audioanalyzer"
echo "AudioAnalyzer $VERSION installed in $DEST/AudioAnalyzer"
