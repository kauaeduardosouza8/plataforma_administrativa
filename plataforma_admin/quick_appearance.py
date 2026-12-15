"""Configuração de temas Qt Quick com o mesmo formato de preferências."""

import re

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QVBoxLayout

from .appearance import MIN_FONT_SCALE, MAX_FONT_SCALE, appearance_preview
from .quick_hub import QuickSurface, presentation_theme
from .style_catalog import STYLES, copy_profiles, style_defaults


COLOR_FIELDS = {'dark_background': 'Fundo escuro', 'light_background': 'Fundo claro', 'accent': 'Destaque'}


class AppearanceModel(QObject):
    changed = Signal()
    scale_changed = Signal()
    error_changed = Signal()

    def __init__(self, shell, dialog):
        super().__init__(dialog)
        self.shell, self.dialog = shell, dialog
        self.style = shell.interface_style
        self.dark_mode = shell.dark
        self.values = shell.appearance.copy()
        self.profiles = copy_profiles(shell.appearance_profiles)
        self.scale = shell.font_scale
        self.error = ''
        self.colors = presentation_theme(self.style)

    @Property('QVariantMap', constant=True)
    def theme(self):
        return self.colors

    @Property('QVariantList', constant=True)
    def styles(self):
        return [dict(key=key, title=profile['name'], description=profile['description'])
                for key, profile in STYLES.items()]

    @Property('QVariantList', constant=True)
    def colorFields(self):
        return [dict(key=key, title=title) for key, title in COLOR_FIELDS.items()]

    @Property(str, notify=changed)
    def selectedStyle(self):
        return self.style

    @Property(bool, notify=changed)
    def dark(self):
        return self.dark_mode

    @Property(int, notify=scale_changed)
    def fontScale(self):
        return self.scale

    @Property(int, constant=True)
    def minimumScale(self):
        return MIN_FONT_SCALE

    @Property(int, constant=True)
    def maximumScale(self):
        return MAX_FONT_SCALE

    @Property('QVariantMap', notify=changed)
    def preferences(self):
        return self.values

    @Property('QVariantMap', notify=changed)
    def preview(self):
        return appearance_preview(self.style, self.dark_mode, self.values)

    @Property(str, notify=error_changed)
    def message(self):
        return self.error

    @Slot(str)
    def selectStyle(self, style):
        if style in STYLES and style != self.style:
            self.profiles[self.style] = dict(dark=self.dark_mode, appearance=self.values.copy())
            self.style = style
            self.load(self.profiles.get(style))

    def load(self, profile):
        state = self.shell.normalized_profile(self.style, profile)
        self.dark_mode, self.values = state['dark'], state['appearance']
        self.error = ''
        self.changed.emit()
        self.error_changed.emit()

    @Slot(bool)
    def setDark(self, dark):
        if dark != self.dark_mode:
            self.dark_mode = dark
            self.changed.emit()

    @Slot(int)
    def setScale(self, value):
        if MIN_FONT_SCALE <= value <= MAX_FONT_SCALE and value != self.scale:
            self.scale = value
            self.scale_changed.emit()

    @Slot(str, str)
    def setColor(self, key, value):
        if key in COLOR_FIELDS and self.values[key] != value:
            self.values[key] = value
            self.changed.emit()

    @Slot(str)
    def resetColor(self, key):
        if key in COLOR_FIELDS:
            self.setColor(key, STYLES[self.style]['appearance'][key])

    @Slot()
    def resetStyle(self):
        self.load(style_defaults(self.style))

    @Slot()
    def save(self):
        if any(not re.fullmatch(r'#[0-9a-fA-F]{6}', value) for value in self.values.values()):
            self.error = 'Informe cores no formato #RRGGBB.'
            self.error_changed.emit()
            return
        self.shell.save_appearance(self.style, self.dark_mode, self.scale,
                                   {key: value.lower() for key, value in self.values.items()}, self.profiles)
        self.dialog.accept()

    @Slot()
    def cancel(self):
        self.dialog.reject()


class QuickAppearance(QDialog):
    def __init__(self, shell):
        super().__init__(shell)
        self.setWindowTitle('Personalização da plataforma')
        self.setMinimumWidth(500)
        self.surface = QuickSurface()
        self.model = AppearanceModel(shell, self)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        self.surface.load_scene('Appearance.qml', appearance=self.model)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.surface)
        self.resize(540, round(self.surface.rootObject().implicitHeight()) + 24)
