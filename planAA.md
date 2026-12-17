# AudioAnalyzer – Planung

*Stand 2026-12-17, Version 1.0.0*

Der AudioAnalyzer ist ein freies Programm zum Ansehen und Anhören von Audiodateien: Wellenform, Spektrogramm, Blockspektrum, Pegelverlauf, Wiedergabe mit Schleife. Er wird parallel zur Vorlesung *Signalverarbeitung 2* entwickelt. In den Präsenzterminen arbeiten die Studierenden selbst damit, am eigenen Laptop und mit Kopfhörern.

Dieses Dokument fasst die bisherigen Entscheidungen zusammen und legt fest, was Version 1.0 können muss und wie sie gebaut wird. Es wird im Repository weitergeführt; Änderungen stehen in der git-Historie.

## 1 Ziele

1. **Bild und Klang verbinden.** Was man im Spektrogramm sieht, hört man sofort, auch als Schleife über einen kurzen Bereich.
2. **Nachvollziehbar rechnen.** Jede Anzeige ist mit wenigen Zeilen numpy/scipy berechnet. Die Rechenfunktionen sind lesbar und dienen den Studierenden als Referenz für ihre eigenen Notebook-Lösungen.
3. **Einfach zu installieren** auf Linux, Windows und macOS, auch für Studierende ohne Python-Erfahrung.
4. **Erweiterbar.** Neue Merkmale (aus späteren Vorlesungswochen oder von Studierenden) kommen als neue Spur dazu, ohne dass sich das Fenster ändert.

**Kein Ziel:** ein Messprogramm nach Norm (Terz-/Oktavanalyse nach Norm, Kalibrierung, Übertragungsfunktion mit $H_1$/$H_2$). Das gehört in die Akustische Messtechnik.

## 2 Getroffene Entscheidungen

| Nr. | Entscheidung |
|---|---|
| D1 | Fenster: Übersicht der ganzen Datei oben, darunter ein senkrecht scrollbarer Stapel von Merkmalsspuren mit gemeinsamer Zeitachse (Abschnitt 3). |
| D2 | Python mit PySide6 (Qt) und pyqtgraph; Rechnung mit numpy/scipy. Eine JUCE-Fassung wäre ein eigenes Projekt. |
| D3 | Linux, Windows und macOS; „Öffnen mit …“ im Dateimanager auf allen drei. |
| D4 | MP3 ist wichtig. Version 1.0 liest WAV, FLAC, OGG und MP3 über `soundfile`; ffmpeg kommt später. |
| D5 | Alles öffentlich: GitHub, MIT-Lizenz, Issues für Fehlermeldungen. |
| D6 | Spezielle Verfahren (z. B. GCC-PHAT) kommen erst in späteren Versionen. |
| E4 | Version 1.0: Dateien bis 10 Minuten, höchstens Stereo. |
| E10 | Kein Apple-Entwicklerkonto: Die macOS-Fassung ist nicht signiert (Gatekeeper-Hinweis in der Anleitung). |
| E12 | Wiedergabe mit Schleife ist Teil von Version 1.0. |
| E13 | Kanalwahl Mono/Seite in 1.0; Voreinstellungen „harte Schleife“ und „−12 dB“. |
| D7 | Zweisprachig: Oberfläche Englisch und Deutsch, vollständig über Übersetzungslisten, damit weitere Sprachen ohne Codeänderung dazukommen können (Abschnitt 5.5). |
| D8 | Rechteinhaber in der Lizenz: Joerg Bitzer @ Jade University of Applied Sciences, 2026. |
| D9 | Python ab 3.12. |
| D10 | Bezeichner, Kommentare und Docstrings im Code englisch (Abschnitt 5.4). |
| D11 | Die CI (Tests und Pakete auf Linux, Windows, macOS) läuft nur auf Anforderung oder für ein Release (Tag `v*`), nicht bei jedem Push. |
| D12 | Nach 1.0 entsteht jede Erweiterung auf einem eigenen Branch (`feature/…`) und kommt erst nach Entscheidung auf `main`, weil einzelne Erweiterungen Aufgaben für Studierende werden können. Die Versionsnummer setzt erst das Zusammenführen. |

## 3 Fenster und Bedienung

