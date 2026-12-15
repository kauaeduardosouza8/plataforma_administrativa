"""Apresentação Qt Quick do HUB, ligada às mesmas ações da janela."""

from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtWidgets import QApplication

from .hub import HUB_SHORTCUTS, HUB_TITLES, hub_layout, minimum_card_height, normalized, shortcut_text
from .icons import DRAWINGS, icon_color, module_pixmap
from .modules import MODULES, SPECS
from .style_catalog import DEFAULT_STYLE, STYLES


class HubIcons(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Pixmap)

    def requestPixmap(self, identifier, size, requested_size):
        name, _, rgb = identifier.partition('/')
        color = QColor('#' + rgb)
        if name not in DRAWINGS or not color.isValid():
            return QPixmap()
        pixels = requested_size.width() if requested_size.width() > 0 else 32
        pixmap = module_pixmap(name, color.name(), pixels / 32)
        pixmap.setDevicePixelRatio(1)
        size.setWidth(pixels)
        size.setHeight(pixels)
        return pixmap


def icon_source(name, ink):
    return f'image://hub-icons/{name}/{ink.lstrip("#")}'


def presentation_theme(style):
    profile = STYLES[style]
    colors = QApplication.instance().theme_colors
    panel, control, family, weight = profile.get(
        'shape', (12, 7, 'Georgia', 400) if style == 'atelie' else (18, 11, 'Segoe UI', 600))
    return dict(colors, style=style, layout=profile.get('hub', ''), panel=panel,
                control=control, family=family, weight=weight, title=HUB_TITLES.get(style, 'Módulos'))


class QuickSurface(QQuickWidget):
    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
        self.engine().addImageProvider('hub-icons', HubIcons())

    def load_scene(self, filename, **properties):
        self.setInitialProperties(properties)
        self.setSource(QUrl.fromLocalFile(str(Path(__file__).with_name('qml') / filename)))
        if self.status() != QQuickWidget.Status.Ready:
            raise RuntimeError('\n'.join(error.toString() for error in self.errors()))


class HubSearch(QObject):
    textChanged = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self._text = ''

    def text(self):
        return self._text

    @Slot(str)
    def setText(self, text):
        if text != self._text:
            self._text = text
            self.textChanged.emit(text)

    value = Property(str, text, setText, notify=textChanged)


class HubModel(QObject):
    theme_changed = Signal()
    summaries_changed = Signal()
    queues_changed = Signal()
    filter_changed = Signal()
    module_requested = Signal(str)
    shortcut_requested = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.search = HubSearch(self)
        self.search.textChanged.connect(self.filter_changed)
        self.style = DEFAULT_STYLE
        self.colors = {}
        self.icons = {}
        self.summaries = {spec.id: {'text': 'Disponível', 'tooltip': ''} for spec in MODULES}
        self.counts = {}

    def update_theme(self, dark):
        profile = STYLES[self.style]
        colors = presentation_theme(self.style)
        ink = colors['accent_ink'] if 'hub' in profile else icon_color(dark)
        self.icons = {spec.id: icon_source(spec.icon, ink) for spec in MODULES}
        self.colors = colors
        self.theme_changed.emit()

    def filtered(self):
        term = normalized(self.search.text())
        return [spec for spec in MODULES if term in normalized(spec.title + ' ' + spec.description)]

    @Property('QVariantList', notify=filter_changed)
    def modules(self):
        return [{'key': spec.id, 'name': spec.title, 'description': spec.description}
                for spec in self.filtered()]

    @Property('QVariantMap', notify=theme_changed)
    def theme(self):
        return self.colors

    @Property('QVariantMap', notify=theme_changed)
    def moduleIcons(self):
        return self.icons

    @Property('QVariantMap', notify=summaries_changed)
    def moduleSummaries(self):
        return self.summaries

    @Property('QVariantList', notify=queues_changed)
    def queues(self):
        result = []
        for key, (label, tooltip) in HUB_SHORTCUTS.items():
            title, accessible = shortcut_text(key, self.counts[key]) if key in self.counts else (label, tooltip)
            result.append(dict(key=key, title=title, tooltip=tooltip, accessible=accessible))
        return result

    @Property(QObject, constant=True)
    def searchField(self):
        return self.search

    @Slot(int, int, str, str, result='QVariantMap')
    def layoutFor(self, width, height, style, text):
        geometry = hub_layout(style, width, height, normalized(text))
        return dict(geometry._asdict(),
                    card_height=minimum_card_height(style, geometry.compact, geometry.dense,
                                                    geometry.minimal, geometry.folio))

    @Slot(str)
    def openModule(self, key):
        if key in SPECS:
            self.module_requested.emit(key)

    @Slot(str)
    def openQueue(self, key):
        if key in HUB_SHORTCUTS:
            self.shortcut_requested.emit(key)

    @Slot()
    def openFirst(self):
        modules = self.filtered()
        if modules:
            self.openModule(modules[0].id)


class QuickModuleHub(QuickSurface):
    module_requested = Signal(str)
    shortcut_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName('hub')
        self.model = HubModel(self)
        self.search = self.model.search
        self.model.module_requested.connect(self.module_requested)
        self.model.shortcut_requested.connect(self.shortcut_requested)

    def set_interface_style(self, style):
        self.model.style = style

    def set_dark(self, dark):
        self.model.update_theme(dark)
        self.setClearColor(QColor(self.model.colors['bg']))
        if self.source().isEmpty():
            self.load_scene('Hub.qml', hub=self.model)

    def set_summary(self, key, text, tooltip=''):
        self.model.summaries[key] = dict(text=text, tooltip=tooltip)
        self.model.summaries_changed.emit()

    def set_queue_count(self, key, count):
        self.model.counts[key] = count
        self.model.queues_changed.emit()

    def open_first_visible(self):
        self.model.openFirst()
