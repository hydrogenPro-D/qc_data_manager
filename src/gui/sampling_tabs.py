"""The QC Sampling tab: two ways of deciding the rate, a sub tab each.

    Adaptive     one interval per vat, moved by the last stretch of results
    Statistical  the run lengths over a range, and what they imply

ADAPTIVE IS FIRST because it is the one an operator looks at during a shift:
what are we testing at, and why. The statistical tab answers a slower question,
what the rate ought to be over a quarter, and it is where that argument is had.

A SHELL, NOT A THIRD METHOD. Everything MainWindow used to call on the
statistical widget it now calls here, and this passes it along. The adaptive
side is fed from the same electrode frame and the same interval table, so
nothing is read twice on its account.
"""

from __future__ import annotations

import pandas as pd
from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
    QWidget,
)

from src.data_access.sampling import (adaptive, current_intervals,
                                      demo_history, interval_history)
from src.data_access.sampling.interval_history import BY_RULE
from src.data_access.sampling.recent import recent_rows
from src.data_access.sampling.run_lengths import KEPT_VATS

from .adaptive_sampling_gui import AdaptiveSamplingWidget
from .widgets.sampling_history import VatSampling
from .sampling_charts import GOOD, INK, MUTED
from .sampling_gui import CARD, CARD_RADIUS, EDGE, FONT, QcSamplingWidget
from .styles.tab_styles import PLOT_TABS_STYLE
from .widgets.no_wheel_tabs import NoWheelTabWidget
from .widgets.sampling_switch import SamplingSwitch

ADAPTIVE, STATISTICAL = "Adaptive", "Statistical"


ADAPTIVE_METHOD, STATISTICAL_METHOD = "adaptive", "statistical"
# How far the page of the method nobody chose is faded. Faint enough that the
# tab reads as switched off from across the room, solid enough to still be
# read: it is an analysis while it is off, not a dead page.
DIMMED = 0.5
METHOD_CAPTION = "Rate decided by"
METHOD_TIPS = {
    ADAPTIVE_METHOD: ("The adaptive method sets each vat's interval from its "
                      "recent results.\n\nThe intervals on the "
                      "Statistical tab become read only."),
    STATISTICAL_METHOD: ("The intervals are set by hand, from the Statistical "
                         "tab.\n\nThe adaptive method still shows what "
                         "it would do, and changes nothing."),
}
# The pair reads as one control with two positions, so the frame and the fill
# belong to the control and the buttons carry only their words.
_METHOD_FRAME = """
QWidget#methodChoice {{ background: {card}; border: 1px solid {edge};
                        border-radius: {radius}px; }}
"""
_METHOD_BUTTON = """
QPushButton {{ color: {ink}; background: transparent; border: none;
               padding: 5px 14px; font-family: {font}; font-size: 12px;
               font-weight: 700; }}
QPushButton[lit="true"] {{ color: #FFFFFF; }}
"""
_METHOD_HIGHLIGHT = """
QWidget#methodHighlight {{ background: {accent}; border-radius: {radius}px; }}
"""


def _dim(page: QWidget, dim: bool) -> None:
    """Fade a whole page, or bring it back.

    The tab strip's own crossfade deliberately keeps its effect on an overlay
    rather than on a live page, so a page is free to carry one of its own.
    """
    if not dim:
        page.setGraphicsEffect(None)
        return
    effect = QGraphicsOpacityEffect(page)
    effect.setOpacity(DIMMED)
    page.setGraphicsEffect(effect)


