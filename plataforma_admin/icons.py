"""Ícones vetoriais próprios, com o mesmo traço e uma única cor por tema."""
from PySide6.QtCore import QByteArray, QEvent, QRectF, QSize
from PySide6.QtGui import QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QToolButton


DRAWINGS = {
    'leaf': '<path d="M20 3C9 2 3 7 5 14c2 8 17 5 15-11zM4 22L16 9"/>',
    'price': '<path d="M3 3h9l9 9-9 9-9-9V3z"/><circle cx="7.5" cy="7.5" r="1"/><path d="M10 16l6-6m-5 1h.01M15 15h.01"/>',
    'home': '<path d="M3 11l9-8 9 8M5 10v11h14V10M10 21v-7h4v7"/>',
    'collapse': '<path d="M15 5l-7 7 7 7"/>',
    'expand': '<path d="M9 5l7 7-7 7"/>',
    'copy': '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V3H3v13h5"/>',
    'search': '<circle cx="10" cy="10" r="6"/><path d="M15 15l6 6"/>',
    'settings': '<circle cx="12" cy="12" r="3"/><path d="M9 3h6l1 3 3 1 2 5-2 5-3 1-1 3H9l-1-3-3-1-2-5 2-5 3-1z"/>',
    'list': '<path d="M8 5h13M8 12h13M8 19h13M3 5h1M3 12h1M3 19h1"/>',
    'history': '<path d="M4 8a9 9 0 119 13M3 3v6h6M12 7v6l4 2"/>',
    'people': '<circle cx="9" cy="8" r="3"/><path d="M3 21v-3a6 6 0 0112 0v3M16 5a3 3 0 010 6m2 4a5 5 0 013 5"/>',
    'calendar': '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4M17 3v4M3 10h18M7 14h3m4 0h3m-10 4h3"/>',
    'chart': '<path d="M3 3v18h18M7 17v-5m5 5V7m5 10V4"/>',
    'database': '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 4 18 4 18 0V5M3 12c0 4 18 4 18 0"/>',
    'medicine': '<path d="M8.5 15.5l7-7M5 19a5 5 0 010-7l7-7a5 5 0 017 7l-7 7a5 5 0 01-7 0z"/>',
    'card': '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 10h18M7 15h3m4 0h3"/>',
    'return': '<path d="M4 8l8-4 8 4v11l-8 3-8-3V8zm0 0l8 4 8-4M12 12v10M8 2H3v5m0-5l5 5"/>',
    'tasks': '<rect x="5" y="4" width="15" height="17" rx="2"/><path d="M9 2h7v4H9zM8 12l2 2 4-4m1 7h2"/>',
    'receipt': '<path d="M6 3h12v19l-3-2-3 2-3-2-3 2V3zm3 5h6m-6 4h6m-6 4h3"/>',
    'box': '<path d="M3 7l9-4 9 4v11l-9 4-9-4V7zm0 0l9 4 9-4M12 11v11M8 5l9 4v4"/>',
    'restock': '<path d="M20 8a8 8 0 00-14-3L3 8m0-5v5h5m-4 8a8 8 0 0014 3l3-3m0 5v-5h-5M9 10h6v6H9z"/>',
}


def module_pixmap(name, color, dpr=1.0):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
           f'fill="none" stroke="{color}" stroke-width="1.6" '
           f'stroke-linecap="round" stroke-linejoin="round">{DRAWINGS[name]}</svg>')
    renderer = QSvgRenderer(QByteArray(svg.encode('utf-8')))
    pixmap = QPixmap(round(32 * dpr), round(32 * dpr))
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill('transparent')
    painter = QPainter(pixmap)
    try:
        renderer.render(painter, QRectF(0, 0, 32, 32))
    finally:
        painter.end()
    return pixmap


def icon_color(dark=True):
    app = QApplication.instance()
    palette = getattr(app, 'theme_colors', {})
    if palette.get('mode_dark') == dark:
        return palette['text']
    from .appearance import colors
    return colors(dark)['text']


def module_icon(name, dark=True, dpr=1.0, color=None):
    return QIcon(module_pixmap(name, color or icon_color(dark), dpr))


class MonochromeToolButton(QToolButton):
    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.icon_name = name
        self.setIconSize(QSize(16, 16))
        self.refresh_icon()

    def refresh_icon(self):
        fg = QApplication.palette().color(QPalette.ColorRole.WindowText).name()
        self.setIcon(module_icon(self.icon_name, dpr=self.devicePixelRatioF(), color=fg))

    def changeEvent(self, event):
        super().changeEvent(event)
        if hasattr(self, 'icon_name') and event.type() in (QEvent.Type.PaletteChange, QEvent.Type.ApplicationPaletteChange):
            self.refresh_icon()
