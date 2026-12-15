"""Cabeçalho e abas Qt Quick da janela integrada."""

from PySide6.QtCore import QObject, Property, Qt, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QSizePolicy, QVBoxLayout

from .modules import SPECS
from .quick_hub import QuickSurface, icon_source, presentation_theme
from .style_catalog import STYLES


class WorkspaceModel(QObject):
    theme_changed = Signal()
    tabs_changed = Signal()

    def __init__(self, shell, parent):
        super().__init__(parent)
        self.shell = shell
        self.colors = {}

    @Property('QVariantMap', notify=theme_changed)
    def theme(self):
        return self.colors

    @Property('QVariantList', constant=True)
    def styles(self):
        return [{'key': key, 'name': profile['name']} for key, profile in STYLES.items()]

    @Property('QVariantList', notify=tabs_changed)
    def tabs(self):
        tabs = self.shell.tabs
        widgets = {handle.window: key for key, handle in self.shell.handles.items()}
        result = []
        for index in range(tabs.count()):
            key = widgets.get(tabs.widget(index))
            selected = index == tabs.currentIndex()
            color = self.colors['text'] if selected else self.colors['muted']
            if 'chrome_accent' in self.colors:
                color = self.colors['nav_active_text'] if selected else self.colors['nav_text']
            result.append(dict(title=tabs.tabText(index), tooltip=tabs.tabToolTip(index),
                               active=selected, closeable=index > 0,
                               icon=icon_source(SPECS[key].icon if key else 'home', color)))
        return result

    @Slot(int)
    def selectTab(self, index):
        if 0 <= index < self.shell.tabs.count():
            self.shell.tabs.setCurrentIndex(index)

    @Slot(int)
    def closeTab(self, index):
        self.shell.close_tab(index)

    @Slot(int, int)
    def moveTab(self, source, target):
        if 0 < source < self.shell.tabs.count() and 0 < target < self.shell.tabs.count():
            self.shell.tabs.tabBar().moveTab(source, target)

    @Slot(str)
    def chooseStyle(self, style):
        if style in STYLES:
            self.shell.set_interface_style(style)

    @Slot()
    def appearance(self):
        self.shell.show_appearance()

    @Slot()
    def backup(self):
        self.shell.backup_databases()


class QuickWorkspace(QuickSurface):
    def __init__(self, shell):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.model = WorkspaceModel(shell, self)

    def apply_theme(self):
        self.model.colors = presentation_theme(self.model.shell.interface_style)
        self.setClearColor(QColor(self.model.colors['bg']))
        if self.source().isEmpty():
            self.load_scene('Workspace.qml', workspace=self.model)
            self.rootObject().implicitHeightChanged.connect(self.fit_height)
        self.model.theme_changed.emit()
        self.model.tabs_changed.emit()
        self.fit_height()

    def fit_height(self):
        self.setFixedHeight(round(self.rootObject().implicitHeight()))


class MessageModel(QObject):
    changed = Signal()
    message_changed = Signal()

    def __init__(self, parent, *, colors=None, message='', confirmation=False):
        super().__init__(parent)
        self.colors = colors or {}
        self.text = message
        self.confirm = confirmation

    @Property('QVariantMap', notify=changed)
    def theme(self):
        return self.colors

    @Property(str, notify=message_changed)
    def message(self):
        return self.text

    @Property(bool, constant=True)
    def confirmation(self):
        return self.confirm

    @Slot(str)
    def set_message(self, text):
        self.text = text
        self.message_changed.emit()

    @Slot(bool)
    def finish(self, accepted):
        self.parent().done(QDialog.DialogCode.Accepted if accepted else QDialog.DialogCode.Rejected)


class QuickStatus(QuickSurface):
    def __init__(self, source):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.model = MessageModel(self, message=source.currentMessage())
        source.messageChanged.connect(self.model.set_message)

    def apply_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.setClearColor(QColor(self.model.colors['bg']))
        if self.source().isEmpty():
            self.load_scene('StatusBar.qml', status=self.model)
            self.rootObject().implicitHeightChanged.connect(self.fit_height)
        self.model.changed.emit()
        self.fit_height()

    def fit_height(self):
        self.setFixedHeight(round(self.rootObject().implicitHeight()))


def workspace_message(shell, title, message, confirmation):
    dialog = QDialog(shell)
    dialog.setWindowTitle(title)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(0, 0, 0, 0)
    surface = QuickSurface()
    layout.addWidget(surface)
    model = MessageModel(dialog, colors=presentation_theme(shell.interface_style),
                         message=message, confirmation=confirmation)
    surface.setClearColor(QColor(model.colors['bg']))
    surface.load_scene('WorkspaceMessage.qml', notice=model)
    dialog.resize(min(560, max(420, shell.width() - 30)), round(surface.rootObject().implicitHeight()))
    result = dialog.exec() == QDialog.DialogCode.Accepted
    dialog.deleteLater()
    return result
