"""Limites da janela em pixels lógicos, inclusive após desconectar um monitor."""
from PySide6.QtCore import QRect


def fit_rect(rect, available, minimum=(860, 540)):
    width = min(available.width(), max(min(minimum[0], available.width()), rect.width()))
    height = min(available.height(), max(min(minimum[1], available.height()), rect.height()))
    x = max(available.x(), min(rect.x(), available.right() - width + 1))
    y = max(available.y(), min(rect.y(), available.bottom() - height + 1))
    return QRect(x, y, width, height)
