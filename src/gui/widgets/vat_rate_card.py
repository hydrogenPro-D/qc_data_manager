"""One vat's sampling rate, drawn the same way on both methods' tabs.

The two methods show the same figure, and while each drew it its own way the
pair read as two unrelated screens: a big number on a card here, a row in a
grid there. The look lives here so neither tab can drift from the other, and so
the only difference left between them is what each one lets you do with the
figure, which is the real difference.

Not a widget, a set of parts. The adaptive card carries a switch and is
clickable; the statistical one carries a spin box and a sentence about the
optimum. They are built from the same pieces rather than forced into one class
that would have to know about both.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from src.data_access.sampling import current_intervals

from ..sampling_charts import GOOD, INK, MUTED
from ..styles.input_styles import INPUT_FIELD_STYLE
from ..styles.table_styles import SLIM_SCROLLBAR_STYLE
from .no_scroll_inputs import NoScrollSpinBox
from .toggle_switch import HEIGHT as SWITCH_HEIGHT

CARD = "#FFFFFF"
EDGE = "#DCE8EA"
# All but square. These panels are dense tables of numbers, and a radius on a
# card that is mostly grid reads as a bubble with a spreadsheet in it.
CARD_RADIUS = 3
# Named rather than left to Qt's default. Every other style in this app names
# its family, and a widget that does not inherits whatever the platform picks,
# which is not always a font with the glyphs to draw a number in.
FONT = "'Segoe UI', 'Inter', Arial, sans-serif"

# Both tabs keep their rates in a column this wide, down the right hand side.
CARD_WIDTH = 250
CARD_NAME = "vatRateCard"
# "1 in 25", the way the whole plant says it out loud.
RATE_PREFIX = "1 in"
RATE_SIZE = 21
HEADING_SIZE = 11
# EVERY CARD IS EXACTLY THIS TALL, whichever tab drew it and whatever is on
# it. The two columns stand in the same corner of two tabs, and cards that did
# not line up across a tab switch read as a fault. So the height is built from
# fixed rows rather than from what each card happens to hold: the padding, the
# four rows the fullest card stacks, and the gaps between them. The emptier
# card simply keeps the spare room at its foot.
PAD_V = 9
ROW_GAP = 3
HEADING_ROW = 15
# Tall enough for the box that stands in that row, so a card with a figure to
# type in is the same height as one with a figure to read.
RATE_ROW = 32
# The row under the switch: a line of small print, and the Apply button when
# there is one. Sized to the button, so the card does not grow when it appears.
BOTTOM_ROW = 28
# The border is painted inside the card, so the rows have the frame's own
# edge to clear as well. Left out, the fullest card is two pixels short and
# squeezes its last row.
CARD_BORDER = 1
CARD_HEIGHT = (2 * (PAD_V + CARD_BORDER) + HEADING_ROW + RATE_ROW
               + SWITCH_HEIGHT + BOTTOM_ROW + 3 * ROW_GAP)


def text_style(size: int, weight: int = 500, colour: str = INK) -> str:
    """One label's style, in the family and weights this pair of tabs uses."""
    return (f"font-family: {FONT}; font-size: {size}px; font-weight: {weight};"
            f"color: {colour}; background: transparent; border: none;")


def rate_card() -> tuple[QFrame, QVBoxLayout]:
    """A white card for one vat, and the column to fill it with."""
    frame = QFrame()
    frame.setObjectName(CARD_NAME)
    frame.setFixedHeight(CARD_HEIGHT)
    paint_edge(frame)
    box = QVBoxLayout(frame)
    box.setContentsMargins(14, PAD_V, 14, PAD_V)
    box.setSpacing(ROW_GAP)
    return frame, box


def paint_edge(frame: QFrame, selected: bool = False) -> None:
    """The card's border, picked out while it is the one being looked at."""
    edge = GOOD if selected else EDGE
    width = 2 if selected else 1
    frame.setStyleSheet(
        f"QFrame#{CARD_NAME} {{ background: {CARD}; border: {width}px solid "
        f"{edge}; border-radius: {CARD_RADIUS}px; }}")


