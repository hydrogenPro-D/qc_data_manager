"""The crack model's opinion of one sample, beside the operator's own.

A scale from clean to cracked, the model's score on it, what the operator
chose, and how far apart the two are. Flagged when they are two
classifications apart or more, which is "fine" against "microcracks": a
disagreement somebody should look at rather than a matter of taste.

NOTHING IS COMPUTED HERE. The widget is handed a :class:`SampleScore` and
draws it. What the number means lives in ``crack_scoring``.

IT SAYS DEMO ACROSS IT, on purpose and at the plant's request. The model
agrees with its graders 82% of the time by rank, which is a good second
opinion and not a verdict, and nothing in the application reads it. The
watermark is what stops a panel that looks official from being treated as one.

SCORING IS SLOW, about five seconds a frame on a processor without a graphics
card, so the panel is given its answer rather than fetching it: the window it
sits in opens at once with the data, and this fills in afterwards. See
:class:`CrackScoreWorker`.
"""

from __future__ import annotations

import time
from pathlib import Path

from PyQt6.QtCore import (QObject, QPoint, QPointF, QRectF, Qt, QThread,
                          QTimer, pyqtSignal)
from PyQt6.QtGui import (QColor, QFont, QFontMetrics, QLinearGradient,
                         QPainter, QPen, QPixmap)
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                             QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from src.data_access.sem_edx.crack_scoring import (
    FLAG_DISTANCE, REJECT_SCORE, STAGE_PREPARING, STAGE_SCORING, FrameScore,
    SampleScore, current_model_id, distance, flagged, name_of_band,
    severity_of_note,
)
from src.data_access.sem_edx.sem_note_rules import CATEGORIES
from ..styles.table_styles import SLIM_SCROLLBAR_STYLE
from .thinking_brain import ThinkingBrain
from .zoomable_image import ZoomableImage

TITLE = "Model classification"
# The stamp says what a subtitle used to: a trial, read by nothing.
DEMO_TEXT = "DEMO"
# Both opinions are named, so neither line can be mistaken for the other. The
# model makes an assessment; the operator's is the result.
MODEL_LINE = "Model assessment: {name}"
OPERATOR_LINE = "Operator: {name}"
OPERATOR_NONE = "Operator: not classified"

# Clean on the left, cracked on the right, because that is the direction the
# five classifications run in and the direction the number grows.
CLEAN = "#14B8A6"
MIDDLE = "#F5B301"
CRACKED = "#E05A4F"
INK = "#1F2937"
MUTED = "#6B7280"
EDGE = "#DCE8EA"
CARD = "#FFFFFF"
FLAG_INK = "#B91C1C"
FLAG_FILL = "#FEF2F2"
FONT = "'Segoe UI', 'Inter', Arial, sans-serif"

# The scale itself: where the bands change, which is every fifth.
TICKS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
# The two ends, named. A number between nought and one says nothing on its own
# to somebody who has not been told which end is the bad one.
SCALE_ENDS = (CATEGORIES[0], CATEGORIES[-1])
REJECT_INK = "#B91C1C"
BAR_HEIGHT = 14
BAR_PAD = 10
# Room under the numbers for the two words.
WORD_HEIGHT = 15
# Room under the bar for the numbers, and above it for the captures' marks
# with their ordinals over them.
LABEL_HEIGHT = 16
MARKER_HEIGHT = 28
SCALE_HEIGHT = MARKER_HEIGHT + BAR_HEIGHT + LABEL_HEIGHT + WORD_HEIGHT + 4

PANEL_NAME = "crackScorePanel"
# Wide enough that the capture is worth looking at. The panel is mostly a
# picture now, and a picture of nickel foam at 244 px across is a grey smudge:
# whether the ligaments are cracked is the whole question being asked.
PANEL_WIDTH = 400
# HOW LONG THE ANIMATION IS SHOWN AT LEAST. A score read back from the database
# arrives in a few milliseconds, and a panel that flickers once and fills in
# looks like a glitch rather than like something that happened. So the answer
# waits for the animation rather than the other way round. It costs a second
# and a bit of a window nobody is reading yet.
MIN_THINKING_MS = 2000
# The captures above the figures, at the microscope's own 4:3. A floor, not a
# size: the panel grows with the window and the capture grows with it.
THUMB_WIDTH = PANEL_WIDTH - 24
THUMB_HEIGHT = THUMB_WIDTH * 3 // 4
# AND NO TALLER. A wide panel makes a 4:3 capture tall enough to push the
# figures off the bottom of the window, which is the one thing the panel is
# for. Past this the capture stops growing and the picture sits in the middle
# of its box; the viewer is where a capture is looked at life size.
THUMB_MAX_HEIGHT = 290
# ENOUGH FOR AN ORDINARY SAMPLE, ALL OF IT. The panel decides how tall the
# window opens, and at 520 it opened on a capture with the verdict under the
# fold, which is the one thing somebody opened it to read. 640 covers the
# capture, the scale, the verdict, three captures listed and the flag. A
# sample with fifteen captures is taller still and scrolls, which is right:
# forcing the window to 840 to list them all would be worse.
PANEL_MIN_HEIGHT = 640
# Side by side, the panel holds two columns and needs room for both: a
# capture worth looking at and a column of figures that does not wrap every
# line. Squeezed into one panel's width the figures were cut off the edge.
# Sized to fit, not to fill. The dialog that uses this sits on a laptop
# screen, and a window whose layout wants more than the screen is not made
# bigger by Qt, it is clipped: the figures were cut off the right edge.
SIDE_PANEL_WIDTH = 650
FIGURES_WIDTH = 280
# The title above the capture and the pager under it, which the capture does
# not get to use.
PAGER_ROOM = 78
# WHERE THE STAMP STARTS, as a fixed distance down the panel rather than
# wherever the capture happens to end. Tied to the capture it moved every time
# the panel re-laid out, which is on every score, every page and every resize,
# and a watermark that jumps draws the eye to itself all day. This is the
# title, a capture at its full height, and the pager under it.
# What each capture is kept at in memory, ready to be scaled down to whatever
# the panel is at this moment. The originals are 2560x1920 and three of them
# held at full size is sixty megabytes for a dialog.
KEPT_WIDTH = 1400
STAMP_ABOVE = 24
STAMP_BELOW = 34

