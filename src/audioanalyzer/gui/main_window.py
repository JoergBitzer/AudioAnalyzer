"""Main window: transport bar, overview, scrollable track area, menus, drag and drop, playback."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QLabel, QMainWindow, QMessageBox, QScrollArea,
                               QSlider, QToolBar, QVBoxLayout, QWidget)

from .. import __version__, i18n
from ..audio_io import AudioLoadError, LoadErrorKind, load
from ..playback import ChannelMode, LoopTransition
from ..playback.transport import GAIN_DEFAULT_DB, GAIN_MAX_DB, GAIN_MIN_DB
from . import icons
from .state import AnalysisChannel, ViewState
from .tracks import BlockRow, Overview, RmsRow, SpectrogramRow, TimePlot, WaveformRow, fmt_num

FILE_FILTER = "Audio (*.wav *.flac *.ogg *.mp3 *.WAV *.FLAC *.OGG *.MP3)"


class MainWindow(QMainWindow):
    def __init__(self, output_factory=None):
        """``output_factory(data, fs)`` creates the playback output; the default uses the sound card."""
        super().__init__()
        self.state = ViewState()
        self._output_factory = output_factory
        self.output = None
        screen = QApplication.primaryScreen()
        if screen is not None:                     # fit the window onto the screen
            g = screen.availableGeometry()
            self.resize(min(1400, int(0.92 * g.width())), min(950, int(0.88 * g.height())))
        else:
            self.resize(1400, 950)
        self.setAcceptDrops(True)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.overview = Overview(self.state)
        lay.addWidget(self.overview)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.track_layout = QVBoxLayout(inner)
        self.track_layout.setContentsMargins(0, 0, 0, 0)
        self.rows = {"spectrogram": SpectrogramRow(self.state, self.scroll),
                     "block": BlockRow(self.state, self.scroll),          # belongs to the spectrogram: directly below it
                     "waveform": WaveformRow(self.state, self.scroll),
                     "rms": RmsRow(self.state, self.scroll)}
        from .. import lanes                       # additional feature lanes (lanes/__init__.py, LANES)
        for cls in lanes.LANES:
            if cls.KEY in self.rows:
                raise ValueError(f"lane key {cls.KEY!r} is used twice")
            self.rows[cls.KEY] = cls(self.state, self.scroll)
        self.rows["spectrogram"].block_row_toggled.connect(lambda on: self._set_track_visible("block", on))
        self.rows["spectrogram"].colormap_changed.connect(lambda k: self._on_colormap_changed(k))
        self.rows["spectrogram"].hover_mode_changed.connect(
            lambda m: [a.setChecked(k == m) for k, a in self.hover_actions.items()])
        for key, row in self.rows.items():
            self.track_layout.addWidget(row)
            row.hide_requested.connect(lambda k=key: self._set_track_visible(k, False))
        self.track_layout.addStretch(1)
        self.scroll.setWidget(inner)
        lay.addWidget(self.scroll, 1)
        self.setCentralWidget(central)

        self._build_transport_bar()
        self._build_menus()
        self.status = QLabel()
        self.statusBar().addWidget(self.status, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(33)                 # about 30 frames per second
        self.timer.timeout.connect(self._tick)
        self.state.region_changed.connect(self._on_region)
        self.state.cursor_changed.connect(self._on_cursor)
        self.state.block_changed.connect(self._on_block_selected)
        self._prev_block = None              # (start, end) in samples of the previously selected block
        self._loading = False
        self.state.a4_changed.connect(lambda _hz: self.retranslate())
        self.retranslate()

    # ------------------------------------------------------------------ building
    def _build_transport_bar(self):
        tb = QToolBar()
        tb.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        tb.setIconSize(QSize(26, 26))
        self.act_play = QAction(icons.play(), "", self)
        self.act_play.triggered.connect(self.play)
        self.act_pause = QAction(icons.pause(), "", self)
        self.act_pause.triggered.connect(self.pause)
        self.act_stop = QAction(icons.stop(), "", self, shortcut=QKeySequence(Qt.Key.Key_Escape))
        self.act_stop.triggered.connect(self.stop_or_clear)
        self.act_loop = QAction(icons.loop(), "", self, checkable=True, shortcut=QKeySequence(Qt.Key.Key_L))
        self.act_loop.toggled.connect(self._on_loop)
        self.act_block_region = QAction(icons.block_region(), "", self, shortcut=QKeySequence(Qt.Key.Key_B))
        self.act_block_region.triggered.connect(self.block_as_region)
        for a in (self.act_play, self.act_pause, self.act_stop, self.act_loop):
            tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.act_block_region)
        # Space = play/pause everywhere in the window. Not a QAction shortcut: a focused spin box, check box or
        # button would take the key first. An application event filter sees it before any widget.
        QApplication.instance().installEventFilter(self)
        self.chk_crossfade = QCheckBox()
        self.chk_crossfade.toggled.connect(self._on_transition)
        tb.addWidget(self.chk_crossfade)
        tb.addSeparator()
        self.lbl_channel = QLabel()
        tb.addWidget(self.lbl_channel)
        self.cmb_channel = QComboBox()
        self.cmb_channel.currentIndexChanged.connect(self._on_channel_mode)
        tb.addWidget(self.cmb_channel)
        self.lbl_gain = QLabel()
        tb.addWidget(self.lbl_gain)
        self.sld_gain = QSlider(Qt.Orientation.Horizontal)
        self.sld_gain.setRange(int(GAIN_MIN_DB), int(GAIN_MAX_DB))
        self.sld_gain.setValue(int(GAIN_DEFAULT_DB))
        self.sld_gain.setFixedWidth(140)
        self.sld_gain.valueChanged.connect(self._on_gain)
        tb.addWidget(self.sld_gain)
        self.lbl_gain_value = QLabel()
        tb.addWidget(self.lbl_gain_value)
        self.chk_follow_sel = QCheckBox()
        self.chk_follow_sel.setChecked(QSettings().value("playback/follow_selection", True, bool))
        self.chk_follow_sel.toggled.connect(lambda on: QSettings().setValue("playback/follow_selection", on))
        tb.addWidget(self.chk_follow_sel)
        # the selection changes continuously while it is dragged: follow it when it has been still for 150 ms
        self._sel_timer = QTimer(self)
        self._sel_timer.setSingleShot(True)
        self._sel_timer.setInterval(150)
        self._sel_timer.timeout.connect(self._on_selection_settled)
        self.chk_follow = QCheckBox()
        tb.addWidget(self.chk_follow)
        self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        tb2 = QToolBar()
        tb2.setMovable(False)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb2)
        self.lbl_time = QLabel()
        self.lbl_time.setMinimumWidth(380)
        tb2.addWidget(self.lbl_time)

    def _build_menus(self):
        mb = self.menuBar()
        self.menu_file = mb.addMenu("")
        self.act_open = self.menu_file.addAction("", self.open_dialog, QKeySequence.StandardKey.Open)
        self.menu_recent = self.menu_file.addMenu("")
        self.menu_recent.aboutToShow.connect(self._fill_recent)
        self.act_export = self.menu_file.addAction("", self.export_png)
        self.menu_file.addSeparator()
        self.act_quit = self.menu_file.addAction("", self.close, QKeySequence.StandardKey.Quit)
        self.menu_view = mb.addMenu("")
        self.track_actions = {}
        for key in self.rows:
            a = self.menu_view.addAction("")
            a.setCheckable(True)
            a.setChecked(True)
            a.toggled.connect(lambda on, k=key: self._set_track_visible(k, on))
            self.track_actions[key] = a
        self.menu_view.addSeparator()
        self.menu_channel = self.menu_view.addMenu("")
        self.channel_group = QActionGroup(self)
        self.channel_actions = {}
        for ch in (AnalysisChannel.MID, AnalysisChannel.LEFT, AnalysisChannel.RIGHT):
            a = self.menu_channel.addAction("")
            a.setCheckable(True)
            a.setChecked(ch == self.state.channel)
            a.triggered.connect(lambda _=False, c=ch: self.state.set_channel(c))
            self.channel_group.addAction(a)
            self.channel_actions[ch] = a
        self.menu_hover = self.menu_view.addMenu("")
        self.hover_group = QActionGroup(self)
        self.hover_actions = {}
        for mode, _ in SpectrogramRow.HOVER_MODES:
            act = self.menu_hover.addAction("")
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, m=mode: self.rows["spectrogram"].set_hover_mode(m))
            self.hover_group.addAction(act)
            self.hover_actions[mode] = act
        self.act_a4 = self.menu_view.addAction("", lambda: self.rows["spectrogram"].ask_a4())
        self.playhead_delay_ms = QSettings().value("playback/playhead_delay_ms", 0.0, float)
        self.act_delay = self.menu_view.addAction("", self.ask_playhead_delay)
        self.menu_cmap = self.menu_view.addMenu("")
        self.cmap_group = QActionGroup(self)
        self.cmap_actions = {}
        from .tracks import COLORMAPS
        for key in COLORMAPS:
            act = self.menu_cmap.addAction("")
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, k=key: self._set_colormap(k))
            self.cmap_group.addAction(act)
            self.cmap_actions[key] = act
        self.act_zoom_all = self.menu_view.addAction("", lambda: self.state.set_view(0, self.state.duration),
                                                     QKeySequence(Qt.Key.Key_Home))
        self.act_prev_block = self.menu_view.addAction("", lambda: self.state.step_block(-1),
                                                       QKeySequence(Qt.Key.Key_Left))
        self.act_next_block = self.menu_view.addAction("", lambda: self.state.step_block(+1),
                                                       QKeySequence(Qt.Key.Key_Right))
        self.menu_cursor = self.menu_view.addMenu("")
        self.act_cur_file = self.menu_cursor.addAction("", self.state.cursor_to_file_start, QKeySequence(Qt.Key.Key_1))
        self.act_cur_region = self.menu_cursor.addAction("", self.state.cursor_to_region_start,
                                                         QKeySequence(Qt.Key.Key_2))
        self.act_cur_view = self.menu_cursor.addAction("", self.state.cursor_to_view_start, QKeySequence(Qt.Key.Key_3))
        self.act_cur_block = self.menu_cursor.addAction("", self.state.cursor_to_block_start,
                                                        QKeySequence(Qt.Key.Key_4))
        self.menu_lang = mb.addMenu("")
        self.lang_group = QActionGroup(self)
        for code in i18n.available_languages():
            a = self.menu_lang.addAction(i18n.language_name(code))
            a.setCheckable(True)
            a.setData(code)
            a.triggered.connect(lambda _=False, c=code: self.set_language(c))
            self.lang_group.addAction(a)
        self.menu_help = mb.addMenu("")
        self.act_shortcuts = self.menu_help.addAction("", self.show_shortcuts, QKeySequence(Qt.Key.Key_F1))
        self.menu_help.addSeparator()
        self.act_about = self.menu_help.addAction("", self.about)
        self.shortcuts_dialog = None

    def retranslate(self):
        """Set all texts (again) - called at start and after a language change."""
        self.setWindowTitle(self.tr("AudioAnalyzer {v}").format(v=__version__)
                            + (f" – {self.state.audio.path.name}" if self.state.audio else ""))
        self.act_play.setText(self.tr("Play from the cursor (Space)"))
        self.act_pause.setText(self.tr("Pause (Space)"))
        self.act_stop.setText(self.tr("Stop, back to the cursor (Esc); when stopped: clear the region"))
        self.act_loop.setText(self.tr("Loop the region (L)"))
        self.act_block_region.setText(self.tr("Selected block as region (B)"))
        self.act_prev_block.setText(self.tr("Previous block (←)"))
        self.act_next_block.setText(self.tr("Next block (→)"))
        self.menu_cursor.setTitle(self.tr("Cursor (playback start)"))
        self.act_cur_file.setText(self.tr("To the start of the file (1)"))
        self.act_cur_region.setText(self.tr("To the start of the region (2)"))
        self.act_cur_view.setText(self.tr("To the start of the view (3)"))
        self.act_cur_block.setText(self.tr("To the start of the selected block (4)"))
        self.menu_cursor.setToolTip(self.tr("Shift + click in a track or the overview sets the cursor"))
        self.chk_crossfade.setText(self.tr("5 ms crossfade"))
        self.lbl_channel.setText("  " + self.tr("Playback:") + " ")
        idx = self.cmb_channel.currentIndex()
        self.cmb_channel.blockSignals(True)
        self.cmb_channel.clear()
        for text, mode in ((self.tr("Stereo"), ChannelMode.STEREO), (self.tr("Left only"), ChannelMode.LEFT),
                           (self.tr("Right only"), ChannelMode.RIGHT), (self.tr("Mono (L+R)/2"), ChannelMode.MID),
                           (self.tr("Side (L−R)/2"), ChannelMode.SIDE)):
            self.cmb_channel.addItem(text, mode)
        self.cmb_channel.setCurrentIndex(max(idx, 0))
        self.cmb_channel.blockSignals(False)
        self.lbl_gain.setText("  " + self.tr("Volume:") + " ")
        self.chk_follow.setText(self.tr("View follows"))
        self.chk_follow_sel.setText(self.tr("Play follows selection"))
        self.chk_follow_sel.setToolTip(self.tr(
            "When the yellow selection changes, the cursor moves to its start and running playback jumps there. "
            "If the selection is the selected block (key B), it moves along with the arrow keys: loop block by block"))
        self.menu_file.setTitle(self.tr("&File"))
        self.act_open.setText(self.tr("&Open…"))
        self.menu_recent.setTitle(self.tr("Open &recent"))
        self.act_export.setText(self.tr("Export view as PNG…"))
        self.act_quit.setText(self.tr("&Quit"))
        self.menu_view.setTitle(self.tr("&View"))
        names = {"spectrogram": self.tr("Spectrogram and block spectrum"), "waveform": self.tr("Waveform"),
                 "block": self.tr("Selected block"), "rms": self.tr("RMS level")}
        for key, a in self.track_actions.items():
            a.setText(names[key] if key in names else self.rows[key].title_text())
        self.menu_cmap.setTitle(self.tr("Spectrogram colour map"))
        self.menu_hover.setTitle(self.tr("Mouse information in the spectrogram"))
        for mode, name in SpectrogramRow.HOVER_MODES:
            self.hover_actions[mode].setText(QCoreApplication.translate("SpectrogramRow", name))
            self.hover_actions[mode].setChecked(mode == self.rows["spectrogram"].hover_mode)
        self.act_delay.setText(self.tr("Playhead delay ({d} ms)…").format(d=fmt_num(self.playhead_delay_ms, 0)))
        self.act_a4.setText(self.tr("Reference pitch A4 for note names ({f} Hz)…").format(f=fmt_num(self.state.a4, 1)))
        from .tracks import COLORMAPS
        spec = self.rows["spectrogram"]
        for key, act in self.cmap_actions.items():
            act.setText(QCoreApplication.translate("SpectrogramRow", COLORMAPS[key][0]))
            act.setChecked(key == spec.colormap_key)
        self.menu_channel.setTitle(self.tr("Analysis channel"))
        self.channel_actions[AnalysisChannel.MID].setText(self.tr("Mono sum (L+R)/2"))
        self.channel_actions[AnalysisChannel.LEFT].setText(self.tr("Left"))
        self.channel_actions[AnalysisChannel.RIGHT].setText(self.tr("Right"))
        self.act_zoom_all.setText(self.tr("Show whole file (Home)"))
        self.menu_lang.setTitle(self.tr("&Language"))
        for a in self.lang_group.actions():
            a.setChecked(a.data() == self.language)
        self.menu_help.setTitle(self.tr("&Help"))
        self.act_shortcuts.setText(self.tr("Keyboard and mouse…"))
        self.act_about.setText(self.tr("About AudioAnalyzer"))
        if self.shortcuts_dialog is not None:
            self.shortcuts_dialog.retranslate()
        for row in self.rows.values():
            row.retranslate()
        self.overview.retranslate()
        self._on_gain(self.sld_gain.value())
        self._update_time_label()
        self._update_status()

    @property
    def language(self) -> str:
        return getattr(self, "_language", i18n.SOURCE_LANGUAGE)

    def set_language(self, code: str):
        self._language = i18n.install(QCoreApplication.instance(), code)
        i18n.save_language(self._language)
        self.retranslate()
        if self.state.audio is not None:
            self.state.params_changed.emit()
            self.state.block_changed.emit(self.state.block)

    # ------------------------------------------------------------------ files
    RECENT_MAX = 12

    @staticmethod
    def recent_files() -> list[str]:
        files = QSettings().value("recent_files", [], list) or []
        return [str(f) for f in files][:MainWindow.RECENT_MAX]

    def _remember(self, path):
        p = str(Path(path).resolve())
        files = [f for f in self.recent_files() if f != p]
        QSettings().setValue("recent_files", [p] + files[:self.RECENT_MAX - 1])

    def _fill_recent(self):
        """Fill the submenu when it opens: newest first; missing files are shown greyed out."""
        m = self.menu_recent
        m.clear()
        files = self.recent_files()
        if not files:
            a = m.addAction(self.tr("(no files yet)"))
            a.setEnabled(False)
            return
        for i, f in enumerate(files, 1):
            p = Path(f)
            a = m.addAction(f"&{i % 10}  {p.name}" if i <= 10 else p.name, lambda f=f: self.open_file(f))
            a.setToolTip(f)
            a.setStatusTip(f)
            if not p.exists():
                a.setEnabled(False)
                a.setText(a.text() + "  " + self.tr("(not found)"))
        m.setToolTipsVisible(True)
        m.addSeparator()
        m.addAction(self.tr("Clear list"), lambda: QSettings().setValue("recent_files", []))

    def open_dialog(self):
        start = QSettings().value("last_dir", str(Path.home()), str)
        path, _ = QFileDialog.getOpenFileName(self, self.tr("Open audio file"), start, FILE_FILTER)
        if path:
            QSettings().setValue("last_dir", str(Path(path).parent))
            self.open_file(path)

    def open_file(self, path) -> bool:
        try:
            audio = load(path)
        except AudioLoadError as exc:
            if getattr(self, "quiet", False):      # self-test: no dialog that would wait for a click
                print(self.load_error_text(exc), file=sys.stderr)
            else:
                QMessageBox.warning(self, self.tr("Cannot open file"), self.load_error_text(exc))
            return False
        self._close_output()
        self._loading = True                     # the first block selection must not move the cursor
        try:
            self.state.set_audio(audio)
        finally:
            self._loading = False
        self._remember(path)
        self.retranslate()
        return True

    def load_error_text(self, exc: AudioLoadError) -> str:
        d = exc.details
        name = exc.path.name
        if exc.kind is LoadErrorKind.TOO_LONG:
            return self.tr("{f} is {d} s long. Version 1.0 opens files up to {l} s.").format(
                f=name, d=fmt_num(d["duration"], 1), l=fmt_num(d["limit"], 0))
        if exc.kind is LoadErrorKind.TOO_MANY_CHANNELS:
            return self.tr("{f} has {c} channels. Version 1.0 opens mono and stereo files.").format(
                f=name, c=d["channels"])
        if exc.kind is LoadErrorKind.EMPTY:
            return self.tr("{f} contains no samples.").format(f=name)
        return self.tr("{f} could not be read (format not supported or file damaged).").format(f=name)

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        urls = [u for u in ev.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.open_file(urls[0].toLocalFile())

    def export_png(self, path: str | None = None):
        if path is None:
            start = str(Path(QSettings().value("last_dir", str(Path.home()), str)) / "view.png")
            path, _ = QFileDialog.getSaveFileName(self, self.tr("Export view as PNG"), start, "PNG (*.png)")
        if path:
            self.centralWidget().grab().save(path, "PNG")
        return path

    # ------------------------------------------------------------------ tracks
    def _set_colormap(self, key: str):
        self.rows["spectrogram"].set_colormap(key)

    def _on_colormap_changed(self, key: str):
        for k, act in self.cmap_actions.items():
            act.setChecked(k == key)

    def _set_track_visible(self, key: str, on: bool):
        self.rows[key].setVisible(on)
        a = self.track_actions[key]
        if a.isChecked() != on:
            a.setChecked(on)
        btn = self.rows["spectrogram"].btn_block
        if key == "block" and btn.isChecked() != on:
            btn.setChecked(on)

    # ------------------------------------------------------------------ playback
    def _ensure_output(self) -> bool:
        if self.output is not None:
            return True
        if self.state.audio is None:
            return False
        try:
            if self._output_factory is not None:
                self.output = self._output_factory(self.state.audio.data, self.state.fs)
            else:
                from ..playback.devices import SoundDeviceOutput
                self.output = SoundDeviceOutput(self.state.audio.data, self.state.fs)
        except Exception as exc:          # no sound card, device busy, PortAudio missing
            self.output = None
            QMessageBox.warning(self, self.tr("Playback not possible"),
                                self.tr("The audio output could not be opened:\n{e}").format(e=exc))
            return False
        t = self.output.transport
        t.gain_db = self.sld_gain.value()
        t.loop = self.act_loop.isChecked()
        t.transition = LoopTransition.CROSSFADE if self.chk_crossfade.isChecked() else LoopTransition.HARD
        t.channel_mode = self.cmb_channel.currentData() or ChannelMode.STEREO
        if self.state.region is not None:
            t.set_region(*self.state.region)
        self._update_status()
        return True

    def _close_output(self):
        if self.output is not None:
            self.timer.stop()
            try:
                self.output.close()
            except Exception:
                pass
            self.output = None
            self._show_position()

    def play(self):
        """Start at the cursor; after a pause, continue where playback stopped."""
        if not self._ensure_output():
            return
        tr = self.output.transport
        if tr.playing:
            return
        if not tr.paused:
            tr.set_position(self.state.cursor)
        tr.play()
        self.timer.start()

    def pause(self):
        if self.output is not None and self.output.transport.playing:
            self.output.transport.pause()

    def toggle_play(self):
        if self.output is not None and self.output.transport.playing:
            self.pause()
        else:
            self.play()

    def _on_cursor(self, sample: int):
        if self.output is not None and not self.output.transport.playing:
            self.output.transport.set_position(sample)      # a new cursor cancels a pause
        self._show_position()

    def _show_position(self):
        """Black line = current position: the cursor when stopped, the pause position, or the playhead."""
        if self.state.audio is None:
            self._set_playheads(None)
            return
        if self.output is not None:
            if self.output.transport.playing:
                return                                       # the timer moves the line
            t = self.output.transport.position / self.state.fs
        else:
            t = self.state.cursor / self.state.fs
        self._set_playheads(t)
        self._update_time_label(t)

    def stop_or_clear(self):
        """Esc: stop (also from a pause) and return to the cursor; when already stopped, clear the region."""
        tr = self.output.transport if self.output is not None else None
        if tr is not None and (tr.playing or tr.paused):
            tr.stop()
            if not tr.playing:
                self._show_position()
        elif self.state.region is not None:
            self.state.set_region(None)

    def _on_block_selected(self, index: int):
        """If the selection is exactly the previous block ("block as selection", key B), it moves to the new block."""
        st = self.state
        if st.audio is None:
            return
        new = (index * st.stft.hop, index * st.stft.hop + st.stft.block_len)
        prev, self._prev_block = self._prev_block, new
        if self._loading or not self.chk_follow_sel.isChecked() or prev == new:
            return
        if st.region is not None and tuple(st.region) == prev:
            st.set_region(new)

    def _on_selection_settled(self):
        """Play follows the selection: cursor to its start; running playback jumps there."""
        st = self.state
        if st.region is None or not self.chk_follow_sel.isChecked():
            return
        st.set_cursor(st.region[0])
        if self.output is not None and self.output.transport.playing:
            self.output.transport.jump_to(st.region[0])

    def block_as_region(self):
        if self.state.audio is None:
            return
        start = self.state.block * self.state.stft.hop
        self.state.set_region((start, start + self.state.stft.block_len))

    def _on_region(self, region):
        if region is not None and not self._loading:
            self._sel_timer.start()
        if self.output is not None:
            self.output.transport.set_region(*(region if region is not None else (None,)))
        self._update_time_label()

    def _on_loop(self, on: bool):
        if self.output is not None:
            self.output.transport.loop = on

    def _on_transition(self, on: bool):
        if self.output is not None:
            self.output.transport.transition = LoopTransition.CROSSFADE if on else LoopTransition.HARD

    def _on_channel_mode(self, _index: int):
        if self.output is not None and self.cmb_channel.currentData() is not None:
            self.output.transport.channel_mode = self.cmb_channel.currentData()

    def _on_gain(self, value: int):
        self.lbl_gain_value.setText(self.tr("{g} dB").format(g=value))
        if self.output is not None:
            self.output.transport.gain_db = value

    def _tick(self):
        if self.output is None:
            return
        playing = self.output.transport.playing
        pos = self.output.audible_position() if hasattr(self.output, "audible_position") \
            else self.output.transport.position
        if playing:                    # extra delay of the output that the driver does not report (e.g. Bluetooth)
            pos = max(0.0, pos - self.playhead_delay_ms / 1000 * self.state.fs)
        t = pos / self.state.fs
        self._set_playheads(t)          # also when paused or stopped: this is where playback (re)starts
        if playing and self.chk_follow.isChecked():
            s, e = self.state.view
            if not s <= t <= e:
                self.state.set_view(t, t + (e - s))
        self._update_time_label(t)
        self._update_status()
        if not playing:
            self.timer.stop()

    def _set_playheads(self, t):
        self.overview.set_playhead(t)
        for row in self.rows.values():
            if isinstance(getattr(row, "plot", None), TimePlot):
                row.plot.set_playhead(t)

    def _update_time_label(self, t: float | None = None):
        if self.state.audio is None:
            self.lbl_time.setText(self.tr("Open a file or drop it here"))
            return
        t = self.state.cursor / self.state.fs if t is None else t
        text = f"{fmt_time(t)} / {fmt_time(self.state.duration)}   " + self.tr("Cursor {c}").format(
            c=fmt_time(self.state.cursor / self.state.fs))
        if self.state.region is not None:
            a, b = (v / self.state.fs for v in self.state.region)
            text += "   " + self.tr("Region {a}–{b}").format(a=fmt_time(a), b=fmt_time(b))
        self.lbl_time.setText(text)

    def _update_status(self):
        a = self.state.audio
        if a is None:
            self.status.setText("")
            return
        parts = [self.tr("{fs} Hz, {fmt}, loaded with {l}").format(fs=a.fs, fmt=a.format, l=a.loader)]
        if self.output is not None and getattr(self.output, "resampled", False):
            parts.append(self.tr("playback resampled {a} → {b} Hz").format(a=a.fs, b=self.output.out_fs))
        if self.output is not None and self.output.transport.playing and hasattr(self.output, "latency_s"):
            parts.append(self.tr("output latency {l} ms").format(l=fmt_num(self.output.latency_s * 1000, 0)))
        if self.output is not None and getattr(self.output, "underflows", 0):
            parts.append(self.tr("dropouts: {n}").format(n=self.output.underflows))
        self.status.setText("   ·   ".join(parts))

    def show_shortcuts(self):
        """Help → Keyboard and mouse (F1): non-modal, stays open next to the main window."""
        if self.shortcuts_dialog is None:
            from .help import ShortcutsDialog
            self.shortcuts_dialog = ShortcutsDialog(self)
        self.shortcuts_dialog.show()
        self.shortcuts_dialog.raise_()
        self.shortcuts_dialog.activateWindow()

    def about(self):
        QMessageBox.about(self, self.tr("About AudioAnalyzer"), self.tr(
            "<b>AudioAnalyzer {v}</b><br>View and listen to audio files.<br><br>"
            "© 2026 Joerg Bitzer @ Jade University of Applied Sciences<br>MIT licence<br>"
            "<a href='https://github.com/JoergBitzer/AudioAnalyzer'>github.com/JoergBitzer/AudioAnalyzer</a>")
            .format(v=__version__))

    def eventFilter(self, obj, ev):
        if (ev.type() == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Space
                and ev.modifiers() == Qt.KeyboardModifier.NoModifier
                and QApplication.activeWindow() is self):
            if not ev.isAutoRepeat():
                self.toggle_play()
            return True
        return super().eventFilter(obj, ev)

    def ask_playhead_delay(self):
        """Extra delay of the black playhead, for outputs whose latency the driver does not report correctly."""
        from PySide6.QtWidgets import QInputDialog
        ms, ok = QInputDialog.getDouble(
            self, self.tr("Playhead delay"),
            self.tr("The playhead runs ahead of the sound? Enter the extra output delay in ms\n"
                    "(0 for most sound cards; Bluetooth headphones often 150–250 ms):"),
            self.playhead_delay_ms, 0.0, 1000.0, 0)
        if ok:
            self.playhead_delay_ms = ms
            QSettings().setValue("playback/playhead_delay_ms", ms)
            self.retranslate()

    def closeEvent(self, ev):
        QApplication.instance().removeEventFilter(self)
        self._close_output()
        super().closeEvent(ev)


def fmt_time(t: float) -> str:
    m, s = divmod(max(t, 0.0), 60)
    return f"{int(m):02d}:{fmt_num(s, 3).zfill(6)}"
