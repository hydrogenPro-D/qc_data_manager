"""A SEM capture with a magnifier under the cursor.

Every window that shows one of these shows it smaller than it was taken: the
originals are 2560x1920 and the largest any of them gets is a few hundred
pixels across. Whether a ligament is cracked is a question about detail that
the scaling has thrown away, so hovering over the picture puts it back, from
the full size image rather than from what is on screen.

ONE WIDGET, EVERY WINDOW. The panel's capture, the import dialog's and the
image viewer's are the same class, so the magnifier behaves the same in all
three and there is one place to change it.

It draws, it does not navigate: nothing is clicked, nothing moves, and taking
the mouse off the picture puts it back as it was.
"""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QLabel

# How much bigger the magnified patch is than what it covers on screen. Three
# is enough to see a crack that the scaling smoothed away, and small enough
# that the patch is not a blur of its own.
ZOOM = 3.0
# The magnifier itself, in pixels on screen.
LOUPE = 190
# Room between the cursor and the edge of the picture before the loupe is
# nudged back inside it.
LOUPE_EDGE = 4
LOUPE_INK = "#14B8A6"
LOUPE_SHADE = QColor(15, 20, 22, 90)


class ZoomableImage(QLabel):
    """A label showing a scaled capture, magnified under the cursor.

    ``set_source`` is given the best copy there is, which is what the
    magnifier reads. ``setPixmap`` goes on being what is drawn.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._source = QPixmap()
        self._at: QPoint | None = None
        self.setMouseTracking(True)

    # ---- what it magnifies ----------------------------------------------
    def set_source(self, pixmap: QPixmap | None) -> None:
        """The largest copy of this capture there is."""
        self._source = pixmap if pixmap is not None else QPixmap()
        self.update()

    def clear_source(self) -> None:
        self._source = QPixmap()
        self._at = None

    # ---- following the mouse --------------------------------------------
    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        self._at = event.position().toPoint()
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        self._at = None
        self.update()
        super().leaveEvent(event)

    # ---- drawing ---------------------------------------------------------
    def _drawn_rect(self) -> QRect:
        """Where the picture actually sits, which is centred in the label.

        A capture held to a height smaller than its width allows is letterboxed
        inside its label, and the magnifier has to read from the picture rather
        than from the space around it.
        """
        shown = self.pixmap()
        if shown is None or shown.isNull():
            return QRect()
        size = shown.size()
        return QRect(QPoint((self.width() - size.width()) // 2,
                            (self.height() - size.height()) // 2), size)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        super().paintEvent(event)
        if self._at is None or self._source.isNull():
            return
        drawn = self._drawn_rect()
        if drawn.isEmpty() or not drawn.contains(self._at):
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # Where the cursor is in the full size capture, as a fraction of the
        # picture on screen rather than of the label around it.
        across = (self._at.x() - drawn.x()) / max(1, drawn.width())
        down = (self._at.y() - drawn.y()) / max(1, drawn.height())
        # The patch of the original that fills the loupe at this zoom.
        wide = self._source.width() * (LOUPE / ZOOM) / max(1, drawn.width())
        tall = self._source.height() * (LOUPE / ZOOM) / max(1, drawn.height())
        patch = QRectF(self._source.width() * across - wide / 2,
                       self._source.height() * down - tall / 2, wide, tall)
        # Pulled back inside the capture at its edges, so a corner magnifies
        # the corner rather than half a loupe of nothing.
        patch.moveLeft(min(max(0.0, patch.left()),
                           max(0.0, self._source.width() - wide)))
        patch.moveTop(min(max(0.0, patch.top()),
                          max(0.0, self._source.height() - tall)))

        box = QRect(self._at.x() - LOUPE // 2, self._at.y() - LOUPE // 2,
                    LOUPE, LOUPE)
        inside = self.rect().adjusted(LOUPE_EDGE, LOUPE_EDGE,
                                      -LOUPE_EDGE, -LOUPE_EDGE)
        if box.width() <= inside.width():
            box.moveLeft(min(max(box.left(), inside.left()),
                             inside.right() - box.width()))
        if box.height() <= inside.height():
            box.moveTop(min(max(box.top(), inside.top()),
                            inside.bottom() - box.height()))

        painter.drawPixmap(box, self._source, patch.toRect())
        # A ring, so the magnified patch reads as an instrument held over the
        # picture rather than as part of it.
        painter.setPen(QPen(LOUPE_SHADE, 3))
        painter.drawRect(box.adjusted(1, 1, -1, -1))
        painter.setPen(QPen(QColor(LOUPE_INK), 1))
        painter.drawRect(box)
        painter.end()
