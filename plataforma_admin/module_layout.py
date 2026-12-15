"""Apresentação comum aos módulos; os objetos e serviços legados são preservados."""
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QBoxLayout, QComboBox,
    QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLayout, QLineEdit, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QTabWidget, QVBoxLayout, QWidget)

from .icons import module_icon
from .modules import SPECS
from .responsive import wrap_controls
from .table_presentation import CompactColumns
from .usage_overview import UsageOverview

CONTENT_INSET = 16


@dataclass
class Destination:
    key: str
    title: str
    icon: str
    callback: object
    action: bool = False
    tooltip: str = ''


class ModuleViewport(QScrollArea):
    """A página ativa determina o espaço necessário, sem herdar o tamanho dos ajustes."""
    def __init__(self, widget):
        super().__init__()
        self.stack = None
        self.setObjectName('moduleViewport')
        self.setWidgetResizable(True)
        self.setWidget(widget)
        self.stack = widget if isinstance(widget, (QStackedWidget, QTabWidget)) else None
        if self.stack is not None:
            self.stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            if self.stack.layout():
                self.stack.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
            self.stack.currentChanged.connect(self.sync_minimum)
            for index in range(self.stack.count()):
                self.stack.widget(index).installEventFilter(self)
            self.sync_minimum()

    def sync_minimum(self, *args):
        if self.stack is None or self.stack.currentWidget() is None:
            return
        page = self.stack.currentWidget()
        hint = page.minimumSizeHint()
        height = max(0, hint.height())
        if page.hasHeightForWidth():
            height = max(height, page.heightForWidth(self.viewport().width()))
        self.stack.setMinimumSize(max(0, hint.width()), height)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.LayoutRequest and self.stack and watched is self.stack.currentWidget():
            self.sync_minimum()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.sync_minimum()


