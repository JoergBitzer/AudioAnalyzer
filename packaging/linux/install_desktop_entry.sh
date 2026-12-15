#!/usr/bin/env bash
# Adds AudioAnalyzer to the "Open with ..." menu of Linux file managers (Thunar, Nautilus, Dolphin, ...)
# for the current user only. Run from the unpacked package folder (or give its path as $1).
# Undo: packaging/linux/install_desktop_entry.sh --remove
set -euo pipefail
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
if [ "${1:-}" = "--remove" ]; then
  rm -f "$APPS/audioanalyzer.desktop" "$ICONS/audioanalyzer.svg"
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "AudioAnalyzer removed from the menu."
  exit 0
fi
APP_DIR=$(cd "${1:-$(dirname "$0")}" && pwd)
EXE="$APP_DIR/AudioAnalyzer"
[ -x "$EXE" ] || EXE=$(command -v audioanalyzer)       # pip installation
mkdir -p "$APPS" "$ICONS"
sed "s|^Exec=.*|Exec=\"$EXE\" %f|" "$APP_DIR/audioanalyzer.desktop" > "$APPS/audioanalyzer.desktop"
cp "$APP_DIR/audioanalyzer.svg" "$ICONS/audioanalyzer.svg"
update-desktop-database "$APPS" 2>/dev/null || true
echo "AudioAnalyzer is now offered under 'Open with' for WAV, FLAC, MP3 and OGG files."
