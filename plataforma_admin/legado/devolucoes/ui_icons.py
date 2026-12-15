from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _draw_icon(kind: str, color: str, size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(color), max(1.6, size / 12))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    scale = size / 24

    if kind == "suppliers":
        painter.drawRoundedRect(QRectF(4 * scale, 7 * scale, 16 * scale, 13 * scale), 1.5, 1.5)
        painter.drawLine(QPointF(7 * scale, 7 * scale), QPointF(7 * scale, 4 * scale))
        painter.drawLine(QPointF(7 * scale, 4 * scale), QPointF(17 * scale, 4 * scale))
        painter.drawLine(QPointF(17 * scale, 4 * scale), QPointF(17 * scale, 7 * scale))
        for x in (8, 12, 16):
            painter.drawLine(QPointF(x * scale, 10 * scale), QPointF(x * scale, 13 * scale))
        painter.drawRect(QRectF(10 * scale, 16 * scale, 4 * scale, 4 * scale))
    elif kind == "reasons":
        path = QPainterPath()
        path.moveTo(4 * scale, 6 * scale)
        path.lineTo(13 * scale, 6 * scale)
        path.lineTo(20 * scale, 13 * scale)
        path.lineTo(13 * scale, 20 * scale)
        path.lineTo(4 * scale, 11 * scale)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawEllipse(QPointF(8 * scale, 10 * scale), 1.2 * scale, 1.2 * scale)
    elif kind == "credit_methods":
        painter.drawRoundedRect(
            QRectF(3 * scale, 6 * scale, 18 * scale, 13 * scale), 2.2, 2.2
        )
        painter.drawLine(
            QPointF(4 * scale, 10 * scale), QPointF(20 * scale, 10 * scale)
        )
        painter.drawLine(
            QPointF(7 * scale, 15 * scale), QPointF(11 * scale, 15 * scale)
        )
    elif kind == "appearance":
        for y, knob_x in ((6, 9), (12, 15), (18, 7)):
            painter.drawLine(QPointF(4 * scale, y * scale), QPointF(20 * scale, y * scale))
            painter.setBrush(QColor(color))
            painter.drawEllipse(QPointF(knob_x * scale, y * scale), 2 * scale, 2 * scale)
            painter.setBrush(Qt.NoBrush)
    elif kind == "data_control":
        painter.drawRoundedRect(
            QRectF(4 * scale, 3 * scale, 16 * scale, 18 * scale), 1.8, 1.8
        )
        painter.drawLine(
            QPointF(8 * scale, 8 * scale), QPointF(16 * scale, 8 * scale)
        )
        painter.drawLine(
            QPointF(8 * scale, 12 * scale), QPointF(16 * scale, 12 * scale)
        )
        painter.drawLine(
            QPointF(8 * scale, 16 * scale), QPointF(13 * scale, 16 * scale)
        )
    painter.end()
    return pixmap


def make_navigation_icon(
    kind: str,
    normal_color: str,
    checked_color: str,
    size: int = 22,
) -> QIcon:
    icon = QIcon()
    icon.addPixmap(_draw_icon(kind, normal_color, size), QIcon.Normal, QIcon.Off)
    icon.addPixmap(_draw_icon(kind, checked_color, size), QIcon.Normal, QIcon.On)
    return icon