class ModuleLayout(QWidget):
    navigation_changed = Signal()

    def __init__(self, key, window):
        super().__init__()
        self.key, self.window = key, window
        self.current = ''
        self.dark = True
        self.destinations = {}
        self.buttons = {}
        self.bottom_destinations = set()
        self.quick_rail = None
        self.extra_icons = []
        self.setObjectName('moduleWorkspace')
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.rail = QFrame()
        self.rail.setObjectName('moduleRail')
        self.rail.setFixedWidth(64)
        outer.addWidget(self.rail)
        rail_box = QVBoxLayout(self.rail)
        rail_box.setContentsMargins(8, 8, 8, 8)
        rail_box.setSpacing(6)
        rail_scroll = QScrollArea()
        rail_scroll.setObjectName('railScroll')
        rail_scroll.viewport().setObjectName('railViewport')
        rail_scroll.setWidgetResizable(True)
        rail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rail_scroll.setStyleSheet('QScrollBar:vertical {width:4px;}')
        navigation = QWidget()
        navigation.setObjectName('moduleNavigation')
        navigation_box = QVBoxLayout(navigation)
        navigation_box.setContentsMargins(0, 0, 0, 0)
        navigation_box.setSpacing(6)
        rail_scroll.setWidget(navigation)
        rail_box.addWidget(rail_scroll, 1)
        self.nav = QVBoxLayout()
        self.nav.setSpacing(5)
        navigation_box.addLayout(self.nav)
        navigation_box.addStretch(1)
        self.actions = QVBoxLayout()
        self.actions.setSpacing(5)
        navigation_box.addLayout(self.actions)
        self.body = QWidget()
        body_box = QVBoxLayout(self.body)
        body_box.setContentsMargins(0, 0, 0, 0)
        body_box.setSpacing(0)
        outer.addWidget(self.body, 1)
        self.header = QFrame()
        self.header.setObjectName('moduleHeader')
        header_box = QHBoxLayout(self.header)
        header_box.setContentsMargins(CONTENT_INSET, 9, CONTENT_INSET, 9)
        header_box.setSpacing(10)
        self.logo = QLabel()
        self.logo.setFixedSize(24, 24)
        header_box.addWidget(self.logo)
        self.title = QLabel(SPECS[key].title)
        self.title.setObjectName('moduleTitle')
        header_box.addWidget(self.title)
        divider = QLabel(' / ')
        divider.setObjectName('muted')
        header_box.addWidget(divider)
        self.section = QLabel()
        self.section.setObjectName('moduleSection')
        self.section.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header_box.addWidget(self.section, 1)
        self.header_actions = QHBoxLayout()
        header_box.addLayout(self.header_actions)
        body_box.addWidget(self.header)
        self.content = QStackedWidget()
        self.content.setObjectName('moduleContent')
        self.content.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        body_box.addWidget(self.content, 1)

    def add_view(self, widget):
        # Somente o conteúdo do módulo pode rolar se o monitor for muito pequeno.
        # O cabeçalho e a navegação ficam sempre acessíveis.
        viewport = ModuleViewport(widget)
        self.content.addWidget(viewport)
        return self.content.count() - 1

    def add_destination(self, destination, bottom=False):
        self.destinations[destination.key] = destination
        if bottom:
            self.bottom_destinations.add(destination.key)
        button = QPushButton()
        button.setObjectName('moduleNav')
        button.setProperty('navigation', True)
        button.setCheckable(not destination.action)
        button.setIconSize(QSize(22, 22))
        button.setFixedSize(44, 40)
        button.setToolTip(destination.tooltip or destination.title)
        button.setAccessibleName(destination.title)
        button.setAccessibleDescription(destination.tooltip)
        button.clicked.connect(lambda checked=False, name=destination.key: self.navigate(name))
        (self.actions if bottom else self.nav).addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.buttons[destination.key] = button
        self.refresh_icons()
        return button

    def use_quick_navigation(self, style):
        if not self.destinations or self.rail.isHidden() and self.quick_rail is None:
            return
        if self.quick_rail is None:
            from .quick_navigation import QuickNavigation
            self.quick_rail = QuickNavigation(self)
            self.layout().insertWidget(0, self.quick_rail)
            self.rail.hide()
        self.quick_rail.apply_theme(style)

    def navigate(self, key):
        entry = self.destinations.get(key)
        if entry is None:
            return
        entry.callback()
        if not entry.action:
            self.select(key)

    def select(self, key):
        if key not in self.destinations or self.destinations[key].action:
            return
        self.current = key
        self.section.setText(self.destinations[key].title)
        self.section.setToolTip(self.destinations[key].title)
        for name, button in self.buttons.items():
            if button.isCheckable():
                button.setChecked(name == key)
        self.navigation_changed.emit()
        self.refresh_icons()

    def refresh_icons(self, dark=None):
        if dark is not None:
            self.dark = dark
        dpr = self.devicePixelRatioF()
        self.logo.setPixmap(module_icon(SPECS[self.key].icon, self.dark, dpr).pixmap(QSize(24, 24)))
        c = getattr(QApplication.instance(), 'theme_colors', {})
        nav_color = c.get('nav_text') if c.get('interface_style') else None
        for key, button in self.buttons.items():
            color = c.get('nav_active_text') if button.isChecked() and nav_color else nav_color
            button.setIcon(module_icon(self.destinations[key].icon, self.dark, dpr, color=color))
        for button, name in self.extra_icons:
            button.setIcon(module_icon(name, self.dark, dpr))


def _page_destination(frame, key, title, icon, stack, index, callback=None, bottom=False, tooltip=''):
    def activate():
        frame.content.setCurrentIndex(0)
        if callback:
            callback()
        stack.setCurrentIndex(index)
    frame.add_destination(Destination(key, title, icon, activate, tooltip=tooltip), bottom)


def _synchronize_stack(frame, stack, keys):
    stack.currentChanged.connect(lambda index: frame.select(keys[index]) if 0 <= index < len(keys) else None)


