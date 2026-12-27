"""Chips: small rounded buttons that wrap over several lines, used for filters.

They are painted with the palette, so they follow the theme without a style sheet.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QPainter, QPalette, QPen
from PySide6.QtWidgets import QAbstractButton, QLayout, QLayoutItem, QSizePolicy, QWidget


class Chip(QAbstractButton):
    """A checkable rounded button; checked means that its filter is on."""

    def __init__(self, text: str, checked: bool = False) -> None:
        super().__init__()
        # An "&" in a name is text here, not a keyboard shortcut.
        self.label = text
        self.setAccessibleName(text)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        return QSize(
            metrics.horizontalAdvance(self.label) + metrics.height() + 4, metrics.height() + 8
        )

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.FontChange:
            self.updateGeometry()
        super().changeEvent(event)

    def paintEvent(self, _event) -> None:
        palette = self.palette()
        if self.isChecked():
            fill, text = QPalette.Highlight, QPalette.HighlightedText
        else:
            fill, text = QPalette.Button, QPalette.ButtonText
        text_color = palette.color(text)
        border = palette.color(text)
        if self.isEnabled() and (self.underMouse() or self.hasFocus()):
            border = palette.color(QPalette.Highlight if not self.isChecked() else text)
        else:
            border.setAlphaF(0.3)
        if not self.isEnabled():
            text_color.setAlphaF(0.5)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(border, 1))
        painter.setBrush(palette.color(fill))
        painter.drawRoundedRect(area, area.height() / 2, area.height() / 2)
        painter.setPen(text_color)
        painter.drawText(self.rect(), Qt.AlignCenter, self.label)


class FlowLayout(QLayout):
    """Puts widgets after each other and starts a new line when the width is used up."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 6) -> None:
        super().__init__(parent)
        self.items: list[QLayoutItem] = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item: QLayoutItem) -> None:
        self.items.append(item)

    def count(self) -> int:
        return len(self.items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self.arrange(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self.arrange(rect, move=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self.items:
            size = size.expandedTo(item.minimumSize())
        return size

    def arrange(self, rect: QRect, move: bool) -> int:
        """Return the height that the items need in ``rect``, and place them if ``move``."""
        x, y, line_height = rect.x(), rect.y(), 0
        for item in self.items:
            size = item.sizeHint()
            if line_height and x + size.width() > rect.x() + rect.width():
                x, y, line_height = rect.x(), y + line_height + self.spacing(), 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), size))
            x += size.width() + self.spacing()
            line_height = max(line_height, size.height())
        return y + line_height - rect.y()


def clear_layout(layout: QLayout) -> None:
    """Remove the widgets of a layout; safe while one of them is handling a click."""
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget is not None:
            widget.hide()
            widget.deleteLater()
