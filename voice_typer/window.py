"""The single control window: a mic toggle, a recalibrate icon and a gear.

The feature that makes the app usable without reading anything is that the
whole window changes color to report
what the pipeline is doing (green = hearing you, orange = transcribing,
white = typing). Those four colors are semantic signals rather than theming,
so unlike the rest of the styling they are fixed hex values.

The window is deliberately one row of controls and nothing else. Settings live
in a separate dialog (see settings_dialog.py): this window sits on top of
whatever you are dictating into, so every pixel it occupies covers up the real
work. The user sets its width by dragging the frame; the app itself never
resizes it after it first appears.
"""

from __future__ import annotations

import logging
import time

from PyQt6.QtCore import QSignalBlocker, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import (QApplication, QCheckBox, QHBoxLayout,
                             QSizePolicy, QSpacerItem, QStyle, QToolButton,
                             QVBoxLayout, QWidget)
from windowchrome import (apply_checkboxes, apply_frame,
                          close_markdown_windows)

from . import APP_NAME, UI_FONT_PX, messages
from .audio import MAX_PHRASE_DURATION_S, AudioRecorder, NoiseCalibrator
from .config import (DEFAULT_AUTO_ADJUST_SENSITIVITY,
                     DEFAULT_MIC_AUTO_OFF_TIMEOUT_S, DEFAULT_SILENCE_THRESHOLD,
                     DEFAULT_VOICE_THRESHOLD, DEFAULT_WINDOW_WIDTH,
                     VOICE_THRESHOLDS, get_input_devices, load_config, save_setting)
from .keyboard import close_keyboard_injector, get_keyboard_injector, type_text
from .settings_dialog import SettingsDialog

log = logging.getLogger(__name__)

# =============================================================================
# Styling
# =============================================================================

PHASE_COLORS = {
    "speech-detected": "#229954",
    "transcribing": "#CA6F1E",
    "typing": "#FFFFFF",
}

# The checkbox label runs at UI_FONT_PX and its indicator is enlarged by
# `windowchrome.apply_checkboxes()` (see _build_top_row), because this window
# is glanced at rather than read. The icons are sized to sit at the same
# visual weight rather than looking like afterthoughts next to it.
ICON_PX = 22
ICON_BUTTON_PX = 32
# Minimum space between the mic checkbox's label and the icon buttons.
LABEL_GAP_PX = 12


def build_stylesheet() -> str:
    """QSS for the window's controls -- set on each of them, never on the window.

    The phase *background* is not in here: it is the window's palette (see
    on_processing_phase_changed). `windowchrome`'s frame paints the window's
    background from the `Window` palette role, on a child widget covering the
    whole window, so a stylesheet background on the window is painted over.
    And a widget carrying a stylesheet stops passing its palette down to its
    children -- the frame's included -- which is why this sheet goes on the
    checkbox and the icon buttons rather than on the window. The selectors can still
    name the window as an ancestor, because a rule matches against the
    widget's parents wherever the sheet is set.

    The 'typing' phase forces text black because its background is white, and
    hangs off the window's dynamic `phase` property, so switching phase is a
    property set plus a repolish. Qt does not repaint child text just because
    the ancestor's background changed -- each child type has to be named.

    The indicator's *size* is deliberately not here. It was a
    `QCheckBox::indicator` rule and is now `windowchrome.apply_checkboxes()`,
    shared with the other apps -- see `windowchrome/README.md` §12, which is
    also where the reason it is a style and not a stylesheet lives. What
    remains this sheet's business is the font size.

    Checking the mic deliberately does *not* recolor the label. It used to go
    red (`color: #e53935`), which fought the window's own phase colors -- the
    background is already saying what the pipeline is doing, in three colors
    chosen for that job, and a fourth color on the text competed with it. So
    the label keeps the theme's foreground in every state, which is white on
    a dark desktop and black on a light one. Do not pin it to a hex value:
    the 'typing' phase paints the window white, and a hard-coded white label
    would vanish into it -- which is exactly what the rule below exists to
    prevent.
    """
    rules = [
        f"QCheckBox {{ font-size: {UI_FONT_PX}px; }}",
        f"QToolButton#iconButton {{ min-width: {ICON_BUTTON_PX}px;"
        f" min-height: {ICON_BUTTON_PX}px; border-radius: 4px; }}",
    ]

    # White background needs dark text on every child that draws any. The icon
    # buttons draw none: their icons are white pixmaps in every phase.
    rules.append('QWidget#voiceTyperWindow[phase="typing"] QCheckBox { color: #000000; }')
    return "\n".join(rules)