```
+------------------------------------------------------------+
| [>/||] [Stop] [Schleife] Kanal: Stereo v  Pegel: -12 dB    |
| 00:12,345 / 03:20,000   Bereich 00:10,000-00:14,000        |
+------------------------------------------------------------+
| Übersicht: Wellenform der ganzen Datei                     |
| [====sichtbarer Ausschnitt====]  (ziehen = verschieben)    |
+------------------------------------------------------------+
| senkrecht scrollbarer Spurenbereich, gemeinsame Zeitachse  |
| +--------------------------------------+-----------------+ |
| | Spektrogramm (Ausschnitt, dB, plasma)| Blockspektrum   | |
| +--------------------------------------+-----------------+ |
| | Wellenform (Ausschnitt, Block mark.) | Kennwerte       | |
| +--------------------------------------+-----------------+ |
| | Gewählter Block (Zeitsignal, Fenster)|                 | |
| +--------------------------------------+-----------------+ |
| | RMS-Verlauf in dBFS                  |                 | |
| +--------------------------------------+-----------------+ |
| | ... weitere Merkmalsspuren (ab 1.1)                  ^ | |
| +------------------------------------------------------v-+ |
+------------------------------------------------------------+
```

- Die **Transportleiste** oben steuert die Wiedergabe (Abschnitt 4) mit den üblichen Piktogrammen der Audioprogramme: Dreieck (Abspielen), zwei Striche (Pause), Quadrat (Stopp), Kreispfeile (Schleife); dazu „gewählter Block als Bereich“. Der Text steht im Tooltip.
- Die **Übersicht** zeigt immer die ganze Datei und ist zweigeteilt:
    - **obere Hälfte** (Werte über null): die Ansicht. Das blaue Rechteck verschieben oder an den Kanten ziehen (Zoom); Klick daneben zentriert die Ansicht; Mausrad zoomt.
    - **untere Hälfte** (Werte unter null): Block und Bereich. Klick wählt den Block (die Ansicht folgt, falls nötig), Ziehen wählt den Bereich für die Schleife.
