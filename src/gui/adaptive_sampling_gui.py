"""The adaptive half of QC Sampling: one interval per vat, moved by recent results.

A second method beside the run length statistics, not a replacement for them.
The statistics say what rate pays on average over a long history; this says
what the rate should be in this vat today, from the last stretch of tested
electrodes.

NOTHING IS COMPUTED HERE. The widget is handed a :class:`VatSampling` per vat
and draws it. What moves the interval, and when, lives in the data layer, so
this file stays a view and the method can be tested without Qt.

TWO SWITCHES, DIFFERENT QUESTIONS. The one on the statistical tab says whether
QC asks for electrodes at all. This one says whether the interval is allowed to
move by itself. Off, the method still works out what it would do and offers it
beside an Apply button, which is why manual and automatic are the same code.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from src.data_access.sampling import current_intervals
from .sampling_charts import MUTED
from .widgets.sampling_history import (
    EVIDENCE_TITLE, Timeline, VatHistories, VatSampling,
)
from .widgets.vat_rate_card import (
    BOTTOM_ROW, CARD_HEIGHT, CARD_NAME, EDGE, FONT, PAD_V, RATE_PREFIX,
    ROW_GAP, intervals_panel, rate_box,
    paint_edge, rate_label, text_style, vat_heading,
)
from .sampling_gui import BACKDROP, _card
from .styles.button_styles import TOOLBAR_BUTTON_STYLE, apply_modern_shadow
from .widgets.toggle_switch import ToggleSwitch

TITLE = "Adaptive"


# Greyed rather than hidden: the vat is still being sampled at that rate, it
# is simply not this method setting it.
DISABLED = "#A9B6BA"
NOT_IN_CHARGE = ("The statistical method is deciding the rate.\n\n"
                 "Switch it over at the top of the tab to let this one adjust "
                 "the interval.")

# How long the box waits after the last step before it writes. Long enough to
# ride out a held arrow, short enough that nobody wonders whether it took.
COMMIT_MS = 400

SWITCH_TEXT = "Adjust automatically"
SWITCH_TIP_ON = ("The interval moves by itself as results come in, between the "
                 "floor and the ceiling below.\n\nIt is recomputed from the "
                 "recorded history every time a verdict is saved, so two "
                 "machines cannot move it twice.")
SWITCH_TIP_OFF = ("The interval only changes when somebody applies it. The "
                  "method still works out what it would set, and offers it.")

# The one line under the switch. Automatic may only move inside the bounds, so
# that is what is worth saying; by hand, the bounds decide nothing and the
# figure the method arrived at is the whole of what the card has to offer.
SUGGESTED_TEXT = "Suggested sampling interval: {rate}"
# Said shorter when the Apply button is beside it on the same row: the long
# form needs the width of the card to itself, and the button is the rest of
# the sentence anyway.
SUGGESTED_SHORT = "Suggested: {rate}"




# What the rule's own words are for each band, which are not its field names.
BAND_WORDS = {"new": "New bath", "settled": "Settled bath",
              "tired": "Worn bath"}
AGE_LINE = "{band}, {charge} Ah since it was dumped on {dumped}."
# No dump on record is not a fresh bath, but it is treated as one, and a card
# that said nothing would leave the tight interval looking like a fault.
AGE_UNKNOWN = "No dump on record, so the bath is treated as a new one."
NOTHING_TESTED = "Nothing tested since the dump, so it starts tight."
# The count is a phrase of its own, so one test reads as a sentence too.
TESTS_ONE = "the last test"
TESTS_MANY = "the last {tests} tests"
CLEAN_LINE = "Nothing failed in {tests}, so it may widen to {cap}."
FAILED_LINE = "{failures} of {tests} failed, so it may not pass {cap}."
FAILED_ONE = "{tests} failed, so it may not pass {cap}."
LAST_MOVED = "Last moved {when}"


def advice_lines(vat: VatSampling) -> str:
    """Why the rule arrived at this interval, in a sentence a shift can read."""
    advice = vat.advice
    if advice is None:
        return ""
    if advice.since_dump:
        charge = ("?" if advice.amp_hours is None
                  else f"{advice.amp_hours:,.0f}")
        age = AGE_LINE.format(band=BAND_WORDS.get(advice.band, advice.band),
                              charge=charge, dumped=str(advice.dumped)[:10])
    else:
        age = AGE_UNKNOWN
    cap = f"{RATE_PREFIX} {advice.cap}"
    tests = (TESTS_ONE if advice.tests == 1
             else TESTS_MANY.format(tests=advice.tests))
    if not advice.tests:
        memory = NOTHING_TESTED
    elif advice.failures == advice.tests == 1:
        memory = FAILED_ONE.format(tests=tests.capitalize(), cap=cap)
    elif advice.failures:
        memory = FAILED_LINE.format(failures=advice.failures, tests=tests,
                                    cap=cap)
    else:
        memory = CLEAN_LINE.format(tests=tests, cap=cap)
    return f"{age}\n{memory}"


# The same text as the card beside it, so one tab cannot drift from the other.
_text = text_style



class VatCard(QFrame):
    """One vat: the rate it is testing at, and the control over it."""

    auto_requested = pyqtSignal(str, bool)
    apply_requested = pyqtSignal(str, int)

    def __init__(self, parent=None, vat: str = "") -> None:
        super().__init__(parent)
        self.vat = vat
        # Whether the adaptive method is the one deciding the rate. While it
        # is not, the card still shows what the vat is testing at and nothing
        # on it can change that.
        self._in_charge = True
        # A switch arriving from another machine slides, so the change is seen.
        # The first fill is not a change, so it is drawn where it belongs.
        self._drawn = False
        # True while the card is being filled from stored values, so the box
        # does not report a change nobody made.
        self._filling = False
        # What the database held at the last fill, so a figure typed back to
        # where it already was writes nothing.
        self._shown = 0
        self.setObjectName(CARD_NAME)
        # Exactly the height of the card on the other tab, in every state it
        # can be in. The Apply button shares a row with the small print rather
        # than adding one, so a vat with something to apply is not taller than
        # the vat beside it.
        self.setFixedHeight(CARD_HEIGHT)

        self.heading = vat_heading(vat)
        self.rate = rate_label(f"{RATE_PREFIX} 0")
        # While nothing is adjusting it, the rate is set here rather than on
        # the other tab: the same box, in the same place on the same card.
        self.rate_prefix = rate_label(RATE_PREFIX)
        self.rate_box = rate_box(self)
        self.rate_box.valueChanged.connect(self._on_typed)
        # NOT ON EVERY STEP. Writing a step costs a write, a re-read and a
        # redraw of all three vats, about a third of a second, while the
        # arrow's own auto repeat fires every fiftieth of one. Held down, the
        # presses queued up behind a frozen widget and the figure snapped back
        # to the last read: the arrow looked broken. So the steps are let run
        # and the figure is written once the hand comes off it.
        self._commit = QTimer(self)
        self._commit.setSingleShot(True)
        self._commit.setInterval(COMMIT_MS)
        self._commit.timeout.connect(self._commit_typed)
        # At once where there is nothing to wait for: Enter, or the box losing
        # focus, both mean the figure is final.
        self.rate_box.editingFinished.connect(self._commit_typed)
        rate_row = QHBoxLayout()
        rate_row.setContentsMargins(0, 0, 0, 0)
        rate_row.setSpacing(8)
        rate_row.addWidget(self.rate, 1)
        rate_row.addWidget(self.rate_prefix, 0)
        rate_row.addWidget(self.rate_box, 1)
        # Bounds while it adjusts itself, the suggestion while it does not.
        self.note = QLabel("")
        self.note.setStyleSheet(_text(11, 500, MUTED))
        self.note.setFixedHeight(BOTTOM_ROW)

        self.switch_label = QLabel(SWITCH_TEXT)
        self.switch_label.setStyleSheet(_text(11, 700, MUTED))
        self.switch = ToggleSwitch()
        self.switch.requested.connect(
            lambda on: self.auto_requested.emit(self.vat, on))
        # Under the rate rather than beside it: the column is as wide as the
        # other tab's panel, and the three of them on one line clipped the
        # label to "Adjust automat".
        switch_row = QHBoxLayout()
        switch_row.setContentsMargins(0, 0, 0, 0)
        switch_row.setSpacing(8)
        switch_row.addWidget(self.switch_label, 1)
        switch_row.addWidget(self.switch, 0)

        # Only ever on screen when the method wants a different rate and
        # nothing is applying it automatically.
        self.apply_button = QPushButton("Apply")
        self.apply_button.setFixedHeight(BOTTOM_ROW)
        self.apply_button.setStyleSheet(TOOLBAR_BUTTON_STYLE)
        apply_modern_shadow(self.apply_button)
        self.apply_button.clicked.connect(self._on_apply)
        self.apply_button.hide()

        # The last row: what the method has to say, and the button that acts
        # on it. One row whether or not the button is there.
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(8)
        bottom.addWidget(self.note, 1)
        bottom.addWidget(self.apply_button, 0)

        box = QVBoxLayout(self)
        box.setContentsMargins(14, PAD_V, 14, PAD_V)
        box.setSpacing(ROW_GAP)
        box.addWidget(self.heading, 0)
        box.addLayout(rate_row, 0)
        box.addLayout(switch_row, 0)
        box.addLayout(bottom, 0)
        self._paint_edge()

    def show_vat(self, vat: VatSampling) -> None:
        """Draw one vat's state, proposal and all."""
        self.vat = vat.vat
        self.heading.setText(f"Vat {vat.vat}")
        self.rate.setText(f"{RATE_PREFIX} {vat.interval}" if vat.interval
                          else "not set")
        self._show_rate(vat)
        self._shown = int(vat.interval or 0)
        self.note.setText(self._note(vat, vat.waiting and not vat.automatic))
        self.note.setVisible(bool(self.note.text()))
        self.switch.set_state(vat.automatic, animate=self._drawn)
        self.switch.setToolTip(SWITCH_TIP_ON if vat.automatic else SWITCH_TIP_OFF)

        offer = vat.waiting and not vat.automatic
        self.apply_button.setVisible(offer)
        # WHY, by hovering. The card has room for the figure and nothing else,
        # and the two facts behind it, the bath's age and what the last few
        # tests did, are what anybody asked about it will want.
        self._explain(vat)
        self._proposed = vat.proposed
        self._drawn = True

    def _explain(self, vat: VatSampling) -> None:
        """The reasoning and when the rate last moved, on the figure itself."""
        lines = [advice_lines(vat)]
        if vat.last_moved:
            lines.append(LAST_MOVED.format(when=vat.last_moved))
        text = "\n\n".join(line for line in lines if line)
        self.rate.setToolTip(text)
        self.rate_box.setToolTip(text)

    def _show_rate(self, vat: VatSampling) -> None:
        """Read it while the method moves it, type it while nobody does."""
        typed = not vat.automatic
        self.rate.setVisible(not typed)
        self.rate_prefix.setVisible(typed)
        self.rate_box.setVisible(typed)
        if not typed or self._being_typed_in():
            return
        # Filled without reporting it back out: this is what the database
        # already holds, and an echo would write it again.
        self._filling = True
        self.rate_box.setValue(vat.interval or current_intervals.DEFAULT_INTERVAL)
        self._filling = False

    def _on_typed(self, value: int) -> None:
        """A step or a keystroke. Noted, and written once it settles."""
        if self._filling or not self._in_charge:
            return
        # Restarted by each step, so a run of them is one write at the end.
        self._commit.start()

    def _commit_typed(self) -> None:
        """Write the figure in the box, the way Apply writes one."""
        self._commit.stop()
        if self._filling or not self._in_charge:
            return
        value = int(self.rate_box.value())
        if value != self._shown:
            self.apply_requested.emit(self.vat, value)

    def _being_typed_in(self) -> bool:
        """Whether somebody is working in the box at this moment.

        A refresh lands every minute and on every electrode saved anywhere, and
        it must not pull the figure out from under a hand that is setting it.
        """
        return self._commit.isActive() or self.rate_box.hasFocus()

    @staticmethod
    def _note(vat: VatSampling, offering: bool = False) -> str:
        """The line under the switch, which only a hand set vat has anything for.

        An automatic vat says nothing: the figure above is already what the
        method set, and the bounds it moved inside are on the chart's own axis.
        """
        if vat.automatic:
            return ""
        rate = vat.proposed or vat.interval
        text = SUGGESTED_SHORT if offering else SUGGESTED_TEXT
        return text.format(rate=rate) if rate else ""

    def set_in_charge(self, in_charge: bool) -> None:
        """Let this card act, or show it as a read out of somebody else's rate."""
        self._in_charge = bool(in_charge)
        self.switch.setEnabled(self._in_charge)
        self.rate_box.setEnabled(self._in_charge)
        self.switch_label.setStyleSheet(
            _text(11, 700, MUTED if self._in_charge else DISABLED))
        tip = "" if self._in_charge else NOT_IN_CHARGE
        self.switch.setToolTip(tip)
        self.switch_label.setToolTip(tip)
        self.apply_button.setEnabled(self._in_charge)

    def _paint_edge(self) -> None:
        """The card's own border."""
        paint_edge(self)

    def _on_apply(self) -> None:
        self.apply_requested.emit(self.vat, int(getattr(self, "_proposed", 0)))