def keep_label_readable_when_disabled(checkbox: QCheckBox) -> None:
    """Draw a disabled checkbox's label in the theme's normal text color.

    Calibration disables the mic checkbox while the window is orange, and the
    theme's disabled text is a mid gray that all but vanishes into the orange
    -- the same orange is perfectly readable the rest of the time, with the
    normal text color. The disabled indicator still shows that the box is
    busy. Done in the palette rather than as a `:disabled` rule in the sheet,
    because a sheet color would have to be a hex value, and the label must
    keep the theme's foreground (see build_stylesheet).
    """
    palette = checkbox.palette()
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text,
                 QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role,
                         palette.color(QPalette.ColorGroup.Active, role))
    checkbox.setPalette(palette)


# =============================================================================
# Icons
# =============================================================================

# Symbolic icons first, and not only out of taste: a symbolic icon is a
# single-color silhouette carried in its alpha channel, so it can be painted
# white. The full-color fallbacks cannot -- painting Yaru's
# `preferences-system` turns the gear into a filled blob -- so those are used
# as they ship.
GEAR_SYMBOLIC = ("preferences-system-symbolic", "emblem-system-symbolic",
                 "applications-system-symbolic")
GEAR_FALLBACK = ("preferences-system", "emblem-system", "system-run")

# The recalibrate button. `microphone-sensitivity-*` is the freedesktop status
# icon for mic sensitivity -- the name of the setting this button serves -- and
# both Yaru and Adwaita ship it. The level bars and refresh arrows behind it
# are for themes that lack it.
RECALIBRATE_SYMBOLIC = ("microphone-sensitivity-medium-symbolic",
                        "multimedia-equalizer-symbolic", "view-refresh-symbolic")
RECALIBRATE_FALLBACK = ("audio-input-microphone", "view-refresh")

# The icons are white in every phase. The window's background changes color to
# report what the pipeline is doing, but the icons do not follow it -- one
# fixed color is all this window needs, and it is what the theme's own dark
# titlebar draws in.
ICON_COLOR = QColor("#FFFFFF")


def load_icon(
    symbolic_names: tuple[str, ...],
    fallback_names: tuple[str, ...],
    standard_pixmap: QStyle.StandardPixmap,
    dpr: float,
) -> QIcon:
    """Resolve a theme icon, painted white if it is safe to paint.

    A thin icon theme that has neither name still yields a usable icon via the
    Qt style, at the cost of not being white.
    """
    for name in symbolic_names:
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            return paint(icon, ICON_COLOR, dpr)
    for name in fallback_names:
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            return icon
    return QApplication.style().standardIcon(standard_pixmap)


def paint(icon: QIcon, color: QColor, dpr: float) -> QIcon:
    """Repaint a symbolic icon's silhouette in `color`.

    SourceIn keeps the alpha channel and replaces everything else, which is
    exactly a symbolic icon's shape. `dpr` is passed through so the pixmap is
    rendered at the screen's real resolution rather than upscaled.
    """
    source = icon.pixmap(QSize(ICON_PX, ICON_PX), dpr)
    tinted = QPixmap(source.size())
    tinted.setDevicePixelRatio(source.devicePixelRatio())
    tinted.fill(Qt.GlobalColor.transparent)

    painter = QPainter(tinted)
    painter.drawPixmap(0, 0, source)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(tinted.rect(), color)
    painter.end()
    return QIcon(tinted)


# =============================================================================
# Window
# =============================================================================


