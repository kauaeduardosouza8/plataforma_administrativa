"""Navegação lateral Qt Quick, ligada aos destinos dos módulos."""

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QColor

from .quick_hub import QuickSurface, icon_source, presentation_theme


class NavigationModel(QObject):
    changed = Signal()

    def __init__(self, frame, parent):
        super().__init__(parent)
        self.frame = frame
        self.colors = {}
        frame.navigation_changed.connect(self.changed)

    @Property('QVariantMap', notify=changed)
    def theme(self):
        return self.colors

    @Property('QVariantList', notify=changed)
    def entries(self):
        result = []
        for key, destination in self.frame.destinations.items():
            active = key == self.frame.current
            ink = self.colors['nav_active_text'] if active else self.colors['nav_text']
            result.append(dict(key=key, title=destination.title, tooltip=destination.tooltip or destination.title,
                               active=active, bottom=key in self.frame.bottom_destinations,
                               icon=icon_source(destination.icon, ink)))
        return result

    @Slot(str)
    def navigate(self, key):
        self.frame.navigate(key)


class QuickNavigation(QuickSurface):
    def __init__(self, frame):
        super().__init__()
        self.setFixedWidth(64)
        self.model = NavigationModel(frame, self)

    def apply_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.setClearColor(QColor(self.model.colors['nav_bg']))
        if self.source().isEmpty():
            self.load_scene('Navigation.qml', theme=self.model.theme, entries=self.model.entries)
            self.rootObject().navigate.connect(self.model.navigate)
            self.model.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        root = self.rootObject()
        root.setProperty('theme', self.model.theme)
        root.setProperty('entries', self.model.entries)