PAGER = "{at} of {total}"
# What the animation says, per stage. One image is not "1st of 1".
STAGE_WORDS = {STAGE_PREPARING: "Image processing {nth} of {total} images",
               STAGE_SCORING: "AI model is scoring {nth} of {total} images"}
STAGE_ALONE = {STAGE_PREPARING: "Image processing",
               STAGE_SCORING: "AI model is scoring"}
# THE VERDICT IS THE SAMPLE'S, and it holds still while the captures are paged
# through. The figures used to follow the picture, which meant the panel's own
# answer moved every time somebody pressed Next.
FINAL_LINE = "Model assessment: {name}"
# One row per capture, the one being looked at in bold, the one that decides
# marked. This is what ties a picture to a prediction.
# THREE DECIMALS, which is what the model is deterministic to and what the
# database stores. At two, a capture at 0.1996 and one at 0.2012 both print
# 0.20 while falling either side of the line between Fine and Few micro
# cracks, and the list reads as though one number produced two answers.
CAPTURE_ROW = "{nth}&nbsp; {score:.3f}&nbsp; {name}"

# A capture Qt cannot decode. The model may still have scored it, so this is
# about the picture, not about the score.
THUMB_MISSING = "no preview"
PAGER_STYLE = """
QPushButton { background: #F3F7F8; color: #1F2937; border: 1px solid #DCE8EA;
              border-radius: 4px; padding: 2px 10px; font-size: 11px;
              font-weight: 700; }
QPushButton:hover:enabled { background: #E8F1F2; }
QPushButton:disabled { color: #B6C2C4; }
"""


# EVERY RUNNING SCORE, HELD HERE. A QThread destroyed while it is still
# running takes the process with it, and a panel can be dropped without ever
# being closed: a dialog built and discarded, or one garbage collected while
# the model is still reading. Parented to the panel, the thread died with it;
# held here, it finishes on its own and lets go. Qt drops a connection to a
# destroyed receiver by itself, so the answer simply goes nowhere.
_running: set = set()


def _band_of(score: float) -> tuple[int, str]:
    """The band a stored score falls in, the same five the model uses."""
    band = max(0, min(int(float(score) * len(CATEGORIES)), len(CATEGORIES) - 1))
    return band, CATEGORIES[band]


def _ordinal(number: int) -> str:
    """1 -> 1st, 2 -> 2nd. The teens are the exception, as ever."""
    if 10 <= number % 100 <= 20:
        ending = "th"
    else:
        ending = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{ending}"


def _text(size: int, weight: int = 500, colour: str = INK) -> str:
    return (f"font-family: {FONT}; font-size: {size}px; font-weight: {weight};"
            f"color: {colour}; background: transparent; border: none;")


class CrackScoreWorker(QObject):
    """Scores one sample off the UI thread, once, then stops.

    A thread per panel rather than a pool: a panel is opened by hand, one at a
    time, and the model holds a lock of its own anyway. Scoring a sample is
    seconds, so there is nothing to gain from sharing a worker and a great
    deal to lose from a half finished one outliving the window that asked.
    """

    done = pyqtSignal(object)
    # (stage, which capture, how many). Queued across the thread boundary by
    # Qt, so the panel's own repainting happens where it belongs.
    stage = pyqtSignal(str, int, int)

    def __init__(self, paths) -> None:
        super().__init__()
        self._paths = [str(path) for path in (paths or [])]

    def run(self) -> None:
        from src.data_access.sem_edx.crack_scoring import score_sample

        try:
            self.done.emit(score_sample(self._paths, on_stage=self.stage.emit))
        except Exception as e:  # never leave the panel waiting for ever
            self.done.emit(SampleScore(error=f"The model failed: {e}"))