class MethodChoice(QWidget):
    """Which of the two methods decides the interval. One, never both.

    Both tabs stay open and readable whichever is chosen: the one not in
    charge is an analysis, not a control. This is the only thing that says
    which is which, so it is a pair of buttons rather than a tick somewhere.

    THE FILL SLIDES ACROSS rather than appearing under the other word. The
    point being made is that the rate was handed from one method to the other,
    and a thing that moves says that where two things lighting up do not.
    """

    chosen = pyqtSignal(str)
    SLIDE_MS = 180
    # Room between the fill and the frame around it, so the moving block does
    # not scrape the border it slides along.
    INSET = 2

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        caption = QLabel(METHOD_CAPTION)
        caption.setStyleSheet(f"color: {MUTED}; font-family: {FONT};"
                              f"font-size: 11px; font-weight: 700;"
                              f"background: transparent; border: none;")

        self.choice = QWidget()
        self.choice.setObjectName("methodChoice")
        self.choice.setStyleSheet(_METHOD_FRAME.format(
            card=CARD, edge=EDGE, radius=CARD_RADIUS))

        # Built before the buttons and kept under them: a child added later
        # would be painted on top of the words it is supposed to sit behind.
        self.highlight = QWidget(self.choice)
        self.highlight.setObjectName("methodHighlight")
        self.highlight.setStyleSheet(_METHOD_HIGHLIGHT.format(
            accent=GOOD, radius=max(1, CARD_RADIUS - 1)))
        self.highlight.lower()

        self._slide = QPropertyAnimation(self.highlight, b"geometry", self)
        self._slide.setDuration(self.SLIDE_MS)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide.finished.connect(self._light)

        self.buttons: dict[str, QPushButton] = {}
        row = QHBoxLayout(self.choice)
        row.setContentsMargins(0, 0, 0, 0)
        # Joined, so the pair reads as one control with two positions rather
        # than as two buttons that happen to be next to each other.
        row.setSpacing(0)
        for method, label in ((ADAPTIVE_METHOD, ADAPTIVE),
                              (STATISTICAL_METHOD, STATISTICAL)):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(METHOD_TIPS[method])
            button.setStyleSheet(_METHOD_BUTTON.format(ink=INK, font=FONT))
            button.clicked.connect(
                lambda _checked, name=method: self.chosen.emit(name))
            self.buttons[method] = button
            row.addWidget(button, 0)

        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        line.addWidget(caption, 0)
        line.addWidget(self.choice, 0)

    def set_method(self, method: str) -> None:
        """Show this one as the one in charge. Emits nothing."""
        self._method = method
        for name, button in self.buttons.items():
            button.setChecked(name == method)
        self._slide_highlight()

    def _slide_highlight(self, animate: bool = True) -> None:
        """Move the fill under whichever word is in charge."""
        button = self.buttons.get(getattr(self, "_method", ""))
        if button is None or not button.width():
            return
        box = button.geometry().adjusted(self.INSET, self.INSET,
                                         -self.INSET, -self.INSET)
        self._slide.stop()
        if not animate or not self.highlight.width():
            # Nothing to slide from, on the first lay out or a resize: it is
            # put where it belongs rather than flying in from the corner.
            self.highlight.setGeometry(box)
            self._light()
            return
        self._slide.setStartValue(self.highlight.geometry())
        self._slide.setEndValue(box)
        self._slide.start()
        return

    def _light(self) -> None:
        """Whiten the word the fill is now under, and darken the other."""
        for name, button in self.buttons.items():
            button.setProperty("lit", name == getattr(self, "_method", ""))
            button.style().unpolish(button)
            button.style().polish(button)

    def showEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().showEvent(event)
        self._slide_highlight(animate=False)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        self._slide_highlight(animate=False)


