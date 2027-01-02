"""The Settings dialog: what the main window used to expand to show.

Split out of `window.py` so the main window can be a single row of controls.
The main window is a utility that sits on top of whatever you are dictating
into, so it should never grow, and -- more importantly -- never *resize
itself*: on Wayland a self-resizing window gets stale sizes replayed back at it
by mutter on focus changes, which once made its widgets overlap.

This dialog is deliberately dumb. It owns widgets and input validation and
nothing else: it never touches the config file and never sees the recorder.
Validated values leave through signals, and the window applies them. That
keeps the window the single owner of both, which matters because most of the
settings have live side effects on a running audio stream.
"""

from __future__ import annotations

import logging
from typing import Any

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                             QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QSizePolicy, QVBoxLayout, QWidget)
from windowchrome import (apply_buttons, apply_checkboxes, apply_comboboxes,
                          apply_frame, apply_text_fields)

from .config import VOICE_THRESHOLDS
from .help import show_user_guide

log = logging.getLogger(__name__)

# =============================================================================
# Copy
# =============================================================================

# Width budget for the wrapped help paragraphs, and therefore the width of the
# dialog. See _help_label for why this is fixed rather than maximum.
HELP_TEXT_WIDTH = 440

# Vertical rhythm: each setting is a tight stack of label, control and help
# text, and the wider gap between stacks is what separates the settings.
SETTING_SPACING = 22
STACK_SPACING = 8

THRESHOLD_HELP = (
    "Typical range is 0.001–0.02: lower values make the mic more sensitive; "
    "raise it to ignore background noise. Set the value as low as possible for "
    "best reliability. If you have any problems with this application try "
    "lowering this threshold value. Auto-Calibrate listens to the room for a "
    "few seconds and picks a value just above its background noise; stay "
    "quiet while it does."
)

AUTO_ADJUST_HELP = (
    "The silence threshold is measured from the room's background noise each "
    "time VoxEnter starts. If the noise changes, such as a fan turning on or "
    "off, click the recalibrate button beside the gear in the main window. "
    "Uncheck this to set the threshold yourself."
)

VOICE_THRESHOLD_HELP = (
    "How easily a sound above the background noise turns the mic green. High "
    "reacts to the slightest sound. Medium ignores faint ones, such as a tap "
    "on the desk. Low needs a normal speaking voice."
)

CALIBRATE_LABEL = "Auto-Calibrate Silence Threshold"
CALIBRATING_LABEL = "Listening... stay quiet"


AUTO_OFF_HELP = (
    "Automatically turn off the microphone after this many seconds without a "
    "successful transcription. Set to 0 to disable auto-off."
)


def build_dialog_stylesheet() -> str:
    """QSS for the dialog only.

    Kept separate from the window's sheet rather than inherited from it. A
    child dialog does inherit its parent's stylesheet, so the window's rules
    are scoped to widgets the window actually owns -- otherwise the white
    "typing" phase, which forces child text to black, would black out this
    dialog's text on its own dark background every time you dictate a word.

    The muted color is the theme's own window text color, faded, so the help
    paragraphs stay readable on both light and dark desktops.
    """
    muted = QApplication.palette().color(QPalette.ColorRole.WindowText)
    muted.setAlpha(180)
    return (
        f"QLabel#helpText {{ font-size: 14px; color: rgba({muted.red()},"
        f" {muted.green()}, {muted.blue()}, 0.7); }}"
    )


# =============================================================================
# Dialog
# =============================================================================