class DemoStamp(QWidget):
    """``DEMO`` across whatever it covers, and invisible to the mouse."""

    # Of the panel's width, after the tilt. Big enough to read at a glance,
    # small enough that it never runs off the side of its own panel.
    FILL = 0.62
    TILT = -32

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Segoe UI", 10, QFont.Weight.Black)
        # Grown until it fills its share of the width, so the stamp is the
        # same size relative to any panel it is put on.
        wanted = self.width() * self.FILL
        for size in range(10, 80):
            font.setPointSize(size)
            if QFontMetrics(font).horizontalAdvance(DEMO_TEXT) >= wanted:
                break
        painter.setFont(font)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.rotate(self.TILT)
        painter.setPen(QPen(QColor(31, 41, 55, 30)))
        height = QFontMetrics(font).height()
        painter.drawText(QRectF(-self.width(), -height / 2, self.width() * 2,
                                height),
                         Qt.AlignmentFlag.AlignCenter, DEMO_TEXT)
        painter.end()


class CaptureView(ZoomableImage):
    """The capture, always at the microscope's 4:3, whatever width it gets.

    It keeps its own shape rather than being told one by the panel: inside a
    scroll area the panel is resized before the viewport settles, so a height
    worked out up there is worked out from the wrong width and stays wrong.
    """

    def __init__(self, parent=None, on_resize=None,
                 tallest: int = THUMB_MAX_HEIGHT) -> None:
        super().__init__(parent)
        self._on_resize = on_resize
        self._tallest = 0
        self.set_tallest(tallest)

    def set_tallest(self, tallest: int) -> None:
        """The most height this capture may take, and so the most width.

        NO WIDER THAN ITS OWN SHAPE ALLOWS. A label holding a 550 px wide
        pixmap reports that as its size hint, and a layout hands out stretch
        only above the hints, so without this the capture takes the room its
        neighbour needed and the figures are cut off the edge.
        """
        tallest = max(120, int(tallest))
        if tallest == self._tallest:
            return
        self._tallest = tallest
        self.setMaximumWidth(int(tallest * 4 / 3))
        self.setMaximumHeight(tallest)
        self.updateGeometry()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        wanted = max(1, min(self.width() * 3 // 4, self._tallest))
        if self.height() != wanted:
            # Settles in one more pass: the next resize finds them equal.
            self.setFixedHeight(wanted)
        if callable(self._on_resize):
            self._on_resize()


class ScaleBar(QWidget):
    """The scale, the model's mark on it, and the operator's.

    One picture rather than two numbers: how far apart they are is the thing
    being shown, and a gap between two marks says that without arithmetic.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedHeight(SCALE_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)
        self._scores: tuple[float, ...] = ()
        self._human: int | None = None
        self._at = -1

    def show_marks(self, scores, human_severity: int | None,
                   at: int = -1) -> None:
        """Every capture on the scale, with the one being viewed picked out.

        All of them rather than the worst alone: the captures are different
        spots on one electrode, and how far apart they landed is the thing a
        single mark hides.
        """
        self._scores = tuple(scores or ())
        self._human = human_severity
        self._at = int(at)
        self.update()

    def _x_of(self, value: float) -> float:
        left, right = BAR_PAD, self.width() - BAR_PAD
        return left + (right - left) * max(0.0, min(1.0, float(value)))

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        top = MARKER_HEIGHT
        left, right = BAR_PAD, self.width() - BAR_PAD

        gradient = QLinearGradient(left, 0.0, right, 0.0)
        gradient.setColorAt(0.0, QColor(CLEAN))
        gradient.setColorAt(0.5, QColor(MIDDLE))
        gradient.setColorAt(1.0, QColor(CRACKED))
        bar = QRectF(left, top, right - left, BAR_HEIGHT)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(bar, 3.0, 3.0)

        painter.setPen(QPen(QColor(255, 255, 255, 160), 1))
        for tick in TICKS[1:-1]:
            x = self._x_of(tick)
            painter.drawLine(QPointF(x, top), QPointF(x, top + BAR_HEIGHT))

        painter.setPen(QPen(QColor(MUTED)))
        painter.setFont(QFont("Segoe UI", 7))
        for tick in TICKS:
            x = self._x_of(tick)
            box = QRectF(x - 14, top + BAR_HEIGHT + 2, 28, LABEL_HEIGHT)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, f"{tick:.1f}")

        # WHERE THE PLANT STOPS ACCEPTING, drawn through the bar rather than
        # under it: it is a limit, not another tick.
        reject = self._x_of(REJECT_SCORE)
        painter.setPen(QPen(QColor(REJECT_INK), 2))
        painter.drawLine(QPointF(reject, top - 3),
                         QPointF(reject, top + BAR_HEIGHT + 3))

        # The two ends, named, under the numbers.
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        words = top + BAR_HEIGHT + LABEL_HEIGHT + 2
        painter.setPen(QPen(QColor(CLEAN).darker(115)))
        painter.drawText(QRectF(left, words, (right - left) / 2, WORD_HEIGHT),
                         Qt.AlignmentFlag.AlignLeft, SCALE_ENDS[0])
        painter.setPen(QPen(QColor(CRACKED).darker(115)))
        painter.drawText(QRectF(left + (right - left) / 2, words,
                                (right - left) / 2, WORD_HEIGHT),
                         Qt.AlignmentFlag.AlignRight, SCALE_ENDS[1])

        # The operator's classification first, under the model's, since it is
        # the one the model is being read against.
        if self._human:
            middle = (self._human - 0.5) / len(CATEGORIES)
            x = self._x_of(middle)
            painter.setPen(QPen(QColor(INK), 2, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(x, top - 2),
                             QPointF(x, top + BAR_HEIGHT + 2))

        for index, score in enumerate(self._scores):
            looking = index == self._at
            x = self._x_of(score)
            ink = QColor(INK)
            if not looking:
                ink.setAlphaF(0.42)
            painter.setPen(QPen(ink, 1))
            painter.setBrush(ink)
            size = 5.5 if looking else 4.0
            painter.drawPolygon(QPointF(x, top - 1),
                                QPointF(x - size, top - 1 - size * 1.6),
                                QPointF(x + size, top - 1 - size * 1.6))
            # The ordinal over its own mark, which is what ties a row of the
            # list below to a place on the scale.
            painter.setFont(QFont("Segoe UI", 7,
                                  QFont.Weight.Black if looking
                                  else QFont.Weight.Normal))
            painter.drawText(QRectF(x - 12, 0, 24, 12),
                             Qt.AlignmentFlag.AlignCenter, str(index + 1))
        painter.end()


class CrackScorePanel(QFrame):
    """The whole panel: the scale, the figures, and the DEMO stamp over it."""

    def __init__(self, parent=None, get_scores=None, on_scored=None,
                 show_operator: bool = True,
                 min_height: int = PANEL_MIN_HEIGHT,
                 capture_height: int = THUMB_MAX_HEIGHT,
                 side_by_side: bool = False) -> None:
        """``get_scores()`` answers ``{filename: {score, note, model_id}}``
        for this sample, and ``on_scored(filename, score, model_id, note)``
        records one. Both optional: without them the panel scores every time,
        which is what it did before there was anywhere to keep the answer.

        ``show_operator`` is False where the operator's own classification is
        already on screen beside the panel, which is every window with a
        Result box in it. Saying it twice, once in a box being typed into and
        once as a line of print, invites somebody to change one and believe
        the other. The image viewer has no such box, so there it stays.

        HOW FAR APART THEY ARE IS SAID EITHER WAY. That is the one thing no
        other part of the window shows.
        """
        super().__init__(parent)
        self._get_scores = get_scores
        self._on_scored = on_scored
        self._show_operator = bool(show_operator)
        self._side_by_side = bool(side_by_side)
        self.setObjectName(PANEL_NAME)
        # A floor rather than a width, so a window pulled wider gives the
        # capture the room instead of leaving it in a column of white.
        self.setMinimumWidth(SIDE_PANEL_WIDTH if side_by_side else PANEL_WIDTH)
        # The panel sets how tall its window opens. Beside a form that has a
        # summary and four fields of its own, the full floor makes a window
        # taller than the screen, so that caller asks for less and the list
        # scrolls instead.
        self.setMinimumHeight(int(min_height))
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Preferred)
        self.setStyleSheet(
            f"QFrame#{PANEL_NAME} {{ background: {CARD}; border: 1px solid "
            f"{EDGE}; border-radius: 4px; }}")
        self._thread: QThread | None = None
        self._worker: CrackScoreWorker | None = None
        self._note = ""
        # The last answer, kept so the comparison can be redrawn when somebody
        # changes their classification, without reading the images again.
        self._result: SampleScore | None = None
        # One capture to show instead of the worst, for a window that is
        # looking at one capture rather than at the sample. Empty means the
        # sample's verdict, which is the worst of them.
        self._focus = ""

        title = QLabel(TITLE)
        title.setStyleSheet(_text(12, 800))
        # Where the model came from and which one it is, for anybody who asks
        # the panel rather than reads it. The stamp carries the warning.
        self.setToolTip("")

        # THE CAPTURES THEMSELVES. A number about a picture, next to the
        # picture: paging through them moves the figures below with them, so
        # the score on the panel is always the score for what is on screen.
        self._capture_height = int(capture_height)
        self.thumb = CaptureView(on_resize=self._redraw_capture,
                                 tallest=self._capture_height)
        # THE FLOOR CANNOT BE BIGGER THAN THE CEILING, in either direction.
        # A minimum width of 376 beat a maximum of 306 and the capture stayed
        # 376 wide, which pushed the figures beside it over the panel's edge.
        widest = int(self._capture_height * 4 / 3)
        self.thumb.setMinimumSize(min(THUMB_WIDTH, widest),
                                  min(THUMB_HEIGHT, self._capture_height))
        self.thumb.setSizePolicy(QSizePolicy.Policy.Expanding,
                                 QSizePolicy.Policy.Fixed)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # THE CARD'S OWN WHITE, not a dark box. A capture held to a height
        # smaller than its width allows is centred in its label, and against
        # black that reads as two bars either side of the picture. Against the
        # card it reads as the picture sitting in the panel, which is what it
        # is.
        self.thumb.setStyleSheet(
            f"background: {CARD}; border: 1px solid {EDGE};"
            f"border-radius: 3px; color: {MUTED}; font-size: 10px;")
        self.previous_button = QPushButton("Previous")
        self.next_button = QPushButton("Next")
        self.pager = QLabel("")
        self.pager.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pager.setStyleSheet(_text(10, 600, MUTED))
        for button in (self.previous_button, self.next_button):
            button.setStyleSheet(PAGER_STYLE)
            button.setFixedHeight(22)
        self.previous_button.clicked.connect(lambda: self._step(-1))
        self.next_button.clicked.connect(lambda: self._step(1))
        pager_row = QHBoxLayout()
        pager_row.setContentsMargins(0, 0, 0, 0)
        pager_row.setSpacing(6)
        pager_row.addWidget(self.previous_button, 0)
        pager_row.addWidget(self.pager, 1)
        pager_row.addWidget(self.next_button, 0)
        self._pager_row = pager_row
        # The captures on show, and the scaled ones already read off the share.
        self._paths: list[str] = []
        self._at = 0
        # Each capture at KEPT_WIDTH, scaled down to the panel's size on the
        # way to the screen. Read once per capture however often it is drawn.
        self._thumbs: dict[str, QPixmap] = {}

        # Shown instead of the figures while the model reads. The panel is
        # the one place in this application with something worth watching
        # happen, so it gets to look like it.
        self.brain = ThinkingBrain()
        self.scale = ScaleBar()
        self.headline = QLabel("")
        self.headline.setStyleSheet(_text(20, 800))
        self.band = QLabel("")
        self.band.setWordWrap(True)
        self.band.setStyleSheet(_text(13, 800))
        # Every capture behind the verdict. The list says which one decides,
        # so a sentence saying the same thing was one line too many.
        self.captures = QLabel("")
        self.captures.setTextFormat(Qt.TextFormat.RichText)
        self.captures.setStyleSheet(_text(11, 500, MUTED))
        self.human = QLabel("")
        self.human.setWordWrap(True)
        self.human.setStyleSheet(_text(11, 600, MUTED))
        self.verdict = QLabel("")
        self.verdict.setWordWrap(True)
        self.verdict.setStyleSheet(_text(11, 700, MUTED))
        self.flag = QLabel("")
        self.flag.setWordWrap(True)
        self.flag.setStyleSheet(
            f"{_text(11, 800, FLAG_INK)} background: {FLAG_FILL};"
            f"border: 1px solid #FCA5A5; border-radius: 4px; padding: 5px 7px;")
        self.flag.hide()
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.detail.setStyleSheet(_text(10, 500, MUTED))

        # IT SCROLLS. A sample with fifteen captures has fifteen rows under
        # the verdict, and that is taller than the window it sits in. The
        # whole panel scrolls rather than the list alone, so a short window
        # can still reach the figures under the picture.
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            + SLIM_SCROLLBAR_STYLE)
        self.area.viewport().setStyleSheet("background: transparent;")
        self.area.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.area)

        box = QVBoxLayout(inner)
        box.setContentsMargins(12, 10, 12, 10)
        box.setSpacing(6)
        # The capture and its pager, which move together whichever way the
        # panel is laid out.
        self.capture_side = QWidget()
        capture_box = QVBoxLayout(self.capture_side)
        capture_box.setContentsMargins(0, 0, 0, 0)
        capture_box.setSpacing(6)
        # NOT centred: an alignment flag pins a widget to its size hint, and
        # the capture is supposed to fill whatever width it is given.
        capture_box.addWidget(self.thumb, 0)
        capture_box.addLayout(pager_row, 0)

        # Everything the model has to say.
        self.figures_side = QWidget()
        figures = QVBoxLayout(self.figures_side)
        figures.setContentsMargins(0, 0, 0, 0)
        figures.setSpacing(6)
        figures.addWidget(self.brain, 1)
        figures.addWidget(self.scale, 0)
        figures.addWidget(self.headline, 0)
        figures.addWidget(self.band, 0)
        figures.addWidget(self.captures, 0)
        figures.addWidget(self.human, 0)
        figures.addWidget(self.verdict, 0)
        figures.addWidget(self.flag, 0)
        figures.addWidget(self.detail, 0)
        figures.addStretch(1)

        box.addWidget(title, 0)
        if self._side_by_side:
            # SIDE BY SIDE, for a window that is wide and short. Stacked, a
            # capture big enough to judge by pushes the verdict off the
            # bottom; beside the figures it can be twice the size and the
            # window gets wider rather than taller.
            capture_box.addStretch(1)
            # THE FIGURES TAKE WHAT THEY NEED AND THE CAPTURE TAKES THE REST,
            # which is how the image viewer is laid out: a column of readings
            # beside a picture as big as the window allows.
            self.figures_side.setFixedWidth(FIGURES_WIDTH)
            pair = QHBoxLayout()
            pair.setContentsMargins(0, 0, 0, 0)
            pair.setSpacing(14)
            pair.addWidget(self.capture_side, 1)
            pair.addWidget(self.figures_side, 0)
            box.addLayout(pair, 1)
        else:
            box.addWidget(self.capture_side, 0)
            box.addSpacing(4)
            box.addWidget(self.figures_side, 1)

        # Over the whole panel, not under it. A watermark the figures can hide
        # behind is one somebody will not see on the screenshot they paste
        # into an email, which is exactly where it has to be legible.
        self.stamp = DemoStamp(self)
        # Nothing to show until captures arrive, and an empty capture view is
        # a black rectangle where a picture is supposed to be.
        self._show_capture()
        # Everything the answer is written into, hidden together while the
        # animation has the panel to itself.
        self._answer = (self.scale, self.headline, self.band, self.captures,
                        self.human, self.verdict, self.detail)
        # When the waiting started, or None where nothing is waiting: a score
        # handed straight in, as a test does, is drawn at once.
        self._waiting_since: float | None = None
        # A CHILD OF THE PANEL, not a singleShot. The reveal is deferred by
        # over a second, and a window closed inside that second takes a loose
        # timer's callback into a widget that no longer exists. Parented, it
        # dies with the panel.
        self._reveal_timer = QTimer(self)
        self._reveal_timer.setSingleShot(True)
        self._reveal_timer.timeout.connect(self._reveal)
        self.waiting()
        self._waiting_since = None

    # ---- what the window calls ------------------------------------------
    def waiting(self) -> None:
        """Before there is anything, and while the model is working."""
        self._waiting_since = time.monotonic()
        self.scale.show_marks((), severity_of_note(self._note)
                              if self._show_operator else None)
        self.headline.setText("")
        self.band.setText("")
        self._show_human()
        self.verdict.setText("")
        self.flag.hide()
        self.detail.setText("")
        for widget in self._answer:
            widget.hide()
        self.brain.show()

    def _reveal(self) -> None:
        """Put the animation away and show what the model said."""
        self._reveal_timer.stop()
        self._waiting_since = None
        self.brain.hide()
        for widget in self._answer:
            widget.show()
        self.human.setVisible(bool(self.human.text()))
        self.verdict.setVisible(bool(self.verdict.text()))
        self.detail.setVisible(bool(self.detail.text()))
        self.captures.setVisible(bool(self.captures.text()))

    def score(self, paths, note: str = "") -> None:
        """Show what is already known, and read the rest on a worker thread.

        THE DATABASE FIRST. Every capture already scored by the model that is
        installed today is taken from there; only what is missing goes near
        the model. A sample opened a second time therefore costs one query
        rather than five seconds a capture, and still shows the animation,
        because an answer that appears instantly reads as a fault.
        """
        self._note = str(note or "")
        self.show_captures(paths)
        self.waiting()
        self.stop()

        kept = self._kept(paths)
        if kept is not None:
            self.show_score(kept)
            return

        # NOT PARENTED TO THE PANEL. See _running.
        self._thread = QThread()
        self._worker = CrackScoreWorker(paths)
        self._worker.moveToThread(self._thread)
        self._worker.stage.connect(self._on_stage)
        self._thread.started.connect(self._worker.run)
        self._worker.done.connect(self._store)
        self._worker.done.connect(self.show_score)
        self._worker.done.connect(self._thread.quit)
        held = (self._thread, self._worker)
        _running.add(held)
        self._thread.finished.connect(lambda: _running.discard(held))
        self._thread.finished.connect(self._thread.deleteLater)
        # LET GO WHEN IT FINISHES. deleteLater destroys the C++ thread on the
        # next pass of the event loop, and the panel went on holding the
        # Python wrapper for it: closing the window then called quit() on an
        # object that was already gone, which is a RuntimeError in the user's
        # face for a thread that had finished its work minutes earlier.
        self._thread.finished.connect(self._forget)
        self._thread.start()

    def show_captures(self, paths) -> None:
        """The captures this panel is about, paged through one at a time.

        Read when each is first looked at rather than all at once: they are
        five megabyte TIFs on a share, and the first one is the only one
        anybody is waiting for.
        """
        self._paths = [str(path) for path in (paths or [])]
        self._at = 0
        self._thumbs.clear()
        self._show_capture()

    def _step(self, step: int) -> None:
        if not self._paths:
            return
        self._at = max(0, min(self._at + step, len(self._paths) - 1))
        self._show_capture()

    def _show_capture(self) -> None:
        """Draw the capture on show, and move the figures to match it."""
        total = len(self._paths)
        for widget in (self.thumb, self.previous_button, self.next_button,
                       self.pager):
            widget.setVisible(total > 0)
        if not total:
            self._focus = ""
            return
        # One capture is not something to page through, so the buttons go and
        # the picture stays.
        for button in (self.previous_button, self.next_button):
            button.setVisible(total > 1)
        self.pager.setVisible(total > 1)
        self.previous_button.setEnabled(self._at > 0)
        self.next_button.setEnabled(self._at < total - 1)
        self.pager.setText(PAGER.format(at=self._at + 1, total=total))
        self.thumb.setPixmap(self._thumb_of(self._paths[self._at]))
        self._place_stamp()
        self.focus_on(self._paths[self._at])

    def _thumb_of(self, path: str) -> QPixmap:
        """The capture at the size this panel is now, read off the share once."""
        if path not in self._thumbs:
            picture = QPixmap(path)
            self._thumbs[path] = QPixmap() if picture.isNull() else (
                picture.scaledToWidth(
                    KEPT_WIDTH, Qt.TransformationMode.SmoothTransformation))
        kept = self._thumbs[path]
        if kept.isNull():
            self.thumb.setText(THUMB_MISSING)
            self.thumb.clear_source()
            return kept
        # THE MAGNIFIER READS THIS, not the small copy on screen: the panel
        # shows a capture a few hundred pixels across and the question being
        # asked is about detail the scaling threw away.
        self.thumb.set_source(kept)
        return kept.scaled(self.thumb.width(), self.thumb.height(),
                           Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)

    def _redraw_capture(self) -> None:
        """Re-scale the capture into whatever size the view just took."""
        if self._paths and 0 <= self._at < len(self._paths):
            self.thumb.setPixmap(self._thumb_of(self._paths[self._at]))
        self._place_stamp()

    def focus_on(self, path) -> None:
        """Show this capture's own score rather than the sample's worst.

        For the image viewer, which pages through the captures one at a time:
        the number on the panel has to be the number for the picture on screen,
        or the two contradict each other.
        """
        self._focus = str(path or "")
        if self._result is not None:
            self._fill(self._result)

    def set_note(self, note: str) -> None:
        """The operator has chosen, or changed, their classification."""
        self._note = str(note or "")
        if self._result is not None:
            self._fill(self._result)
        else:
            self._show_human()

    def _kept(self, paths) -> SampleScore | None:
        """Every capture, from the store, or None if any of them is missing.

        All or nothing on purpose: a half stored sample would mean running the
        model anyway, and the stored half would then be scored twice.
        """
        if not callable(self._get_scores) or not paths:
            return None
        model = current_model_id()
        if not model:
            return None
        try:
            stored = dict(self._get_scores() or {})
        except Exception as e:
            print(f"Could not read the stored crack scores: {e}")
            return None

        frames = []
        for path in paths:
            row = stored.get(Path(str(path)).name)
            if not row or str(row.get("model_id") or "") != model:
                return None
            value = float(row.get("score") or 0.0)
            band, name = _band_of(value)
            frames.append(FrameScore(path=str(path), score=value, band=band,
                                     band_name=name,
                                     note=str(row.get("note") or "")))
        notes = [f"{frame.name}: {frame.note}" for frame in frames
                 if frame.note]
        return SampleScore(frames=tuple(frames), model_id=model,
                           notes=tuple(notes))

    def _store(self, result: SampleScore) -> None:
        """Keep what the model just worked out, so nobody waits for it twice."""
        if not callable(self._on_scored) or not result.scored:
            return
        for frame in result.frames:
            try:
                self._on_scored(frame.name, frame.score, result.model_id,
                                frame.note)
            except Exception as e:
                print(f"Could not store the score of {frame.name}: {e}")

    def _on_stage(self, stage: str, at: int, total: int) -> None:
        """Say what the model is doing, and which capture it is on."""
        if total > 1:
            words = STAGE_WORDS.get(stage, "{nth} of {total}")
            self.brain.set_caption(words.format(nth=_ordinal(at), total=total))
        else:
            self.brain.set_caption(STAGE_ALONE.get(stage, stage))

    def _forget(self) -> None:
        """The worker has finished and Qt is about to delete it."""
        self._thread, self._worker = None, None

    def stop(self) -> None:
        """Let go of the worker and the pending reveal. The window may close
        before either of them has anything to say."""
        self._reveal_timer.stop()
        self.brain.stop()
        thread, worker = self._thread, self._worker
        self._thread, self._worker = None, None
        if thread is None:
            return
        # Every one of these can find a C++ object Qt has already destroyed,
        # because finishing and closing race: the window is shut by hand and
        # the thread ends on its own, in whichever order.
        try:
            worker.done.disconnect()
            worker.stage.disconnect()
        except (TypeError, RuntimeError):
            pass
        # Asked to stop, not waited for. It is a score, not a save: whoever
        # closed the window is not waiting on it, the model releases its own
        # lock when it finishes, and _running keeps it alive until it does.
        try:
            thread.quit()
        except RuntimeError:
            pass

    def show_score(self, result: SampleScore) -> None:
        """Draw what the model made of it, once the animation has had its turn."""
        self._fill(result)
        if self._waiting_since is None:
            self._reveal()
            return
        left = MIN_THINKING_MS - (time.monotonic() - self._waiting_since) * 1000
        if left <= 0:
            self._reveal()
        else:
            self._reveal_timer.start(int(left))

    def _fill(self, result: SampleScore) -> None:
        """Write the answer into the labels. Whether they are on screen yet
        is the animation's business, not this."""
        self._result = result
        severity = (severity_of_note(self._note) if self._show_operator
                    else None)
        self._show_human()
        if result is None or not result.scored:
            self.scale.show_marks((), severity)
            self.captures.setText("")
            self.headline.setText("No score")
            self.band.setText(getattr(result, "error", "") or
                              "The model could not read these images.")
            self.verdict.setText("")
            self.flag.hide()
            self.detail.setText("")
            return

        worst = result.worst
        at = self._focus_index(result)
        self.scale.show_marks([frame.score for frame in result.frames],
                              severity, at)
        # THE SAMPLE'S VERDICT, which is the worst capture and does not move
        # when somebody pages to another one.
        self.headline.setText(f"{worst.score:.3f}")
        self.band.setText(FINAL_LINE.format(
            name=name_of_band(worst.band) or worst.band_name))
        self._show_captures(result, at)
        self._show_verdict(worst.band)
        self._show_detail(result)

    def _focus_index(self, result: SampleScore) -> int:
        """Which capture is being looked at, or -1 where none is."""
        if not self._focus:
            return -1
        for index, frame in enumerate(result.frames):
            if frame.path == self._focus or frame.name == self._focus:
                return index
        return -1

    def _show_captures(self, result: SampleScore, at: int) -> None:
        """Every capture, so a picture can be tied to a prediction.

        The one being looked at is in bold and the one that decides is marked,
        which between them answer "which picture gave which score" by looking
        rather than by reading.
        """
        if len(result.frames) < 2:
            self.captures.setText("")
            self.captures.setVisible(False)
            return
        worst = result.worst
        rows = []
        for index, frame in enumerate(result.frames):
            row = CAPTURE_ROW.format(nth=_ordinal(index + 1), score=frame.score,
                                     name=name_of_band(frame.band)
                                     or frame.band_name)
            if frame is worst:
                row = f"{row} &nbsp;&#9664;"
            rows.append(f"<b>{row}</b>" if index == at else row)
        self.captures.setText("<br>".join(rows))
        self.captures.setVisible(True)

    # ---- the three lines under the figure --------------------------------
    def _show_human(self) -> None:
        if not self._show_operator:
            self.human.setText("")
            self.human.hide()
            return
        chosen = self._note.strip()
        self.human.setText(OPERATOR_LINE.format(name=chosen) if chosen
                           else OPERATOR_NONE)

    def _show_verdict(self, band: int) -> None:
        """Said only when the two are far enough apart to matter.

        Agreeing needs no sentence, and one classification apart is a matter
        of taste between two people looking at the same foam. A line that
        appears whatever happens is a line nobody reads, which is no use on
        the day it says something worth reading. So it appears with the flag
        and at no other time, and then it says which way and by how much.
        """
        apart = distance(band, self._note)
        if not apart or abs(apart) < FLAG_DISTANCE:
            self.verdict.setText("")
            self.verdict.hide()
            self.flag.hide()
            return
        way = "worse" if apart > 0 else "milder"
        step = "step" if abs(apart) == 1 else "steps"
        self.verdict.setText(f"{abs(apart)} {step} {way} than the operator.")
        self.verdict.show()
        if flagged(band, self._note):
            self.flag.setText(
                f"Flagged: {FLAG_DISTANCE} or more classifications apart.")
            self.flag.show()
        else:
            self.flag.hide()

    def _show_detail(self, result: SampleScore) -> None:
        """WARNINGS ONLY. The per capture figures and the model's name were
        here and were noise: nobody reading a panel wants an audit trail on it.
        What is left is the two things that mean the number should not be taken
        at face value. The model's name is on the panel's own tooltip, and in
        the database beside every score it produced.
        """
        lines = []
        if result.frames_disagree:
            lines.append("The captures disagree widely, so which spot was "
                         "photographed is deciding this.")
        # A note means the capture is off what the model was trained on, and
        # the model's own README is explicit that it must not be swallowed.
        lines.extend(result.notes)
        self.detail.setText("\n".join(lines))
        self.detail.setVisible(bool(lines))
        self.setToolTip(result.model_id)

    # ---- the stamp -------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().resizeEvent(event)
        if self._side_by_side:
            # Beside the figures there is nothing under the capture but its
            # pager, so it may have the height of the panel. A taller window
            # then means a bigger picture rather than more white.
            self.thumb.set_tallest(self.area.viewport().height() - PAGER_ROOM)
        self._place_stamp()

    def _place_stamp(self) -> None:
        """UNDER THE CAPTURE, not over it.

        Centred on the whole panel it lands on the picture, which is opaque
        and dark, and a watermark nobody can read is a watermark that is not
        doing its job. Below it there is white to sit on.
        """
        box = self.rect()
        # WHETHER THERE ARE CAPTURES, not whether the capture is on screen.
        # isVisible() is False for every widget whose window has not been
        # shown yet, so the first placement decided there was no picture and
        # stamped the whole panel, and the next redraw moved it. A watermark
        # that lands in one place and then jumps is worse than either.
        if self._paths and self._side_by_side:
            # Over the figures, since the picture is the left hand half.
            left = self.figures_side.mapTo(self, QPoint(0, 0)).x()
            box.setLeft(max(box.left(), min(left, box.right() - 80)))
        elif self._paths:
            # A constant, not the capture's own position. Short panels keep a
            # strip of their own to put it in.
            under = STAMP_ABOVE + self._capture_height + STAMP_BELOW
            box.setTop(min(under, max(0, box.height() - 90)))
        self.stamp.setGeometry(box)
        self.stamp.raise_()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        self.stop()
        super().closeEvent(event)