class VoiceTyperWindow(QWidget):
    """Small always-on-top-of-mind control panel for dictation."""

    def __init__(self) -> None:
        super().__init__()

        self.recorder: AudioRecorder | None = None
        self.is_recording = False
        self.config = load_config()
        self._active_phase: str | None = None
        self._settings_dialog: SettingsDialog | None = None
        self._calibrator: NoiseCalibrator | None = None

        # Auto-off timer state
        self._last_audio_detection_time: float | None = None

        # Scanned here rather than when the settings dialog is first opened.
        # The rescan tears down and reinitializes PortAudio, which is safe at
        # startup -- _auto_start_microphone has not run yet -- and decidedly
        # not safe later, with a capture stream open.
        self.input_devices = get_input_devices(rescan=True)

        self.setObjectName("voiceTyperWindow")
        self.setWindowTitle(APP_NAME)
        # windowchrome's title bar and border, in place of the system's. No
        # maximize button: the height is pinned to one row of controls, so
        # maximizing could only stretch the row across the screen. The frame
        # sets the window's contents margins, so it has to come before the
        # height is fixed from sizeHint() below, which includes them.
        apply_frame(self, maximize=False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(0)
        layout.addLayout(self._build_top_row())

        # The width is the user's: it starts at the saved width (400 by
        # default) and can be dragged down to what the controls need, the
        # title eliding as it goes. The height is pinned to the title bar and
        # the one row of controls, and is not saved.
        self.setFixedHeight(self.sizeHint().height())
        self.resize(self._get_window_width(), self.height())

        self._auto_off_timer = QTimer(self)
        self._auto_off_timer.setInterval(1000)
        self._auto_off_timer.timeout.connect(self._check_auto_off)

        QTimer.singleShot(0, self._auto_start_microphone)

    # -- construction ------------------------------------------------------

    def _build_top_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(4)

        self.mic_checkbox = QCheckBox("Enable Mic")
        self.mic_checkbox.setStyleSheet(build_stylesheet())
        # The enlarged indicator is windowchrome's, shared with the other
        # apps. It has to be applied to the widget rather than written into
        # build_stylesheet(); §12 of that README says why.
        apply_checkboxes(self.mic_checkbox)
        keep_label_readable_when_disabled(self.mic_checkbox)
        self.mic_checkbox.toggled.connect(self.on_mic_toggled)
        row.addWidget(self.mic_checkbox)

        # A fixed gap the expanding spacer below can't shrink away, so the
        # label keeps clear of the icon buttons even with the window dragged
        # to its narrowest.
        row.addSpacing(LABEL_GAP_PX)
        row.addItem(QSpacerItem(
            0, 0, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum
        ))

        # Re-measures the room's noise on demand. Only meaningful in
        # auto-adjust mode, so it is shown only then; the manual mode has its
        # own Auto-Calibrate button in Settings.
        self.recalibrate_button = self._icon_button(
            RECALIBRATE_SYMBOLIC, RECALIBRATE_FALLBACK,
            QStyle.StandardPixmap.SP_BrowserReload,
            "Recalibrate Mic Sensitivity", self._start_calibration,
        )
        # The hidden button keeps its space, so showing it never raises the
        # row's minimum width. Otherwise turning auto-adjust on with the window
        # dragged to its narrowest would make the window resize itself, which
        # it must never do. Hidden, the space just joins the spacer's gap.
        policy = self.recalibrate_button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.recalibrate_button.setSizePolicy(policy)
        self.recalibrate_button.setVisible(self._get_auto_adjust())
        row.addWidget(self.recalibrate_button)

        self.settings_button = self._icon_button(
            GEAR_SYMBOLIC, GEAR_FALLBACK,
            QStyle.StandardPixmap.SP_FileDialogDetailedView,
            "Settings", self.open_settings,
        )
        row.addWidget(self.settings_button)
        # No close button: the title bar already has one, at the same size, a
        # few pixels away. A second one only made the window wider.
        return row

    def _icon_button(self, symbolic, fallback, standard_pixmap, name, on_click) -> QToolButton:
        """A compact square icon-only button.

        The name doubles as tooltip and accessible name: an icon-only button
        with neither is invisible to a screen reader.
        """
        button = QToolButton()
        button.setObjectName("iconButton")
        button.setStyleSheet(build_stylesheet())
        button.setAutoRaise(True)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setIconSize(QSize(ICON_PX, ICON_PX))
        button.setToolTip(name)
        button.setAccessibleName(name)
        button.clicked.connect(on_click)

        button.setIcon(
            load_icon(symbolic, fallback, standard_pixmap, self.devicePixelRatioF())
        )
        return button

    # -- settings dialog ---------------------------------------------------

    def open_settings(self) -> None:
        """Show the settings dialog, reusing the one instance if it exists."""
        if self._settings_dialog is None:
            dialog = SettingsDialog(
                self,
                input_devices=self.input_devices,
                current_device=self.config.get("audio_device"),
                silence_threshold=self._get_silence_threshold(),
                auto_adjust=self._get_auto_adjust(),
                voice_threshold=self._get_voice_threshold(),
                auto_off_timeout=self._get_auto_off_timeout(),
            )
            dialog.audio_device_changed.connect(self.on_audio_device_changed)
            dialog.silence_threshold_changed.connect(self._update_silence_threshold)
            dialog.auto_adjust_changed.connect(self._update_auto_adjust)
            dialog.voice_threshold_changed.connect(self._update_voice_threshold)
            dialog.auto_off_timeout_changed.connect(self._update_auto_off_timeout)
            dialog.calibrate_requested.connect(self._start_calibration)
            # A launch-time calibration may already be running.
            dialog.set_calibrating(self._calibrator is not None)
            self._settings_dialog = dialog

        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    # -- phase display -----------------------------------------------------

    def on_processing_phase_changed(self, phase: str) -> None:
        """Repaint the window to match the pipeline's current phase."""
        target = phase if phase in PHASE_COLORS else None
        if self._active_phase == target:
            return
        self._active_phase = target

        # The background is the palette's `Window` role, which the frame
        # paints (see build_stylesheet). A palette with only that role set
        # leaves the rest to the theme; a default-constructed one sets nothing,
        # handing the idle window back to the theme's own color.
        palette = QPalette()
        if target:
            palette.setColor(QPalette.ColorRole.Window, QColor(PHASE_COLORS[target]))
        self.setPalette(palette)

        self.setProperty("phase", target or "")
        # Qt only re-evaluates property-based selectors on a repolish, and a
        # repolish reaches exactly one widget. The property is on this window,
        # but the rule that flips the checkbox's text black for the white
        # phase is on the checkbox, so it has to be repolished too -- without
        # this the "Enable Mic" label stays white on white.
        for widget in (self, self.mic_checkbox):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self.update()
        log.debug(f"Processing phase active: {phase}")

    # -- settings: saving --------------------------------------------------

    def _save_setting(self, key: str, value: object) -> None:
        """Change one setting, here and in the file.

        Never the whole of self.config: it dates from launch, and keyboard.py
        has written a newer portal_restore_token to the file since.
        """
        self.config[key] = value
        save_setting(key, value)

    # -- settings: silence threshold --------------------------------------

    def _get_silence_threshold(self) -> float:
        return float(self.config.get("silence_threshold", DEFAULT_SILENCE_THRESHOLD))

    def _update_silence_threshold(self, value: float) -> None:
        """Persist a new threshold and push it at the running stream."""
        value = float(value)
        self._save_setting("silence_threshold", value)
        if self.recorder:
            self.recorder.set_silence_threshold(value)
        formatted = f"{value:.4f}".rstrip("0").rstrip(".") or "0"
        print(f"🎚️ Silence threshold set to {formatted}")

    def _get_auto_adjust(self) -> bool:
        return bool(self.config.get("auto_adjust_sensitivity", DEFAULT_AUTO_ADJUST_SENSITIVITY))

    def _update_auto_adjust(self, enabled: bool) -> None:
        self._save_setting("auto_adjust_sensitivity", enabled)
        print(f"🎚️ Auto-adjust mic sensitivity {'on' if enabled else 'off'}")
        self.recalibrate_button.setVisible(enabled)
        # Measure now rather than waiting for the next launch, so turning it
        # on visibly does something.
        if enabled:
            self._start_calibration()

    def _start_calibration(self) -> None:
        """Measure the room's noise and set the threshold from it.

        The recorder is stopped for the duration, for two reasons: the room
        noise is exactly what it should not be acting on, and some devices
        (raw ALSA ones) cannot be opened twice. The checkbox is left checked
        but disabled, and the recorder comes back once calibration ends.
        """
        if self._calibrator is not None:
            return
        self.stop_recording()
        self.mic_checkbox.setEnabled(False)
        self.recalibrate_button.setEnabled(False)
        # Orange, as while the mic starts up: busy, and not listening.
        self.on_processing_phase_changed("transcribing")

        calibrator = NoiseCalibrator(self.config.get("audio_device"))
        calibrator.finished.connect(self._on_calibration_finished)
        calibrator.failed.connect(self._on_calibration_failed)
        success, error_msg = calibrator.start()
        if not success:
            self._on_calibration_failed(error_msg or "Unknown microphone error.")
            return

        self._calibrator = calibrator
        if self._settings_dialog is not None:
            self._settings_dialog.set_calibrating(True)
        print("🎚️ Calibrating silence threshold - stay quiet...")

    def _on_calibration_finished(self, threshold: float) -> None:
        # Saved even in auto mode, so that unchecking auto-adjust starts the
        # manual entry from the last measured value. Applied before
        # _end_calibration, which starts the recorder with whatever is saved.
        self._update_silence_threshold(threshold)
        if self._settings_dialog is not None:
            self._settings_dialog.show_threshold(threshold)
        self._end_calibration()

    def _on_calibration_failed(self, message: str) -> None:
        # The mic could not be read, so the recorder would only fail the same
        # way and show a second error: leave it off.
        self.mic_checkbox.setChecked(False)
        self._end_calibration()
        self._show_mic_error(message)

    def _end_calibration(self) -> None:
        self._calibrator = None
        if self._settings_dialog is not None:
            self._settings_dialog.set_calibrating(False)
        self.mic_checkbox.setEnabled(True)
        self.recalibrate_button.setEnabled(True)
        self.on_processing_phase_changed("idle")
        # Checked unless something turned the mic off meanwhile, such as a
        # device change in the dialog.
        if self.mic_checkbox.isChecked():
            self.start_recording()

    # -- settings: voice sensitivity --------------------------------------

    def _get_voice_threshold(self) -> str:
        return self.config.get("voice_threshold", DEFAULT_VOICE_THRESHOLD)

    def _update_voice_threshold(self, name: str) -> None:
        """Persist a new voice sensitivity and push it at the running stream."""
        self._save_setting("voice_threshold", name)
        if self.recorder:
            self.recorder.set_voice_margin(VOICE_THRESHOLDS[name])
        print(f"🎚️ Voice sensitivity set to {name}")

    # -- settings: auto-off timeout ---------------------------------------

    def _get_window_width(self) -> int:
        return int(self.config.get("window_width", DEFAULT_WINDOW_WIDTH))

    def _get_auto_off_timeout(self) -> int:
        return int(self.config.get("mic_auto_off_timeout", DEFAULT_MIC_AUTO_OFF_TIMEOUT_S))

    def _update_auto_off_timeout(self, value: int) -> None:
        # Read live by _check_auto_off on every tick, so there is nothing to
        # push anywhere -- saving it is enough.
        value = int(value)
        self._save_setting("mic_auto_off_timeout", value)
        if value == 0:
            print("⏱️  Mic auto-off disabled")
        else:
            print(f"⏱️  Mic auto-off timeout set to {value}s")

    # -- microphone --------------------------------------------------------

    def _auto_start_microphone(self) -> None:
        """Turn the mic on at launch, showing orange while it initializes."""
        self.on_processing_phase_changed("transcribing")
        # Let the orange actually paint before the blocking device open.
        QTimer.singleShot(100, self._complete_auto_start)

    def _complete_auto_start(self) -> None:
        if self._get_auto_adjust():
            # Checked without starting the recorder: the threshold has to be
            # measured first, and the calibration starts the recorder when it
            # ends because the box is checked.
            with QSignalBlocker(self.mic_checkbox):
                self.mic_checkbox.setChecked(True)
            self._start_calibration()
            return
        self.mic_checkbox.setChecked(True)  # triggers on_mic_toggled
        self.on_processing_phase_changed("idle")

    def on_audio_device_changed(self, name: str | None) -> None:
        """Handle microphone selection change."""
        # The stream is already open on the old device, so stop first.
        if self.mic_checkbox.isChecked():
            self.mic_checkbox.setChecked(False)

        self._save_setting("audio_device", name)
        log.info(f"Microphone changed to: {name or 'System Default'}")

    def on_mic_toggled(self, checked: bool) -> None:
        if checked:
            self.start_recording()
        else:
            self.stop_recording()

    def start_recording(self) -> None:
        """Start audio recording."""
        if self.is_recording:
            return

        self.recorder = AudioRecorder(
            audio_device=self.config.get("audio_device"),
            silence_threshold=self._get_silence_threshold(),
            voice_margin=VOICE_THRESHOLDS[self._get_voice_threshold()],
        )
        self.recorder.phase_changed.connect(self.on_processing_phase_changed)
        self.recorder.speech_transcribed.connect(self.on_speech_transcribed)

        success, error_msg = self.recorder.start()
        if not success:
            self.recorder = None
            self._show_mic_error(error_msg or "Unknown microphone error.")
            self.mic_checkbox.setChecked(False)
            return

        self.is_recording = True
        print("🎤 Microphone ON - listening...")

        self._start_auto_off_timer()

        # First use triggers the portal permission dialog, so get it out of
        # the way now rather than mid-sentence.
        injector = get_keyboard_injector()
        injector.initialize(callback=self._on_keyboard_ready)

    def stop_recording(self) -> None:
        """Stop audio recording."""
        if not self.is_recording:
            return

        self.is_recording = False
        if self.recorder:
            self.recorder.stop()
            self.recorder = None

        self._auto_off_timer.stop()
        print("🔇 Microphone OFF")

    def _show_mic_error(self, message: str) -> None:
        messages.warning(self, "Microphone Error", message)

    def _on_keyboard_ready(self, success: bool) -> None:
        if success:
            print("⌨️  Keyboard access granted - ready to type!")
        else:
            print("⚠️  Keyboard access denied - text will not be typed")

    # -- transcription results --------------------------------------------

    def on_speech_transcribed(self, text: str) -> None:
        """Type a finished transcription wherever the cursor is."""
        # Marks the mic as actively in use, deferring auto-off.
        self._last_audio_detection_time = time.time()

        recorder = self.recorder

        def finished() -> None:
            if recorder:
                recorder.notify_typing_done()
            else:
                self.on_processing_phase_changed("idle")

        try:
            type_text(text, on_finished=finished)
        except Exception as e:
            log.error(f"Failed to type transcribed text: {e}", exc_info=True)
            finished()

    # -- auto-off inactivity timer ----------------------------------------

    def _start_auto_off_timer(self) -> None:
        self._last_audio_detection_time = time.time()  # reset baseline
        self._auto_off_timer.start()
        log.debug("Auto-off inactivity timer started")

    def _check_auto_off(self) -> None:
        """Disable the mic once it has gone unused for the configured time.

        Never in the middle of a phrase, unless the phrase reaches
        MAX_PHRASE_DURATION_S. That limit holds even with auto-off disabled.
        """
        if not self.is_recording or self.recorder is None:
            self._auto_off_timer.stop()
            return

        if self.recorder.phrase_duration_s() >= MAX_PHRASE_DURATION_S:
            self._stop_overlong_phrase()
            return

        timeout = self._get_auto_off_timeout()
        if timeout <= 0:
            return  # auto-off disabled; keep ticking in case it is re-enabled

        elapsed = time.time() - (self._last_audio_detection_time or 0)
        # Being busy only holds auto-off back. It doesn't restart the timer:
        # typed text does that (on_speech_transcribed), and noise shouldn't.
        if elapsed >= timeout and not self.recorder.is_busy():
            log.info(f"Mic auto-off: no transcription for {elapsed:.0f}s (threshold {timeout}s)")
            print(f"⏱️  Mic auto-off after {timeout}s of inactivity")
            self._auto_off_timer.stop()
            self.mic_checkbox.setChecked(False)  # triggers stop_recording

    def _stop_overlong_phrase(self) -> None:
        """Turn the mic off after too much unbroken sound, and say why.

        The box is modal, so the mic can't be turned back on until the user
        has closed it. It stays off then too: whatever made the noise may
        still be going, and checking Enable Mic is one click.
        """
        minutes = MAX_PHRASE_DURATION_S // 60
        log.warning(f"Mic off: {minutes} minutes of sound without a pause")
        print(f"⏱️  Mic off after {minutes} minutes of sound without a pause")
        # Off before the box opens, or the recorder would go on listening
        # behind it.
        self.mic_checkbox.setChecked(False)  # triggers stop_recording
        messages.warning(
            self, "Microphone Turned Off",
            f"VoxEnter heard {minutes} minutes of sound without a pause, which is the "
            "limit, so it turned the microphone off. Anything you said in that "
            "time was not typed.\n\n"
            "If you were speaking, pause for a second between phrases so that "
            "each one gets typed.\n\n"
            "If you weren't, a steady noise such as a fan is probably being "
            "picked up. Stop the noise, or recalibrate the microphone.\n\n"
            "To continue, close this message and check Enable Mic.",
        )

    # -- teardown ----------------------------------------------------------

    def closeEvent(self, event) -> None:
        """Clean up when the window closes."""
        # A child dialog does not close with its parent, and while it is still
        # open Qt has a window left and will not quit the app.
        if self._settings_dialog is not None:
            self._settings_dialog.close()
        # The User Guide, which the Settings dialog's Help button opens.
        close_markdown_windows()
        if self._calibrator is not None:
            self._calibrator.cancel()
            self._calibrator = None
        if self.width() != self._get_window_width():
            self._save_setting("window_width", self.width())
        self.stop_recording()
        close_keyboard_injector()
        super().closeEvent(event)
