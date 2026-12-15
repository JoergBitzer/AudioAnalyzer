"""Help → Keyboard and mouse (F1): all shortcuts and mouse gestures on one page, grouped by task."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout


class ShortcutsDialog(QDialog):
    """Non-modal window with the shortcut tables; texts follow the current language (:meth:`retranslate`)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        lay = QVBoxLayout(self)
        lay.addWidget(self.browser)
        lay.addWidget(buttons)
        self.resize(720, 760)
        self.retranslate()

    def _keys(self):
        """Modifier names as printed on the keyboard (Qt's Ctrl is the Command key on macOS)."""
        ctrl = "⌘" if sys.platform == "darwin" else self.tr("Ctrl")
        return {"ctrl": ctrl, "shift": self.tr("Shift"), "wheel": self.tr("wheel"), "home": self.tr("Home")}

    def sections(self) -> list[tuple[str, list[tuple[str, str]]]]:
        k = self._keys()
        return [
            (self.tr("Playback"), [
                (self.tr("Space"), self.tr("Play from the cursor / pause (works everywhere in the window)")),
                ("Esc", self.tr("Stop, back to the cursor; when stopped: clear the region")),
                ("L", self.tr("Loop the region on/off")),
                ("B", self.tr("Selected block as region (loop one block)")),
                (self.tr("Play follows selection"),
                 self.tr("When the selection changes, the cursor moves to its start and playback jumps there")),
            ]),
            (self.tr("Cursor (black line = playback start)"), [
                (self.tr("{shift} + click").format(**k), self.tr("Set the cursor (in every track and the overview)")),
                ("1", self.tr("Cursor to the start of the file")),
                ("2", self.tr("Cursor to the start of the region (yellow)")),
                ("3", self.tr("Cursor to the start of the view")),
                ("4", self.tr("Cursor to the start of the selected block")),
            ]),
            (self.tr("Region and block"), [
                (self.tr("Click in a track"), self.tr("Select the block at this time")),
                (self.tr("Drag in a track"), self.tr("Select a region (yellow)")),
                ("← / →", self.tr("Previous / next block")),
                (self.tr("Overview, lower half"), self.tr("Click: block; drag: region")),
            ]),
            (self.tr("View and zoom"), [
                (k["wheel"].capitalize(), self.tr("Scroll the track area")),
                (self.tr("{ctrl} + {wheel}").format(**k), self.tr("Zoom in time")),
                (self.tr("{shift} + {wheel}").format(**k), self.tr("Move in time")),
                (self.tr("{ctrl} + {shift} + {wheel}").format(**k),
                 self.tr("Zoom the amplitude of the waveform displays")),
                (k["home"], self.tr("Show the whole file")),
                (self.tr("Overview, upper half"),
                 self.tr("Drag the blue frame: move the view; drag its edges: zoom; click: centre the view")),
            ]),
            (self.tr("Spectrogram"), [
                (self.tr("{ctrl} + drag").format(**k),
                 self.tr("Rectangle: sets frequency range, region and view at once")),
                (self.tr("{wheel} over the frequency axis or the side spectrum").format(**k),
                 self.tr("Zoom frequency ({shift}: move)").format(**k)),
                (self.tr("Handles of the colour bar"), self.tr("dB range of the colours")),
                (self.tr("Mouse over the spectrogram"),
                 self.tr("Time, frequency, note name and level (View → Mouse information in the spectrogram)")),
                (self.tr("Buttons Block / Spectrum"), self.tr("Show or hide the selected block and the side spectrum")),
            ]),
            (self.tr("Everywhere"), [
                (self.tr("Right-click a track"), self.tr("Track settings (parameters, statistics, hide)")),
                (self.tr("Drop a file onto the window"), self.tr("Open it")),
                ("F1", self.tr("This overview")),
            ]),
        ]

    def html(self) -> str:
        heading = self.tr("Keyboard and mouse")
        parts = [f"<h2>{heading}</h2>"]
        for title, rows in self.sections():
            parts.append(f"<h3>{title}</h3><table cellspacing='0' cellpadding='4' width='100%'>")
            for key, effect in rows:
                parts.append(f"<tr><td width='38%'><b>{key}</b></td><td>{effect}</td></tr>")
            parts.append("</table>")
        return "".join(parts)

    def retranslate(self):
        self.setWindowTitle(self.tr("Keyboard and mouse"))
        self.browser.setHtml(self.html())
