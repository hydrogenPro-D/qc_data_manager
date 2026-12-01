"""One sample's captures, shown big and paged through one at a time.

The image viewer is built from this, and so is the import window: choosing a
result is the same act as looking at a capture, so it is the same picture, the
same size, with the same Previous and Next under it.

THE PICTURES ARE READ ONE AT A TIME. They are 2560x1920 TIFs on a share, and a
sample can carry fifteen of them, so each is loaded when it is first looked at
and then kept.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                             QWidget)

from ..styles.button_styles import SECONDARY_BUTTON_STYLE
from .zoomable_image import ZoomableImage

NOTHING = "No images were found for this sample"
UNREADABLE = "{name} could not be opened"
CAPTION = "{at} of {total}   ·   {name}"
VIEW_STYLE = ("QLabel { background-color: #111827; border-radius: 8px;"
              "color: #E5E7EB; }")
CAPTION_STYLE = "color: #6B6B6B; font-size: 12px;"


class CaptureBrowser(QWidget):
    """A big capture, its name, and the two buttons that move between them."""

    # The capture now on screen, as a path. Whatever is beside this follows it.
    focused = pyqtSignal(str)

    def __init__(self, parent=None, images: list | None = None,
                 tallest: int = 460) -> None:
        super().__init__(parent)
        self._images = [Path(p) for p in (images or [])]
        self._index = 0
        self._loaded: dict[int, QPixmap] = {}

        self.view = ZoomableImage()
        self.view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.view.setMinimumHeight(tallest)
        self.view.setStyleSheet(VIEW_STYLE)

        self.caption = QLabel()
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption.setStyleSheet(CAPTION_STYLE)

        self.previous_button = QPushButton("Previous")
        self.next_button = QPushButton("Next")
        for button, step in ((self.previous_button, -1), (self.next_button, 1)):
            button.setMinimumHeight(38)
            button.setMinimumWidth(110)
            button.setStyleSheet(SECONDARY_BUTTON_STYLE)
            button.clicked.connect(lambda _c, s=step: self.step(s))

        self.controls = QHBoxLayout()
        self.controls.setSpacing(8)
        self.controls.addWidget(self.previous_button, 0)
        self.controls.addWidget(self.next_button, 0)
        self.controls.addStretch(1)

        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        box.addWidget(self.view, 1)
        box.addWidget(self.caption, 0)
        box.addLayout(self.controls, 0)

        self.show_current()

    # ---- paging ---------------------------------------------------------
    def step(self, step: int) -> None:
        """Move by one, stopping at the ends rather than wrapping.

        Three captures is few enough that wrapping just loses your place; the
        buttons say where you are instead.
        """
        if not self._images:
            return
        self._index = max(0, min(self._index + step, len(self._images) - 1))
        self.show_current()

    def current(self) -> str:
        """The capture on screen, or empty where there is none."""
        if not self._images:
            return ""
        return str(self._images[self._index])

    def _pixmap(self, index: int) -> QPixmap:
        if index not in self._loaded:
            self._loaded[index] = QPixmap(str(self._images[index]))
        return self._loaded[index]

    def show_current(self) -> None:
        total = len(self._images)
        self.previous_button.setEnabled(self._index > 0)
        self.next_button.setEnabled(self._index < total - 1)
        for button in (self.previous_button, self.next_button):
            button.setVisible(total > 1)

        if not total:
            self.view.setText(NOTHING)
            self.caption.setText("")
            return

        name = self._images[self._index].name
        pixmap = self._pixmap(self._index)
        if pixmap.isNull():
            self.view.setText(UNREADABLE.format(name=name))
            self.view.clear_source()
        else:
            # Magnified from the original, not from what is on screen.
            self.view.set_source(pixmap)
            self.view.setPixmap(pixmap.scaled(
                self.view.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        self.caption.setText(CAPTION.format(at=self._index + 1, total=total,
                                            name=name))
        self.focused.emit(self.current())

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        """Re-fit the capture when the window changes size."""
        super().resizeEvent(event)
        if self._images:
            self.show_current()