def _compact_texts(root):
    for label in root.findChildren(QLabel):
        if len(label.text()) > 70 and label.maximumWidth() > 100:
            label.setWordWrap(True)
        if label.objectName() in ('pageTitle', 'Title', 'titleLabel'):
            label.setObjectName('pageTitle')
            label.setStyleSheet('')
        elif label.objectName() in ('pageSubtitle', 'Subtitle', 'eyebrow'):
            label.setObjectName('muted')
            label.setStyleSheet('')
    for entry in root.findChildren(QLineEdit):
        if entry.minimumWidth() > 140:
            entry.setMinimumWidth(120)
    for combo in root.findChildren(QComboBox):
        combo.setMinimumContentsLength(min(16, combo.minimumContentsLength()))
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    for form in root.findChildren(QFormLayout):
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    for table in root.findChildren(QAbstractItemView):
        if table.parentWidget() and isinstance(table.parentWidget(), QComboBox):
            continue
        table.setMinimumWidth(0)


def _retire_appearance_page(window, stack, page, shortcut=None):
    """Conserva referências legadas, mas retira a página da navegação utilizável."""
    holder = QWidget(page)
    holder.setLayout(page.layout())
    holder.hide()
    page._platform_hidden_appearance = holder
    QVBoxLayout(page)
    stack.currentChanged.connect(lambda index: stack.setCurrentIndex(0) if stack.currentWidget() is page else None)
    if shortcut:
        for action in window.findChildren(QShortcut):
            if action.key() == QKeySequence(shortcut):
                action.setKey(QKeySequence())


def _standardize_insets(key, window):
    """Um único recuo de página; o preenchimento interno dos cartões é preservado."""
    if key in ('pbms', 'faturas', 'uso_interno', 'devolucoes', 'precificador'):
        stack = window.tabs if key == 'precificador' else (window._stack if key == 'pbms' else (window.pages if key == 'devolucoes' else window.stack))
        for index in range(stack.count()):
            page = stack.widget(index)
            page.layout().setContentsMargins(CONTENT_INSET, CONTENT_INSET, CONTENT_INSET, CONTENT_INSET)
            if key == 'faturas':
                # O corpo da página ocupava 20 partes entre dois espaçadores;
                # essa centralização somava um recuo proporcional à janela.
                outer = page.layout()
                for position in reversed(range(outer.count())):
                    if outer.itemAt(position).spacerItem():
                        outer.takeAt(position)
                body = page.findChild(QWidget, 'pageBody')
                body.layout().setContentsMargins(0, 0, 0, 0)
    else:
        root = window._platform_original_root
        root.layout().setContentsMargins(CONTENT_INSET, CONTENT_INSET, CONTENT_INSET, CONTENT_INSET)
        if key == 'convenios':
            for index in range(window.pages.count()):
                window.pages.widget(index).layout().setContentsMargins(0, 0, 0, 0)


