# AudioAnalyzer – Anleitung

Diese Anleitung erklärt, wie Sie den AudioAnalyzer installieren und bedienen. Sie richtet sich an alle, die das Programm in der Vorlesung *Signalverarbeitung 2* und in den Übungen benutzen. Wer selbst eine neue Spur programmieren möchte, findet das in [neue_spur.md](neue_spur.md).

**Was das Programm kann:** Audiodateien ansehen und anhören. Es zeigt die Wellenform, ein Spektrogramm mit dem Spektrum eines Blocks oder eines Bereichs, den Pegelverlauf und spielt die Datei ab, auch einen Bereich in einer lückenlosen Schleife. Alle Anzeigen sind so skaliert, wie wir es in der Vorlesung rechnen; Sie können die Werte mit Ihren Notebooks nachprüfen.

**Grenzen von Version 1.0:** WAV (16/24/32 bit, float), FLAC, OGG und MP3; Mono oder Stereo; höchstens 10 Minuten. Andere Formate (z. B. M4A, Tonspuren von Videos) wandeln Sie vorher um, z. B. mit Audacity.

**Inhalt**

1. [Installation](#1-installation)
2. [Das Fenster](#2-das-fenster)
3. [Vier Begriffe: Ansicht, Block, Bereich, Cursor](#3-vier-begriffe-ansicht-block-bereich-cursor)
4. [Die Spuren](#4-die-spuren)
5. [Wiedergabe und Schleife](#5-wiedergabe-und-schleife)
6. [Rezepte für typische Aufgaben](#6-rezepte-für-typische-aufgaben)
7. [Tastatur und Maus](#7-tastatur-und-maus)
8. [Probleme und Lösungen](#8-probleme-und-lösungen)
9. [Fehler melden, mitmachen](#9-fehler-melden-mitmachen)

---

## 1 Installation

Die fertigen Pakete stehen auf der GitHub-Seite des Projekts unter **Releases**: <https://github.com/JoergBitzer/AudioAnalyzer/releases>. Laden Sie die Datei für Ihr System aus dem neuesten Release herunter (unter *Assets*). Python brauchen Sie dafür nicht; alles Nötige ist im Paket.

Die Pakete sind **nicht signiert** (eine Signatur kostet Geld und lohnt sich für ein Lehrprogramm nicht). Windows und macOS warnen deshalb beim ersten Start. Die Schritte unten zeigen, wie Sie das Programm trotzdem öffnen.

### 1.1 Windows (10 und 11)

1. `AudioAnalyzer-<version>-windows-setup.exe` herunterladen und starten.
2. Erscheint „Der Computer wurde durch Windows geschützt“: auf **Weitere Informationen** klicken, dann **Trotzdem ausführen**.
3. Dem Installer folgen. Er braucht **keine Administratorrechte** und installiert nur für Ihren Benutzer.

Danach finden Sie AudioAnalyzer im Startmenü. Im Explorer steht er bei WAV, FLAC, MP3 und OGG unter Rechtsklick → **Öffnen mit**. Ihre bisherigen Standardprogramme bleiben unverändert.

**Aktualisieren:** den Installer der neuen Version starten. **Entfernen:** *Einstellungen → Apps → Installierte Apps → AudioAnalyzer → Deinstallieren*.

### 1.2 macOS (Apple Silicon: M1 und neuer)

> **Hinweis:** Das macOS-Paket wird automatisch gebaut und geprüft, wurde aber noch nicht auf einem echten Mac ausprobiert. Wenn etwas nicht klappt, melden Sie es bitte (Abschnitt 9) oder installieren Sie aus dem Quelltext (Abschnitt 1.4).

1. `AudioAnalyzer-<version>-macos-arm64.zip` herunterladen; Safari entpackt es meist selbst, sonst doppelt anklicken.
2. `AudioAnalyzer.app` in den Ordner **Programme** ziehen.
3. **Erster Start:**
   - bis macOS 14 (Sonoma): Rechtsklick (bzw. Ctrl + Klick) auf die App → **Öffnen** → im Dialog noch einmal **Öffnen**;
   - ab macOS 15 (Sequoia): App doppelt anklicken, die Warnung mit **Fertig** schließen, dann *Systemeinstellungen → Datenschutz & Sicherheit*, ganz unten bei „AudioAnalyzer wurde blockiert“ auf **Dennoch öffnen** klicken und bestätigen.

   Das ist nur einmal nötig. Wer das Terminal kennt, kann stattdessen `xattr -dr com.apple.quarantine /Applications/AudioAnalyzer.app` eingeben.

Danach steht AudioAnalyzer im Finder bei Audiodateien unter Rechtsklick → **Öffnen mit**. Für Macs mit Intel-Prozessor gibt es kein fertiges Paket; installieren Sie dort aus dem Quelltext (Abschnitt 1.4).

**Aktualisieren:** die neue App über die alte ziehen (ersetzen). **Entfernen:** die App in den Papierkorb ziehen.

### 1.3 Linux (x86_64; Ubuntu 22.04 oder neuer und vergleichbare Systeme)

```
tar xzf AudioAnalyzer-<version>-linux-x86_64.tar.gz
AudioAnalyzer/AudioAnalyzer                    # starten
AudioAnalyzer/install_desktop_entry.sh         # optional: Startmenü und „Öffnen mit …“
```

`install_desktop_entry.sh` trägt das Programm nur für Ihren Benutzer ein; die bisherigen Standardprogramme bleiben. Rückgängig mit `AudioAnalyzer/install_desktop_entry.sh --remove`. **Aktualisieren:** das neue Archiv an dieselbe Stelle entpacken.

### 1.4 Aus dem Quelltext (alle Systeme, auch Intel-Macs)

Sie brauchen Python 3.12 oder neuer.

```
git clone https://github.com/JoergBitzer/AudioAnalyzer.git
cd AudioAnalyzer
python -m venv .venv
.venv/bin/pip install -e .                     # Windows: .venv\Scripts\pip install -e .
.venv/bin/audioanalyzer                        # Windows: .venv\Scripts\audioanalyzer
```

Unter Linux braucht die Wiedergabe die Bibliothek PortAudio: `sudo apt install libportaudio2`. Aktualisieren: `git pull` im Ordner `AudioAnalyzer`.

### 1.5 Funktioniert es?

Öffnen Sie eine Datei (Abschnitt 2) und drücken Sie die **Leertaste**: Sie hören die Datei, und eine schwarze Linie läuft mit. Zum Ausprobieren liegt eine kleine Beispieldatei im Repository: [bilder/beispiel_klang.wav](bilder/beispiel_klang.wav) (6 s Stereo: drei Töne, ein Akkord, ein Gleitton). Die Bilder in dieser Anleitung zeigen genau diese Datei.

---

## 2 Das Fenster

**Datei öffnen:** *Datei → Öffnen…*, die Datei ins Fenster ziehen, „Öffnen mit …“ im Dateimanager oder *Datei → Zuletzt geöffnet* (die letzten 12 Dateien). Die **Sprache** stellen Sie im Menü *Sprache* ein (Deutsch oder Englisch).

![Das Hauptfenster mit der Beispieldatei. Ein Block bei 1,5 s ist gewählt (grün), der Bereich 1,2–2,1 s (gelb), der Cursor steht bei 1,2 s (schwarz).](bilder/anleitung_fenster.png)

| Nr. | Teil | Wozu |
|---|---|---|
| 1 | Menüleiste | Datei, Ansicht (Spuren ein/aus, Analysekanal, Farbschema, Kammerton), Sprache, Hilfe (**F1**: alle Tasten und Mausgesten) |
| 2 | Transportleiste | Abspielen, Pause, Stopp, Schleife, „Block als Bereich“; Überblendung, Wiedergabekanal, Lautstärke (Abschnitt 5) |
| 3 | Zeitzeile | aktuelle Position / Dauer, Cursor, Bereich |
| 4 | Übersicht | immer die ganze Datei. Obere Hälfte: der sichtbare Ausschnitt (blau), verschieben und zoomen. Untere Hälfte: Klick wählt einen Block, Ziehen einen Bereich |
| 5 | Kopfzeile des Spektrogramms | Blocklänge $N$, Fenster, Überlappung, Frequenzachse (linear/log) und -bereich, Farbbereich in dB mit **Auto** |
| 6 | Spektrogramm | Pegel über Zeit und Frequenz |
| 7 | Farbskala | zwei Griffe für den untersten und obersten dB-Wert der Farben |
| 8 | Spektrum rechts | Spektrum des gewählten Blocks oder des Bereichs, in dBFS |
| 9 | Gewählter Block | die $N$ Abtastwerte des Blocks, auf Wunsch mit Fenster multipliziert |
| 10 | Wellenform | der sichtbare Ausschnitt; links blau, rechts rot |
| 11 | Seitenfeld | Dateiangaben, gewählter Block |
| 12 | RMS-Pegel | Pegelverlauf (unten im Spurenbereich, nach unten scrollen) |
| 13 | Statusleiste | Abtastrate, Format, Ladeweg; während der Wiedergabe die Latenz der Soundkarte |

Alle Spuren haben **dieselbe Zeitachse**; Zoom und Verschieben wirken auf alle. Mit dem Mausrad scrollen Sie im Spurenbereich nach unten. Spuren blenden Sie im Menü *Ansicht* oder per Rechtsklick → *Spur ausblenden* aus. Jede Spur hat ein **Kontextmenü** (Rechtsklick) mit ihren Einstellungen.

---

## 3 Vier Begriffe: Ansicht, Block, Bereich, Cursor

| Begriff | Farbe | Was es ist | Wie Sie es ändern |
|---|---|---|---|
| **Ansicht** | blau (Übersicht) | der Zeitausschnitt, den die Spuren zeigen | Strg + Mausrad (zoomen), Umschalt + Mausrad (verschieben), blaues Rechteck in der Übersicht ziehen, **Pos1**: ganze Datei (*Ansicht → Ganze Datei zeigen*) |
| **Block** | grün | die $N$ Abtastwerte, aus denen das Spektrum rechts und die Spur „Gewählter Block“ berechnet werden; dieselben Blöcke wie im Spektrogramm | **Klick** in eine Spur; **← / →**: vorheriger / nächster Block |
| **Bereich** | gelb | ein frei gewählter Zeitabschnitt: für die Schleife, das Bereichsspektrum und den RMS-Wert des Bereichs | **Ziehen** in einer Spur oder in der unteren Hälfte der Übersicht; **B**: gewählter Block wird Bereich; **Esc** (im Stillstand) hebt ihn auf |
| **Cursor** | schwarz | Startpunkt der Wiedergabe | **Umschalt + Klick**; Tasten **1–4**: Anfang von Datei, Bereich, Ansicht, Block |

Beim Abspielen läuft die schwarze Linie mit; nach Stopp springt sie zum Cursor zurück.

**Analysekanal und Wiedergabekanal sind verschieden:**

- Der **Analysekanal** (Menü *Ansicht → Analysekanal*) bestimmt, woraus Spektrogramm, Spektrum, gewählter Block und RMS-Pegel berechnet werden: **Monosumme (L+R)/2** (Voreinstellung), **links** oder **rechts**. Er steht in der Kopfzeile jeder Spur („Kanal: (L+R)/2“). Die Wellenform zeigt immer beide Kanäle.
- Der **Wiedergabekanal** (Transportleiste, *Wiedergabe*) bestimmt nur, was Sie hören: Stereo, nur links, nur rechts, Mono (L+R)/2 oder Seite (L−R)/2.

---

## 4 Die Spuren

### 4.1 Spektrogramm und Spektrum

Das Spektrogramm zerlegt das Signal in Blöcke der Länge $N$ (mit dem gewählten Fenster und der Überlappung), berechnet für jeden Block die DFT und zeigt den Pegel in dBFS als Farbe (Voreinstellung `plasma`: dunkel = leise, gelb = laut).

![Spektrogramm der Beispieldatei mit logarithmischer Frequenzachse (50 Hz bis 10 kHz) und mit **Auto** angepasstem Farbbereich (−105 bis −10 dB). Die Obertöne der drei Töne sind als waagerechte Linien zu sehen, der Gleitton als Kurve. Rechts das gemittelte Spektrum des gelben Bereichs (Welch, 81 Blöcke, schwarz) mit der Statistik je Frequenz.](bilder/anleitung_spektrogramm.png)

**Einstellungen in der Kopfzeile:**

- **$N$, Fenster, Überlappung:** wie in der Vorlesung. Großes $N$: feine Frequenzauflösung ($\Delta f = f_s/N$), grobe Zeitauflösung; kleines $N$ umgekehrt.
- **linear / logarithmisch:** Frequenzachse. Für Musik und Sprache ist logarithmisch meist besser.
- **f: … – … Hz** und **↺:** Frequenzbereich. Schneller: Mausrad über der Frequenzachse oder über dem Spektrum rechts (zoomen), mit Umschalt verschieben. **Strg + Ziehen** im Spektrogramm zieht ein Rechteck auf: Es wird zugleich Frequenzbereich, Bereich und Ansicht.
- **Farben: … – … dB:** welcher Pegel die dunkelste und die hellste Farbe bekommt. Die Griffe der Farbskala (7) tun dasselbe, Ziehen in der Mitte verschiebt beide. **Auto** passt den Bereich einmal an den sichtbaren Ausschnitt an (oben das Maximum, unten etwa der Rauschboden); **↺** stellt −120 … 0 dB wieder her.
- **Block / Spektrum:** blenden die Spur „Gewählter Block“ und das Spektrum rechts ein und aus.
- **des Blocks / des Bereichs (Welch):** Das Spektrum rechts zeigt entweder den gewählten Block oder den Mittelwert über alle Blöcke des gelben Bereichs (ohne Bereich: die ganze Datei), dazu die Statistik je Frequenz (Maximum, Perzentile, Minimum; Auswahl im Kontextmenü). Das gemittelte Spektrum ist viel ruhiger und eignet sich zum Ablesen von Rauschböden.

**Maus-Anzeige:** Über dem Spektrogramm zeigt das Programm Zeit, Frequenz, den Notennamen mit Abweichung in Cent (z. B. „A3 +0 ct“) und den Pegel an dieser Stelle; über dem Spektrum rechts Frequenz, Note und Pegel. Wo die Anzeige steht (*Ansicht → Maus-Anzeige im Spektrogramm*: an der Maus, in einer Zeile unter dem Spektrogramm, aus) und welcher Kammerton gilt (*Ansicht → Kammerton A4 für Notennamen*, Voreinstellung 440 Hz), stellen Sie im Menü *Ansicht* ein.

**So ist das Spektrum skaliert:** Ein Sinus mit dem Spitzenwert $\hat x$ erscheint als Linie mit dem Pegel $20\lg\hat x$ dBFS, unabhängig von $N$ und Fenster, wenn seine Frequenz genau auf eine Frequenzlinie fällt; dazwischen zeigt die Linie bis zu 1,4 dB weniger (Hann-Fenster). Ein voll ausgesteuerter Sinus liegt also bei 0 dBFS, ein Sinus mit Spitzenwert 0,5 bei −6 dBFS.

**Stolperfalle Rauschen:** Bei Rauschen hängt der angezeigte Pegel je Frequenzlinie von $N$ ab: Verdoppeln von $N$ senkt ihn um etwa 3 dB, weil sich dieselbe Leistung auf doppelt so viele Linien verteilt. Ein Ton bleibt dagegen gleich hoch. Vergleichen Sie Rauschpegel deshalb nur bei gleichem $N$ und gleichem Fenster (mehr dazu in Woche 3, Leistungsdichtespektrum).

**Farbschema** (Menü *Ansicht* oder Kontextmenü): Plasma (Standard), Viridis, Regenbogen, Hot, Grau, Schwarz/weiß (binär, Schwelle in der Mitte zwischen den Griffen).

### 4.2 Gewählter Block

Die $N$ Abtastwerte des gewählten Blocks, mit eigener Zeitachse in ms. Im Kontextmenü: **Mit dem Fenster multiplizieren** zeigt, was die DFT tatsächlich sieht. Mit **← / →** gehen Sie Block für Block weiter.

### 4.3 Wellenform

Der sichtbare Ausschnitt mit beiden Kanälen (links blau, rechts rot) und dem gewählten Block (grün). **Strg + Umschalt + Mausrad** vergrößert die Amplitude, damit Sie auch leise Stellen sehen (bis etwa −100 dBFS); zurück über das Kontextmenü. Das funktioniert genauso in der Übersicht und im gewählten Block.

Im Seitenfeld rechts stehen Dateiname, Format, Abtastrate, Kanäle, Dauer, der Ladeweg und Nummer und Zeit des gewählten Blocks.

### 4.4 RMS-Pegel

![RMS-Pegel der Beispieldatei (Blocklänge 100 ms). Schwarz der RMS-Wert je Block, farbig die Statistik von $|x|$ je Block (Maximum, Perzentile, Minimum). Rechts oben der RMS-Wert des gelben Bereichs.](bilder/anleitung_rms.png)

- **Schwarz:** RMS-Wert je Block in dBFS nach **AES17**: Ein voll ausgesteuerter Sinus hat 0 dBFS. (Ohne diese Konvention, also bezogen auf den Spitzenwert 1, wären es −3,0 dB.)
- **Farbig:** Statistik der Beträge $|x|$ innerhalb jedes Blocks: das Maximum (Spitzenpegel), Perzentile (z. B. 50 % = Median) und das Minimum. Auswahl per Rechtsklick. Der Abstand zwischen Maximum und RMS ist der Crest-Faktor in dB.
- **Blocklänge** (links in der Kopfzeile) und **Untergrenze**: Werte darunter (z. B. ein Minimum von 0, also $-\infty$ dB) werden auf der Untergrenze gezeichnet.
- **Bereich: … dBFS** (rechts oben): RMS-Wert des gelben Bereichs.
- **Referenz:** eine gestrichelte Linie, z. B. ein Zielpegel.
- **Kalibrierung:** „$x$ dBFS ≙ $y$ dB SPL“; dann zeigen Achse und Kurven Schalldruckpegel. **aus Bereich** übernimmt den RMS-Wert des gelben Bereichs als $x$, z. B. die Aufnahme eines Kalibrators mit 94 dB SPL. Kalibrierung und Referenz werden gespeichert, weil sie zum Messaufbau gehören.

---

## 5 Wiedergabe und Schleife

| | Taste | Wirkung |
|---|---|---|
| ▶ / ❚❚ | **Leertaste** | Abspielen ab dem Cursor; noch einmal: Pause, danach geht es an derselben Stelle weiter |
| ■ | **Esc** | Stopp, zurück zum Cursor; im Stillstand: Bereich aufheben |
| ⟳ | **L** | Schleife über den gelben Bereich ein/aus |
| [▮] | **B** | gewählter Block wird Bereich |

- **Schleife:** Der Bereich wird **ohne Lücke** wiederholt. Ohne Schleife spielt das Programm einfach weiter und beachtet den Bereich nicht.
- **5 ms Überblendung:** Ohne (Voreinstellung) hören Sie genau die periodische Fortsetzung des Bereichs, so wie die DFT einen Block sieht; mit Überblendung wird die Nahtstelle geglättet.
- **Wiedergabe folgt Auswahl** (Voreinstellung an): Ein neu gewählter Bereich setzt den Cursor an seinen Anfang, und eine laufende Wiedergabe springt dorthin. Zusammen mit **B** und **← / →** hören Sie so **Block für Block** in der Schleife durch.
- **Ansicht folgt:** Der Ausschnitt scrollt mit der Abspielmarke mit.
- **Lautstärke:** −40 bis 0 dB, Voreinstellung −12 dB. Lauter als die Datei wird es nie. **Vorsicht mit Kopfhörern** bei Testsignalen: erst leise beginnen.
- **Abtastraten:** Kann Ihre Soundkarte die Rate der Datei nicht (z. B. 8 kHz), rechnet das Programm nur für die Wiedergabe um; die Statusleiste zeigt das an. Alle Anzeigen bleiben bei den Originaldaten.

**Was die Schleife hörbar macht** (zum Ausprobieren mit eigenen Testdateien):

| Schleife über … | Was Sie hören |
|---|---|
| 1-kHz-Sinus, genau 10 Perioden (10 ms) | durchgehender Ton ohne Knacken |
| 1-kHz-Sinus, 10,5 Perioden | Knacken mit 95,2 Hz: Sprung an der Nahtstelle; die Ursache des Leckeffekts |
| einen Block mit $N = 1024$ bei $f_s = 48$ kHz | Brummen mit $f_s/N = 46{,}875$ Hz $= \Delta f$: die DFT sieht den Block als periodisch |
| 50 ms Lüftergeräusch, dann 50 ms Sprache | Lüfter klingt fast unverändert, Sprache wird zu einem starren Ton: Stationarität |

---

## 6 Rezepte für typische Aufgaben

**Frequenz eines Tons bestimmen.** Block im Ton anklicken, Maus über die Spitze im Spektrum rechts halten: Frequenz, Note und Pegel stehen an der Maus. Genauer wird es mit größerem $N$ (feinere Frequenzlinien). Für Obertöne die Frequenzachse auf logarithmisch stellen.

**Pegel eines Abschnitts messen.** Abschnitt als Bereich ziehen; der RMS-Wert steht rechts oben in der Spur RMS-Pegel. Den Spitzenpegel zeigt die rote Kurve „Max“.

**Rauschboden bestimmen.** Eine ruhige Stelle (oder die ganze Datei) als Bereich wählen, rechts **des Bereichs (Welch)** einstellen, im Spektrogramm **Auto** drücken. Im gemittelten Spektrum (schwarz) den Pegel ablesen und $N$ dazu notieren (Stolperfalle in Abschnitt 4.1).

**Übersteuerung (Clipping) finden.** In der Spur RMS-Pegel die Kurve „Max“ ansehen: Wo sie an 0 dBFS anstößt, ist die Datei voll ausgesteuert. In der Wellenform hineinzoomen (Strg + Mausrad): Abgeschnittene Spitzen sind flach. Im Spektrogramm erscheinen dort zusätzliche Obertöne.

**Unterschied zwischen links und rechts.** In der Wellenform beide Kanäle vergleichen (blau, rot). Im Menü *Ansicht → Analysekanal* nacheinander links und rechts wählen. Zum Anhören: Wiedergabe *Seite (L−R)/2*: Bei einer Mono-Aufnahme ist dann nichts zu hören.

**Einen Block genau ansehen und anhören.** Block anklicken, **B** (Block wird Bereich), **L** (Schleife), **Leertaste**. Mit **← / →** weiter; die Schleife wandert mit.

**Bild für ein Protokoll.** *Datei → Ansicht als PNG exportieren…* speichert den sichtbaren Fensterinhalt (Übersicht und Spuren, ohne Menü und Transportleiste) als Bild.

---

## 7 Tastatur und Maus

**F1** (Menü *Hilfe → Tastatur und Maus*) zeigt alle Tasten und Mausgesten auf einer Seite, nach Aufgaben geordnet. Unter macOS steht ⌘ statt Strg. Die wichtigsten:

| Aktion | Wirkung |
|---|---|
| Mausrad | Spuren scrollen |
| Strg + Mausrad | Zeit zoomen (um die Mausposition) |
| Umschalt + Mausrad | Zeit verschieben |
| Pos1 | ganze Datei |
| Klick in eine Spur | Block wählen |
| Ziehen in einer Spur | Bereich wählen |
| Umschalt + Klick | Cursor setzen |
| 1, 2, 3, 4 | Cursor an den Anfang von Datei, Bereich, Ansicht, Block |
| ← / → | vorheriger / nächster Block |
| Mausrad über Frequenzachse oder Spektrum | Frequenz zoomen (mit Umschalt: verschieben) |
| Strg + Ziehen im Spektrogramm | Rechteck: Frequenzbereich, Bereich und Ansicht |
| Strg + Umschalt + Mausrad | Amplitude zoomen (Wellenformen) |
| Leertaste | Abspielen / Pause |
| Esc | Stopp; im Stillstand: Bereich aufheben |
| L | Schleife |
| B | gewählter Block als Bereich |
| Rechtsklick auf eine Spur | Einstellungen der Spur, Spur ausblenden |

---

## 8 Probleme und Lösungen

| Problem | Lösung |
|---|---|
| Windows: „Der Computer wurde durch Windows geschützt“ | *Weitere Informationen → Trotzdem ausführen* (Abschnitt 1.1) |
| macOS: „kann nicht geöffnet werden“ oder „wurde blockiert“ | Abschnitt 1.2, Schritt 3 |
| macOS: App startet auf einem Intel-Mac nicht | Das Paket ist nur für Apple Silicon; aus dem Quelltext installieren (Abschnitt 1.4) |
| Kein Ton | Lautstärke in der Transportleiste (−12 dB ist die Voreinstellung) und am System prüfen; Wiedergabekanal *Seite* ist bei Mono-Dateien still; Ausgabegerät im System wählen und das Programm neu starten |
| Meldung „Wiedergabe nicht möglich“ | Ein anderes Programm belegt die Soundkarte exklusiv, oder es ist kein Ausgabegerät da. Unter Linux aus dem Quelltext: `libportaudio2` installieren |
| Die Abspielmarke läuft dem Ton voraus (z. B. mit Bluetooth-Kopfhörern) | *Ansicht → Verzögerung der Abspielmarke (… ms)…*: zusätzliche Verzögerung eingeben (Bluetooth typisch 150–250 ms) |
| Knackser oder Aussetzer | Andere Programme schließen; die Statusleiste zählt Aussetzer mit |
| „… ist … s lang. Version 1.0 öffnet Dateien bis 600 s.“ | Datei kürzen (z. B. in Audacity) |
| „… hat … Kanäle. Version 1.0 öffnet Mono- und Stereodateien.“ | auf Stereo heruntermischen (z. B. in Audacity) |
| „… konnte nicht gelesen werden“ | Format nicht unterstützt (z. B. M4A) oder Datei beschädigt; als WAV oder FLAC speichern |
| Spektrogramm fast einfarbig | **Auto** drücken oder den Farbbereich mit den Griffen der Farbskala anpassen |
| Spur verschwunden | Menü *Ansicht*: Spur wieder einschalten |

---

## 9 Fehler melden, mitmachen

**Fehler gefunden oder einen Wunsch?** Auf der GitHub-Seite unter **Issues** → *New issue* beschreiben: Was haben Sie getan, was ist passiert, was haben Sie erwartet? Dazu die Version (Fenstertitel oder *Hilfe → Über AudioAnalyzer*), Ihr Betriebssystem und wenn möglich die Datei oder ein Bildschirmfoto. Ohne GitHub-Konto: per Mail an die Lehrenden.

**Selbst eine Spur programmieren?** Die Anleitung [neue_spur.md](neue_spur.md) zeigt an einem durchgerechneten Beispiel, wie eine neue Merkmalsspur entsteht, von der Rechnung in `numpy` über die Tests bis zum Pull Request. Geplante Erweiterungen stehen im Versionsplan in [planAA.md](../planAA.md), Abschnitt 9.

---

*Die Bildschirmfotos dieser Anleitung erzeugt `tools/make_guide_screenshots.py` (ohne Bildschirm, mit der Beispieldatei `docs/bilder/beispiel_klang.wav`).*
