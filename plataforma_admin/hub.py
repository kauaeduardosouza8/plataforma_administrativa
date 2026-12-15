"""HUB compacto: todos os módulos na mesma página, sem área de rolagem."""
import unicodedata
from typing import NamedTuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (QBoxLayout, QGridLayout, QHBoxLayout, QLabel, QLayout, QLineEdit,
                              QApplication, QFrame, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from .icons import icon_color, module_pixmap
from .interface_feedback import ViewNotice
from .modules import MODULES
from .style_catalog import DEFAULT_STYLE, STYLES, normalize_style


HUB_SHORTCUTS = {
    'tarefas': ('Tarefas de hoje', 'Tarefas pendentes na data de hoje'),
    'devolucoes': ('Créditos pendentes', 'Devoluções aguardando crédito'),
    'pbms': ('Reposição PBMS', 'Fila de reposição, com os itens mais antigos primeiro'),
}
HUB_TITLES = {'aurora': 'Seu espaço de trabalho.', 'atelie': 'Seu dia, em ordem.'}


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                   if not unicodedata.combining(c))


def shortcut_text(key, count):
    label, description = HUB_SHORTCUTS[key]
    if count is None:
        return label + '  ·  —', description + '. Contagem indisponível.'
    value = f'{count:,}'.replace(',', '.')
    return f'{label}  ·  {value}', f'{description}. Total: {value}.'


class HubLayout(NamedTuple):
    columns: int
    compact: bool
    dense: bool
    minimal: bool
    show_shortcuts: bool
    large_shortcuts: bool
    sidebar: str
    folio: bool


def hub_layout(style, width, height, text):
    layout = STYLES[style].get('hub', '')
    sidebar = layout if layout in ('left', 'right') and width >= 1060 and height >= 540 and not text else ''
    folio = layout in ('folio', 'marquee', 'right') and width >= 900 and height >= 560
    columns = 4 if width >= 1120 or height < 480 else 3
    if style == 'atelie' and width >= 900 and height >= 560:
        columns = 2
    elif folio:
        columns = 2
    elif sidebar == 'left':
        columns = 4 if width >= 1280 else 3
    elif layout and width >= 750:
        columns = 4
    return HubLayout(columns, height < (730 if folio else 680 if columns == 2 else 590),
                     height < 420, height < 420 and width < 760,
                     not text and width >= 620 and height >= 400,
                     height >= (740 if columns == 2 else 640), sidebar, folio)


def minimum_card_height(style, compact, dense, minimal, folio):
    if minimal:
        return 64
    if dense:
        return 90
    if folio:
        return 64 if compact else 84
    if style == 'atelie':
        return 86 if compact else 110
    if 'hub' in STYLES[style]:
        return 92 if compact else 118
    return 100 if compact else 142


class HubWelcome(QFrame):
    shortcut_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName('hubWelcome')
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 6, 12, 6)
        box.setSpacing(5)
        self.title = QLabel('Pendências')
        self.title.setObjectName('hubWelcomeTitle')
        box.addWidget(self.title)
        row = self.row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        row.setSpacing(6)
        row.addStretch(0)
        self.buttons = {}
        for key, (label, description) in HUB_SHORTCUTS.items():
            button = QPushButton(label)
            button.setObjectName('hubShortcut')
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(description)
            button.setAccessibleDescription(description)
            button.clicked.connect(lambda checked=False, name=key: self.shortcut_requested.emit(name))
            row.addWidget(button)
            self.buttons[key] = button
        row.addStretch(1)
        box.addLayout(row)
        self.set_compact(True)

    def set_compact(self, compact, sidebar=False, centered=False):
        self.title.setVisible(not compact)
        self.title.setAlignment(Qt.AlignmentFlag.AlignHCenter if centered else Qt.AlignmentFlag.AlignLeft)
        self.row.setDirection(QBoxLayout.Direction.TopToBottom if sidebar else QBoxLayout.Direction.LeftToRight)
        self.row.setStretch(0, int(centered))
        self.setMinimumWidth(208 if sidebar else 0)

    def set_count(self, key, count):
        button = self.buttons[key]
        label, accessible_name = shortcut_text(key, count)
        button.setText(label)
        button.setAccessibleName(accessible_name)

    def paintEvent(self, event):
        super().paintEvent(event)
        c = getattr(QApplication.instance(), 'theme_colors', {})
        if 'chrome_accent' in c:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() - 145, 5)
        color = QColor(c.get('accent_ink', '#748973'))
        color.setAlpha(45)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        leaf = QPainterPath()
        leaf.moveTo(45, 100)
        leaf.cubicTo(15, 60, 55, 3, 125, 0)
        leaf.cubicTo(145, 60, 100, 95, 45, 100)
        painter.drawPath(leaf)
        color.setAlpha(90)
        painter.setBrush(color)
        second = QPainterPath()
        second.moveTo(50, 100)
        second.cubicTo(4, 100, -9, 70, 0, 42)
        second.cubicTo(35, 40, 65, 65, 50, 100)
        painter.drawPath(second)
        painter.end()


