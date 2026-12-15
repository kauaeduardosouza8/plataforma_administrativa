from contextlib import closing
import json
import logging
import sqlite3

from PySide6.QtCore import QDate, QSettings, QSize, QThread, QTimer, Qt
from PySide6.QtGui import QActionGroup, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QLayout, QLineEdit, QTableView,
    QLabel, QMainWindow, QMenu, QMessageBox, QPushButton,
    QTabBar, QTabWidget, QVBoxLayout, QWidget)

from . import __version__
from .modules import SPECS, load_module
from .hub import HUB_SHORTCUTS, ModuleHub
from .storage import create_backup
from .theme import stylesheet
from .appearance import AppearanceDialog, DEFAULT_FONT_SCALE, normalize_font_scale, valid_color
from .style_catalog import STYLES, normalize_style, style_defaults
from .icons import module_icon
from .view_state import FILTERS, capture_module, resolve, restore_module_safely
from .window_placement import fit_rect

LOG = logging.getLogger(__name__)

DRAFT_FIELDS = {
    'tarefas': ('Nova tarefa', ('quick_add_input',)),
    'faturas': ('Emissão de fatura', ('invoice_value',)),
    'uso_interno': ('Novo lançamento', ('barcode_entry', 'description_entry', 'quantity_entry')),
}


