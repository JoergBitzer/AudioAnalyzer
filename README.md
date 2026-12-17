# AudioAnalyzer

**Deutsch:** Freies Programm zum Ansehen und Anhören von Audiodateien: Wellenform, Spektrogramm mit Blockspektrum, Pegelverlauf und Wiedergabe mit Schleife. Es wird parallel zur Vorlesung *Signalverarbeitung 2* an der Jade Hochschule entwickelt und läuft unter Linux, Windows und macOS. Die Oberfläche gibt es auf Deutsch und Englisch.

**English:** A free tool to view and listen to audio files: waveform, spectrogram with block spectrum, level over time and looped playback. Developed alongside the course *Signal Processing 2* at Jade University of Applied Sciences; runs on Linux, Windows and macOS. User interface in English and German.

**Stand / Status:** 1.0.0 (getestet unter Windows und Linux; macOS ungetestet / tested on Windows and Linux; macOS untested). Planung / plan: [planAA.md](planAA.md) (Deutsch).

## Fertige Pakete / Ready-made packages

**Anleitung / user guide:** [docs/anleitung.md](docs/anleitung.md) – Installation, Bedienung, Rezepte, Probleme und Lösungen (Deutsch).

Ab Version 1.0 auf der Seite *Releases* / from version 1.0 on the *Releases* page:

- **Linux:** `AudioAnalyzer-<version>-linux-x86_64.tar.gz` entpacken, `AudioAnalyzer/AudioAnalyzer` starten. „Öffnen mit …“ im Dateimanager / "Open with" in the file manager: `AudioAnalyzer/install_desktop_entry.sh` (nur für den eigenen Benutzer, die bisherigen Standardprogramme bleiben / current user only, existing default programs stay; rückgängig / undo: `--remove`).
- **Windows:** `AudioAnalyzer-<version>-windows-setup.exe` (ohne Administratorrechte / no admin rights needed); trägt „Öffnen mit“ für WAV, FLAC, MP3, OGG ein / adds "Open with" for WAV, FLAC, MP3, OGG.
- **macOS:** `AudioAnalyzer-<version>-macos-<arch>.zip` entpacken; die App ist nicht signiert: beim ersten Start Rechtsklick → Öffnen / the app is not signed: first start with right-click → Open.

Prüfen ohne Bildschirm / check without a screen: `AudioAnalyzer --self-test datei.wav`.

Aus dem Quelltext für den eigenen Benutzer installieren oder aktualisieren (Linux) / install or update from source for the current user (Linux): `tools/install_user.sh`.

## Aus dem Quelltext / From source

```
python -m venv .venv
.venv/bin/pip install -e .            # Windows: .venv\Scripts\pip install -e .
.venv/bin/audioanalyzer [datei.wav]
```

Python 3.12 oder neuer / or newer. Formate / formats: WAV, FLAC, OGG, MP3 (bis 10 min, Mono oder Stereo / up to 10 min, mono or stereo). Unter Linux wird PortAudio für die Wiedergabe gebraucht / on Linux, playback needs PortAudio (`sudo apt install libportaudio2`).

## Bedienung / Controls

| Aktion / Action | Wirkung / Effect |
|---|---|
| Mausrad / wheel | Spuren scrollen / scroll the tracks |
| Strg + Mausrad / Ctrl + wheel | Zeit zoomen / zoom in time |
| Umschalt + Mausrad / Shift + wheel | Zeit verschieben / pan in time |
| Übersicht oben / overview, upper half | Ansicht verschieben, zoomen / move, zoom the view |
| Übersicht unten / overview, lower half | Klick: Block, Ziehen: Bereich / click: block, drag: region |
| Klick in eine Spur / click in a track | Block wählen / select a block |
| Ziehen in einer Spur / drag in a track | Bereich wählen / select a region |
| Leertaste / Space | Abspielen ab Cursor, Pause / play from the cursor, pause |
| Esc | Stopp, zurück zum Cursor; danach Bereich aufheben / stop, back to the cursor; then clear the region |
| Umschalt + Klick / Shift + click | Cursor setzen / set the cursor |
| 1, 2, 3, 4 | Cursor an Anfang von Datei, Bereich, Ansicht, Block / cursor to start of file, region, view, block |
| Rad über Frequenzachse oder Blockspektrum / wheel over frequency axis or block spectrum | Frequenz zoomen / zoom frequency |
| Strg + Ziehen im Spektrogramm / Ctrl + drag in the spectrogram | Rechteck: Frequenz, Bereich und Ansicht / rectangle: frequency, region and view |
| ← / → | vorheriger/nächster Block / previous/next block |
| Strg + Umschalt + Rad / Ctrl + Shift + wheel | Amplitude zoomen (Wellenformen) / zoom the amplitude (waveforms) |
| Griffe der Farbskala, Knopf Auto / colour bar handles, Auto button | dB-Bereich der Farben, Auto passt ihn an / dB range of the colours, Auto fits it |
| L | Schleife / loop |
| B | gewählter Block als Bereich / selected block as region |
| Pos1 / Home | ganze Datei / whole file |
| Rechtsklick auf eine Spur / right-click a track | Parameter, ausblenden / parameters, hide |
| F1 | Übersicht Tastatur und Maus / keyboard and mouse overview |

Dateien lassen sich ins Fenster ziehen / files can be dropped onto the window.

## Für Studierende: Notebook-Funktionen im Analyzer / Notebook functions in the analyzer

| Notebook (Vorlesung) | AudioAnalyzer |
|---|---|
| `pegel(x)` | `audioanalyzer.dsp.level.rms_dbfs`, `peak_dbfs`, `rms_track` |
| Spektrogramm, Blockspektrum | `audioanalyzer.dsp.spectrogram.spectrogram`, `block_spectrum` |

## Entwicklung / Development

```
.venv/bin/pip install -e ".[test]"
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest      # Tests ohne Bildschirm und Soundkarte
.venv/bin/python tools/update_translations.py             # Übersetzungslisten aktualisieren / update translations
```

**Eigene Spur bauen / build your own lane:** [docs/neue_spur.md](docs/neue_spur.md) – Schritt für Schritt mit Beispiel (Clipping und Lücken) und Git-Ablauf bis zum Pull Request (Deutsch). Neue Funktionen entstehen auf eigenen Branches / new features are developed on their own branches.

Übersetzungen / translations: `src/audioanalyzer/i18n/translations/audioanalyzer_<sprache>.ts` (Qt Linguist). Eine neue Sprache braucht nur eine neue Datei / a new language needs only a new file.

Lizenz / licence: [MIT](LICENSE), © 2026 Joerg Bitzer @ Jade University of Applied Sciences.
