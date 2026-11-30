"""One vat's sampling history: the tests behind it, and the rate it ran at.

SHARED BY BOTH METHODS ON PURPOSE. Whichever of them is deciding the interval,
the plant was sampled at one rate at any one moment, so the history is one
thing and both tabs draw it from the same place. Once there is a table behind
it, that is the one table both of them read.

The evidence strip is the adaptive method's argument rather than part of the
history, so it is drawn only where that argument is being made: the statistical
tab asks for the rate alone.

NOTHING IS COMPUTED HERE. The widgets are handed a :class:`VatSampling` per vat
and draw it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QToolTip,
    QVBoxLayout, QWidget,
)

from src.data_access.sampling.adaptive import Recommendation
from src.data_access.sampling.recent import (
    PROBE, TESTED_BAD, TESTED_GOOD, UNTESTED,
)
from ..date_display import format_utc_timestamp_for_display
from ..sampling_charts import BAD, GOOD, INK, MUTED
from ..styles.table_styles import SLIM_SCROLLBAR_STYLE
from .vat_rate_card import EDGE, RATE_PREFIX, text_style


TINT = {UNTESTED: "#D8E4E7", TESTED_GOOD: GOOD, TESTED_BAD: BAD,
        PROBE: "#F3B6B1"}
MARK_LABELS = ((TESTED_GOOD, "tested, passed"), (TESTED_BAD, "tested, failed"),
               (PROBE, "tested after a failure, not counted"),
               (UNTESTED, "not tested"))
# The same words on a tooltip, where there is no swatch beside them to say
# which colour is being explained.
MARK_WORDS = dict(MARK_LABELS)

# The card under the cards: what QC actually did, and the rate it did it at.
EVIDENCE_TITLE = "QC History"

@dataclass(frozen=True)
class VatSampling:
    """One vat's sampling rate, where it is going, and what says so."""

    vat: str
    # What the database holds today, as "test one in every this many".
    interval: int = 0
    # What the method would set. The same as ``interval`` when it agrees.
    proposed: int = 0
    automatic: bool = False
    # The floor and the ceiling of the band this bath is in. The method may
    # move the interval only between them.
    floor: int = 0
    ceiling: int = 0
    # What the rule made of the vat, and the facts it got there by: the band,
    # the bath's age and how many of the remembered tests failed. None where
    # nothing has worked it out, which is every made up vat in demo mode.
    advice: Recommendation | None = None
    # When the rate last changed, in words. Fills the space a proposal would
    # take, so a card with nothing to apply does not read as half drawn.
    last_moved: str = ""
    # The last stretch of electrodes, oldest first, one token each.
    recent: tuple[str, ...] = ()
    # ``(marking, made)`` for the same stretch, in the same order. What a tick
    # says when it is pointed at; empty where nobody asked for the detail.
    electrodes: tuple[tuple[str, str], ...] = ()
    # The interval over the same stretch, one value per electrode, so the two
    # strips read against each other.
    history: tuple[int, ...] = ()

    @property
    def waiting(self) -> bool:
        """Whether there is a proposal nobody has applied yet."""
        return bool(self.proposed) and self.proposed != self.interval

# The same text as the cards beside it, so one tab cannot drift from the other.
_text = text_style

# Room above and below the line inside the chart, so a rate sitting at the top
# of its range is not drawn on the frame.
CHART_PAD = 9.0
# The axis line and its ticks. EDGE is a gridline tint and all but disappears
# where the scale itself has to be seen.
AXIS = "#A9BFC5"
# About this many numbers up the side: enough to read a rate off the chart,
# few enough that the labels do not collide in the height one vat gets.
AXIS_STEPS = 4
# What gets a number: the rate in force now, and the two bounds it may move
# between. Every rate the stretch ever ran at would be six figures up a chart
# an inch tall, and the one worth reading at a glance is the one it is on.



def scale_of(values, floor: int = 0, ceiling: int = 0) -> tuple[int, int]:
    """The lowest and highest interval the chart has to fit, bounds included.

    Nought is not a rate, it is a stretch nobody recorded the rate for, and
    letting it into the scale drags the axis down to nothing and squeezes the
    line into the top half of a chart that is mostly empty.
    """
    known = [value for value in values if value]
    if not known:
        return 0, 0
    low = min([*known, floor or min(known)])
    high = max([*known, ceiling or max(known)])
    return low, high


