# Eine neue Spur bauen

Diese Anleitung zeigt Schritt für Schritt, wie Sie dem AudioAnalyzer eine eigene **Merkmalsspur** hinzufügen, also eine Zeile im Spurenbereich, die einen aus dem Signal berechneten Wert über der Zeit zeigt. Das Beispiel ist eine Spur **„Clipping und Lücken“**: Sie zeigt, wo ein Signal übersteuert ist und wo es digitale Stille (Aussetzer) enthält. Der Git-Ablauf vom ersten Klonen bis zum Pull Request ist mit beschrieben.

Die fertige Lösung des Beispiels liegt im Branch `beispiel/clip-luecken-spur` (nur dort, sie wird nicht nach main übernommen); alle Codeblöcke unten sind aus diesem Branch übernommen und laufen mit den Tests durch.

**Voraussetzungen:** Python ≥ 3.12, Git, ein GitHub-Konto (für den Pull Request), Grundkenntnisse in numpy. Qt-Kenntnisse brauchen Sie nicht: Alles, was mit Fenstern zu tun hat, erledigt die Basisklasse.

## Inhalt

1. [Wie eine Spur aufgebaut ist](#1-wie-eine-spur-aufgebaut-ist)
2. [Git, Teil 1: Projekt holen und Branch anlegen](#2-git-teil-1-projekt-holen-und-branch-anlegen)
3. [Das Merkmal genau festlegen](#3-das-merkmal-genau-festlegen)
4. [Die Rechnung in `dsp`](#4-die-rechnung-in-dsp)
5. [Tests für die Rechnung](#5-tests-für-die-rechnung)
6. [Die Spur-Klasse](#6-die-spur-klasse)
7. [Die Spur eintragen](#7-die-spur-eintragen)
8. [Übersetzung](#8-übersetzung)
9. [Ausprobieren und Test der Spur](#9-ausprobieren-und-test-der-spur)
10. [Git, Teil 2: Commit, Push, Pull Request](#10-git-teil-2-commit-push-pull-request)
11. [Checkliste vor dem Pull Request](#11-checkliste-vor-dem-pull-request)
12. [Typische Fehler](#12-typische-fehler)

---

## 1 Wie eine Spur aufgebaut ist

Eine Spur besteht aus zwei Teilen in zwei Dateien. Dazu kommt eine Zeile, die sie einträgt:

```
src/audioanalyzer/
├── dsp/clipping.py          ① Rechnung: reine numpy-Funktionen, ohne Qt, mit pytest geprüft
├── lanes/clip_gap.py        ② Spur: Unterklasse von FeatureLane, ruft ① auf und beschriftet
└── lanes/__init__.py        ③ eine Zeile: die Spur in LANES eintragen
tests/test_clipping.py       Tests für ① und ②
```

| Teil | Was Sie schreiben | Was Sie **nicht** schreiben müssen |
|---|---|---|
| ① `dsp` | das Verfahren als Funktion: Signal hinein, Zahlen heraus | – |
| ② `FeatureLane` | Titel, y-Achse, Parameter, `compute(x, fs)` → Kurven und Text | Zeitachse, Zoom, Cursor, Bereich, Abspielmarke, Maus-Bedienung, Rechnen im Hintergrund, Menüeintrag, Sprachwechsel, Fehleranzeige |
| ③ `LANES` | Import und eine Zeile in der Liste | – |

**Warum die Trennung?** Die Rechnung in ① können Sie ohne Fenster testen (schnell, auch in der CI), im Notebook der Vorlesung benutzen und mit der Formel aus dem Skript vergleichen. Die Spur in ② bleibt dadurch kurz.

**Was die Basisklasse für Sie tut** (`src/audioanalyzer/lanes/base.py`):

- Sie zeigt die Kurven auf der gemeinsamen Zeitachse; Zoomen, Verschieben, Bereich ziehen, Block wählen und Cursor setzen funktionieren wie in jeder Spur.
- Sie ruft `compute` **in einem Hintergrund-Thread** auf, wenn eine Datei geöffnet wird, der Analysekanal wechselt (*Ansicht → Analysekanal*) oder sich die Parameter Ihrer Spur ändern. Das Fenster bleibt dabei bedienbar.
- Sie trägt die Spur in *Ansicht* ein (ein- und ausblenden) und in das Kontextmenü („Spur ausblenden“).
- Wirft `compute` eine Ausnahme, erscheint die Fehlermeldung im Seitenfeld der Spur; das Programm läuft weiter.

## 2 Git, Teil 1: Projekt holen und Branch anlegen

**Regel des Projekts (Planung D12):** Jede Erweiterung entsteht auf einem eigenen Branch und kommt erst nach Durchsicht über einen Pull Request nach `main`. Auf `main` wird nicht direkt gearbeitet.

### 2.1 Projekt holen

*Studierende* haben keine Schreibrechte im Projekt. Sie arbeiten in einer eigenen Kopie (**Fork**):

1. Auf <https://github.com/JoergBitzer/AudioAnalyzer> oben rechts **Fork** → **Create fork**.
2. Den Fork klonen und das Original als zweite Quelle `upstream` eintragen:

```bash
git clone https://github.com/<IHR-KONTO>/AudioAnalyzer.git
cd AudioAnalyzer
git remote add upstream https://github.com/JoergBitzer/AudioAnalyzer.git
```

*Mitglieder des Projekts* klonen direkt: `git clone git@github.com:JoergBitzer/AudioAnalyzer.git`. Überall, wo unten `upstream` steht, heißt die Quelle bei Ihnen `origin`.

### 2.2 Umgebung einrichten und prüfen, dass alles läuft

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"                   # Windows: .venv\Scripts\pip install -e ".[test]"
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q   # Windows (PowerShell): $env:QT_QPA_PLATFORM="offscreen"; .venv\Scripts\python -m pytest -q
.venv/bin/audioanalyzer                              # das Programm starten
```

Alle Tests müssen grün sein, **bevor** Sie etwas ändern. Sonst wissen Sie später nicht, ob ein Fehler von Ihnen kommt.

### 2.3 Branch anlegen

Immer vom neuesten Stand von `main` aus:

```bash
git switch main
git pull upstream main            # Mitglieder: git pull
git switch -c feature/clip-luecken-spur
```

Namen: `feature/<kurzer-name>` für neue Funktionen, `fix/<kurzer-name>` für Fehlerbehebungen; Kleinbuchstaben, Bindestriche, keine Umlaute.

## 3 Das Merkmal genau festlegen

Bevor Sie programmieren, schreiben Sie auf, **was genau** berechnet wird. „Clipping erkennen“ ist keine Definition.

**Clipping (Übersteuerung):** Ein übersteuertes Signal wird vom Wandler oder einer Software bei Vollaussteuerung abgeschnitten. Die Welle bekommt ein flaches Dach: **mehrere aufeinanderfolgende** Abtastwerte liegen bei $\lvert x\rvert \approx 1$. Ein einzelner Wert bei Vollaussteuerung ist dagegen erlaubt (eine Spitze, die genau ausgesteuert ist).

> Definition: Ein Clipping-Ereignis sind mindestens `min_run` = 2 aufeinanderfolgende Abtastwerte mit $\lvert x\rvert \ge$ `threshold` (Voreinstellung 0,999).

**Lücke (digitale Stille):** Eine echte Aufnahme enthält immer etwas Rauschen; selbst eine „stille“ Aufnahme mit 24 bit hat kaum zwei gleiche Werte hintereinander. Eine längere Folge **exakter Nullen** entsteht durch Aussetzer (Puffer-Unterlauf), Schnitte oder eingefügte Stille.

> Definition: Eine Lücke sind mindestens `min_duration` (Voreinstellung 2 ms) mit $\lvert x\rvert \le$ `tolerance` (Voreinstellung 0, also exakt null).

Die Dauer ist in Sekunden angegeben, nicht in Abtastwerten, damit die Definition bei jeder Abtastrate dasselbe bedeutet. Die Nulldurchgänge eines Sinus sind keine Lücke: Dort ist höchstens ein einzelner Wert exakt 0.

**Darstellung:** Für jeden 50-ms-Block der Anteil (in %) der Abtastwerte, die zu einem Clipping-Ereignis bzw. zu einer Lücke gehören. Daneben ein Text: Anzahl der Ereignisse, das erste Ereignis, die längste Lücke.

| Parameter | Voreinstellung | einstellbar über |
|---|---|---|
| Schwelle `threshold` | 0,999 | Kontextmenü: 0,99 / 0,999 / 0,9999 |
| Mindestlänge Clipping `min_run` | 2 Abtastwerte | fest |
| kürzeste Lücke `min_duration` | 2 ms | Kontextmenü: 1 … 100 ms |
| Blocklänge der Kurven | 50 ms | fest |

## 4 Die Rechnung in `dsp`

Neue Datei `src/audioanalyzer/dsp/clipping.py`:

```python
"""Clipping and gaps (digital silence) in a signal.

* **Clipping:** at least ``min_run`` consecutive samples with ``|x| >= threshold``. A single sample at full scale
  can be a legal peak; a run of equal full-scale samples is the flat top of a clipped wave.
* **Gap:** at least ``min_duration`` seconds in which ``|x| <= tolerance`` (with tolerance 0: exactly zero). Real
  recordings always contain some noise; a long run of exact zeros is a dropout, a cut, or an edited-in silence.

Both return the runs as start indices and lengths (in samples), so the caller can count events, measure the longest
one, or turn them into a fraction per block for a display (:func:`fraction_per_block`).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Runs:
    """Runs of samples: ``starts[i]`` is the first sample of run i, ``lengths[i]`` its number of samples."""
    starts: np.ndarray
    lengths: np.ndarray

    def __len__(self) -> int:
        return len(self.starts)

    @property
    def total(self) -> int:
        """Number of samples in all runs together."""
        return int(self.lengths.sum())


def find_runs(mask: np.ndarray, min_length: int = 1) -> Runs:
    """Runs of ``True`` in a boolean array that are at least ``min_length`` samples long."""
    m = np.asarray(mask, dtype=bool).ravel()
    edges = np.diff(np.concatenate(([0], m.view(np.int8), [0])))   # +1: a run starts, -1: a run has ended
    starts = np.flatnonzero(edges == 1)
    lengths = np.flatnonzero(edges == -1) - starts
    keep = lengths >= max(1, int(min_length))
    return Runs(starts[keep], lengths[keep])


def detect_clipping(x: np.ndarray, threshold: float = 0.999, min_run: int = 2) -> Runs:
    """Runs of at least ``min_run`` samples with ``|x| >= threshold`` (``x`` normalised to full scale ±1)."""
    return find_runs(np.abs(x) >= threshold, min_run)


def detect_gaps(x: np.ndarray, fs: float, min_duration: float = 0.002, tolerance: float = 0.0) -> Runs:
    """Runs of at least ``min_duration`` seconds with ``|x| <= tolerance``."""
    return find_runs(np.abs(x) <= tolerance, int(np.ceil(min_duration * fs)))


def fraction_per_block(runs: Runs, n_samples: int, block_len: int) -> tuple[np.ndarray, np.ndarray]:
    """Share of samples (0 … 1) per block of ``block_len`` samples that lie in one of the runs.

    Returns the block centres (in samples) and the shares; the last block may be shorter."""
    d = np.zeros(n_samples + 1, dtype=np.int32)     # +1 where a run starts, -1 after it ends: no Python loop
    np.add.at(d, runs.starts, 1)
    np.add.at(d, runs.starts + runs.lengths, -1)
    mask = np.cumsum(d[:-1]) > 0
    starts = np.arange(0, n_samples, block_len)
    counts = np.add.reduceat(mask, starts) if n_samples else np.zeros(0)
    sizes = np.minimum(starts + block_len, n_samples) - starts
    return starts + sizes / 2, counts / sizes
```

**Erläuterungen:**

- **`find_runs` ohne Schleife.** Eine Python-Schleife über 10 Minuten Audio (28,8 Millionen Werte) dauert viele Sekunden. Der Trick: Man hängt vorn und hinten eine 0 an die Maske und bildet die Differenz. Wo sie +1 ist, beginnt ein Lauf; wo sie −1 ist, endet er:

  ```
  Maske        0 1 1 0 1 0 0 1 1 1
  gepolstert 0 0 1 1 0 1 0 0 1 1 1 0
  diff          0 +1 0 −1 +1 −1 0 +1 0 0 −1
  ```
  Starts bei 1, 4, 7; Enden bei 3, 5, 10; Längen 2, 1, 3.
- **`fraction_per_block`** arbeitet ebenfalls ohne Schleife über die Ereignisse: Es setzt +1 an jeden Anfang und −1 hinter jedes Ende und bildet die kumulative Summe. Dann zählt `np.add.reduceat` die markierten Werte je Block.
- **Rückgabe in Abtastwerten.** Die `dsp`-Funktionen kennen keine Spur. Die Umrechnung in Sekunden macht erst die Spur.
- **Docstrings und Bezeichner auf Englisch** (Planung D10), damit Beiträge aus anderen Ländern möglich sind. Kommentare dürfen kurz sein, sollen aber das *Warum* erklären.

## 5 Tests für die Rechnung

Testen Sie mit Signalen, deren richtige Antwort Sie **vorher ausrechnen** können. Neue Datei `tests/test_clipping.py` (die ersten sechs Tests):

```python
"""dsp.clipping: clipping and gaps, checked with signals whose answer is known."""
import numpy as np
import pytest

from audioanalyzer.dsp.clipping import detect_clipping, detect_gaps, find_runs, fraction_per_block
from conftest import sine

FS = 48000


def test_find_runs_starts_lengths_and_minimum_length():
    r = find_runs(np.array([0, 1, 1, 0, 1, 0, 0, 1, 1, 1], bool))
    assert r.starts.tolist() == [1, 4, 7] and r.lengths.tolist() == [2, 1, 3]
    r = find_runs(np.array([0, 1, 1, 0, 1, 0, 0, 1, 1, 1], bool), min_length=2)
    assert r.starts.tolist() == [1, 7] and r.total == 5
    assert len(find_runs(np.zeros(5, bool))) == 0


def test_clipped_sine_gives_one_run_per_half_wave():
    x = np.clip(sine(100, FS, 0.1, peak=2.0), -1, 1)  # 0.1 s of 100 Hz, 6 dB too loud: 20 half waves clipped
    r = detect_clipping(x)
    assert len(r) == 20
    # |2 sin| >= 1 for a third of each period: 160 samples per half wave (2 x 80)
    assert r.lengths == pytest.approx(160, abs=2)


def test_full_scale_peak_of_an_unclipped_sine_is_not_clipping():
    x = sine(1000, FS, 0.1, peak=1.0, phase=np.pi / 2)   # touches 1.0, but only one sample per peak
    assert len(detect_clipping(x, threshold=0.99999, min_run=2)) == 0


def test_gap_of_exact_zeros_is_found_but_not_short_zero_crossings():
    x = sine(440, FS, 1.0)
    x[24000:24480] = 0.0                               # 10 ms dropout
    r = detect_gaps(x, FS, min_duration=0.002)
    assert r.starts.tolist() == [24000] and r.lengths.tolist() == [480]
    assert len(detect_gaps(sine(440, FS, 1.0), FS)) == 0   # isolated zeros of the sine: no gap


def test_tolerance_finds_near_silence():
    x = sine(440, FS, 0.5)
    x[1000:2000] = 1e-6
    assert len(detect_gaps(x, FS)) == 0
    assert detect_gaps(x, FS, tolerance=1e-5).lengths.tolist() == [1000]


def test_fraction_per_block():
    x = np.ones(1000)
    x[100:300] = 0
    t, frac = fraction_per_block(detect_gaps(x, 1000, min_duration=0.01), len(x), 400)
    assert t.tolist() == [200, 600, 900]             # last block is 200 samples long
    assert frac.tolist() == [0.5, 0.0, 0.0]
```

**Woher kommen die Sollwerte?**

- **Halbwellen:** Ein Sinus mit Spitze 2, begrenzt auf ±1, ist übersteuert, solange $\lvert\sin\rvert \ge 0{,}5$ ist. Das gilt von 30° bis 150°, also auf 2/3 jeder Halbwelle. Bei 100 Hz und 48 kHz hat eine Halbwelle 240 Abtastwerte, davon sind 160 übersteuert. In 0,1 s gibt es 20 Halbwellen.
- **Lücke:** Die Werte 24 000 … 24 479 werden auf null gesetzt. Das ist genau eine Lücke von 480 Abtastwerten, also 10 ms.
- **Gegenproben:** Ein unverzerrter Sinus, der 1,0 genau berührt, darf **kein** Clipping melden. Ein Sinus mit seinen Nulldurchgängen darf **keine** Lücke melden. Gegenproben finden die meisten Fehler in Definitionen.

Ausführen, nur diese Datei:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests/test_clipping.py
```

> **Aus der Entstehung dieses Beispiels:** Der Halbwellen-Test schlug zuerst fehl, weil die Funktion `sine()` aus `tests/conftest.py` als Voreinstellung die Spitze 0,5 hat. `2 * sine(...)` war deshalb gerade eben voll ausgesteuert und nicht übersteuert. Die Rechnung war richtig, der Test falsch. Prüfen Sie bei einem roten Test immer beide Seiten.

## 6 Die Spur-Klasse

Neue Datei `src/audioanalyzer/lanes/clip_gap.py`:

```python
"""Lane "Clipping and gaps": share of clipped samples and of digital silence per block, with a summary.

Example lane of the guide ``docs/neue_spur.md``. The numerics are in :mod:`audioanalyzer.dsp.clipping`.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

from ..dsp.clipping import detect_clipping, detect_gaps, fraction_per_block
from ..gui.tracks import fmt_num                  # number with decimal comma in German
from .base import Curve, FeatureLane, LaneResult


class ClipGapLane(FeatureLane):
    KEY = "clip_gap"
    HEIGHT = 200
    Y_RANGE = (-5.0, 105.0)                        # percent, with a small margin

    THRESHOLDS = (0.99, 0.999, 0.9999)             # |x| from which a sample counts as full scale
    MIN_GAPS_MS = (1.0, 2.0, 5.0, 20.0, 100.0)     # shortest gap that is reported
    BLOCK_S = 0.05                                 # 50 ms blocks for the curves

    def __init__(self, state, scroll):
        self.threshold = 0.999                     # own parameters: before super().__init__
        self.min_gap_ms = 2.0
        super().__init__(state, scroll)

    def title_text(self) -> str:
        return self.tr("Clipping and gaps")

    def y_label(self):
        return self.tr("Share per block"), "%"

    def param_key(self) -> tuple:
        return (self.threshold, self.min_gap_ms)

    def compute(self, x: np.ndarray, fs: int) -> LaneResult:
        clips = detect_clipping(x, self.threshold)
        gaps = detect_gaps(x, fs, self.min_gap_ms / 1000)
        block = max(1, int(round(self.BLOCK_S * fs)))
        t, clip_share = fraction_per_block(clips, len(x), block)
        _, gap_share = fraction_per_block(gaps, len(x), block)
        curves = [Curve(t / fs, 100 * clip_share, self.tr("clipped"), "#d62728"),
                  Curve(t / fs, 100 * gap_share, self.tr("gap (digital silence)"), "#1f77b4")]
        lines = [self.tr("{n} clipping events, {s} samples").format(n=len(clips), s=clips.total)]
        if len(clips):
            lines.append(self.tr("first at {t} s").format(t=fmt_num(clips.starts[0] / fs, 3)))
        lines.append(self.tr("{n} gaps ≥ {d} ms").format(n=len(gaps), d=fmt_num(self.min_gap_ms, 0)))
        if len(gaps):
            i = int(np.argmax(gaps.lengths))
            lines.append(self.tr("longest {d} ms at {t} s").format(
                d=fmt_num(gaps.lengths[i] / fs * 1000, 1), t=fmt_num(gaps.starts[i] / fs, 3)))
        lines.append(self.tr("threshold |x| ≥ {th}").format(th=fmt_num(self.threshold, 4)))
        return LaneResult(curves, "<br>".join(lines))

    def fill_menu(self, menu: QMenu):
        sub = menu.addMenu(self.tr("Clipping threshold"))
        for th in self.THRESHOLDS:
            a = QAction(fmt_num(th, 4), sub, checkable=True, checked=th == self.threshold)
            a.triggered.connect(lambda _=False, th=th: self._set(threshold=th))
            sub.addAction(a)
        sub = menu.addMenu(self.tr("Shortest gap"))
        for ms in self.MIN_GAPS_MS:
            a = QAction(f"{fmt_num(ms, 0)} ms", sub, checkable=True, checked=ms == self.min_gap_ms)
            a.triggered.connect(lambda _=False, ms=ms: self._set(min_gap_ms=ms))
            sub.addAction(a)

    def _set(self, **params):
        for name, value in params.items():
            setattr(self, name, value)
        self.params_changed()
```

**Der Aufbau, Teil für Teil:**

| Element | Bedeutung |
|---|---|
| `KEY` | interner, eindeutiger Name (Kleinbuchstaben). Zwei Spuren mit demselben `KEY` → Fehlermeldung beim Start. |
| `HEIGHT` | Höhe der Spur in Pixeln. |
| `Y_RANGE` | feste y-Achse; `None` passt sie an die Daten an. Für Prozent ist eine feste Achse besser: Ein „0 %“ soll auch wie null aussehen. |
| `__init__` | **erst** die eigenen Parameter setzen, **dann** `super().__init__(state, scroll)`. Die Basisklasse ruft schon im Konstruktor `title_text()` und `y_label()` auf. |
| `title_text()` | Titel der Spur; immer über `self.tr(...)`, damit er übersetzt wird (Abschnitt 8). |
| `y_label()` | Beschriftung und Einheit der y-Achse. |
| `param_key()` | Tupel **aller** eigenen Parameter. Die Basisklasse rechnet nur neu, wenn sich dieses Tupel oder die Daten geändert haben. Fehlt hier ein Parameter, wirkt seine Änderung nicht. |
| `compute(x, fs)` | die eigentliche Arbeit. `x` ist der **Analysekanal** (Monosumme, links oder rechts, je nach *Ansicht → Analysekanal*), float32, normiert auf ±1; `fs` die Abtastrate. Gibt ein `LaneResult` zurück: eine Liste von `Curve` (Zeit **in Sekunden**, Werte, Name, Farbe, `style="line"` oder `"points"`) und einen Text für das Seitenfeld (einfaches HTML wie `<br>`, `<b>` erlaubt). |
| `fill_menu(menu)` | optional: Einträge im Kontextmenü (Rechtsklick auf die Spur). |
| `params_changed()` | nach jeder Parameteränderung aufrufen. Die Basisklasse rechnet dann im Hintergrund neu. |

**Zwei Regeln für `compute`:**

1. `compute` läuft in einem **Hintergrund-Thread**. Lesen Sie dort nur Attribute von `self`. Ändern Sie keine Bedienelemente (kein `setText`, kein `plot`). Das Zeichnen übernimmt die Basisklasse, sobald das Ergebnis da ist.
2. Rechnen Sie **vektorisiert** (numpy), siehe Abschnitt 4. Eine Datei von 10 Minuten muss in wenigen Sekunden durchlaufen.

**Zahlen im Text** formatieren Sie mit `fmt_num(wert, nachkommastellen)`. Diese Funktion setzt das Dezimalzeichen der eingestellten Sprache, im Deutschen also das Komma.

**Mono-Summe und Clipping:** Die Spur sieht den Analysekanal. Ist bei einer Stereodatei nur der linke Kanal übersteuert, liegt die Monosumme $(L+R)/2$ unter 1, und die Spur meldet nichts. Prüfen Sie Stereodateien deshalb mit *Analysekanal: Links* und *Rechts*. Das ist eine bewusste Vereinfachung des Beispiels. Eine Erweiterung könnte alle Kanäle prüfen; dafür bräuchte `compute` die Daten aller Kanäle.

## 7 Die Spur eintragen

In `src/audioanalyzer/lanes/__init__.py` die Klasse importieren und in `LANES` aufnehmen:

```python
"""Feature lanes: additional tracks built on :class:`~audioanalyzer.lanes.base.FeatureLane`.

Every lane in ``LANES`` appears below the built-in tracks, in this order. To add a lane: write the module
(e.g. ``lanes/my_feature.py``), import its class here and append it to ``LANES``. Guide: ``docs/neue_spur.md``.
"""
from __future__ import annotations

from .base import Curve, FeatureLane, LaneResult
from .clip_gap import ClipGapLane

LANES: list[type[FeatureLane]] = [
    ClipGapLane,
]

__all__ = ["LANES", "Curve", "FeatureLane", "LaneResult"]
```

Die Reihenfolge in `LANES` ist die Reihenfolge im Fenster, unter den eingebauten Spuren.

## 8 Übersetzung

Alle sichtbaren Texte stehen im Code auf Englisch in `self.tr("...")`. Die deutsche Übersetzung steht in `src/audioanalyzer/i18n/translations/audioanalyzer_de.ts`.

1. Neue Texte einsammeln und übersetzen lassen:

   ```bash
   .venv/bin/python tools/update_translations.py
   ```

   Die Ausgabe nennt die Zahl der unübersetzten Texte (`unfinished`).
2. Die `.ts`-Datei bearbeiten. Das geht mit **Qt Linguist** (`.venv/bin/pyside6-linguist src/audioanalyzer/i18n/translations/audioanalyzer_de.ts`) oder mit einem Texteditor. Jeder neue Text sieht so aus:

   ```xml
   <message>
       <source>Clipping and gaps</source>
       <translation type="unfinished"></translation>
   </message>
   ```

   Übersetzung eintragen und `type="unfinished"` entfernen:

   ```xml
       <translation>Clipping und Lücken</translation>
   ```
3. `tools/update_translations.py` noch einmal ausführen. Das Skript erzeugt die `.qm`-Datei, die das Programm lädt.

**Regeln** (ein Test in `tests/test_translations.py` prüft sie):

- Jeder Text im Code ist übersetzt.
- **Kein `self.tr` in einem f-String.** Platzhalter schreiben Sie so: `self.tr("first at {t} s").format(t=...)`. Das Übersetzungswerkzeug findet nur wörtliche Texte, und die Übersetzung darf die Platzhalter umstellen („erstes bei {t} s“).
- Der Kontext einer Übersetzung ist der **Klassenname**, hier `ClipGapLane`. Benennen Sie die Klasse um, müssen Sie die Übersetzungen neu einsammeln.

## 9 Ausprobieren und Test der Spur

### 9.1 Ansehen

```bash
.venv/bin/audioanalyzer datei_D.wav       # aus den Analyzer-Dateien zu Woche 1
```

`datei_D.wav` aus den Analyzer-Aufgaben der Woche 1 ist um 6 dB übersteuert. Die Spur zeigt bei jedem Anschlag eine rote Spitze. Im Seitenfeld steht „587 Clipping-Ereignisse, 1458 Abtastwerte“.

> Die Lösung zu Woche 1 nennt 2405 Werte mit $\lvert x\rvert \ge 0{,}999$. Die Spur zählt weniger, weil sie einzelne Werte bei Vollaussteuerung nicht als Clipping wertet (`min_run` = 2, Abschnitt 3). Beide Zahlen sind richtig, sie beantworten verschiedene Fragen. Solche Unterschiede gehören in die Beschreibung Ihrer Spur.

Eine Datei **mit Lücken** zum Ausprobieren erzeugen Sie so:

```bash
.venv/bin/python -c "
import numpy as np, soundfile as sf
fs = 48000
x = 0.1 * np.random.default_rng(0).standard_normal(5 * fs)   # 5 s Rauschen, sicher unter Vollaussteuerung
x[fs:fs + 480] = 0           # 10 ms Aussetzer bei 1 s
x[3 * fs:3 * fs + 48] = 0    # 1 ms bei 3 s: unter der Voreinstellung 2 ms
sf.write('luecken.wav', x, fs, subtype='PCM_24')"
.venv/bin/audioanalyzer luecken.wav
```

Erwartet: Mit der Voreinstellung wird eine Lücke gemeldet (10 ms bei 1,000 s). Mit *Rechtsklick → Kürzeste Lücke → 1 ms* sind es zwei.

### 9.2 Test der Spur im Fenster

Auch die Spur selbst bekommt einen Test. Er läuft ohne Bildschirm (`QT_QPA_PLATFORM=offscreen`):

```python
def test_clip_gap_lane_in_the_window(qtbot, write, monkeypatch):
    """The lane appears, finds the clipped half waves and the gap, and follows its own parameters."""
    from PySide6.QtWidgets import QMessageBox

    from audioanalyzer.gui.main_window import MainWindow
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    w = MainWindow()
    qtbot.addWidget(w)
    x = np.clip(sine(100, FS, 1.0, peak=2.0), -1, 1).astype(np.float32)   # 100 clipped half waves
    x[24000:24480] = 0                                                   # 10 ms gap
    assert w.open_file(write("clip.wav", x, FS, subtype="FLOAT"))
    lane = w.rows["clip_gap"]
    qtbot.waitUntil(lambda: lane.result is not None, timeout=5000)
    clip, gap = lane.result.curves
    assert np.max(gap.y) == pytest.approx(100 * 480 / 2400)               # 10 ms in a 50 ms block
    assert gap.t[np.argmax(gap.y)] == pytest.approx(0.525)
    assert np.mean(clip.y) == pytest.approx(100 * 2 / 3, abs=1)          # a 2/3 of the time at full scale
    from audioanalyzer.gui.tracks import fmt_num                         # decimal point or comma, as the system
    assert "1 gaps ≥ 2 ms" in lane.info.text()
    assert f"longest {fmt_num(10, 1)} ms at {fmt_num(0.5, 3)} s" in lane.info.text()
    assert "198 clipping events" in lane.info.text()                     # the gap removed one period (2 half waves)
    lane._set(min_gap_ms=20.0)                                           # 10 ms gap no longer counts
    qtbot.waitUntil(lambda: "0 gaps ≥ 20 ms" in lane.info.text(), timeout=5000)
```

- `qtbot.waitUntil(...)` wartet, bis die Rechnung im Hintergrund fertig ist.
- Zahlen im Text vergleichen Sie mit `fmt_num`. Je nach Spracheinstellung des Rechners steht dort ein Punkt oder ein Komma.

Zum Schluss **alle** Tests:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

## 10 Git, Teil 2: Commit, Push, Pull Request

### 10.1 Committen

Committen Sie in kleinen, abgeschlossenen Schritten: Jeder Commit lässt die Tests grün.

```bash
git status                       # was hat sich geändert?
git diff                         # genau ansehen, bevor es in den Commit geht
git add src/audioanalyzer/dsp/clipping.py tests/test_clipping.py
git commit -m "dsp: Clipping und Lücken erkennen (find_runs, detect_clipping, detect_gaps)"
git add src/audioanalyzer/lanes/clip_gap.py src/audioanalyzer/lanes/__init__.py \
        src/audioanalyzer/i18n/translations/ tests/test_clipping.py
git commit -m "Spur Clipping und Lücken"
```

**Commit-Nachricht:** erste Zeile kurz (≤ 72 Zeichen), sagt *was*; darunter nach einer Leerzeile bei Bedarf das *Warum*.

**Nicht committen:**

- `.venv/`, `build/`, `dist/` (stehen in `.gitignore`);
- Testdateien wie `luecken.wav`;
- die Versionsnummer in `src/audioanalyzer/__init__.py`. Die setzt der Betreuer beim Zusammenführen.

### 10.2 Hochladen und Pull Request

```bash
git push -u origin feature/clip-luecken-spur
```

Dann auf GitHub: Ihr Fork zeigt einen Hinweis **Compare & pull request**. Alternativ mit der GitHub-Kommandozeile: `gh pr create --base main`.

- **Ziel:** `JoergBitzer/AudioAnalyzer`, Branch `main`.
- **Titel:** was die Spur zeigt.
- **Beschreibung:**
  - die Definition aus Abschnitt 3;
  - wie Sie getestet haben;
  - ein Bildschirmfoto der Spur (*Datei → Ansicht als PNG exportieren*);
  - bekannte Grenzen, z. B. „nur Analysekanal“.

Die CI läuft im Projekt nur auf Anforderung (Planung D11). Ihre lokalen Tests sind deshalb die erste Prüfung; der Betreuer startet die CI vor dem Zusammenführen.

### 10.3 Änderungswünsche einarbeiten

Kommentare im Pull Request arbeiten Sie auf demselben Branch ein: ändern, committen, `git push`. Der Pull Request aktualisiert sich von selbst.

### 10.4 Neuen Stand von `main` übernehmen

Hat sich `main` inzwischen geändert, holen Sie den neuen Stand in Ihren Branch:

```bash
git fetch upstream
git merge upstream/main          # Mitglieder: git fetch && git merge origin/main
```

**Konflikte** entstehen fast immer an denselben drei Stellen, weil jede neue Spur sie berührt:

| Datei | Lösung |
|---|---|
| `lanes/__init__.py` | beide Importe und beide Einträge in `LANES` behalten |
| `audioanalyzer_de.ts` | Konfliktmarken entfernen und beide Blöcke behalten; dann `tools/update_translations.py` ausführen, das ordnet die Datei neu |
| `audioanalyzer_de.qm` (binär) | nicht von Hand lösen: `git checkout --theirs` auf die Datei, dann `tools/update_translations.py`, das erzeugt sie neu |

Danach `git add` auf die gelösten Dateien, Tests ausführen, `git commit`, `git push`.

### 10.5 Nach dem Zusammenführen

```bash
git switch main
git pull upstream main
git branch -d feature/clip-luecken-spur
```

## 11 Checkliste vor dem Pull Request

- [ ] Die Definition des Merkmals steht im Docstring der `dsp`-Datei (was genau, mit welchen Parametern, warum so).
- [ ] Die Rechnung liegt in `src/audioanalyzer/dsp/`, ist vektorisiert und ohne Qt.
- [ ] Tests mit vorher ausgerechneten Sollwerten, mindestens eine Gegenprobe, ein Test der Spur im Fenster.
- [ ] `param_key()` enthält alle eigenen Parameter; nach jeder Änderung wird `params_changed()` aufgerufen.
- [ ] `compute` ändert keine Bedienelemente und gibt Zeiten in Sekunden zurück.
- [ ] Alle Texte über `self.tr`, keine `tr` in f-Strings, deutsche Übersetzung vollständig.
- [ ] Zahlen im Text mit `fmt_num`.
- [ ] Die Spur ist mit einer Datei von 10 Minuten noch flott.
- [ ] Alle Tests grün: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q`.
- [ ] Ein Branch, ein Thema; Versionsnummer nicht geändert.

## 12 Typische Fehler

| Beobachtung | Ursache | Abhilfe |
|---|---|---|
| `AttributeError` beim Start, z. B. `'MyLane' object has no attribute 'threshold'` | `title_text()` oder `y_label()` benutzt einen Parameter, der erst nach `super().__init__` gesetzt wird | eigene Attribute **vor** `super().__init__(state, scroll)` setzen |
| Parameter im Menü geändert, Anzeige bleibt gleich | Parameter fehlt in `param_key()` oder `params_changed()` wird nicht aufgerufen | beides prüfen |
| Rote Fehlermeldung im Seitenfeld der Spur | Ausnahme in `compute` | der Text zeigt die letzten Zeilen des Tracebacks; Fall als Test nachbauen und in `dsp` beheben |
| Kurven stehen an der falschen Stelle oder sind gestaucht | Zeiten in Abtastwerten statt in Sekunden | `t / fs` |
| Fenster friert ein oder stürzt beim Rechnen ab | Bedienelement in `compute` geändert | in `compute` nur rechnen; Text über `LaneResult.summary` |
| Rechnung dauert bei langen Dateien sehr lange | Python-Schleife über Abtastwerte | mit numpy vektorisieren (Abschnitt 4) |
| `test_all_texts_translated` schlägt fehl | neue Texte nicht übersetzt | Abschnitt 8 |
| `test_no_literal_translation_inside_f_strings` schlägt fehl | `f"{self.tr('...')}"` | Text vorher in eine Variable, oder `.format` |
| `ValueError: lane key ... is used twice` | `KEY` schon vergeben | anderen `KEY` wählen |