def vat_heading(vat: str) -> QLabel:
    """Which vat the card is about, small and out of the way."""
    label = QLabel(f"Vat {vat}")
    label.setFixedHeight(HEADING_ROW)
    label.setStyleSheet(text_style(HEADING_SIZE, 800, MUTED))
    return label


def rate_label(text: str = "") -> QLabel:
    """The figure itself, which is the one thing read from across the room."""
    label = QLabel(text)
    label.setFixedHeight(RATE_ROW)
    label.setStyleSheet(text_style(RATE_SIZE, 800))
    return label


# The box the figure is typed into, at the size the label beside it is drawn,
# so the card reads as one sentence rather than as a word and a form.
RATE_BOX_STYLE = f"""
QSpinBox {{ font-family: {FONT}; font-size: {RATE_SIZE - 3}px;
            font-weight: 800; padding-left: 6px; }}
"""


def rate_box(parent=None) -> NoScrollSpinBox:
    """The editable figure, the same control on whichever tab is setting it."""
    spin = NoScrollSpinBox(parent)
    spin.setRange(current_intervals.MIN_INTERVAL, current_intervals.MAX_INTERVAL)
    spin.setFixedHeight(RATE_ROW)
    spin.setStyleSheet(INPUT_FIELD_STYLE + RATE_BOX_STYLE)
    # Otherwise typing 15 over 12 saves 1 on the way to 15. The value is
    # committed on Enter or when the box loses focus.
    spin.setKeyboardTracking(False)
    return spin


# ---- the panel the cards stand in -----------------------------------------
# One title for the column, on both tabs: without it a stack of cards in the
# corner is three numbers nobody has introduced.
PANEL_TITLE = "Current sampling intervals"
PANEL_NAME = "ratePanel"
PANEL_INNER = "ratePanelInner"
# A floor low enough to be worth having, and it scrolls under that. Sized to
# its contents the panel was the tallest thing in the row and set the whole
# window's minimum height on its own.
PANEL_MIN_HEIGHT = 96
PANEL_TINT = "#EEF4F5"
PANEL_PAD = 12


def panel_caption(text: str, strong: bool = False) -> QLabel:
    """A heading inside the panel, in the ink the figures are printed in."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(
        f"color: {INK}; font-family: {FONT}; font-size: 10pt;"
        f"font-weight: {700 if strong else 600};"
        f"background: transparent; border: none;")
    return label


def intervals_panel() -> tuple[QFrame, QWidget, QVBoxLayout]:
    """The titled column both tabs keep their rates in.

    Returns the panel, the widget inside its scroll area, and the column to
    put cards into. Shared so that the two methods cannot drift into showing
    the same figures in two different corners.
    """
    frame = QFrame()
    frame.setObjectName(PANEL_NAME)
    frame.setStyleSheet(
        f"QFrame#{PANEL_NAME} {{ background: {PANEL_TINT};"
        f"border: 1px solid {EDGE}; border-radius: {CARD_RADIUS}px; }}")
    frame.setFixedWidth(CARD_WIDTH)
    frame.setMinimumHeight(PANEL_MIN_HEIGHT)

    # The cards live in a scroll area so the panel can be squeezed. Its own
    # frame is off and its background transparent, so it reads as part of the
    # panel rather than as a box inside a box.
    area = QScrollArea(frame)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                       + SLIM_SCROLLBAR_STYLE)
    area.viewport().setStyleSheet("background: transparent;")

    inner = QWidget()
    inner.setObjectName(PANEL_INNER)
    inner.setStyleSheet(f"QWidget#{PANEL_INNER} {{ background: transparent; }}")
    area.setWidget(inner)

    outer = QVBoxLayout(frame)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.addWidget(area)

    box = QVBoxLayout(inner)
    box.setContentsMargins(PANEL_PAD, PANEL_PAD, PANEL_PAD, PANEL_PAD)
    box.setSpacing(12)
    box.addWidget(panel_caption(PANEL_TITLE, strong=True))

    column = QVBoxLayout()
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(8)
    box.addLayout(column, 0)
    box.addStretch(1)
    return frame, inner, column