def height_of(value: int, low: int, high: int, height: float) -> float:
    """Where one interval sits, in a chart this tall."""
    top, bottom = CHART_PAD, height - CHART_PAD
    if high == low:
        return (top + bottom) / 2
    return bottom - (value - low) / (high - low) * (bottom - top)


def axis_step(span: int, steps: int = AXIS_STEPS) -> int:
    """A round gap between the numbers: 1, 2, 5, 10, 20, 50 and so on."""
    if span <= 0:
        return 1
    rough = span / steps
    power = 10 ** max(0, int(math.floor(math.log10(rough))))
    for nice in (1, 2, 5, 10):
        if nice * power >= rough:
            return int(nice * power)
    return int(10 * power)


def levels_of(values, floor: int = 0, ceiling: int = 0) -> list[int]:
    """The numbers up the side: an ordinary scale at a round step.

    The ends are always named, since they are what the chart is drawn against,
    and a round figure landing on top of one is dropped rather than printed
    over it.
    """
    low, high = scale_of(values, floor, ceiling)
    if not values:
        return []
    if high == low:
        return [low]
    step = axis_step(high - low)
    marks = {low, high}
    for level in range(((low // step) + 1) * step, high, step):
        if min(level - low, high - level) >= step * 0.4:
            marks.add(level)
    return sorted(marks)


# The least room a number needs over the one under it, labels being about
# eleven pixels tall. A short chart gets fewer numbers, not a stack of them.
LABEL_GAP = 15.0


def spaced_levels(levels, low: int, high: int, height: float,
                  gap: float = LABEL_GAP) -> list[int]:
    """The numbers that still fit, in a chart only this tall.

    The two ends are kept, since they are what the chart is drawn against,
    and a round figure crowding one of them is the one that goes.
    """
    if len(levels) < 2 or height <= 0:
        return list(levels)

    def where(level: int) -> float:
        return height_of(level, low, high, height)

    kept = [levels[0]]
    for level in levels[1:-1]:
        if abs(where(level) - where(kept[-1])) >= gap:
            kept.append(level)
    while len(kept) > 1 and abs(where(levels[-1]) - where(kept[-1])) < gap:
        kept.pop()
    kept.append(levels[-1])
    return kept


class HoveredColumns(QWidget):
    """A chart one column wide per electrode, which answers the pointer.

    Said from the mouse move rather than from Qt's tooltip event, which arrives
    most of a second later: on a row this dense that reads as nothing being
    hoverable at all.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._pitch = 7.0
        self.setMouseTracking(True)

    def drawn(self) -> int:
        """How many electrodes are drawn, which is what the subclass holds."""
        raise NotImplementedError

    def tip_at(self, x: float) -> str:
        """What the electrode under this x says, or '' where none does."""
        raise NotImplementedError

    def set_pitch(self, pitch: float) -> None:
        """How much width one electrode gets. Set by whatever scrolls this."""
        self._pitch = max(1.0, float(pitch))
        self._resize()

    def _at(self, x: float) -> int:
        """Which electrode is under this x, or -1 past either end."""
        index = int(x // self._pitch)
        return index if 0 <= index < self.drawn() else -1

    def _resize(self) -> None:
        self.setFixedWidth(int(self._pitch * self.drawn()))
        self.update()

    def _say(self, x: float, where) -> None:
        """Put what is under the pointer on screen, or clear it.

        Qt reshows the same text without blinking it, so this can be called on
        every move: dragging along the row updates in place.
        """
        text = self.tip_at(x)
        if text:
            QToolTip.showText(where, text, self)
        else:
            QToolTip.hideText()

    def mouseMoveEvent(self, event) -> None:
        self._say(event.position().x(), event.globalPosition().toPoint())
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        QToolTip.hideText()
        super().leaveEvent(event)

    def event(self, event) -> bool:
        """The same answer for a pointer that arrived without moving over the
        chart, a scroll or the window coming up underneath it."""
        if event.type() == QEvent.Type.ToolTip:
            self._say(event.pos().x(), event.globalPos())
            return True
        return super().event(event)


class EvidenceStrip(HoveredColumns):
    """The last stretch of electrodes as ticks, oldest on the left.

    The whole argument for an interval is which of the recent electrodes were
    tested and how they came out, so it is drawn rather than summarised. A long
    unbroken green run is why the rate relaxed, and it reads in one look.

    A RESULT IS LOUD AND A GAP IS NEARLY INVISIBLE. The untested ones are only
    there to show how far apart the tests are; reading them as data is the one
    mistake this picture could cause, so they are a pale hairline and the
    tested ones are four times their width and the full height.
    """

    # Both widths follow the room each electrode gets, so a wide window draws
    # fat bars rather than the same hairlines with more white between them.
    TESTED_SHARE = 0.8
    UNTESTED_SHARE_WIDE = 0.46
    TESTED_RANGE = (5.0, 22.0)
    UNTESTED_RANGE = (2.0, 10.0)
    # How tall a gap is, as a share of the strip. Still short, and sitting on
    # the floor, so the row of them reads as a ruler rather than as results.
    UNTESTED_HEIGHT = 0.52
    RADIUS = 2.0

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._marks: tuple[str, ...] = ()
        # (marking, made) per tick, for the tooltip. A tick on its own cannot
        # be read back to an electrode, which is the first thing anybody looking
        # at a failure wants.
        self._electrodes: tuple[tuple[str, str], ...] = ()
        self.setFixedHeight(34)

    def show_marks(self, marks, electrodes=()) -> None:
        self._marks = tuple(marks)
        self._electrodes = tuple(electrodes)
        self._resize()

    def drawn(self) -> int:
        return len(self._marks)

    def tip_at(self, x: float) -> str:
        """What the electrode under this x says, or '' where none does.

        Only a tested one says anything: an untested tick is drawn to show the
        spacing, and naming it would invite reading the gaps as results.
        """
        index = self._at(x)
        if index < 0 or index >= len(self._electrodes):
            return ""
        if self._marks[index] == UNTESTED:
            return ""
        marking, made = self._electrodes[index]
        lines = [f"{marking}  {MARK_WORDS.get(self._marks[index], '')}".strip()]
        when = format_utc_timestamp_for_display(made)
        if when:
            lines.append(f"Made {when}")
        return "\n".join(lines)

    def paintEvent(self, event) -> None:
        if not self._marks:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        height = float(self.height())
        for index, mark in enumerate(self._marks):
            tested = mark != UNTESTED
            share, (least, most) = ((self.TESTED_SHARE, self.TESTED_RANGE)
                                    if tested else
                                    (self.UNTESTED_SHARE_WIDE,
                                     self.UNTESTED_RANGE))
            width = min(max(self._pitch * share, least), most)
            width = min(width, max(1.0, self._pitch - 1))
            tall = height if tested else height * self.UNTESTED_HEIGHT
            # Centred in its own slot, so the ticks line up with the chart
            # under them whatever width each one is drawn at.
            left = index * self._pitch + (self._pitch - width) / 2
            painter.setBrush(QColor(TINT.get(mark, TINT[UNTESTED])))
            painter.drawRoundedRect(QRectF(left, height - tall, width, tall),
                                    self.RADIUS, self.RADIUS)
        painter.end()


class IntervalTrack(HoveredColumns):
    """What the interval was over that same stretch, as a step line.

    Drawn under the strip and against the same electrodes, so the moment a
    failure pulled the rate down is one glance rather than two charts.
    """

    # What a point says before enough tests have gone by to measure a rate.
    UNKNOWN = "no rate yet"

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._values: tuple[int, ...] = ()
        # The production stamp per electrode, so a point on the line can say
        # when the rate was that. Empty where the frame carries no dates.
        self._dates: tuple[str, ...] = ()
        self._floor = 0
        self._ceiling = 0
        self.setFixedHeight(88)

    def show_track(self, values, floor: int = 0, ceiling: int = 0,
                   dates=()) -> None:
        self._values = tuple(values)
        self._dates = tuple(dates)
        self._floor, self._ceiling = int(floor), int(ceiling)
        self._resize()

    def drawn(self) -> int:
        return len(self._values)

    def tip_at(self, x: float) -> str:
        """The rate at this point in the history, and when that was.

        Anywhere in the column answers, not the two pixels of line itself: the
        question is what the rate was there, and the line is only where it is
        drawn.
        """
        index = self._at(x)
        if index < 0:
            return ""
        value = self._values[index]
        lines = [f"{RATE_PREFIX} {value}" if value else self.UNKNOWN]
        when = (format_utc_timestamp_for_display(self._dates[index])
                if index < len(self._dates) else "")
        if when:
            lines.append(when)
        return "\n".join(lines)

    def paintEvent(self, event) -> None:
        if len(self._values) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        low, high = scale_of(self._values, self._floor, self._ceiling)

        def y_of(value: int) -> float:
            return height_of(value, low, high, float(self.height()))

        # A line under each number on the axis, so the eye can carry the figure
        # across a chart that is wider than the window.
        painter.setPen(QPen(QColor(EDGE), 1, Qt.PenStyle.DashLine))
        for level in spaced_levels(levels_of(self._values, self._floor,
                                             self._ceiling),
                                   low, high, float(self.height())):
            height = y_of(level)
            painter.drawLine(QPointF(0.0, height),
                             QPointF(float(self.width()), height))

        # Down the middle of each electrode's slot, the same place the tick
        # above it is drawn.
        def x_of(index: int) -> float:
            return index * self._pitch + self._pitch / 2

        # A GAP IS NOT A VALUE. Nought means nobody recorded the rate over that
        # stretch, so the pen lifts rather than dropping to the floor and
        # drawing a cliff where the record simply begins.
        path = QPainterPath()
        drawing = False
        for index, value in enumerate(self._values):
            if not value:
                drawing = False
                continue
            if not drawing:
                path.moveTo(x_of(index) if index else 0.0, y_of(value))
                drawing = True
                continue
            # Square corners: the interval is a setting that jumps, never a
            # quantity that slides between two values.
            path.lineTo(x_of(index), y_of(self._values[index - 1] or value))
            path.lineTo(x_of(index), y_of(value))
        if drawing:
            path.lineTo(float(self.width()), y_of(self._values[-1]))
        painter.setPen(QPen(QColor(INK), 2))
        painter.drawPath(path)
        painter.end()


class IntervalAxis(QWidget):
    """The rates the chart beside it ran at, as numbers up the left.

    OUTSIDE THE SCROLL AREA. The chart is a thousand electrodes wide and the
    axis is not, so it is drawn here and stays put while the history slides
    past it.
    """

    WIDTH = 46
    # How far the tick pokes out of the axis line, beside its number.
    TICK = 4.0

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._values: tuple[int, ...] = ()
        self._floor = 0
        self._ceiling = 0
        self.setFixedWidth(self.WIDTH)

    def show_scale(self, values, floor: int = 0, ceiling: int = 0) -> None:
        self._values = tuple(values)
        self._floor, self._ceiling = int(floor), int(ceiling)
        self.update()

    def paintEvent(self, event) -> None:
        if not self._values:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(MUTED))
        font = painter.font()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)

        low, high = scale_of(self._values, self._floor, self._ceiling)
        levels = spaced_levels(
            levels_of(self._values, self._floor, self._ceiling),
            low, high, float(self.height()))
        edge = float(self.width()) - 1.0

        # The axis itself: a line down the side with a tick at each figure,
        # so the numbers read as a scale rather than as labels floating there.
        painter.setPen(QPen(QColor(AXIS), 1))
        painter.drawLine(QPointF(edge, height_of(high, low, high, float(self.height()))),
                         QPointF(edge, height_of(low, low, high, float(self.height()))))
        for level in levels:
            height = height_of(level, low, high, float(self.height()))
            painter.setPen(QPen(QColor(AXIS), 1))
            painter.drawLine(QPointF(edge - self.TICK, height),
                             QPointF(edge, height))
            painter.setPen(QColor(MUTED))
            box = QRectF(0.0, height - 7.0, edge - self.TICK - 3.0, 14.0)
            painter.drawText(box, int(Qt.AlignmentFlag.AlignRight
                                      | Qt.AlignmentFlag.AlignVCenter),
                             str(level))
        painter.end()


class Timeline(QWidget):
    """The strip and the chart under it, scrolled together, newest on the right.

    ONE SCROLL AREA FOR BOTH. They are two views of the same electrodes, and a
    tick that did not sit above the rate it was tested at would be worse than
    not drawing the rate at all. The axis stays outside it, pinned.

    It opens at the right hand end, on what was made last, and a reader drags
    left into the past. Having scrolled back, a redraw leaves them where they
    were: the frame is reloaded on a timer and jumping to the newest electrode
    under somebody's hand would make the history unreadable.
    """

    # How many electrodes fit across before it starts scrolling. The width each
    # one gets follows from this and from however wide the window is.
    VISIBLE = 180
    MIN_PITCH = 4.0
    STRIP_HEIGHT = 34
    # The chart takes whatever height the window can spare, down to this. A
    # fixed height is what used to push the third vat off the bottom of a
    # small screen, and a row half on screen is a row nobody can read.
    CHART_MIN = 42
    GAP = 4
    # Room under the pair for the horizontal scrollbar.
    BAR = 14
    # The vat's name where there is no strip to hang it beside. The chart and
    # the axis are separate widgets of equal height, so whatever stands over
    # one has to stand over the other or the scale slides off the line.
    NAME_HEIGHT = 18

    def __init__(self, parent=None, marks: bool = True) -> None:
        super().__init__(parent)
        self._marks = bool(marks)
        head = self.STRIP_HEIGHT if self._marks else self.NAME_HEIGHT
        self.strip = EvidenceStrip()
        self.track = IntervalTrack()
        self.axis = IntervalAxis()
        # In the row rather than over it: a heading line per vat cost three
        # lines of a card that has to hold three vats without scrolling.
        self.title = QLabel("")
        self.title.setStyleSheet(_text(12, 700))
        self.title.setFixedHeight(head)
        self.title.setAlignment(Qt.AlignmentFlag.AlignRight
                                | Qt.AlignmentFlag.AlignVCenter)

        inner = QWidget()
        inner.setObjectName("timeline")
        inner.setStyleSheet("QWidget#timeline { background: transparent; }")
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(self.GAP)
        if self._marks:
            column.addWidget(self.strip, 0)
        else:
            self.strip.setParent(inner)
            self.strip.hide()
            column.addSpacing(head)
        column.addWidget(self.track, 0)

        self.scroll = QScrollArea()
        self.scroll.setWidget(inner)
        self.scroll.setWidgetResizable(False)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            + SLIM_SCROLLBAR_STYLE)

        # The axis hangs level with the chart, so the strip's height is held
        # open above it rather than the two columns drifting apart.
        side = QVBoxLayout()
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(self.GAP)
        side.addWidget(self.title, 0)
        side.addWidget(self.axis, 0)
        side.addStretch(1)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addLayout(side, 0)
        row.addWidget(self.scroll, 1)
        self.setMinimumHeight(head + self.GAP + self.CHART_MIN + self.BAR)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)
        self._share_height()

    def show_history(self, vat: str, marks, values, floor: int = 0,
                     ceiling: int = 0, electrodes=()) -> None:
        """Draw one vat, keeping where the reader had scrolled to."""
        self.title.setText(f"Vat {vat}")
        bar = self.scroll.horizontalScrollBar()
        # At the right hand end counts as "following the newest", so it keeps
        # following. Anywhere else is a place somebody chose to be.
        following = bar.value() >= bar.maximum() - 1
        self.strip.show_marks(marks, electrodes)
        self.track.show_track(values, floor, ceiling,
                              tuple(made for _, made in electrodes))
        self.axis.show_scale(values, floor, ceiling)
        self._fit()
        if following:
            self._to_newest()

    def _to_newest(self) -> None:
        """Scroll to the right hand end, once the range is known.

        Deferred by one turn: the scrollbar's maximum is set when Qt lays the
        inner widget out, and reading it before that gives zero, which is the
        far past.
        """
        QTimer.singleShot(0, self._jump_to_newest)

    def _jump_to_newest(self) -> None:
        try:
            bar = self.scroll.horizontalScrollBar()
            bar.setValue(bar.maximum())
        except RuntimeError:
            # The row was dropped between asking and the turn coming round,
            # a vat that went away while the frame was being redrawn.
            pass

    def _share_height(self) -> None:
        """Give the chart whatever height is left under the strip."""
        head = self.STRIP_HEIGHT if self._marks else self.NAME_HEIGHT
        room = self.height() - head - self.GAP - self.BAR
        chart = max(self.CHART_MIN, room)
        if chart == self.track.height() and chart == self.axis.height():
            return
        self.track.setFixedHeight(chart)
        self.axis.setFixedHeight(chart)
        self.scroll.widget().adjustSize()

    def _fit(self) -> None:
        """Share the width out, VISIBLE electrodes at a time."""
        room = self.scroll.viewport().width()
        pitch = max(self.MIN_PITCH, room / self.VISIBLE)
        self.strip.set_pitch(pitch)
        self.track.set_pitch(pitch)
        self.scroll.widget().adjustSize()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        bar = self.scroll.horizontalScrollBar()
        following = bar.value() >= bar.maximum() - 1
        self._share_height()
        self._fit()
        if following:
            self._to_newest()

class VatHistories(QWidget):
    """Every vat's history, one row each, with a key over them.

    ``marks`` says whether the tests themselves are drawn above each line. The
    tab that is arguing from them shows them; the one that only wants to know
    what the rate has been does not.
    """

    def __init__(self, parent=None, marks: bool = True) -> None:
        super().__init__(parent)
        self._marks = bool(marks)
        self._vats: dict[str, VatSampling] = {}
        # One row per vat, built as each vat first appears.
        self.timelines: dict[str, Timeline] = {}

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        self.legend = QHBoxLayout()
        self.legend.setContentsMargins(0, 0, 0, 0)
        self.legend.setSpacing(14)
        if self._marks:
            box.addLayout(self.legend, 0)
        self.rows = QVBoxLayout()
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(8)
        box.addLayout(self.rows, 1)

    def show_vats(self, vats) -> None:
        """Draw these vats, and drop the row of any that has gone."""
        self._vats = {vat.vat: vat for vat in vats}
        seen: list[str] = []
        for name, vat in self._vats.items():
            self._timeline_of(name).show_history(name, vat.recent, vat.history,
                                                 vat.floor, vat.ceiling,
                                                 vat.electrodes)
            seen.extend(vat.recent)
        for name in list(self.timelines):
            # A vat that has gone takes its row with it rather than leaving a
            # stale history on screen.
            if name in self._vats:
                continue
            timeline = self.timelines.pop(name)
            timeline.setParent(None)
            timeline.deleteLater()
        if self._marks:
            self._draw_legend(seen)

    def _timeline_of(self, vat: str) -> Timeline:
        """The row for one vat, made the first time it is drawn."""
        timeline = self.timelines.get(vat)
        if timeline is None:
            timeline = self.timelines[vat] = Timeline(marks=self._marks)
            # An equal share each, so three vats fill the card however tall
            # the window happens to be.
            self.rows.addWidget(timeline, 1)
        return timeline

    def _draw_legend(self, marks) -> None:
        """What the ticks mean, for the kinds actually on the strips."""
        while self.legend.count():
            item = self.legend.takeAt(0)
            if item.widget() is not None:
                item.widget().setParent(None)
        shown = set(marks)
        for mark, words in MARK_LABELS:
            if mark not in shown and mark != UNTESTED:
                continue
            swatch = QLabel()
            swatch.setFixedSize(10, 10)
            swatch.setStyleSheet(f"background: {TINT[mark]}; border-radius: 2px;")
            label = QLabel(words)
            label.setStyleSheet(text_style(11, 500, MUTED))
            self.legend.addWidget(swatch, 0)
            self.legend.addWidget(label, 0)
        self.legend.addStretch(1)