class ModuleCard(QPushButton):
    def __init__(self, spec, parent=None):
        super().__init__(parent)
        self.spec = spec
        self.interface_style = DEFAULT_STYLE
        self.setObjectName('moduleCard')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAccessibleName('Abrir ' + spec.title)
        self.setAccessibleDescription(spec.description)
        self.setToolTip(spec.description + '\nClique ou pressione Enter para abrir.')
        self.box = QVBoxLayout(self)
        self.box.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.box.setContentsMargins(16, 14, 16, 14)
        self.box.setSpacing(8)
        head = self.head = QHBoxLayout()
        head.setSpacing(12)
        self.icon = QLabel()
        self.icon.setFixedSize(32, 32)
        head.addWidget(self.icon)
        self.name = QLabel(spec.title)
        self.name.setObjectName('cardTitle')
        self.name.setWordWrap(True)
        head.addWidget(self.name, 1)
        self.arrow = QLabel('›')
        self.arrow.setObjectName('cardArrow')
        head.addWidget(self.arrow)
        self.box.addLayout(head)
        self.description = QLabel(spec.description)
        self.description.setObjectName('muted')
        self.description.setWordWrap(True)
        self.box.addWidget(self.description)
        self.counter = QLabel('Disponível')
        self.counter.setObjectName('muted')
        self.counter.setWordWrap(True)
        self.box.addWidget(self.counter)
        # O cartão inteiro é um único alvo de mouse, teclado e acessibilidade.
        for label in self.findChildren(QLabel):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.set_compact(False)

    def set_compact(self, compact, dense=False, minimal=False, folio=False):
        self.description.setVisible(not compact)
        themed = 'hub' in STYLES[self.interface_style]
        small_card = dense or folio or (themed and compact)
        margin, vertical = (12, 6) if small_card else (16, 10 if compact else 16)
        self.box.setContentsMargins(margin, vertical, margin, vertical)
        self.box.setSpacing(4 if small_card else 6 if compact else 10)
        self.head.setSpacing(8 if themed and compact else 12)
        icon_size = 24 if small_card else 32
        self.icon.setFixedSize(icon_size, icon_size)
        self.icon.setScaledContents(icon_size != 32)
        self.name.setStyleSheet('font-size:11pt' if dense or (themed and compact) else '')
        self.counter.setStyleSheet('font-size:9pt' if dense else '')
        self.counter.setVisible(not minimal)
        self.arrow.setVisible(not minimal)
        self.setMinimumHeight(minimum_card_height(self.interface_style, compact, dense, minimal, folio))

    def set_dark(self, dark):
        colors = QApplication.instance().theme_colors
        color = colors['accent_ink'] if 'hub' in STYLES[self.interface_style] else icon_color(dark)
        self.icon.setPixmap(module_pixmap(self.spec.icon, color, self.devicePixelRatioF()))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            event.accept()
        else:
            super().keyPressEvent(event)