class Shell(QMainWindow):
    def __init__(self, paths, restore=True, hub_factory=ModuleHub, quick_workspace=False):
        super().__init__()
        self.paths = paths
        self.handles = {}
        self.visible_modules = set()
        self.closed_tabs = []
        self.active_id = None
        self._ready = False
        self._restoring_session = restore
        self._connected_screens = set()
        self.quick_workspace = None
        self.settings = QSettings(str(paths.config / 'plataforma.ini'), QSettings.Format.IniFormat)
        self.font_scale = normalize_font_scale(self.settings.value('font_scale', DEFAULT_FONT_SCALE))
        self.interface_style = normalize_style(self.settings.value('interface_style', 'aurora'))
        raw_profiles = self.read_json('appearance_profiles', {})
        self.appearance_profiles = {key: self.normalized_profile(key, value) for key, value in
                                    (raw_profiles.items() if isinstance(raw_profiles, dict) else []) if key in STYLES}
        initial = self.appearance_profiles.get(self.interface_style, style_defaults(self.interface_style))
        self.dark = self.settings.value('dark', initial['dark'], bool)
        saved_appearance = self.read_json('appearance', {})
        saved_appearance = saved_appearance if isinstance(saved_appearance, dict) else {}
        self.appearance = {key: valid_color(saved_appearance.get(key), default)
                           for key, default in initial['appearance'].items()}
        self._shutting_down = False
        self._module_states = self.read_json('views', {})
        if not isinstance(self._module_states, dict):
            self._module_states = {}
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self.save_session)
        self.setWindowTitle(f'Plataforma Administrativa — {__version__}')
        self.resize(1440, 900)
        self.setMinimumSize(860, 540)
        root = QWidget()
        root.setObjectName('shell')
        layout = QVBoxLayout(root)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        platform_header = QFrame()
        platform_header.setObjectName('platformHeader')
        top = QHBoxLayout(platform_header)
        top.setContentsMargins(16, 8, 16, 8)
        self.brand_icon = QLabel()
        self.brand_icon.setFixedSize(28, 28)
        top.addWidget(self.brand_icon)
        brand = QLabel('plataforma administrativa')
        brand.setObjectName('platformBrand')
        top.addWidget(brand)
        label = self.platform_subtitle = QLabel('Área de trabalho')
        label.setObjectName('muted')
        label.setToolTip('Todas as alterações desta versão ficam nas cópias deste projeto.')
        top.addWidget(label)
        top.addStretch()
        self.backup_btn = QPushButton('Backup dos bancos')
        self.backup_btn.clicked.connect(self.backup_databases)
        top.addWidget(self.backup_btn)
        self.style_badge = QLabel()
        self.style_badge.setObjectName('styleBadge')
        top.addWidget(self.style_badge)
        self.personalization_button = QPushButton('Personalização')
        self.personalization_button.setObjectName('personalizationButton')
        self.personalization_button.setToolTip('Estilo, cores e tamanho do texto de toda a plataforma')
        self.personalization_button.setAccessibleName('Personalização da plataforma')
        menu = QMenu(self.personalization_button)
        group = QActionGroup(menu)
        group.setExclusive(True)
        self.style_actions = {}
        for key, profile in STYLES.items():
            action = menu.addAction(profile['name'])
            action.setCheckable(True)
            action.setActionGroup(group)
            action.triggered.connect(lambda checked=False, style=key: self.set_interface_style(style))
            self.style_actions[key] = action
        menu.addSeparator()
        menu.addAction('Cores e aparência…', self.show_appearance)
        self.personalization_button.setMenu(menu)
        top.addWidget(self.personalization_button)
        layout.addWidget(platform_header)
        self.tabs = QTabWidget()
        self.tabs.setObjectName('workspaceTabs')
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setIconSize(QSize(19, 19))
        self.tabs.tabBar().setObjectName('workspaceTabBar')
        self.tabs.tabBar().setExpanding(False)
        self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_current_changed)
        self.tabs.tabBar().tabMoved.connect(self.keep_hub_first)
        self.hub = self.build_hub(hub_factory)
        self.tabs.addTab(self.hub, module_icon('home', self.dark), 'Início')
        self.tabs.tabBar().setTabButton(0, QTabBar.ButtonPosition.RightSide, None)
        if quick_workspace:
            from .quick_workspace import QuickStatus, QuickWorkspace
            platform_header.hide()
            self.tabs.tabBar().hide()
            self.quick_workspace = QuickWorkspace(self)
            layout.addWidget(self.quick_workspace)
        layout.addWidget(self.tabs, 1)
        if self.quick_workspace:
            self.quick_status = QuickStatus(self.statusBar())
            self.statusBar().hide()
            layout.addWidget(self.quick_status)
        self.setCentralWidget(root)
        self.statusBar().showMessage('Pronto · Dados isolados do projeto')
        for key, callback in (
            ('Ctrl+Tab', lambda: self.cycle_tab(1)),
            ('Ctrl+Shift+Tab', lambda: self.cycle_tab(-1)),
            ('Ctrl+W', lambda: self.close_tab(self.tabs.currentIndex())),
            ('Ctrl+Shift+T', self.reopen_tab),
            ('Ctrl+Home', lambda: self.tabs.setCurrentWidget(self.hub)),
        ):
            QShortcut(QKeySequence(key), self, activated=callback)
        self.apply_appearance()
        self.update_navigation_icons()
        self.refresh_hub()
        self.restore_placement(restore)
        self._ready = True
        if restore:
            keys = self.read_json('modules', [])
            keys = keys if isinstance(keys, list) else []
            self._restore_queue = list(dict.fromkeys(key for key in keys if isinstance(key, str) and key in SPECS))
            self._restore_active = self.settings.value('active_module', 'hub')
            search = self.settings.value('hub_search', '')
            self.module_search.setText(search[:512] if isinstance(search, str) else '')
            QTimer.singleShot(0, self.restore_next)
        self.module_search.textChanged.connect(self.schedule_save)

    def read_json(self, key, default):
        try:
            raw = self.settings.value(key, '')
            return json.loads(raw) if isinstance(raw, str) and len(raw) < 2_000_000 else default
        except (ValueError, TypeError):
            return default

    @staticmethod
    def normalized_profile(style, value):
        defaults = style_defaults(style)
        value = value if isinstance(value, dict) else {}
        appearance = value.get('appearance', {})
        appearance = appearance if isinstance(appearance, dict) else {}
        return {'dark': value['dark'] if isinstance(value.get('dark'), bool) else defaults['dark'],
                'appearance': {key: valid_color(appearance.get(key), fallback)
                               for key, fallback in defaults['appearance'].items()}}

    def schedule_save(self, *args):
        if self._ready and not self._restoring_session and not self._shutting_down:
            self._save_timer.start()

    def restore_placement(self, restore):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        if restore:
            geometry = self.settings.value('window_geometry')
            if geometry is not None:
                try:
                    self.restoreGeometry(geometry)
                except (TypeError, ValueError):
                    LOG.warning('Geometria salva inválida; usando tamanho inicial')
        self.fit_to_screen()
        if restore and self.settings.value('window_maximized', False, bool):
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def fit_to_screen(self, *args):
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry().adjusted(8, 30, -8, -8)
        self.setMinimumSize(min(860, available.width()), min(540, available.height()))
        if not self.isMaximized() and not self.isFullScreen():
            self.setGeometry(fit_rect(self.geometry(), available))
        self.update_navigation_icons()

    def showEvent(self, event):
        super().showEvent(event)
        handle = self.windowHandle()
        if handle and not getattr(self, '_screen_hooked', False):
            handle.screenChanged.connect(self.fit_to_screen)
            self._screen_hooked = True
        for screen in QApplication.screens():
            if screen.name() not in self._connected_screens:
                screen.availableGeometryChanged.connect(self.fit_to_screen)
                self._connected_screens.add(screen.name())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'platform_subtitle'):
            self.platform_subtitle.setVisible(self.width() >= 1050)
        if hasattr(self, '_save_timer'):
            self.schedule_save()

    def moveEvent(self, event):
        super().moveEvent(event)
        if hasattr(self, '_save_timer'):
            self.schedule_save()

    def update_navigation_icons(self):
        if not hasattr(self, 'tabs'):
            return
        self.brand_icon.setPixmap(self.windowIcon().pixmap(QSize(26, 26), self.devicePixelRatioF()))
        colors = QApplication.instance().theme_colors
        tab_color = colors['nav_text'] if 'chrome_accent' in colors else None
        self.tabs.setTabIcon(0, module_icon('home', self.dark, self.devicePixelRatioF(), color=tab_color))
        for key, handle in self.handles.items():
            index = self.tabs.indexOf(handle.window)
            if index >= 0:
                self.tabs.setTabIcon(index, module_icon(SPECS[key].icon, self.dark, self.devicePixelRatioF(), color=tab_color))
            handle.window._platform_layout.refresh_icons(self.dark)
        if self.quick_workspace:
            self.quick_workspace.model.tabs_changed.emit()

    def build_hub(self, factory):
        page = factory()
        page.module_requested.connect(self.open_module)
        page.shortcut_requested.connect(self.open_hub_shortcut)
        self.module_search = page.search
        if isinstance(page, ModuleHub):
            self.cards = page.cards
            self.counters = {key: card.counter for key, card in page.cards.items()}
        page.set_dark(self.dark)
        return page

    def filter_cards(self, text):
        self.module_search.setText(text)

    def open_first_visible(self):
        self.hub.open_first_visible()

    def open_hub_shortcut(self, key):
        handle = self.open_module(key)
        if handle is None:
            return
        window = handle.window
        frame = window._platform_layout
        if key == 'tarefas':
            if hasattr(window, 'open_today'):
                window.open_today()
            else:
                today = QDate.currentDate()
                window._reset_task_filters()
                window.calendar.setSelectedDate(today)
                window._on_calendar_date_clicked(today)
                frame.navigate('pending')
                window._load_tasks_for_selected_date()
        elif key == 'devolucoes':
            from .legado.devolucoes.constants import STATUS_AGUARDANDO_CREDITO
            if hasattr(window, 'open_credit_queue'):
                window.open_credit_queue()
            else:
                window.search_input.clear()
                window.clear_filters()
                frame.navigate(STATUS_AGUARDANDO_CREDITO)
        elif key == 'pbms':
            if hasattr(window, 'open_queue'):
                window.open_queue()
            else:
                frame.navigate('dashboard')
                window._dashboard.filter_edit.clear()
                window._dashboard.refresh_pending_items()
                window._dashboard.table.scrollToTop()
        self.schedule_save()

    def refresh_hub(self):
        queries = {
            'cmed': ('SELECT count(*) FROM pmc_products', 'medicamentos PMC'),
            'convenios': ('SELECT count(*) FROM parcelas p JOIN vendas v ON v.id=p.venda_id WHERE v.ativo=1 AND p.conferido=0', 'parcelas a conferir'),
            'devolucoes': ('SELECT count(*) FROM returns', 'devoluções cadastradas'),
            'tarefas': ('SELECT count(*) FROM tasks WHERE completed=0', 'tarefas pendentes'),
            'faturas': ('SELECT count(*) FROM faturas', 'emissões no histórico'),
            'uso_interno': ('SELECT count(*) FROM Produtos', 'produtos cadastrados'),
            'pbms': ('SELECT count(*) FROM pending_items WHERE status IN (?, ?)', 'pendências de reposição'),
            'precificador': ('SELECT count(*) FROM documents', 'XMLs no controle diário'),
        }
        from .legado.devolucoes.constants import STATUS_AGUARDANDO_CREDITO
        from .legado.pbms.app.models import STATUS_PENDING, STATUS_WAITING

        today = QDate.currentDate().toString(Qt.DateFormat.ISODate)
        queues = {
            'tarefas': ('SELECT count(*) FROM tasks WHERE completed=0 AND task_date=?', (today,)),
            'devolucoes': ('SELECT count(*) FROM returns WHERE status=?', (STATUS_AGUARDANDO_CREDITO,)),
        }
        for key, (query, suffix) in queries.items():
            try:
                with closing(sqlite3.connect(self.paths.db(key).as_uri() + '?mode=ro', uri=True)) as conn:
                    conn.execute('PRAGMA query_only=ON')
                    params = (STATUS_PENDING, STATUS_WAITING) if key == 'pbms' else ()
                    count = conn.execute(query, params).fetchone()[0]
                    if key in queues:
                        queue_query, queue_params = queues[key]
                        self.hub.set_queue_count(key, conn.execute(queue_query, queue_params).fetchone()[0])
                    elif key == 'pbms':
                        self.hub.set_queue_count(key, count)
                self.hub.set_summary(key, f'{count:,} {suffix}'.replace(',', '.'),
                                     'Resumo da cópia local atual. Atualizado ao retornar ao início.')
            except Exception:
                LOG.exception('Falha ao consultar resumo de %s', key)
                self.hub.set_summary(key, 'Resumo indisponível')
                if key in HUB_SHORTCUTS:
                    self.hub.set_queue_count(key, None)

    def open_module(self, key):
        first_open = key not in self.handles
        try:
            if first_open:
                self.statusBar().showMessage('Carregando ' + SPECS[key].title + '…')
                (self.quick_status if self.quick_workspace else self.statusBar()).repaint()
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                try:
                    if self.quick_workspace:
                        self.handles[key] = load_module(key, self.paths, quick=True)
                    else:
                        self.handles[key] = load_module(key, self.paths)
                finally:
                    QApplication.restoreOverrideCursor()
                self.handles[key].active(False)
                self.bind_view_state(key, self.handles[key].window)
                self.apply_module_appearance(self.handles[key].window)
                self.handles[key].window._platform_layout.refresh_icons(self.dark)
            handle = self.handles[key]
            if self.tabs.indexOf(handle.window) < 0:
                self.tabs.addTab(handle.window, module_icon(SPECS[key].icon, self.dark, self.devicePixelRatioF()), SPECS[key].title)
                self.update_draft_tab(key)
                self.visible_modules.add(key)
                if self.quick_workspace:
                    self.quick_workspace.model.tabs_changed.emit()
            self.tabs.setCurrentWidget(handle.window)
            handle.window.show()
            if first_open:
                restore_module_safely(key, handle.window, self._module_states.get(key))
            self.save_session()
            self.statusBar().showMessage(SPECS[key].title + ' · Cópia local independente')
            return handle
        except Exception as exc:
            LOG.exception('Falha ao abrir %s', key)
            self.statusBar().showMessage(f'{SPECS[key].title} indisponível. Selecione o módulo para tentar novamente.')
            self.feedback('critical', 'Módulo indisponível', f'{SPECS[key].title}: {exc}\n\nConsulte o log da plataforma.')
            return None

    def bind_view_state(self, key, window):
        if hasattr(window, 'presentation_changed'):
            window.presentation_changed.connect(self.schedule_save)
            if hasattr(window, 'draft_changed'):
                window.draft_changed.connect(lambda: self.update_draft_tab(key))
            return
        window._platform_layout.navigation_changed.connect(self.schedule_save)
        if key == 'precificador':
            window.history_calendar.selectionChanged.connect(self.schedule_save)
            window.ncm_management_tabs.currentChanged.connect(self.schedule_save)
        for name in FILTERS[key]:
            widget = resolve(window, name)
            if isinstance(widget, QLineEdit):
                widget.textChanged.connect(self.schedule_save)
            elif isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self.schedule_save)
            elif hasattr(widget, 'dateChanged'):
                widget.dateChanged.connect(self.schedule_save)
        for table in window._platform_layout.findChildren(QTableView):
            table.horizontalHeader().sectionResized.connect(self.schedule_save)
            table.horizontalHeader().sortIndicatorChanged.connect(self.schedule_save)
            table.verticalScrollBar().valueChanged.connect(self.schedule_save)
        if key in DRAFT_FIELDS:
            for name in DRAFT_FIELDS[key][1]:
                getattr(window, name).textChanged.connect(lambda _text, k=key: self.update_draft_tab(k))
        if key == 'precificador':
            window.draft_changed.connect(lambda: self.update_draft_tab(key))

    def draft_name(self, key, window):
        if hasattr(window, 'draft_name'):
            return window.draft_name()
        if key in DRAFT_FIELDS:
            label, fields = DRAFT_FIELDS[key]
            return label if any(getattr(window, name).text().strip() for name in fields) else ''
        if key == 'precificador' and window.has_settings_draft():
            return 'Parâmetros do Precificador'
        return ''

    def update_draft_tab(self, key):
        window = self.handles[key].window
        index = self.tabs.indexOf(window)
        if index < 0:
            return
        title = SPECS[key].title
        draft = self.draft_name(key, window)
        description = f'{title} · {draft} em edição' if draft else title
        if self.tabs.tabToolTip(index) != description:
            self.tabs.setTabText(index, f'• {title}' if draft else title)
            self.tabs.setTabToolTip(index, description)
            self.tabs.tabBar().setAccessibleTabName(index, description)
            if self.quick_workspace:
                self.quick_workspace.model.tabs_changed.emit()

    def busy(self):
        # Alguns importadores legados guardam QThread em um atributo sem parent.
        # Incluir esses trabalhadores, alem dos filhos QObject das paginas.
        threads = [thread for h in self.handles.values() for thread in h.window.findChildren(QThread)]
        for widget in QApplication.allWidgets():
            threads.extend(value for value in vars(widget).values() if isinstance(value, QThread))
        return any(thread.isRunning() for thread in threads)

    def close_tab(self, index):
        widget = self.tabs.widget(index)
        if widget is None or widget is self.hub:
            return
        if self.busy():
            self.feedback('information', 'Operação em andamento', 'Aguarde o término da operação para fechar a aba.')
            return
        key = next(k for k, h in self.handles.items() if h.window is widget)
        self.handles[key].active(False)
        if key == 'cmed':
            widget.clear_search()
        self.tabs.removeTab(index)
        widget.hide()
        self.visible_modules.discard(key)
        self.closed_tabs.append(key)
        if self.quick_workspace:
            self.quick_workspace.model.tabs_changed.emit()
        self.save_session()

    def reopen_tab(self):
        while self.closed_tabs:
            key = self.closed_tabs.pop()
            if key not in self.visible_modules:
                self.open_module(key)
                return

    def on_current_changed(self, index):
        widget = self.tabs.widget(index)
        for key, handle in self.handles.items():
            handle.active(handle.window is widget)
        if widget is self.hub:
            self.refresh_hub()
        self.active_id = next((key for key, h in self.handles.items() if h.window is widget), None)
        name = SPECS[self.active_id].title if self.active_id else 'Início'
        self.setWindowTitle(f'{name} — Plataforma Administrativa {__version__}')
        self.statusBar().showMessage(name + ' · Dados isolados do projeto')
        self.update_navigation_icons()
        self.schedule_save()

    def keep_hub_first(self, source, destination):
        index = self.tabs.indexOf(self.hub)
        if index != 0:
            self.tabs.tabBar().moveTab(index, 0)
        if self.quick_workspace:
            self.quick_workspace.model.tabs_changed.emit()
        self.save_session()

    def cycle_tab(self, direction):
        self.tabs.setCurrentIndex((self.tabs.currentIndex() + direction) % self.tabs.count())

    def save_session(self):
        if not self._ready or self._restoring_session:
            return
        self._save_timer.stop()
        keys = [key for index in range(self.tabs.count()) for key, h in self.handles.items() if self.tabs.widget(index) is h.window]
        for key, handle in self.handles.items():
            self._module_states[key] = capture_module(key, handle.window)
        self.settings.setValue('modules', json.dumps(keys))
        self.settings.setValue('dark', self.dark)
        self.settings.setValue('appearance', json.dumps(self.appearance))
        self.settings.setValue('font_scale', self.font_scale)
        self.appearance_profiles[self.interface_style] = {'dark': self.dark, 'appearance': self.appearance.copy()}
        self.settings.setValue('interface_style', self.interface_style)
        self.settings.setValue('appearance_profiles', json.dumps(self.appearance_profiles))
        self.settings.setValue('views', json.dumps(self._module_states, ensure_ascii=False))
        self.settings.setValue('active_module', self.active_id or 'hub')
        self.settings.setValue('hub_search', self.module_search.text())
        if not self.isMinimized():
            self.settings.setValue('window_geometry', self.saveGeometry())
            self.settings.setValue('window_maximized', self.isMaximized())
        self.settings.sync()

    def restore_next(self):
        if getattr(self, '_restore_queue', []):
            self.open_module(self._restore_queue.pop(0))
            QTimer.singleShot(0, self.restore_next)
        else:
            desired = self.handles.get(getattr(self, '_restore_active', 'hub'))
            self.tabs.setCurrentWidget(desired.window if desired else self.hub)
            self._restoring_session = False
            self.save_session()

    def toggle_theme(self):
        self.dark = not self.dark
        self.apply_appearance()
        self.save_session()

    def show_appearance(self):
        if self.quick_workspace:
            from .quick_appearance import QuickAppearance
            QuickAppearance(self).exec()
            return
        dialog = AppearanceDialog(self.dark, self.appearance, self,
                                  self.interface_style, self.appearance_profiles,
                                  font_scale=self.font_scale)
        if dialog.exec() == dialog.DialogCode.Accepted:
            self.save_appearance(dialog.interface_style, dialog.mode.currentIndex() == 0,
                                 dialog.font_scale.value(), dialog.preferences, dialog.profiles)

    def save_appearance(self, style, dark, scale, preferences, profiles):
        self.dark = dark
        self.font_scale = normalize_font_scale(scale)
        self.appearance = preferences
        self.interface_style = style
        self.appearance_profiles = {key: self.normalized_profile(key, value)
                                    for key, value in profiles.items() if key in STYLES}
        self.apply_appearance()
        self.save_session()

    def set_interface_style(self, style):
        if style not in STYLES:
            raise ValueError('Estilo de interface desconhecido')
        if style == self.interface_style:
            return
        self.appearance_profiles[self.interface_style] = {'dark': self.dark, 'appearance': self.appearance.copy()}
        state = self.normalized_profile(style, self.appearance_profiles.get(style))
        self.interface_style = style
        self.dark, self.appearance = state['dark'], state['appearance']
        self.apply_appearance()
        self.save_session()

    def apply_appearance(self):
        app = QApplication.instance()
        background = self.appearance['dark_background' if self.dark else 'light_background']
        app.setStyleSheet(stylesheet(self.dark, background, self.appearance['accent'], self.interface_style,
                                     font_scale=self.font_scale))
        self.hub.set_interface_style(self.interface_style)
        self.hub.set_dark(self.dark)
        if self.quick_workspace:
            self.quick_workspace.apply_theme()
            self.quick_status.apply_theme(self.interface_style)
        self.style_badge.setText(STYLES[self.interface_style]['name'])
        for key, action in self.style_actions.items():
            action.setChecked(key == self.interface_style)
        for handle in self.handles.values():
            self.apply_module_appearance(handle.window)
        self.update_navigation_icons()

    def apply_module_appearance(self, window):
        from .task_appearance import apply_task_appearance
        colors = QApplication.instance().theme_colors
        if hasattr(window, 'apply_quick_theme'):
            window.apply_quick_theme(self.interface_style)
        if self.quick_workspace and hasattr(window._platform_layout, 'use_quick_navigation'):
            window._platform_layout.use_quick_navigation(self.interface_style)
        if hasattr(window, 'apply_platform_theme'):
            window.apply_platform_theme(colors)
        if hasattr(window, 'task_view_tabs'):
            apply_task_appearance(window, colors)
        if hasattr(window, '_platform_invoice'):
            window._platform_invoice.apply_interface_style(self.interface_style)

    def feedback(self, kind, title, message):
        if self.quick_workspace:
            from .quick_workspace import workspace_message
            return workspace_message(self, title, message, kind == 'question')
        if kind == 'question':
            return QMessageBox.question(self, title, message, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                        QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes
        getattr(QMessageBox, kind)(self, title, message)
        return True

    def backup_databases(self):
        if self.busy():
            self.feedback('information', 'Operação em andamento', 'Aguarde o término da operação antes do backup.')
            return
        try:
            folder = create_backup(self.paths)
            self.statusBar().showMessage('Backup dos bancos e regras validado: ' + folder.name)
            self.feedback('information', 'Backup concluído', 'Os bancos foram copiados e validados, incluindo as regras e parâmetros do Precificador.\n\nDocumentos e demais preferências permanecem na pasta do projeto.')
        except Exception as exc:
            LOG.exception('Falha no backup')
            self.feedback('critical', 'Backup não concluído', str(exc))

    def shutdown(self):
        self._restoring_session = False
        self.save_session()
        self._shutting_down = True
        for handle in self.handles.values():
            handle.shutdown()

    def closeEvent(self, event):
        if self.busy():
            self.feedback('information', 'Operação em andamento', 'Aguarde o término da operação antes de sair.')
            event.ignore()
            return
        if self.handles and not self._shutting_down:
            drafts = [self.draft_name(key, handle.window) for key, handle in self.handles.items()]
            drafts = [draft for draft in drafts if draft]
            message = 'Encerrar os módulos abertos?'
            if drafts:
                message += '\n\nFormulários em edição:\n' + '\n'.join('• ' + draft for draft in drafts)
            if not self.feedback('question', 'Encerrar plataforma', message):
                event.ignore()
                return
        if not self._shutting_down:
            self.shutdown()
        event.accept()