def standardize_module(key, window, settings):
    original = window.takeCentralWidget()
    window._platform_original_root = original
    original.setParent(window)
    original.hide()
    frame = ModuleLayout(key, window)
    window.setCentralWidget(frame)
    window._platform_layout = frame
    if window.menuWidget():
        window.menuWidget().hide()
    window.statusBar().hide()

    if key in ('pbms', 'faturas', 'uso_interno'):
        stack = window._stack if key == 'pbms' else window.stack
        frame.add_view(stack)
        if key == 'pbms':
            _retire_appearance_page(window, stack, window._settings_page, 'Ctrl+3')
            entries = [('dashboard', 'Aguardando recebimento', 'restock', 'Fila de reposição aguardando recebimento'),
                       ('catalog', 'Catálogo', 'list', 'Catálogo de produtos e fornecedores')]
            callback = lambda index: window._sidebar.navigate_to(index)
        elif key == 'faturas':
            appearance = window.theme_combo.parentWidget()
            appearance.hide()
            entries = [('companies', 'Convênios', 'people', 'Cadastrar e consultar convênios'),
                       ('invoice', 'Gerar fatura', 'receipt', 'Gerar fatura'),
                       ('history', 'Histórico', 'history', 'Histórico de faturas'),
                       ('settings', 'Configurações', 'settings', 'Configurações de Faturas')]
            callback = window.show_page
            # A emissão é a atividade principal; cadastros ficam na navegação.
            window.show_page(1)
            for body in stack.findChildren(QWidget, 'pageBody'):
                body.setMaximumWidth(16777215)
            for title in stack.findChildren(QLabel, 'pageTitle'):
                title.hide()
            from .invoice_presentation import install_invoice_presentation
            window._platform_invoice = install_invoice_presentation(window)
        else:
            _retire_appearance_page(window, stack, window.pages['settings'], 'Ctrl+5')
            entries = [('active', 'Lista ativa', 'tasks', 'Lista ativa de consumo'),
                       ('history', 'Histórico', 'history', 'Histórico de listas de consumo'),
                       ('products', 'Produtos', 'box', 'Cadastro de produtos'),
                       ('categories', 'Categorias', 'list', 'Categorias de produtos')]
            original_show_page = window.show_page
            def show_usage_page(name):
                frame.content.setCurrentIndex(0)
                target = name if name != 'settings' else 'active'
                original_show_page(target)
                frame.select(target)
            window.show_page = show_usage_page
            names = list(window.pages)
            callback = lambda index: window.show_page(names[index])
        for index, (name, title, icon, tooltip) in enumerate(entries):
            _page_destination(frame, name, title, icon, stack, index,
                              lambda i=index: callback(i), bottom=name == 'settings', tooltip=tooltip)
        _synchronize_stack(frame, stack, [e[0] for e in entries])
        frame.select(entries[stack.currentIndex()][0])
        if key == 'uso_interno':
            # Indicadores auxiliares deixam a listagem principal e ganham sua página.
            active_layout = window.pages['active'].layout()
            stats = active_layout.takeAt(1).layout()
            while stats.count():
                stats.takeAt(0)
            stats.deleteLater()
            badge = window.active_badge.parentWidget()
            overview = UsageOverview((window.stat_launches, window.stat_quantity,
                                      window.stat_closed, window.stat_days_open), badge)
            window._platform_overview = overview
            index = frame.add_view(overview)
            frame.add_destination(Destination('overview', 'Resumo da lista', 'chart',
                                             lambda: frame.content.setCurrentIndex(index)))
            header = active_layout.takeAt(0).layout()
            header.setParent(None)
            hidden = QWidget(window)
            hidden.setLayout(header)
            hidden.hide()
            window._platform_active_heading = hidden
            for label in window.pages['active'].findChildren(QLabel, 'sectionHint'):
                if label.text() == 'Leia o código e informe a quantidade':
                    label.hide()
            window.add_button.setToolTip('Leia o código de barras e informe a quantidade.')
        elif key == 'pbms':
            dashboard = window._dashboard
            dashboard.title_label.hide()
            frame.header_actions.addWidget(dashboard.count_badge)
            dashboard.count_badge.setObjectName('moduleCount')
            dashboard.count_badge.setStyleSheet('')
            dashboard.count_badge.setToolTip('Itens aguardando recebimento')
            dashboard.refresh_btn.setText('')
            dashboard.refresh_btn.setIcon(module_icon('history'))
            frame.extra_icons.append((dashboard.refresh_btn, 'history'))
            dashboard.import_btn.hide()
            frame.add_destination(Destination('import', 'Importar catálogo', 'database',
                                             dashboard.import_btn.click, True, 'Importar catálogo do PBMS'), True)
            dashboard.footer_count_label.setWordWrap(False)
            columns = CompactColumns(dashboard.table, settings, 'table/compact', (0, 1, 2, 3, 4), (2,))
            dashboard.footer_layout.addWidget(columns.button)
            columns.button.setVisible(dashboard.table.rowCount() > 0)

    elif key == 'convenios':
        frame.add_view(original)
        window.pages.tabBar().hide()
        window.install_compact_columns(settings)
        for label in original.findChildren(QLabel):
            if label.text() == 'Convênios Corporativos':
                label.hide()
        for button in original.findChildren(QPushButton):
            if button.text() == 'Nova venda':
                frame.header_actions.addWidget(button)
        window.balance.hide()
        _page_destination(frame, 'monthly', 'Competência', 'calendar', window.pages, 0,
                          tooltip='Conferir parcelas por competência')
        _page_destination(frame, 'customers', 'Funcionários', 'people', window.pages, 1,
                          tooltip='Consultar e cadastrar funcionários')
        frame.add_destination(Destination('balance', 'Saldo', 'chart', window.open_balance, True,
                                         'Consultar extrato do saldo'), True)
        _synchronize_stack(frame, window.pages, ['monthly', 'customers'])
        frame.select('monthly')

    elif key == 'devolucoes':
        _retire_appearance_page(window, window.pages, window.appearance_page)
        frame.add_view(window.pages)
        header = window.returns_page.layout().itemAt(0).layout()
        actions = header.itemAtPosition(0, 1).widget()
        frame.header_actions.addWidget(actions)
        window.title_label.hide()
        window.subtitle_label.hide()
        frame.header.setToolTip(window.subtitle_label.text())
        header.removeWidget(window.summary_label)
        window.summary_label.setWordWrap(True)
        window.summary_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(window.summary_label, 0, 0, 1, 2)
        entries = list(window.nav_buttons.items())
        for index, (status, button) in enumerate(entries):
            frame.add_destination(Destination(status, button.text(), ('box', 'return', 'tasks')[index],
                                             lambda s=status: window.switch_status(s)))
            button.toggled.connect(lambda checked, s=status: frame.select(s) if checked else None)
        sections = [('suppliers', 'Fornecedores', 'people'), ('reasons', 'Motivos', 'list'),
                    ('credit_methods', 'Recebimentos', 'card'), ('data_control', 'Controle de dados', 'database')]
        for name, title, icon in sections:
            frame.add_destination(Destination(name, title, icon, lambda n=name: window.show_section(n)))
            window.section_buttons[name].toggled.connect(lambda checked, n=name: frame.select(n) if checked else None)
        window.pages.currentChanged.connect(lambda index: frame.select(window.current_status if index == 0 else
            {1: 'suppliers', 2: 'reasons', 3: 'credit_methods', 4: 'data_control', 5: 'appearance'}[index]))
        frame.select(window.current_status)
        window._initialize_return_column_widths()
        columns = CompactColumns(window.table, window.settings, 'table/return_compact', (0, 1, 3, 4), (1, 4),
                                 before_compact=window._flush_return_column_widths)
        window.table_footer_row.addWidget(columns.button)
        columns.button.clicked.connect(window._fit_return_table_columns)
        columns.button.clicked.connect(window._align_return_values)
        window._align_return_values()

    elif key == 'cmed':
        layout = original.layout()
        top = layout.takeAt(0).layout()
        top.setParent(None)
        tools = QWidget()
        tools.setLayout(top)
        tools.setParent(window)
        tools.hide()
        window._platform_cmed_tools = tools
        frame.add_view(original)
        frame.add_destination(Destination('search', 'Consultar medicamento', 'search', lambda: window.input.setFocus()))
        actions = {'Gerenciar tabelas': ('database', 'Gerenciar tabelas PMC e PMVG'),
                   'Armazenamento e limpeza': ('box', 'Armazenamento e limpeza da CMED'),
                   'Configurações': ('settings', 'Configurar UF e ICMS da consulta')}
        for button in tools.findChildren(QPushButton):
            title = button.text()
            icon, tooltip = actions.get(title, ('settings', title))
            frame.add_destination(Destination(title, title, icon, button.click, True, tooltip), True)
        frame.select('search')
        # Resultado e histórico têm seu próprio espaço, sem forçar a janela a crescer.
        window.recent.setMinimumHeight(100)
        window.recent.setMaximumHeight(16777215)
        layout.setStretchFactor(window.recent, 1)
        for label in (window.name, window.presentation, window.lab, window.reg, window.message):
            label.setWordWrap(True)
        for button in window.copy_field_buttons.values():
            button.setText('')
            button.setIcon(module_icon('copy'))
            frame.extra_icons.append((button, 'copy'))
        recent_header = window.recent.horizontalHeader()
        recent_header.setStretchLastSection(False)
        for column, width in ((0, 100), (3, 95), (4, 95)):
            recent_header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            window.recent.setColumnWidth(column, width)
        for column in (1, 2):
            recent_header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)

    elif key == 'precificador':
        window.tabs.tabBar().hide()
        window.tabs.setMovable(False)
        window.history_items_table.setMinimumHeight(160)
        window.history_documents_table.setMinimumHeight(90)
        window.history_sidebar.setMinimumWidth(250)
        # Personalização global fica no HUB; densidade operacional é mantida.
        for control in (window.theme_combo, window.font_size_spin):
            control.parentWidget().hide()
        window.color_preview.parentWidget().parentWidget().hide()
        density_field = window.density_combo.parentWidget()
        for grid in window.settings_page.findChildren(QGridLayout):
            if grid.indexOf(density_field) >= 0:
                grid.removeWidget(density_field)
                grid.addWidget(density_field, 0, 0, 1, 2)
                break
        for label in window.settings_page.findChildren(QLabel):
            if label.text() == 'Personalização':
                label.hide()
        stack = window.tabs
        frame.add_view(stack)
        entries = [('ncm_search', 'Pesquisa por NCM', 'search'),
                   ('judicial', 'Orçamento judicial', 'medicine'),
                   ('daily', 'Controle diário', 'calendar'),
                   ('ncm_rules', 'Regras NCM', 'list'),
                   ('fiscal_profiles', 'Perfis fiscais', 'card'),
                   ('settings', 'Parâmetros', 'settings')]
        for name, title, icon in entries:
            index = next(i for i in range(stack.count()) if stack.widget(i).property('pageKey') == name)
            _page_destination(frame, name, title, icon, stack, index, bottom=name == 'settings')
        stack.currentChanged.connect(lambda i: frame.select(str(stack.widget(i).property('pageKey'))))
        frame.navigate('ncm_search')
        for anchor in (window.history_link_button, window.history_calendar_toggle,
                       window.groups_search, window.rules_search):
            wrap_controls(anchor.parentWidget(), anchor)

    elif key == 'tarefas':
        # As listas já possuem rolagem própria. O painel acompanha a área da
        # aba, sem um segundo scroll que redimensione e desloque o calendário.
        frame.content.addWidget(original)
        frame.rail.hide()
        frame.header.hide()
        task_icons = {'collapse':'collapse', 'expand':'expand', 'calendar':'calendar',
                      'metrics':'chart', 'sync':'restock', 'settings':'settings'}
        window._draw_header_icon = lambda name: module_icon(task_icons[name],
            color=QApplication.instance().theme_colors['text'])
        window.header_clock_label.setMinimumSize(104, 44)
        for button in (window.toggle_calendar_btn, window.month_analysis_btn,
                       window.metrics_btn, window.sync_cobrancas_btn, window.settings_btn):
            button.setFixedSize(32, 32)
        window.settings_btn.setToolTip('Gerenciar categorias')
        for index, (name, title, icon) in enumerate((('pending', 'Pendentes', 'tasks'),
                ('completed', 'Concluídas', 'history'), ('reminders', 'Lembretes', 'calendar'))):
            frame.add_destination(Destination(name, title, icon,
                                  lambda i=index: window.task_view_tabs.setCurrentIndex(i)))
        frame.add_destination(Destination('calendar', 'Calendário', 'calendar', window.calendar.setFocus))
        window.task_view_tabs.currentChanged.connect(lambda index: frame.select(('pending', 'completed', 'reminders')[index]))
        window.calendar.clicked.connect(lambda date: frame.select(('pending', 'completed', 'reminders')[window.task_view_tabs.currentIndex()]))
        frame.select(('pending', 'completed', 'reminders')[window.task_view_tabs.currentIndex()])

    _standardize_insets(key, window)
    _compact_texts(frame)
    controls = {
        'convenios': ('search', 'client_search'),
        'tarefas': ('quick_add_input', 'search_filter_input'),
        'uso_interno': ('barcode_entry', 'active_search', 'product_search', 'category_search'),
        'pbms': (),
    }
    for name in controls.get(key, ()):
        wrap_controls(frame, getattr(window, name, None))
    if key == 'pbms':
        wrap_controls(frame, window._dashboard.filter_edit)
    return frame
