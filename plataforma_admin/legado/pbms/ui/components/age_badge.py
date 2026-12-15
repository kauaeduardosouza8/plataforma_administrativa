"""
PBMS Tracker — Age Badge Component & Delegate
Circular badge displaying pending item wait days with smooth color interpolation.
Provides both a standalone QWidget (AgeBadge) and a QStyledItemDelegate (AgeBadgeDelegate).
"""

from __future__ import annotations

from typing import Optional, Union

from PySide6.QtCore import QModelIndex, QObject, QRect, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QWidget

from plataforma_admin.legado.pbms.ui.theme import get_badge_color


# Convenience export matching survey blueprint
get_badge_colors = get_badge_color


class AgeBadge(QWidget):
    """
    Circular badge widget rendering the number of waiting days.
    Background color interpolates smoothly from soft green (0 days)
    to amber yellow (5 days) to danger red (10+ days).
    Text automatically adapts for optimal contrast.
    """

    def __init__(self, days: Union[int, float, str] = 0, parent: Optional[QWidget] = None):
        super().__init__(parent)
        try:
            self._days: int = int(days)
        except (ValueError, TypeError):
            self._days = 0

        # Enable default size policies
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    @property
    def days(self) -> int:
        """Returns the number of waiting days displayed by this badge."""
        return self._days

    @days.setter
    def days(self, value: Union[int, float, str]) -> None:
        """Sets the wait days and triggers a repaint."""
        try:
            self._days = int(value)
        except (ValueError, TypeError):
            self._days = 0
        self.update()

    def set_days(self, days: Union[int, float, str]) -> None:
        """Explicit setter method for wait days."""
        self.days = days

    def text(self) -> str:
        """
        Formatted label displayed inside the circle badge.
        Displays '10+' when wait days reach or exceed 10.
        """
        if self._days >= 10:
            return "10+"
        return str(max(0, self._days))

    def sizeHint(self) -> QSize:
        return QSize(32, 32)

    def minimumSizeHint(self) -> QSize:
        return QSize(22, 22)

    def paintEvent(self, event) -> None:
        """Paints an antialiased rounded pill badge with centered text."""
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            w = self.width()
            h = self.height()

            bg_hex, text_hex = get_badge_color(self._days)
            bg = QColor(bg_hex)
            border = bg.darker(115)
            text_col = QColor(text_hex)

            rect = QRect(2, 2, w - 4, h - 4)
            painter.setBrush(QBrush(bg))
            painter.setPen(QPen(border, 1.0))
            painter.drawRoundedRect(rect, h // 2, h // 2)

            painter.setPen(QPen(text_col))
            font = self.font()
            font.setBold(True)
            font.setPointSizeF(font.pointSizeF() * 0.9)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"{self.text()}d")
        finally:
            painter.end()


class AgeBadgeDelegate(QStyledItemDelegate):
    """
    Table view delegate for rendering waiting day badges directly inside cells.
    Renders clean, minimalist rounded pills with subtle semantic tints.
    """

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        """Paints a minimalist rounded pill badge in the table cell."""
        painter.save()
        try:
            # Render selection background if row/cell is selected
            if option.state & QStyle.StateFlag.State_Selected:
                painter.fillRect(option.rect, option.palette.highlight())

            # Retrieve wait days from model
            raw_data = index.data(Qt.ItemDataRole.UserRole)
            if raw_data is None:
                raw_data = index.data(Qt.ItemDataRole.DisplayRole)

            try:
                days = int(raw_data)
            except (ValueError, TypeError):
                days = 0

            days = max(0, days)
            bg_hex, text_hex = get_badge_color(days)
            bg = QColor(bg_hex)
            border = bg.darker(115)
            text_col = QColor(text_hex)

            label = f"{days}d"

            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = option.rect

            # Compact pill dimensions for dense table layout
            pill_w = min(rect.width() - 8, 48)
            pill_h = min(rect.height() - 6, 20)
            px = rect.x() + (rect.width() - pill_w) // 2
            py = rect.y() + (rect.height() - pill_h) // 2
            pill_rect = QRect(px, py, pill_w, pill_h)

            painter.setBrush(QBrush(bg))
            painter.setPen(QPen(border, 1.0))
            painter.drawRoundedRect(pill_rect, pill_h // 2, pill_h // 2)

            painter.setPen(QPen(text_col))
            font = QFont(option.font)
            font.setBold(True)
            font.setPointSizeF(font.pointSizeF() * 0.8)
            painter.setFont(font)
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, label)
        finally:
            painter.restore()

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        return QSize(56, 26)