class AdaptiveSamplingWidget(QWidget):
    """The sub tab: every vat's history on the left, its rate on the right.

    ``on_auto_changed(vat, on)`` and ``on_apply(vat, interval)`` are the only
    two ways out of here, both injected, so the tab never reaches a database.
    """

    def __init__(self, parent=None, on_auto_changed=None, on_apply=None) -> None:
        super().__init__(parent)
        self.on_auto_changed = on_auto_changed
        self.on_apply = on_apply
        self._vats: dict[str, VatSampling] = {}
        self._cards: dict[str, VatCard] = {}
        self._in_charge = True
        # The shared history panel, with the evidence drawn: the strips are
        # this method's argument, the line under them is both methods'.
        self.histories = VatHistories(marks=True)
        # Named here as well, because they are what the tab is about.
        self.timelines: dict[str, Timeline] = self.histories.timelines
        self.legend = self.histories.legend

        self.setStyleSheet(f"background: {BACKDROP};")
        # The same panel, in the same corner, as the statistical tab's. The
        # two methods show one figure between them, and it should not have to
        # be hunted for twice.
        side, _inner, self.cards_row = intervals_panel()

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(12)
        left.addWidget(self._evidence_card(), 1)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        layout.addLayout(left, 1)
        layout.addWidget(side, 0)

    # ---- the lower half -------------------------------------------------
    def _evidence_card(self) -> QFrame:
        """All three vats at once, each with its own strip and chart."""
        frame, box = _card(EVIDENCE_TITLE)
        box.addWidget(self.histories, 1)
        return frame

    # ---- what the owner calls -------------------------------------------
    def set_in_charge(self, in_charge: bool) -> None:
        """Whether this method is the one deciding the rate."""
        self._in_charge = bool(in_charge)
        for card in self._cards.values():
            card.set_in_charge(self._in_charge)

    def show_vats(self, vats) -> None:
        """Draw every vat: its card on the right, its history on the left."""
        self._vats = {vat.vat: vat for vat in vats}
        for name, vat in self._vats.items():
            card = self._cards.get(name)
            if card is None:
                card = self._cards[name] = VatCard(vat=name)
                card.auto_requested.connect(self._on_auto)
                card.apply_requested.connect(self._on_apply)
                card.set_in_charge(self._in_charge)
                self.cards_row.addWidget(card, 0)
            card.show_vat(vat)
        self.histories.show_vats(self._vats.values())

    # ---- out ------------------------------------------------------------
    def _on_auto(self, vat: str, on: bool) -> None:
        if callable(self.on_auto_changed):
            self.on_auto_changed(vat, on)

    def _on_apply(self, vat: str, interval: int) -> None:
        if callable(self.on_apply):
            self.on_apply(vat, interval)
