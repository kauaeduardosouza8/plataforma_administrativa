"""Shared application icon for the window, taskbar, and navigation badge."""

from pathlib import Path

from PySide6.QtGui import QIcon, QPixmap


ICON_PNG = Path(__file__).resolve().parent.parent / "assets" / "controle_convenios.png"


def load_app_icon() -> QIcon:
    pixmap = QPixmap(str(ICON_PNG))
    icon = QIcon(pixmap)
    # The brand badge is inert; keep its colors when Qt paints it disabled.
    icon.addPixmap(pixmap, QIcon.Mode.Disabled)
    return icon