class QcSamplingTabs(QWidget):
    """Both sampling methods, and the one interface MainWindow talks to."""

    def __init__(self, parent=None, get_intervals=None, on_interval_changed=None,
                 get_switch=None, on_switch_changed=None, get_auto=None,
                 on_auto_changed=None, get_method=None,
                 on_method_changed=None, get_probes=None,
                 get_history=None) -> None:
        """``get_auto`` answers ``{vat: bool}``, whether that vat adjusts itself.

        ``on_auto_changed(vat, on)`` throws that switch. Both may be None, and
        then every vat reads as hand set, which is what a database with nowhere
        to store it should show.
        """
        super().__init__(parent)
        self._get_intervals = get_intervals
        self._on_interval_changed = on_interval_changed
        self._get_auto = get_auto
        self._on_auto_changed = on_auto_changed
        # ``() -> set`` of the electrodes a failure asked for a test on. None
        # reads as none known, and the strip then draws them as ordinary
        # tests, which is what it did before they could be told apart.
        self._get_probes = get_probes
        self._on_method_changed = on_method_changed
        self._get_method = get_method
        # Whatever the plant has settled on, read from the database. Hand set
        # where there is nothing to read, which is how it ran before there was
        # a choice: the adaptive method decides nothing it has not been given.
        self._method = self._stored_method()
        self._intervals: dict = {}
        # ``() -> {vat: the changes to its interval}``. THE RATE LINE IS THIS
        # AND NOTHING ELSE: it used to be measured back off how far apart the
        # tests fell, which is not the rate anybody set. Empty draws no line.
        self._get_history = get_history
        self._changes: dict = {}
        # The rungs the adaptive method moves between, read once: it is config,
        # and a file changed under a running app would move the rate under it.
        self._ladder = adaptive.Ladder.from_config()
        # ``{vat: BathAge}``, handed over by the window from a worker thread.
        # Empty reads as an unknown age, which the rule treats as a new bath.
        self._ages: dict = {}
        # Whether that has happened at all yet, which is not the same as the
        # answer being empty. Nothing is written automatically until it has.
        self._ages_read = False
        # What was last written for each vat, so an automatic write that the
        # interval read has not caught up with is not sent again every refresh.
        self._applied: dict[str, int] = {}
        # Production's electrodes on a test build, when the window hands them
        # over. None means the strips read the frame the app itself holds.
        self._history_frame = None

        self.statistical = QcSamplingWidget(
            get_intervals=get_intervals,
            on_interval_changed=on_interval_changed)
        self.adaptive = AdaptiveSamplingWidget(
            on_auto_changed=self._on_auto, on_apply=self._on_apply)

        self.tabs = NoWheelTabWidget()
        self.tabs.setStyleSheet(PLOT_TABS_STYLE)
        self.tabs.addTab(self.adaptive, ADAPTIVE)
        self.tabs.addTab(self.statistical, STATISTICAL)
        # ABOVE BOTH, not inside either. Whether QC is sampling at all is not
        # one method's business, and it has to be readable whichever is open.
        # In the tab strip's own corner, so it keeps its place exactly.
        self.sampling_switch = SamplingSwitch(
            get_switch=get_switch, on_switch_changed=on_switch_changed)
        self.method_choice = MethodChoice()
        self.method_choice.chosen.connect(self._on_method)

        corner = QWidget()
        corner.setObjectName("samplingHeader")
        corner.setStyleSheet(
            "QWidget#samplingHeader { background: transparent; }")
        header = QHBoxLayout(corner)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(22)
        header.addWidget(self.method_choice, 0)
        header.addWidget(self.sampling_switch, 0)
        self.tabs.setCornerWidget(corner, Qt.Corner.TopRightCorner)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.tabs, 1)
        # Drawn at once, at whatever the defaults are, so the tab is never
        # blank between opening and the first read answering.
        self._refresh_vats()
        self._apply_method()

    # ---- what MainWindow calls ------------------------------------------
    @property
    def frame(self) -> pd.DataFrame | None:
        """The electrode frame, held by the tab that measures it."""
        return self.statistical.frame

    @frame.setter
    def frame(self, dataframe) -> None:
        self.statistical.frame = dataframe
        self._refresh_vats()

    def load_data(self, dataframe) -> None:
        self.statistical.load_data(dataframe)
        self._refresh_vats()

    def show_loading(self) -> None:
        self.statistical.show_loading()

    def hide_loading(self) -> None:
        self.statistical.hide_loading()

    def is_busy(self) -> bool:
        """Only the statistical tab has an edit to interrupt."""
        return self.statistical.is_busy()

    def reload_switch(self) -> None:
        self.sampling_switch.reload_switch()

    def reload_intervals(self) -> None:
        """Re-read the intervals, for both halves of the tab."""
        self.statistical.reload_intervals()
        if callable(self._get_intervals):
            self._intervals = dict(self._get_intervals() or {})
        if callable(self._get_history):
            self._changes = dict(self._get_history() or {})
        self._refresh_vats()

    def method(self) -> str:
        """Which method is deciding the interval."""
        return self._method

    def set_method(self, method: str) -> None:
        """Hand the rate to one method. Saves nothing by itself."""
        self._method = (ADAPTIVE_METHOD if str(method) == ADAPTIVE_METHOD
                        else STATISTICAL_METHOD)
        self._apply_method()
        # At once rather than on the next sweep: handing it over is the moment
        # the rule's figure starts to count for something.
        self._refresh_vats()

    def _stored_method(self) -> str:
        """Which method the database says is in charge."""
        if not callable(self._get_method):
            return STATISTICAL_METHOD
        return (ADAPTIVE_METHOD if str(self._get_method() or "") == ADAPTIVE_METHOD
                else STATISTICAL_METHOD)

    def reload_method(self) -> None:
        """Re-read which method is in charge, in case another machine moved it.

        Also what a refused write falls back to: the page then shows what the
        database holds rather than what somebody just clicked. On a database
        with nothing to read, the choice stands for as long as the window
        does, which is what it did before there was anywhere to keep it.
        """
        if not callable(self._get_method):
            return
        self.set_method(self._stored_method())

    def _apply_method(self) -> None:
        """Show which one is in charge, and take the other one's controls away.

        THE INTERVAL HAS ONE OWNER. Both tabs write the same column, so the
        one not chosen is left as a read out: it still shows its figures and
        still says what it would do, and nothing on it can act.
        """
        adaptive = self._method == ADAPTIVE_METHOD
        self.method_choice.set_method(self._method)
        self.adaptive.set_in_charge(adaptive)
        self.statistical.set_intervals_editable(not adaptive)
        # The whole page, not only the controls on it. Half a tab greyed and
        # half of it bright reads as a fault rather than as a choice.
        _dim(self.adaptive, not adaptive)
        _dim(self.statistical, adaptive)

    def _on_method(self, method: str) -> None:
        self.set_method(method)
        if callable(self._on_method_changed):
            self._on_method_changed(self._method)
        self.reload_method()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        """Re-read the switch on the way in.

        It is thrown from either application, and a stale one here would be
        worse than the one row costs.
        """
        super().showEvent(event)
        self.reload_switch()
        self.reload_method()

    # ---- the history both tabs draw --------------------------------------
    def _refresh_vats(self, applying: bool = True) -> None:
        """Draw every vat from the frame and the stored intervals.

        ONE LIST, BOTH TABS. The sampling history belongs to the plant, not to
        whichever method set it, so it is measured once here and handed to
        both. When there is a table behind it, this is the one place that
        reads it.

        ``applying`` is False on the one re-entry a write earns itself: the
        figures have to be re-read before the cards are drawn, and that pass
        has nothing left to write.
        """
        automatic = dict(self._get_auto() or {}) if callable(self._get_auto) else {}
        # Once for the three vats rather than once each: it is one read.
        probes = set(self._get_probes() or ()) if callable(self._get_probes) else set()
        vats = [self._vat(vat, bool(automatic.get(vat)), probes)
                for vat in KEPT_VATS]
        if applying and self._apply_automatic(vats):
            self.statistical.reload_intervals()
            if callable(self._get_intervals):
                self._intervals = dict(self._get_intervals() or {})
            if callable(self._get_history):
                self._changes = dict(self._get_history() or {})
            self._refresh_vats(applying=False)
            return
        self.adaptive.show_vats(vats)
        self.statistical.show_history(vats)

    def _apply_automatic(self, vats) -> bool:
        """Write what the rule decided, for the vats that have let it.

        TWO DELIBERATE ACTS, both off until somebody performs them: this
        method has to be the one in charge, and that vat's own switch has to
        be on. Nothing here writes on a plant that has not asked for it.

        Safe to run on every refresh. The interval is a pure function of the
        recorded verdicts, so every machine arrives at the same number and the
        second one to write it changes nothing.

        NOT UNTIL EVERYTHING IS IN. The electrodes and the bath ages arrive on
        a worker thread, seconds apart, and the rule's answer changes as they
        land: written straight away it set a rate from an unknown age and
        corrected itself twice while the window was still opening. One write,
        once it knows what it is going to know.
        """
        if self._method != ADAPTIVE_METHOD or not callable(self._on_interval_changed):
            return False
        if not self._ages_read or self._history() is None:
            return False
        written = False
        for vat in vats:
            if not vat.automatic or not vat.waiting:
                continue
            if self._applied.get(vat.vat) == vat.proposed:
                continue
            self._applied[vat.vat] = int(vat.proposed)
            self._on_interval_changed(vat.vat, int(vat.proposed), BY_RULE)
            written = True
        return written

    def set_bath_ages(self, ages) -> None:
        """The amp hours each bath has taken since its dump, from the window.

        Read on a worker thread and handed over, since it is the production
        database that holds the plating log. An empty answer leaves every vat
        at an unknown age rather than at nought, which is the cautious way
        round: see ``adaptive.UNKNOWN_BAND``.
        """
        self._ages = dict(ages or {})
        self._ages_read = True
        self._refresh_vats()

    def set_history_frame(self, dataframe) -> None:
        """Draw the strips from this frame instead of the app's own.

        What production has been finding, on a build that writes to a test
        database. See ``production_history``; None puts it back to the frame
        the window gave.
        """
        self._history_frame = dataframe
        self._refresh_vats()

    def _history(self):
        """The frame the strips are read from: production's, or ours."""
        history = getattr(self, "_history_frame", None)
        return self.frame if history is None else history

    def _vat(self, vat: str, automatic: bool, probes=()) -> VatSampling:
        """One vat as the cards want it, the rule's proposal included.

        The proposal is REPLAYED from the verdicts since the vat was dumped
        rather than stepped on from what it was last time, so it does not
        matter whether this app was running when a result landed. See
        ``adaptive``.

        The rate line is RECORDED, not measured: it is the figures somebody
        or the rule actually set, from the log in 019. It used to be read back
        off how far apart the tests fell, which is a different quantity and a
        misleading one, since half of QC's tests are containment. See
        ``interval_history``.
        """
        if demo_history.DEMO:
            # Made up, on purpose and temporarily: see demo_history.
            return VatSampling(
                vat=vat, interval=demo_history.interval_of(vat),
                proposed=demo_history.interval_of(vat), automatic=automatic,
                floor=demo_history.bounds_of(vat)[0],
                ceiling=demo_history.bounds_of(vat)[1],
                recent=demo_history.marks_of(vat),
                history=demo_history.intervals_of(vat))
        interval = current_intervals.current_for(self._intervals, vat)
        rows = recent_rows(self._history(), vat, probes=probes)
        marks = tuple(mark for _, mark, _ in rows)
        age = self._ages.get(vat)
        advice = adaptive.recommend(
            rows, self._ladder,
            amp_hours=age.amp_hours if age else None,
            dumped=age.dumped if age else None)
        return VatSampling(
            vat=vat, interval=interval, proposed=advice.interval,
            automatic=automatic, floor=advice.floor, ceiling=advice.ceiling,
            recent=marks,
            electrodes=tuple((marking, made) for marking, _, made in rows),
            history=interval_history.series(rows, self._changes.get(vat, ())),
            advice=advice)

    # ---- out -------------------------------------------------------------
    def _on_auto(self, vat: str, on: bool) -> None:
        if callable(self._on_auto_changed):
            self._on_auto_changed(vat, on)
        self._refresh_vats()

    def _on_apply(self, vat: str, interval: int) -> None:
        """Write a proposed interval, through the same call the spin boxes use."""
        if callable(self._on_interval_changed):
            self._on_interval_changed(vat, int(interval))
        self.reload_intervals()