- Die **schwarze Linie** zeigt immer die aktuelle Position: im Stillstand am Cursor, in der Pause an der Stelle, an der es weitergeht, während der Wiedergabe mitlaufend.
- **Wiedergabe folgt Auswahl** (Schalter in der Transportleiste, Voreinstellung an, gespeichert): Ändert sich die gelbe Auswahl, geht der Cursor an ihren Anfang, und eine laufende Wiedergabe springt sofort dorthin (beim Aufziehen erst, wenn die Auswahl 150 ms still steht). Eine Blockwahl allein ändert nichts. Ist die Auswahl genau der gewählte Block (Taste B, „Block als Auswahl“), wandert sie mit ← → mit: so lässt sich Block für Block in der Schleife durchhören.
- Der **Cursor** (orange gestrichelt, in Übersicht und allen Spuren) ist der Startpunkt der Wiedergabe. Umschalt + Klick (in einer Spur oder der Übersicht) setzt ihn. Tasten: 1 = Anfang der Datei, 2 = Anfang des Bereichs (gelb), 3 = Anfang der Ansicht, 4 = Anfang des gewählten Blocks.
- Die **Spektrogramm-Spur** hat ihre Bedienelemente in der Kopfzeile: Blocklänge $N$, Fenster, Überlappung; Frequenzachse linear oder logarithmisch; Frequenzbereich (Felder in Hz, Mausrad über der Frequenzachse oder dem Blockspektrum zoomt, Umschalt + Mausrad verschiebt, ↺ = ganzer Bereich); Farbbereich in dB (Voreinstellung −120 … 0 dB, ↺ setzt zurück; **Auto** passt ihn einmalig an das sichtbare Spektrogramm an: oben das Maximum, unten das 5-%-Perzentil, also der Rauschboden, in 5-dB-Schritten). Rechts daneben steht die **Farbskala** auf einer festen dB-Achse mit zwei Griffen für den untersten und den obersten Farbwert (Ziehen in der Mitte verschiebt beide). Das **Blockspektrum** folgt dem Farbbereich (Pegelachse) und der Frequenzachse (linear/log, Zoom). Zwei kleine Schalter in der Kopfzeile blenden die Spur „Gewählter Block“ und das Spektrum rechts ein und aus.
- Menü *Datei → Zuletzt geöffnet*: die letzten 12 Dateien (neueste zuerst, nicht mehr vorhandene ausgegraut), „Liste leeren“; gilt für Öffnen-Dialog, Ziehen ins Fenster, Aufruf mit Datei und „Öffnen mit …“.
- **Anzeige an der Maus** im Spektrogramm: Zeit, Frequenz, Note mit Abweichung in Cent (z. B. „A4 +0 ct“, Schreibweise C-2 … F#3 … Ab4, A4 = Kammerton) und Pegel in dBFS an dieser Stelle; im Spektrum rechts Frequenz, Note und Pegel der Kurve. Der Kammerton (Voreinstellung 440 Hz) ist im Menü *Ansicht* und im Kontextmenü einstellbar und wird gespeichert. Die Anzeige lässt sich dort umschalten: an der Maus (Voreinstellung), in einer Zeile unter dem Spektrogramm, oder aus.
- **Farbschema** des Spektrogramms (Menü *Ansicht* oder Kontextmenü, gespeichert): Plasma (Standard), Viridis, Regenbogen (Jet), Hot, Grau, Schwarz/weiß. Schwarz/weiß ist wirklich binär (z. B. für binäre Masken): Schwelle in der Mitte zwischen den beiden Griffen der Farbskala.
- **Hilfe → Tastatur und Maus** (F1): alle Tastenkürzel und Mausgesten auf einer Seite, nach Aufgaben gruppiert (Wiedergabe, Cursor, Bereich und Block, Ansicht und Zoom, Spektrogramm); nicht modal, folgt der Sprache, unter macOS mit ⌘ statt Strg. Qt-eigene Texte (Knöpfe wie *Schließen*, Dateidialoge) werden mit übersetzt.
- **Rechte Anzeige umschaltbar:** Spektrum des gewählten Blocks oder Spektrum des gelben Bereichs (ohne Bereich: ganze Datei). Das Bereichsspektrum ist ein Welch-Periodogramm (Leistung über alle Blöcke des Bereichs gemittelt, gleiche Blocklänge, Fenster und Überlappung wie im Spektrogramm, schwarz) und zeigt zusätzlich je Frequenz die Statistik über die Blöcke: Max, 99/95/75/50/25/5/1 %, Min, in denselben Farben wie beim RMS-Pegel (Auswahl im Kontextmenü, Voreinstellung alle). Max, Min und Mittel nutzen alle Blöcke, die Perzentile höchstens 4000 gleichmäßig verteilte Blöcke. Die Bedienelemente des Spektrogramms stehen in zwei Zeilen.
- **Reihenfolge der Spuren:** Spektrogramm, gewählter Block (gehört zum Spektrogramm), Wellenform, RMS-Verlauf.
- Der **RMS-Verlauf** (AES17) hat in der Kopfzeile: Blocklänge; **Referenz** (gestrichelte Linie, z. B. ein Zielpegel); **Kalibrierung**: „x dBFS ≙ y dB SPL“, dann zeigen Achse, Kurve und Referenz dB SPL. „aus Bereich“ übernimmt den RMS-Wert des gelben Bereichs als dBFS-Wert (z. B. eine Aufnahme eines Kalibrators mit 94 dB SPL). Der RMS-Wert des Bereichs steht in der Kopfzeile. Kalibrierung und Referenz werden gespeichert, weil sie zum Messaufbau gehören.
- Zusätzlich zeigt der RMS-Verlauf die **Statistik von |x| je Block** als farbige Kurven: Maximum, 99-, 95-, 75-, 50- (Median), 25-, 5- und 1-%-Perzentil, Minimum (Pegel $20\lg|x|$ in dBFS; ein voll ausgesteuerter Sinus hat das Maximum 0 dBFS, passend zu AES17). Auswahl im Kontextmenü, Voreinstellung: alle; Legende rechts. Die **Untergrenze** der Anzeige ist einstellbar (Voreinstellung −100 dBFS), weil das Minimum oft 0 ist, also −∞ dB; kleinere Werte werden auf der Untergrenze gezeichnet. Die Rechnung läuft im Nebenthread (10 min Mono: etwa 0,6 s).
- Im **Spurenbereich** teilen alle Spuren die Zeitachse des Ausschnitts. Das Blockspektrum steht rechts neben dem Spektrogramm, mit derselben Frequenzachse, um 90° gedreht. Die Spur „Gewählter Block“ hat eine eigene, kurze Zeitachse.
- Die **Abspielmarke** läuft in Übersicht und allen Spuren mit; ein gewählter Bereich ist überall hell hinterlegt.

| Aktion | Wirkung |
|---|---|
| Mausrad | Spurenbereich senkrecht scrollen |
| Strg + Mausrad | Zoom in der Zeit um die Mausposition |
| Umschalt + Mausrad, Ziehen in der oberen Hälfte der Übersicht | Ausschnitt zeitlich verschieben |
| Klick/Ziehen in der unteren Hälfte der Übersicht | Block wählen / Bereich wählen |
| Umschalt + Klick | Cursor setzen |
| 1, 2, 3, 4 | Cursor an den Anfang der Datei / des Bereichs / der Ansicht / des Blocks |
| Mausrad über Frequenzachse oder Blockspektrum | Frequenz zoomen (Umschalt: verschieben) |
| Strg + Ziehen im Spektrogramm | Rechteck aufziehen: seine Frequenzgrenzen werden der Frequenzbereich, seine Zeitgrenzen der Bereich (gelb) und die Ansicht |
| ← / → | vorheriger / nächster Block (die Ansicht läuft mit) |
| Strg + Umschalt + Mausrad | Amplitudenachse zoomen (symmetrisch um 0, bis ±10⁻⁵ ≈ −100 dBFS) – in allen Wellenformdarstellungen: Übersicht, Wellenform, gewählter Block; zurück über das Kontextmenü |
| Klick in eine Spur | Block wählen; „Gewählter Block“, „Blockspektrum“ und Kennwerte folgen |
| Ziehen in einer Spur | Bereich wählen (für Wiedergabe und Schleife) |
| Esc | Wiedergabe stoppen (auch aus der Pause), zurück zum Cursor; im Stillstand: Bereich aufheben |
| Leertaste | Abspielen ab dem Cursor bzw. Pause; nach einer Pause geht es an derselben Stelle weiter |
| L | Schleife ein und aus |
| B | gewählten Block (Länge $N$) als Bereich übernehmen |
| Kontextmenü einer Spur | ein- und ausblenden, Höhe, Parameter (Blocklänge, Fenster, Überlappung) |

**Lange Dateien:** Für Übersicht und Wellenform werden je Bildschirmpixel Minimum und Maximum vorberechnet. Das Spektrogramm des sichtbaren Ausschnitts wird in einem Nebenthread berechnet, damit die Oberfläche nicht blockiert.

## 4 Wiedergabe und Schleife

- **Abspielen, Pause, Stopp.** Start am Cursor. Pause hält an, Abspielen setzt dort fort; Stopp kehrt zum Cursor zurück. Ist die Schleife an und ein Bereich gewählt, bleibt die Wiedergabe im Bereich: Start am Cursor, wenn er im Bereich liegt, sonst am Bereichsanfang. Ohne Schleife wird der Bereich ignoriert.
- **Schleife:** Der Bereich wird ohne Lücke wiederholt; ein neu gewählter Bereich gilt ab dem nächsten Durchlauf. Die Bereichsgrenzen können auf das Blockraster einrasten.
- **Übergang an der Schleifengrenze:** „hart“ (Voreinstellung) oder „Überblendung 5 ms“. Hart heißt: Man hört genau die periodische Fortsetzung des Bereichs, so wie die DFT sie annimmt.
- **Kanalwahl:** Stereo, nur L, nur R, Mono $(L+R)/2$, Seite $(L-R)/2$.
- **Lautstärke:** −40 dB bis 0 dB, Voreinstellung −12 dB. Keine Verstärkung über 0 dB. Nur beim Anhalten und Stoppen wird über 5 ms ausgeblendet.
- **Abtastraten:** Unterstützt die Soundkarte die Rate der Datei nicht (z. B. 8 kHz), wird nur für die Wiedergabe mit `scipy.signal.resample_poly` umgerechnet; die Statusleiste zeigt das an. Alle Anzeigen rechnen mit den Originaldaten.
- **Ansicht folgt:** schaltbar; der Ausschnitt scrollt mit der Abspielmarke mit.

**Beispiele, die die Schleife hörbar macht:**

| Schleife über … | Was man hört |
|---|---|
| 1-kHz-Sinus, genau 10 Perioden (10 ms) | durchgehenden Ton ohne Knacken |
| 1-kHz-Sinus, 10,5 Perioden (10,5 ms), Bereich beginnt im Maximum | Knacken mit 95,2 Hz: Sprung von +A nach −A an der Grenze, Ursache des Leckeffekts. Beginnt der Bereich im Nulldurchgang, entsteht nur ein Knick (leiseres Knacken). |
| einen Block mit $N = 1024$ bei $f_s = 48$ kHz | Brummen mit 46,875 Hz $= f_s/N = \Delta f$: die DFT sieht den Block als periodisch |
| 50 ms Lüfter gegen 50 ms Sprache | Lüfter klingt fast unverändert, Sprache wird starr: Stationarität |

## 5 Architektur

### 5.1 Schichten

| Schicht | Inhalt | Abhängigkeiten |
|---|---|---|
| `audio_io` | `load(path) -> Audio` (Daten float32, $f_s$, Format, Ladeweg); später ein zweiter Weg über ffmpeg | soundfile |
| `dsp` | reine Rechenfunktionen: STFT/Spektrogramm, Blockspektrum, RMS-Verlauf, Hüllkurve, später Kennwerte, Stereo, Welch | numpy, scipy |
| `tracks` | eine Klasse je Merkmalsspur (Abschnitt 5.2) | dsp |
| `playback` | Transportlogik (Position, Schleife, Überblendung, Kanalmatrix, Lautstärke) als reine Klasse; Ausgabegeräte `sounddevice` und Null-Gerät | numpy, scipy, sounddevice |
| `gui` | Hauptfenster, Übersicht, Spurenbereich, Transportleiste | PySide6, pyqtgraph |
| `i18n` | Laden der Übersetzungen, Sprachwahl | PySide6 |

`io`, `dsp` und die Transportlogik kommen ohne Qt aus und werden ohne Bildschirm und ohne Soundkarte mit pytest geprüft.

### 5.2 Merkmalsspuren

Eingebaute Spuren (Spektrogramm, gewählter Block, Wellenform, RMS) stehen in `gui/tracks.py`. **Neue Spuren** baut man ab 0.19 auf der Schnittstelle `audioanalyzer.lanes` auf:

- eine Unterklasse von `FeatureLane` in einer eigenen Datei `lanes/<name>.py`, eingetragen mit einer Zeile in `LANES` in `lanes/__init__.py`;
- die Unterklasse legt nur fest: Schlüssel `KEY`, Titel (`title_text`), y-Achse (`y_label`, `Y_RANGE`), eigene Parameter (`param_key`, Kontextmenü über `fill_menu`) und die Rechnung `compute(x, fs) -> LaneResult` (Kurven und Text für das Seitenfeld);
- die Rechnung selbst steht als reine Funktion in `audioanalyzer.dsp` und wird dort mit pytest geprüft;
- alles andere übernimmt die Basisklasse: gemeinsame Zeitachse mit Cursor, Bereich und Abspielmarke, dieselbe Maus-Bedienung wie in allen Spuren, Rechnung im Hintergrund bei neuer Datei, neuem Analysekanal oder geänderten eigenen Parametern, Eintrag im Menü *Ansicht*, Sprachwechsel; ein Fehler in `compute` erscheint im Seitenfeld statt das Programm zu beenden.

Anleitung mit durchgerechnetem Beispiel (Clipping und Lücken) und Git-Ablauf: [docs/neue_spur.md](docs/neue_spur.md). Studierende können eigene Spuren als Pull Request einreichen.

### 5.3 Wiedergabe

- Ausgabe über `sounddevice` (PortAudio). Die Rückruffunktion kopiert nur Ausschnitte aus dem geladenen float32-Feld (10 min Stereo bei 48 kHz: 230 MB), legt keinen Speicher neu an und wendet Kanalmatrix und Lautstärke an.
- Puffergröße 2048 Abtastwerte (42,7 ms bei 48 kHz), damit die Spektrogramm-Rechnung im Nebenthread keine Aussetzer erzeugt. Aussetzer werden gezählt und angezeigt.
- Die Abspielmarke wird mit 30 Bildern/s nachgeführt und an der von PortAudio gemeldeten Ausgabezeit ausgerichtet; die Latenz der Soundkarte ist damit ausgeglichen (bis 0.16.1 fehlerhaft: die Marke lief um die Latenz voraus). Meldet der Treiber keine Ausgabezeit, gilt die Latenzschätzung von PortAudio. Die Latenz steht während der Wiedergabe in der Statuszeile (Median über die letzten Puffer, auf 5 ms gerundet, ändert sich erst ab 10 ms; der Wert je Puffer schwankt mit dem Zeitpunkt des Rückrufs, die tatsächliche Latenz nicht). Für Ausgaben, deren Latenz der Treiber nicht kennt (z. B. Bluetooth-Kopfhörer, 150–250 ms), gibt es im Menü *Ansicht* eine zusätzliche Verzögerung der Abspielmarke (gespeichert).
- Ausweichweg ohne zusätzliches Paket: `QAudioSink` aus QtMultimedia.

### 5.4 Geplante Ordnerstruktur

```
AudioAnalyzer/
  planAA.md            diese Planung
  README.md
  LICENSE              MIT
  pyproject.toml       Paket "audioanalyzer", Einstiegspunkt "audioanalyzer"
  src/audioanalyzer/
    __init__.py        __version__
    __main__.py        Start: audioanalyzer [datei]
    audio_io.py
    dsp/               spectrogram.py, level.py, envelope.py, ...
    tracks/            base.py, spectrogram.py, waveform.py, block.py, rms.py
    playback/          transport.py (reine Logik), devices.py
    gui/               main_window.py, overview.py, track_area.py, transport_bar.py
    i18n/              __init__.py; translations/audioanalyzer_de.ts (Quelle), *.qm (gebaut)
  tests/               pytest, ohne Bildschirm und ohne Soundkarte
  testdateien/         erzeugt von tests/erzeuge_testdateien.py (nicht im Repository)
  packaging/           PyInstaller, .desktop-Datei, Inno Setup, Info.plist
  .github/workflows/   Tests und Pakete für Linux, Windows, macOS
```

**Sprache im Code (Folge aus D7):** Bezeichner, Kommentare und Docstrings sind englisch, ebenso die Ausgangstexte der Oberfläche; die deutsche Oberfläche kommt aus der Übersetzungsliste. So können auch Nutzer außerhalb der Vorlesung mitlesen und beitragen. Die Notebook-Funktionen der Vorlesung bleiben deutsch; ihre Gegenstücke im Analyzer heißen z. B. `level()` statt `pegel()`, die Zuordnung steht in der README.

### 5.5 Zwei Sprachen über Übersetzungslisten (D7)

- Alle sichtbaren Texte laufen über Qts Übersetzungssystem (`QCoreApplication.translate` bzw. `self.tr`). Ausgangssprache ist Englisch.
- Die Übersetzungsliste ist eine Qt-Linguist-Datei `audioanalyzer_de.ts` (XML, mit Qt Linguist oder jedem Texteditor bearbeitbar). `pyside6-lupdate` sammelt neue Texte aus dem Code ein, `pyside6-lrelease` übersetzt sie in die kompakte `.qm`-Datei, die das Programm lädt.
- Eine neue Sprache = eine neue `.ts`-Datei; am Code ändert sich nichts.
- Sprache: beim Start die Systemsprache, im Menü umschaltbar und gespeichert (`QSettings`).
- Zahlen in der Oberfläche folgen der Sprache (Dezimalkomma im Deutschen) über `QLocale`.
- Ein Test prüft, dass jede `.ts`-Datei für jeden Text im Code eine Übersetzung hat.

## 6 Technik und Umgebung

- **Python** ab 3.12 (D9); Pakete: PySide6, pyqtgraph, numpy, scipy, soundfile, sounddevice.
- **Formate 1.0:** über `soundfile`/libsndfile WAV (16/24/32 bit, float), FLAC, OGG, MP3. Beim Lesen von MP3 gleicht libsndfile Encoder-Verzögerung und Auffüllung aus: Die Datei hat keinen Versatz gegenüber dem Original.
- **ffmpeg (später):** über PyAV, dessen pip-Pakete die ffmpeg-Bibliotheken mitbringen. Lizenz vor der ersten Verteilung prüfen (LGPL-Bauweise erforderlich, sonst GPL).
- **Linux:** PortAudio kommt aus der Distribution (`libportaudio2`) und wird ins PyInstaller-Paket eingebunden. Unter Windows und macOS bringen die pip-Pakete PortAudio mit.
- **Versionierung:** MAJOR.MINOR.PATCH. Neue Funktion: zweite Stelle erhöhen, dritte auf null; Fehlerbehebung: dritte Stelle erhöhen.
- **Paketname auf PyPI:** `audioanalyzer` ist frei (Stand 2026-12-14).

## 7 Plattformen und Verteilung

| Plattform | Paket | „Öffnen mit …“ |
|---|---|---|
| alle | `pip install audioanalyzer` | – |
| Linux | PyInstaller-Paket (oder AppImage) mit `.desktop`-Datei | `MimeType` für WAV, FLAC, MP3, OGG; gilt für Thunar, Nautilus, Dolphin |
| Windows | PyInstaller plus Installer (Inno Setup) | Dateizuordnung und „Öffnen mit“ über den Installer |
| macOS | PyInstaller-`.app`, nicht signiert | `CFBundleDocumentTypes` in der `Info.plist`; Start beim ersten Mal über Rechtsklick → Öffnen |

GitHub Actions baut die Pakete auf Linux-, Windows- und macOS-Rechnern und führt die Tests ohne Bildschirm aus (`QT_QPA_PLATFORM=offscreen`) – nur auf Anforderung oder für ein Release (D11).

## 8 Anforderungen an Version 1.0

| Nr. | Anforderung | Abnahme |
|---|---|---|
| F1 | Laden über `lade()`: WAV (16/24/32 bit, float), FLAC, OGG, MP3; Mono und Stereo | Testdateien aller Formate öffnen sich; Abtastrate, Länge, Format und Ladeweg werden angezeigt |
| F2 | Übersicht der ganzen Datei mit verschiebbarem Ausschnitt | Ausschnitt und Spuren bleiben synchron |
| F3 | Spurenbereich, senkrecht scrollbar; Spuren ein- und ausblendbar | – |
| F4 | Spur Spektrogramm (Blocklänge $N$, Fenster, Überlappung; dB, `plasma`) mit Farbskala (zwei Griffe für den dB-Bereich) und Blockspektrum rechts (dBFS); Frequenzachse linear oder logarithmisch und zoombar, Blockspektrum folgt | 1-kHz-Sinus mit −6 dBFS: Linie bei 1 kHz, −6 dB in der Skalierung „Spektrum“; Werte gleich `scipy.signal.stft` |
| F5 | Spur Wellenform (Ausschnitt) mit Markierung des gewählten Blocks | Sinus mit −6 dBFS hat den Spitzenwert 0,5 |
| F6 | Spur Gewählter Block (Zeitsignal, optional mit Fenster) | Blockgrenzen gleich denen des Spektrogramms |
| F7 | Spur RMS-Verlauf in dBFS (Blocklänge einstellbar; Konvention nach AES17 angegeben); Referenzlinie; Kalibrierung auf dB SPL, auch aus einem Bereich | Sinus mit −6 dBFS: −6,0 dBFS nach AES17 bzw. −9,0 dB bezogen auf den Spitzenwert |
| F8 | Zoom und Scrollen nach Abschnitt 3, flüssig | 10 min Stereo mit 48 kHz |
| F9 | Drag & Drop; Aufruf `audioanalyzer datei` | – |
| F10 | „Öffnen mit …“ auf allen drei Plattformen | Rechtsklick auf eine MP3-Datei in Thunar, Explorer und Finder |
| F11 | Export der Ansicht als PNG | – |
| F12 | Wiedergabe: Abspielen, Pause, Stopp; Start am Cursor (Umschalt + Klick, Tasten 1–4); mitlaufende Abspielmarke | Impulsfolge mit 1 Hz: Klick und Durchgang der Marke stimmen auf etwa 30 ms überein |
| F13 | Schleife über einen Bereich, lückenlos; Übergang hart oder 5 ms Überblendung; Taste B | Null-Gerät: Ausgabe gleich `np.tile(bereich, ...)`, Abtastwert für Abtastwert; 1-kHz-Sinus über 10 Perioden ohne, über 10,5 Perioden mit Sprung |
| F14 | Kanalwahl Stereo/L/R/Mono/Seite; Lautstärke −40…0 dB, Voreinstellung −12 dB | Datei mit $L = R$: Seite exakt null; bei 0 dB Ausgabe gleich Datei |
| F15 | Wiedergabe beliebiger Abtastraten, bei Bedarf mit Umrechnung | 1-kHz-Sinus in einer 8-kHz-Datei: im Null-Gerät bei 48 kHz Linie bei 1 kHz, Spiegel bei 7 kHz unter −60 dB (Prüfrechnung: −72 dB) |

## 9 Versionsplan

| Version | Inhalt | Bezug zur Vorlesung |
|---|---|---|
| 1.0 | F1–F15 | vor Semesterbeginn |
| 1.1 | Kennwerte (Spitzenwert, RMS, Crest-Faktor, DC, Clipping, genutzte Bits), Spur Histogramm | Woche 1 (Digitalisierung) |
| 1.2 | Spur Stereo: Korrelationsgrad über der Zeit, Laufzeitversatz (KKF), Polarität; Goniometer | Woche 2 (Korrelation) |
| 1.3 | LDS-Skalierung dBFS/Hz, Konfidenzband, Rauschboden (das Welch-Spektrum eines Bereichs in dBFS ist schon in 1.0) | Wochen 3–4 (LDS, Schätzung) |
| Wunsch | **Wellenform-Werkzeuge:** Zeitabstand messen (zwei Marken, Anzeige $\Delta t$ und $1/\Delta t$, z. B. für Periodendauer und Grundfrequenz); Bereich an Nulldurchgängen einrasten (klickfreie Schleifen); Maus-Anzeige mit Zeit und Amplitude. Noch nicht eingeplant, teils mögliche Aufgaben für Studierende (D12) | Wochen 1–2 |
| Beispiel | Spur „Clipping und Lücken“ (Beispiel der Anleitung `docs/neue_spur.md`, Branch `beispiel/clip-luecken-spur`). Bleibt auf dem Branch und kommt **nicht** nach main (Entscheidung 15.12.2026) | Woche 1 |
| später | ffmpeg-Weg, längere Dateien, Mehrkanal; Terz/Oktave, Lautheit, GCC-PHAT, Grundfrequenz | nach Klärung |

## 10 Arbeitsplan bis 1.0

**Stand 2026-12-17 (Version 1.0.0):** Release v1.0.0 auf GitHub. Davor, Stand 0.19.0: Schritte 1–7 sind umgesetzt, 129 Tests laufen ohne Bildschirm und Soundkarte, die CI ist auf Linux, Windows und macOS grün (Tests mit Python 3.12 und 3.13, Pakete). Testversion für alle drei Systeme: Vorabversion v0.17.1 auf GitHub. Schritt 8: Anleitung für Studierende in [docs/anleitung.md](docs/anleitung.md). **Abnahme 1.0.0 (2026-12-17):** F1–F15 erfüllt. Am Gerät geprüft: Installation und Start unter Windows und Linux, „Öffnen mit …“ (mit einer WAV-Datei) unter Windows und Linux, F12 (Abspielmarke passt zur Anzeige). **macOS nicht am Gerät geprüft** (kein Mac verfügbar), nur CI; das steht in den Release-Hinweisen und in der Anleitung. Die älteren Absätze unten beschreiben den Weg dorthin.

**Schritt 7, Stand 0.12.0:** `tools/build_package.sh` baut mit PyInstaller (`packaging/audioanalyzer.spec`) und prüft das Ergebnis mit `--self-test` (Fenster, Datei, Audiobibliothek). **Linux** lokal gebaut und geprüft: tar.gz 125 MB, WAV/FLAC/OGG/MP3, PortAudio im Paket; `install_desktop_entry.sh` trägt „Öffnen mit …“ für den eigenen Benutzer ein (in einem Testordner geprüft, `desktop-file-validate` ohne Fehler). Für eine breitere Verträglichkeit baut die CI das Linux-Paket auf Ubuntu 22.04 (ältere glibc). **Windows:** Inno-Setup-Installer ohne Administratorrechte mit „Öffnen mit“-Einträgen (`packaging/windows/audioanalyzer.iss`). **macOS:** `.app` mit `CFBundleDocumentTypes`, als zip. Windows und macOS werden nur von der CI gebaut (`.github/workflows/package.yml`, auf Anforderung oder bei einem Release); dort noch nicht gelaufen.

**Erster CI-Testlauf (2026-12-15, Tests ohne Pakete):** Linux bestanden; Windows und macOS scheiterten an zwei Testproblemen, nicht am Programm: (1) `pyside6-lupdate.exe` liegt unter Windows woanders, (2) die Test-Einstellungen waren unter Windows (Registry) und macOS (plist) nicht getrennt. Beides behoben (Tests nutzen jetzt INI-Dateien je Test); ein neuer CI-Lauf steht aus.

**Schritt 6, Messung (F8)** mit `tools/measure_performance.py`, 10 min Stereo, 48 kHz, offscreen, Linux-Rechner der Entwicklung: Öffnen 0,34 s (danach 0,6 s Rechnung im Hintergrund); Zoom und Verschieben 2 ms Sperre, Spektrogramm nach 10–50 ms; nächster Block 2 ms; Wechsel des Analysekanals 37 ms; Bereichsspektrum der ganzen Datei 1,4 s im Hintergrund (Anzeige „wird berechnet…“); Speicherspitze 0,83 GB (davon 0,24 GB Programm ohne Datei). Vorher: Kanalwechsel 0,41 s und 1,07 GB; behoben durch RMS ohne laufende Summe und ohne float64-Kopien der ganzen Datei. Auf schwächeren Laptops der Studierenden noch zu prüfen.

1. **Gerüst:** `pyproject.toml`, Paketstruktur, `__version__`, pytest, GitHub Actions mit Tests auf drei Plattformen.
2. **Kern ohne Oberfläche:** `lade()`, Testdateien-Generator, Spektrogramm, Blockspektrum, RMS-Verlauf, Hüllkurve; Abnahmetests zu F1, F4–F7.
3. **Transportlogik** mit Null-Gerät; Tests zu F13–F15.
4. **Oberfläche:** Hauptfenster, Übersicht, Spurenbereich, Bedienung nach Abschnitt 3; Tests offscreen.
5. **Wiedergabe in der Oberfläche:** `sounddevice`, Abspielmarke, Transportleiste (F12).
6. **Leistung:** 10 min Stereo (F8).
7. **Verteilung:** PyInstaller-Pakete, „Öffnen mit …“, Installer (F9, F10); Export (F11).
8. **Version 1.0.0:** Anleitung für Studierende ([docs/anleitung.md](docs/anleitung.md), Bildschirmfotos aus `tools/make_guide_screenshots.py`), Release auf GitHub.

## 11 Offene Fragen

Zurzeit keine.
