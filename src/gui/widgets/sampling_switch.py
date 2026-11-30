"""Whether QC is sampling at all: the switch, and what it says in words.

It was part of the QC Sampling tab's control bar until that tab grew a second
method beside the first. The switch belongs to neither of them: it decides
whether electrodes are asked for at all, in both applications, so it now sits
above the pair of them and is drawn once.

IT DOES NOT MOVE ITSELF. The control follows what the database agreed to, so a
cancelled question or a refused write leaves it saying what is actually stored.
Turning it on asks where the count starts first, since that decides which
electrode each vat is asked for next.

FEATURE BY PRESENCE. ``get_switch`` answering None means this database has no
switch to read, and then nothing is drawn rather than a control that cannot
work.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QWidget,
)

from .sampling_start_dialog import SamplingStartDialog
from .toggle_switch import OFF_FILL, ON_FILL, ToggleSwitch

TITLE = "QC Sampling"
FONT = "'Segoe UI', 'Inter', Arial, sans-serif"

# Loud on purpose: whether QC is sampling at all is the one thing on this tab
# somebody has to be able to read without looking for it.
SWITCH_NAME = "samplingSwitch"
SWITCH_TEXT = "QC Automatic Sampling is {}"
SWITCH_LABEL_STYLE = ("font-family: {font}; font-size: 14px; font-weight: 800;"
                      "letter-spacing: 0.2px; color: {colour};"
                      "background: transparent; border: none;")
SWITCH_TIP_ON = ("Automatic sampling is on. Both applications raise the "
                 "electrode each vat is due to be sampled at.")
SWITCH_TIP_OFF = ("Automatic sampling is off. Nothing is asked for by the "
                  "interval rule, on this machine or any other.\n\n"
                  "Requests raised by hand, and the ones raised around a "
                  "failure, are unaffected.")
SWITCH_FAILED = ("The switch could not be changed.\n\n"
                 "It is left as the database still has it.")


class SamplingSwitch(QWidget):
    """The plant wide sampling switch, with a label that reads across a room."""

    def __init__(self, parent=None, get_switch=None,
                 on_switch_changed=None) -> None:
        super().__init__(parent)
        self._get_switch = get_switch
        self._on_switch_saved = on_switch_changed
        self.state: bool | None = None

        self.switch_label = QLabel()
        self.switch = ToggleSwitch()
        self.switch.requested.connect(self._on_switch_requested)

        # Scoped by name, like every other rule in this application: a bare
        # selector reaches the tooltip window too and paints it black.
        self.setObjectName(SWITCH_NAME)
        self.setStyleSheet(f"QWidget#{SWITCH_NAME} {{ background: transparent; }}")
        line = QHBoxLayout(self)
        # Room on the right: in a tab strip's corner the pill otherwise sits
        # against the window edge with nothing around it.
        line.setContentsMargins(0, 0, 12, 0)
        line.setSpacing(10)
        line.addWidget(self.switch_label, 0)
        line.addWidget(self.switch, 0)
        # Hidden until something says which way it is. A switch drawn at a
        # guess is worse than no switch.
        self._show_switch(None)

    def reload_switch(self) -> None:
        """Re-read it. It is one row, and another machine may have thrown it."""
        if self._get_switch is None:
            return
        try:
            self._show_switch(self._get_switch())
        except Exception as e:
            print(f"Could not read the sampling switch: {e}")

    def _show_switch(self, state: bool | None) -> None:
        """Draw the switch as this, or hide it where there is nothing to draw."""
        self.state = state
        known = state is not None
        for widget in (self.switch_label, self.switch):
            widget.setVisible(known)
        if not known:
            return
        word, colour = ("on", ON_FILL) if state else ("off", OFF_FILL)
        self.switch_label.setText(SWITCH_TEXT.format(word))
        self.switch_label.setStyleSheet(
            SWITCH_LABEL_STYLE.format(font=FONT, colour=colour))
        tip = SWITCH_TIP_ON if state else SWITCH_TIP_OFF
        self.switch_label.setToolTip(tip)
        self.switch.setToolTip(tip)
        self.switch.set_state(state)

    def _on_switch_requested(self, wanted: bool) -> None:
        """Throw it, after asking where the count starts if it is going on.

        The control only moves once the database has agreed, so a write that
        did not land leaves the tab saying what is actually stored.
        """
        if self._on_switch_saved is None:
            return
        start_now = False
        if wanted:
            dialog = SamplingStartDialog(self)
            if not dialog.exec() or dialog.start_now is None:
                return
            start_now = bool(dialog.start_now)
        if not self._on_switch_saved(wanted, start_now):
            QMessageBox.warning(self, TITLE, SWITCH_FAILED)
            return
        self._show_switch(wanted)