class ModuleHub(QWidget):
    module_requested = Signal(str)
    shortcut_requested = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName('hub')
        self._layout_state = None
        self._dark = True
        self.interface_style = DEFAULT_STYLE
        self.box = QVBoxLayout(self)
        self.box.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.box.setContentsMargins(20, 18, 20, 16)
        self.box.setSpacing(12)
        heading = QHBoxLayout()
        title = self.title = QLabel('Seus módulos')
        title.setObjectName('hubTitle')
        heading.addWidget(title)
        heading.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText('Buscar módulo…')
        self.search.setAccessibleName('Buscar módulo')
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(300)
        heading.addWidget(self.search)
        self.box.addLayout(heading)
        self.welcome = HubWelcome()
        self.welcome.shortcut_requested.connect(self.shortcut_requested)
        self.welcome.hide()
        self.workspace = QGridLayout()
        self.workspace.setSpacing(12)
        self.box.addLayout(self.workspace)
        self.workspace.addWidget(self.welcome, 0, 0)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        self.cards = {}
        for spec in MODULES:
            card = ModuleCard(spec, self)
            card.clicked.connect(lambda checked=False, key=spec.id: self.module_requested.emit(key))
            self.cards[spec.id] = card
        self.workspace.addLayout(self.grid, 1, 0)
        self.empty = ViewNotice('Nenhum módulo encontrado', 'Busque pelo nome do módulo ou limpe a pesquisa.',
                                'Limpar busca', self.search.clear)
        self.empty.hide()
        self.box.addWidget(self.empty)
        self.box.addStretch(1)
        self.hint = QLabel('Ctrl+Tab · Alternar abas     Ctrl+Home · Voltar ao início')
        self.hint.setObjectName('muted')
        self.box.addWidget(self.hint)
        self.search.textChanged.connect(self.filter_cards)
        self.search.returnPressed.connect(self.open_first_visible)
        self.reflow()

    def filter_cards(self, text):
        self.reflow()

    def set_summary(self, key, text, tooltip=''):
        counter = self.cards[key].counter
        counter.setText(text)
        counter.setToolTip(tooltip)

    def set_queue_count(self, key, count):
        self.welcome.set_count(key, count)

    def open_first_visible(self):
        for key, card in self.cards.items():
            if not card.isHidden():
                self.module_requested.emit(key)
                break

    def reflow(self):
        text = normalized(self.search.text())
        layout = STYLES[self.interface_style].get('hub', '')
        geometry = hub_layout(self.interface_style, self.width(), self.height(), text)
        columns, compact, dense, minimal, show_shortcuts, large_shortcuts, sidebar, folio = geometry
        state = (geometry, text, self.interface_style)
        if state == self._layout_state:
            return
        self._layout_state = state
        self.hint.setVisible(not dense)
        self.title.setStyleSheet('font-size:15pt' if dense else '')
        self.welcome.set_compact(not (large_shortcuts or sidebar), bool(sidebar), layout == 'marquee')
        self.welcome.setVisible(show_shortcuts)
        self.workspace.removeWidget(self.welcome)
        self.workspace.removeItem(self.grid)
        self.workspace.setColumnStretch(0, int(sidebar != 'left'))
        self.workspace.setColumnStretch(1, int(sidebar == 'left'))
        if sidebar:
            left = sidebar == 'left'
            self.workspace.addWidget(self.welcome, 0, 0 if left else 1, Qt.AlignmentFlag.AlignTop)
            self.workspace.addLayout(self.grid, 0, 1 if left else 0)
        else:
            self.workspace.addWidget(self.welcome, 0, 0)
            self.workspace.addLayout(self.grid, 1, 0)
        self.box.setContentsMargins(14, 8, 14, 8) if dense else self.box.setContentsMargins(20, 18, 20, 16)
        while self.grid.count():
            self.grid.takeAt(0)
        for col in range(4):
            self.grid.setColumnStretch(col, 1 if col < columns else 0)
        index = 0
        for card in self.cards.values():
            visible = text in normalized(card.spec.title + ' ' + card.spec.description)
            card.setVisible(visible)
            card.set_compact(compact, dense, minimal, folio)
            if visible:
                self.grid.addWidget(card, index // columns, index % columns)
                index += 1
        self.empty.setVisible(index == 0)

    def set_dark(self, dark):
        self._dark = dark
        for card in self.cards.values():
            card.set_dark(dark)

    def set_interface_style(self, style):
        if getattr(self, '_styled', False) and self.interface_style == style:
            self.welcome.update()
            return
        self._styled = True
        self.interface_style = normalize_style(style)
        self.title.setText(HUB_TITLES.get(self.interface_style, 'Módulos'))
        for card in self.cards.values():
            card.interface_style = self.interface_style
        self._layout_state = None
        self.reflow()
        self.welcome.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()
        # Refaz a rasterização se a janela mudar para um monitor com outro DPI.
        self.set_dark(self._dark)
