"""A small network, thinking. Shown while the crack model reads a capture.

A progress bar would be a lie here: nothing reports progress through a DINOv2
forward pass, and the honest shapes, a spinner or a blank panel, both say "this
window is broken" to somebody who has not been told what it is doing. So this
says it out loud instead, and five seconds of waiting become five seconds of
watching something work.

IT IS A PICTURE, NOT A READOUT. The nodes are not neurons, the pulses are not
data, and nothing here is measured from the model. It is honest about being a
picture by sitting under a panel stamped DEMO.

IT STOPS WHEN IT IS NOT ON SCREEN. A repainting widget behind a closed dialog
is a core of a tablet's processor spent on nothing, and this one is opened and
shut all day.
"""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QSizePolicy, QWidget

# 30 a second. Smooth enough that the pulses glide, cheap enough that nobody
# notices it running on a tablet.
FRAME_MS = 33
# How long one full turn through the colours takes. Slow: the point is a glow
# that breathes, not a disco.
CYCLE_SECONDS = 6.0
# The layers, by how many nodes each holds. Narrow, wide, narrow reads as
# something being taken apart and put back together.
LAYERS = (3, 5, 4, 2)
NODE_RADIUS = 3.4
# HOW BIG THE NET IS DRAWN, whatever it is given. The panel grew to hold a
# capture and the net grew with it, which made a thinking animation the
# largest thing in the window. It is a flourish beside the figures, so it is
# bounded and centred rather than stretched: longer edges do not make it read
# as more work, only as a wider diagram.
MAX_SPAN = 250
MAX_TALL = 96
# Pulses per edge, spread evenly along it, so the whole net is busy at once.
PULSES = 2
PULSE_RADIUS = 2.6
# Until the worker says otherwise, which is the moment it starts.
CAPTION = "Starting the model"
CAPTION_INK = "#6B7280"
FONT = "'Segoe UI', 'Inter', Arial, sans-serif"


def _hue(turn: float, offset: float = 0.0, value: float = 0.92) -> QColor:
    """One colour off the wheel, at this point in the cycle."""
    return QColor.fromHsvF((turn + offset) % 1.0, 0.62, value)


class ThinkingBrain(QWidget):
    """A network of nodes with signals running through it, in moving colour."""

    def __init__(self, parent=None, caption: str = CAPTION) -> None:
        super().__init__(parent)
        self._caption = caption
        self._turn = 0.0
        self.setMinimumHeight(MAX_TALL + 30)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)
        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)

    def set_caption(self, caption: str) -> None:
        """What it is doing now, said by whoever is doing it."""
        self._caption = str(caption or CAPTION)
        self.update()

    # ---- running --------------------------------------------------------
    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._turn = (self._turn + FRAME_MS / 1000.0 / CYCLE_SECONDS) % 1.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().showEvent(event)
        self.start()

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().hideEvent(event)
        self.stop()

    # ---- where the nodes are --------------------------------------------
    def _nodes(self) -> list[list[QPointF]]:
        """The layers, laid out across the widget and drifting as it runs.

        The drift is what stops it reading as a diagram: a fixed lattice looks
        printed, and a lattice that breathes looks like it is working.
        """
        # Centred inside whatever width it has been given, never wider than
        # MAX_SPAN, and the same vertically.
        span = min(float(MAX_SPAN), max(120.0, self.width() - 36.0))
        left = (self.width() - span) / 2
        right = left + span
        tall = min(float(MAX_TALL), max(60.0, self.height() - 30.0))
        top = max(8.0, (self.height() - 22 - tall) / 2)
        bottom = top + tall
        out = []
        for column, count in enumerate(LAYERS):
            x = left + (right - left) * column / max(1, len(LAYERS) - 1)
            points = []
            for index in range(count):
                share = (index + 0.5) / count
                y = top + (bottom - top) * share
                # A slow wander, out of phase per node, a couple of pixels.
                wobble = math.sin(self._turn * math.tau * 2
                                  + column * 1.3 + index * 0.9)
                points.append(QPointF(x, y + wobble * 3.0))
            out.append(points)
        return out

    # ---- drawing --------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        layers = self._nodes()

        self._draw_glow(painter)
        self._draw_edges(painter, layers)
        self._draw_nodes(painter, layers)
        self._draw_caption(painter)
        painter.end()

    def _draw_glow(self, painter: QPainter) -> None:
        """The breath behind it. Faint, or the card stops being white."""
        centre = QPointF(self.width() / 2, (self.height() - 16) / 2)
        swell = 0.5 + 0.5 * math.sin(self._turn * math.tau)
        radius = MAX_SPAN * (0.42 + 0.06 * swell)
        glow = QRadialGradient(centre, radius)
        middle = _hue(self._turn, 0.0, 1.0)
        middle.setAlphaF(0.17 + 0.07 * swell)
        edge = QColor(middle)
        edge.setAlphaF(0.0)
        glow.setColorAt(0.0, middle)
        glow.setColorAt(1.0, edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(centre, radius, radius)

    def _draw_edges(self, painter: QPainter, layers) -> None:
        """Every node joined to every node in the next layer, and the signals.

        The pulses are what make it read as thinking rather than as a diagram
        of a network: something is moving from left to right, which is what a
        model does to a picture.
        """
        for column in range(len(layers) - 1):
            for start_index, start in enumerate(layers[column]):
                for end_index, end in enumerate(layers[column + 1]):
                    thread = _hue(self._turn, column * 0.08, 0.85)
                    thread.setAlphaF(0.20)
                    painter.setPen(QPen(thread, 1.0))
                    painter.drawLine(start, end)

                    for pulse in range(PULSES):
                        # Each pulse has its own place on the edge, and each
                        # edge its own offset, so nothing marches in step.
                        phase = (self._turn * 3.0 + pulse / PULSES
                                 + (start_index + end_index) * 0.13
                                 + column * 0.21) % 1.0
                        point = QPointF(
                            start.x() + (end.x() - start.x()) * phase,
                            start.y() + (end.y() - start.y()) * phase)
                        # Brightest in the middle of its run, so a pulse
                        # arrives and fades rather than blinking out.
                        strength = math.sin(phase * math.pi)
                        spark = _hue(self._turn, column * 0.08 + 0.1)
                        spark.setAlphaF(0.75 * strength)
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.setBrush(spark)
                        painter.drawEllipse(point, PULSE_RADIUS * strength,
                                            PULSE_RADIUS * strength)

    def _draw_nodes(self, painter: QPainter, layers) -> None:
        for column, points in enumerate(layers):
            for index, point in enumerate(points):
                beat = 0.5 + 0.5 * math.sin(self._turn * math.tau * 2
                                            + column * 0.8 + index * 0.5)
                colour = _hue(self._turn, column * 0.08)
                halo = QColor(colour)
                halo.setAlphaF(0.22 + 0.2 * beat)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(halo)
                painter.drawEllipse(point, NODE_RADIUS * (2.1 + beat * 0.7),
                                    NODE_RADIUS * (2.1 + beat * 0.7))
                painter.setBrush(colour)
                painter.drawEllipse(point, NODE_RADIUS, NODE_RADIUS)

    def _draw_caption(self, painter: QPainter) -> None:
        """The words, with the dots that say it has not stalled."""
        dots = "." * (1 + int(self._turn * CYCLE_SECONDS * 2) % 3)
        painter.setPen(QPen(QColor(CAPTION_INK)))
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        painter.drawText(QRectF(0, self.height() - 22, self.width(), 18),
                         Qt.AlignmentFlag.AlignCenter, f"{self._caption}{dots}")