class SettingsDialog(QDialog):
    """Modeless settings panel. Edits apply as they are made -- no OK/Cancel.

    Signals carry values that are already parsed and range-checked; a value
    that does not survive validation never leaves this class, and the entry it
    came from is reverted to the value still in force.
    """

    # object rather than str: "System Default" is None, not a device name.
    audio_device_changed = pyqtSignal(object)
    silence_threshold_changed = pyqtSignal(float)
    auto_adjust_changed = pyqtSignal(bool)
    voice_threshold_changed = pyqtSignal(str)  # a name from VOICE_THRESHOLDS
    auto_off_timeout_changed = pyqtSignal(int)
    # The dialog cannot measure anything itself: the window owns the mic, and
    # answers with set_calibrating() and show_threshold().
    calibrate_requested = pyqtSignal()

    def __init__(
        self,
        parent: QWidget | None,
        input_devices: list[dict[str, Any]],
        current_device: str | None,
        silence_threshold: float,
        auto_adjust: bool,
        voice_threshold: str,
        auto_off_timeout: int,
    ) -> None:
        super().__init__(parent)

        self.input_devices = input_devices
        self._help_labels: list[QLabel] = []
        self._sized = False
        # Mirrors of the window's config values, kept only so an invalid entry
        # can be reverted and an unchanged one can be ignored.
        self._silence_threshold = float(silence_threshold)
        self._auto_off_timeout = int(auto_off_timeout)

        self.setWindowTitle("VoxEnter Settings")
        # windowchrome's title bar (close button only, as a dialog) and border.
        # showEvent sizes the dialog from sizeHint(), which includes them.
        apply_frame(self)
        self.setStyleSheet(build_dialog_stylesheet())
        # Modeless: the mic keeps running and the main window stays clickable
        # while this is open.
        self.setModal(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(SETTING_SPACING)

        # Microphone device dropdown
        self.mic_dropdown = QComboBox()
        self._populate_mic_dropdown(current_device)
        self._limit_mic_dropdown_width()
        # Connected after populating, so filling the list does not read as a
        # user-initiated device change.
        self.mic_dropdown.currentIndexChanged.connect(self._on_device_index_changed)
        layout.addLayout(self._setting_stack("Input device", self.mic_dropdown))

        # Auto-adjust: when checked, the manual threshold controls below are
        # replaced by a paragraph saying what happens instead.
        self.auto_adjust_checkbox = QCheckBox("Auto-Adjust Mic Sensitivity")
        # The shared larger, lighter indicator, as on the mic checkbox.
        apply_checkboxes(self.auto_adjust_checkbox)
        self.auto_adjust_checkbox.setChecked(auto_adjust)
        self.auto_adjust_checkbox.toggled.connect(self._on_auto_adjust_toggled)
        self.auto_adjust_help = self._help_label(AUTO_ADJUST_HELP)
        auto_adjust_stack = QVBoxLayout()
        auto_adjust_stack.setSpacing(STACK_SPACING)
        auto_adjust_stack.addWidget(self.auto_adjust_checkbox)
        auto_adjust_stack.addWidget(self.auto_adjust_help)
        layout.addLayout(auto_adjust_stack)

        # Silence threshold. In a container so auto-adjust can hide it whole.
        self.threshold_controls = QWidget()
        layout.addWidget(self.threshold_controls)

        self.threshold_entry = QLineEdit()
        self.threshold_entry.setMaxLength(8)
        self.threshold_entry.setFixedWidth(80)
        self.threshold_entry.setToolTip(
            "Lower values detect quieter audio; higher values filter background noise."
        )
        self.threshold_entry.setText(self._format_threshold(self._silence_threshold))
        # editingFinished covers Enter *and* focus-out.
        self.threshold_entry.editingFinished.connect(self._commit_threshold_entry)

        self.calibrate_button = QPushButton(CALIBRATE_LABEL)
        # Styled before its width is measured below.
        apply_buttons(self.calibrate_button)
        # Not autoDefault, or Enter in an entry would also start a calibration,
        # which overwrites the threshold just typed.
        self.calibrate_button.setAutoDefault(False)
        self.calibrate_button.setToolTip(
            "Measure the room's background noise and set the threshold just above it."
        )
        # Keeps the button from shrinking when its text swaps to the shorter
        # "Listening..." label.
        self.calibrate_button.setMinimumWidth(self.calibrate_button.sizeHint().width())
        self.calibrate_button.clicked.connect(self.calibrate_requested)
        threshold_stack = self._setting_stack(
            "Silence threshold",
            self._left_row(self.threshold_entry, self.calibrate_button),
            THRESHOLD_HELP,
        )
        threshold_stack.setContentsMargins(0, 0, 0, 0)
        self.threshold_controls.setLayout(threshold_stack)
        self._show_threshold_controls(not auto_adjust)

        # Voice sensitivity. Shown with auto-adjust on or off: it is a margin on
        # top of the silence threshold, however that was set.
        self.voice_threshold_dropdown = QComboBox()
        for name in VOICE_THRESHOLDS:
            self.voice_threshold_dropdown.addItem(name.capitalize(), name)
        self.voice_threshold_dropdown.setCurrentIndex(
            self.voice_threshold_dropdown.findData(voice_threshold)
        )
        self.voice_threshold_dropdown.currentIndexChanged.connect(
            self._on_voice_threshold_index_changed
        )
        layout.addLayout(
            self._setting_stack(
                "Voice Sensitivity",
                self._left_row(self.voice_threshold_dropdown),
                VOICE_THRESHOLD_HELP,
            )
        )

        # Auto-off timeout
        self.auto_off_entry = QLineEdit()
        self.auto_off_entry.setMaxLength(6)
        self.auto_off_entry.setFixedWidth(80)
        self.auto_off_entry.setToolTip(
            "Seconds of inactivity before the microphone turns off automatically. 0 to disable."
        )
        self.auto_off_entry.setText(str(self._auto_off_timeout))
        self.auto_off_entry.editingFinished.connect(self._commit_auto_off_entry)
        layout.addLayout(
            self._setting_stack(
                "Auto-off timeout (s)", self._left_row(self.auto_off_entry), AUTO_OFF_HELP
            )
        )

        # The shared look: a fill and edge that show up on a dark window.
        apply_text_fields(self.threshold_entry, self.auto_off_entry)
        apply_comboboxes(self.mic_dropdown, self.voice_threshold_dropdown)

        # Close does what the title bar's X does: hides the dialog, which the
        # window keeps and shows again. Nothing to save -- edits already applied.
        # Not autoDefault, so Enter in an entry commits it without closing.
        close_button = QPushButton("Close")
        apply_buttons(close_button)
        close_button.setAutoDefault(False)
        close_button.clicked.connect(self.close)
        # Help is here because the main window is kept too small for it. The
        # guide belongs to the main window rather than to this dialog, so it
        # stays open when Settings is closed.
        help_button = QPushButton("Help")
        apply_buttons(help_button)
        help_button.setAutoDefault(False)
        help_button.setToolTip("Open the User Guide")
        help_button.clicked.connect(lambda: show_user_guide(self.parentWidget()))
        button_row = QHBoxLayout()
        button_row.addWidget(help_button)
        button_row.addStretch(1)
        button_row.addWidget(close_button)
        # Takes up any height the user drags the dialog to, so the settings
        # stay together at the top.
        layout.addStretch(1)
        layout.addLayout(button_row)

        # No SizeConstraint here on purpose: the dialog stays user-resizable,
        # which is what keeps it off the self-resizing path described above.

    def showEvent(self, event) -> None:
        """Pin the wrapped paragraphs' heights the first time we are shown.

        A word-wrapped QLabel only knows its real height once it has been
        polished with the font the stylesheet gives it, which has not happened
        while __init__ is still running. Qt sizes the dialog before then and
        lands on one line per paragraph, clipping the rest. Measuring here and
        fixing the heights makes the layout's minimum equal its hint, so the
        dialog opens at the right size and cannot be dragged small enough to
        clip the text again.
        """
        super().showEvent(event)
        if self._sized:
            return
        self._sized = True
        self.layout().activate()
        for label in self._help_labels:
            # The hidden set of help text has not been polished by show(),
            # and would be measured at the wrong font size without this.
            label.ensurePolished()
            label.setFixedHeight(label.heightForWidth(HELP_TEXT_WIDTH))
        self.layout().activate()
        self.resize(self.sizeHint())

    # -- construction ------------------------------------------------------

    def _setting_stack(
        self, text: str, control: QWidget | QHBoxLayout, help_text: str | None = None
    ) -> QVBoxLayout:
        """One setting: its label, the control under it, then any help text."""
        stack = QVBoxLayout()
        stack.setSpacing(STACK_SPACING)
        stack.addWidget(QLabel(text))
        if isinstance(control, QWidget):
            stack.addWidget(control)
        else:
            stack.addLayout(control)
        if help_text is not None:
            stack.addWidget(self._help_label(help_text))
        return stack

    def _left_row(self, *widgets: QWidget) -> QHBoxLayout:
        """Controls side by side at their own widths, against the left edge."""
        row = QHBoxLayout()
        row.setSpacing(STACK_SPACING)
        for widget in widgets:
            row.addWidget(widget)
        row.addStretch(1)
        return row

    def _help_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("helpText")
        label.setWordWrap(True)
        # Fixed, not maximum. A wrapped label's height is a function of its
        # width (hasHeightForWidth() is True), so with only a maximum the
        # dialog's sizeHint depends on how the layout happens to negotiate
        # width. Pinning the width makes the required height deterministic,
        # which is what keeps the dialog from opening at the wrong height.
        label.setFixedWidth(HELP_TEXT_WIDTH)
        self._help_labels.append(label)
        return label

    def _populate_mic_dropdown(self, current_device: str | None) -> None:
        """Fill the dropdown, selecting the saved device if it is still present."""
        self.mic_dropdown.addItem("System Default")
        for device in self.input_devices:
            self.mic_dropdown.addItem(device["name"])

        if current_device is None:
            self.mic_dropdown.setCurrentIndex(0)
            return

        for i, device in enumerate(self.input_devices):
            if device["name"] == current_device:
                self.mic_dropdown.setCurrentIndex(i + 1)  # +1 for "System Default"
                return

        log.warning(f"Saved device '{current_device}' not found, using default")
        self.mic_dropdown.setCurrentIndex(0)

    def _limit_mic_dropdown_width(self) -> None:
        """Keep long device names from setting the width of the dialog.

        By default a combo box is as wide as its longest item, and microphone
        names can be very long. Here it takes the dialog's width instead. The
        open list is still wide enough for the full names, and the tooltip
        shows the selected one.
        """
        dropdown = self.mic_dropdown
        dropdown.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        dropdown.setMinimumContentsLength(20)
        dropdown.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        metrics = dropdown.fontMetrics()
        longest = max(
            metrics.horizontalAdvance(dropdown.itemText(i)) for i in range(dropdown.count())
        )
        # The extra is room for the item margins and a scroll bar.
        dropdown.view().setMinimumWidth(longest + 48)
        dropdown.setToolTip(dropdown.currentText())
        dropdown.currentTextChanged.connect(dropdown.setToolTip)

    # -- editing -----------------------------------------------------------

    def _on_device_index_changed(self, index: int) -> None:
        name = None if index <= 0 else self.input_devices[index - 1]["name"]
        self.audio_device_changed.emit(name)

    def _on_voice_threshold_index_changed(self, index: int) -> None:
        self.voice_threshold_changed.emit(self.voice_threshold_dropdown.itemData(index))

    def _format_threshold(self, value: float) -> str:
        formatted = f"{float(value):.4f}".rstrip("0").rstrip(".")
        return formatted if formatted else "0"

    def _commit_threshold_entry(self) -> None:
        text = self.threshold_entry.text().strip()
        if not text:
            self.threshold_entry.setText(self._format_threshold(self._silence_threshold))
            return
        try:
            value = float(text)
        except ValueError:
            print("⚠️  Silence threshold must be a number.")
            self.threshold_entry.setText(self._format_threshold(self._silence_threshold))
            return
        if value <= 0:
            print("⚠️  Silence threshold must be positive.")
            self.threshold_entry.setText(self._format_threshold(self._silence_threshold))
            return

        self.threshold_entry.setText(self._format_threshold(value))
        if abs(self._silence_threshold - value) < 1e-6:
            return
        self._silence_threshold = value
        self.silence_threshold_changed.emit(value)

    def _on_auto_adjust_toggled(self, checked: bool) -> None:
        self._show_threshold_controls(not checked)
        self.auto_adjust_changed.emit(checked)

    def _show_threshold_controls(self, visible: bool) -> None:
        """Swap between the manual threshold controls and the auto paragraph.

        This is the one place the dialog resizes itself, and only its height,
        only on a click. The main window must never do this (see window.py);
        the dialog is a different case, and the alternative is a block of
        empty space where the controls were.
        """
        self.threshold_controls.setVisible(visible)
        self.auto_adjust_help.setVisible(not visible)
        if self._sized:  # before the first show, showEvent does the sizing
            self.layout().activate()
            self.resize(self.width(), self.sizeHint().height())

    def set_calibrating(self, active: bool) -> None:
        """Show that the window is listening, and refuse a second request."""
        self.calibrate_button.setEnabled(not active)
        self.calibrate_button.setText(CALIBRATING_LABEL if active else CALIBRATE_LABEL)

    def show_threshold(self, value: float) -> None:
        """Display a threshold the window measured and has already applied."""
        self._silence_threshold = float(value)
        self.threshold_entry.setText(self._format_threshold(value))

    def _commit_auto_off_entry(self) -> None:
        text = self.auto_off_entry.text().strip()
        if not text:
            self.auto_off_entry.setText(str(self._auto_off_timeout))
            return
        try:
            value = int(text)
        except ValueError:
            print("⚠️  Auto-off timeout must be an integer.")
            self.auto_off_entry.setText(str(self._auto_off_timeout))
            return
        if value < 0:
            print("⚠️  Auto-off timeout must be 0 or positive.")
            self.auto_off_entry.setText(str(self._auto_off_timeout))
            return

        self.auto_off_entry.setText(str(value))
        if self._auto_off_timeout == value:
            return
        self._auto_off_timeout = value
        self.auto_off_timeout_changed.emit(value)
