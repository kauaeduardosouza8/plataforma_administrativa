from __future__ import annotations

import sqlite3
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QRect, QSettings, QSize, QTimer, Qt
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QKeySequence,
    QResizeEvent,
    QScreen,
    QShowEvent,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTableView,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from plataforma_admin.interface_feedback import ViewNotice
from plataforma_admin.responsive import FlowLayout

from .constants import (
    STATUS_AGUARDANDO_COLETA,
    STATUS_AGUARDANDO_CREDITO,
    STATUS_FINALIZADA,
    STATUS_LABELS,
)
from .data_control_page import DataControlPage
from .database import Database, ReturnFilters
from .dialogs import (
    DetailsDialog,
    ReturnFiltersDialog,
    ReturnFormDialog,
    TransitionDialog,
)
from .formatting import format_currency, format_date
from .nfe_xml import NfeImportError, read_return_nfe
from .registry_pages import (
    AppearancePage,
    CreditMethodsPage,
    ReasonsPage,
    SuppliersPage,
)
from .theme import (
    DEFAULT_ACCENT,
    DEFAULT_FONT_SIZE,
    DEFAULT_LIST_FONT_SIZE,
    DEFAULT_THEME,
    PALETTES,
    build_stylesheet,
    contrast_text_color,
    normalize_accent,
    normalize_font_size,
    normalize_list_font_size,
)
from .ui_icons import make_navigation_icon
from .window_placement import (
    NormalizedWindowRect,
    WindowRect,
    fit_window_rect,
    normalize_window_rect,
    restore_window_rect,
)


STATUS_SUBTITLES = {
    STATUS_AGUARDANDO_COLETA: "Devoluções cadastradas que ainda permanecem no estabelecimento.",
    STATUS_AGUARDANDO_CREDITO: "Produtos já coletados, aguardando o crédito do fornecedor.",
    STATUS_FINALIZADA: "Créditos recebidos e processos concluídos.",
}

SORT_ROLE = int(Qt.UserRole) + 1


class MainWindow(QMainWindow):
    ALIGNMENT_KEYS = ("left", "center", "right")
    TABLE_COLUMNS = (
        "Cadastro",
        "Produtos",
        "Itens",
        "Valor",
        "Fornecedor",
        "Motivo",
        "Protocolo",
        "NF origem",
        "NF devolução",
    )
    TABLE_BASE_WIDTHS = (76, 128, 64, 76, 88, 76, 74, 68, 78)
    TABLE_EXTRA_WEIGHTS = (0.3, 3.2, 0.5, 0.6, 1.8, 1.4, 1.2, 0.9, 1.0)

    def __init__(self, database: Database, settings: QSettings | None = None):
        super().__init__()
        self.database = database
        self.settings = settings or QSettings("Plataforma Administrativa", "Controle de Devoluções")
        self.current_theme = str(
            self.settings.value("appearance/theme", DEFAULT_THEME)
        )
        if self.current_theme not in ("dark", "light"):
            self.current_theme = DEFAULT_THEME
        self.current_accent = normalize_accent(
            self.settings.value("appearance/accent", DEFAULT_ACCENT)
        )
        self.current_font_size = normalize_font_size(
            self.settings.value("appearance/font_size", DEFAULT_FONT_SIZE)
        )
        self.current_list_font_size = normalize_list_font_size(
            self.settings.value(
                "appearance/list_font_size", DEFAULT_LIST_FONT_SIZE
            )
        )
        self._return_column_alignments = self._read_return_column_alignments()
        self.return_filters = self._read_return_filters()
        self.current_status = STATUS_AGUARDANDO_COLETA
        self._numbered_stages = False
        self._screen_signal_connected = False
        self._restore_maximized = False
        self._compact_layout: bool | None = None
        self._saved_return_column_widths = self._read_return_column_widths()
        self._return_columns_manual = bool(self._saved_return_column_widths)
        self._resizing_return_columns = True
        self.setWindowTitle("Controle de Devoluções")
        self.setMinimumSize(900, 560)
        self.resize(1420, 820)

        root = QWidget()
        root.setObjectName("AppRoot")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        self.top_navigation = self._build_top_navigation()
        layout.addWidget(self.top_navigation)
        self.pages = QStackedWidget()
        self.returns_page = self._build_content()
        self.suppliers_page = SuppliersPage(database, self.settings)
        self.reasons_page = ReasonsPage(database, self.settings)
        self.credit_methods_page = CreditMethodsPage(database, self.settings)
        self.data_control_page = DataControlPage(database)
        self.appearance_page = AppearancePage(
            self.current_theme,
            self.current_accent,
            self.current_font_size,
            self.current_list_font_size,
        )
        self.pages.addWidget(self.returns_page)
        self.pages.addWidget(self.suppliers_page)
        self.pages.addWidget(self.reasons_page)
        self.pages.addWidget(self.credit_methods_page)
        self.pages.addWidget(self.data_control_page)
        self.pages.addWidget(self.appearance_page)
        self.suppliers_page.changed.connect(self._registry_changed)
        self.reasons_page.changed.connect(self._registry_changed)
        self.credit_methods_page.changed.connect(self._registry_changed)
        self.data_control_page.open_return.connect(self.focus_return)
        self.data_control_page.data_changed.connect(self._data_restored)
        self.appearance_page.appearance_changed.connect(self.apply_appearance)
        layout.addWidget(self.pages, 1)
        self._update_navigation_icons()
        self._apply_text_density()
        self._install_shortcuts()
        self.refresh_all()
        self.restore_window_placement()
        self._update_responsive_layout()

    def _build_top_navigation(self) -> QFrame:
        navigation = QFrame()
        navigation.setObjectName("TopNavigation")
        layout = QHBoxLayout(navigation)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(4)
        self.nav_buttons: dict[str, QPushButton] = {}
        self.badges: dict[str, QLabel] = {}
        nav_names = {
            STATUS_AGUARDANDO_COLETA: "Aguardando coleta",
            STATUS_AGUARDANDO_CREDITO: "Aguardando crédito",
            STATUS_FINALIZADA: "Finalizadas",
        }
        shortcuts = ("Ctrl+1", "Ctrl+2", "Ctrl+3")
        for (status, label), shortcut in zip(nav_names.items(), shortcuts):
            item = QWidget()
            item_layout = QHBoxLayout(item)
            item_layout.setContentsMargins(0, 0, 0, 0)
            item_layout.setSpacing(4)
            button = QPushButton()
            button.setObjectName("TopNavButton")
            button.setText(label)
            button.setCheckable(True)
            button.setToolTip(f"{label} ({shortcut})")
            button.clicked.connect(partial(self.switch_status, status))
            badge = QLabel("0")
            badge.setObjectName("TopBadge")
            badge.setAlignment(Qt.AlignCenter)
            item_layout.addWidget(button)
            item_layout.addWidget(badge)
            layout.addWidget(item)
            self.nav_buttons[status] = button
            self.badges[status] = badge
        layout.addStretch(1)
        divider = QFrame()
        divider.setObjectName("VerticalDivider")
        layout.addWidget(divider)

        self.section_buttons: dict[str, QToolButton] = {}
        for key, label, shortcut in (
            ("suppliers", "Fornecedores", "Ctrl+4"),
            ("reasons", "Motivos", "Ctrl+5"),
            ("appearance", "Aparência e tamanho do texto", "Ctrl+6"),
            ("credit_methods", "Formas de recebimento", "Ctrl+7"),
            ("data_control", "Controle de dados", "Ctrl+8"),
        ):
            button = QToolButton()
            button.setObjectName("IconNavButton")
            button.setCheckable(True)
            button.setToolTip(f"{label} ({shortcut})")
            button.setAccessibleName(label)
            button.setIconSize(QSize(22, 22))
            button.clicked.connect(partial(self.show_section, key))
            self.section_buttons[key] = button
            layout.addWidget(button)
        return navigation

    def _update_navigation_icons(self) -> None:
        normal_color = PALETTES[self.current_theme]["text"]
        checked_color = contrast_text_color(self.current_accent)
        for key, button in self.section_buttons.items():
            button.setIcon(
                make_navigation_icon(key, normal_color, checked_color, size=22)
            )

    def _build_content(self) -> QWidget:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(6)

        header = QGridLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setHorizontalSpacing(10)
        header.setVerticalSpacing(1)
        self.title_label = QLabel()
        self.title_label.setObjectName("Title")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("Subtitle")
        self.summary_label = QLabel()
        self.summary_label.setObjectName("SummaryText")

        header_actions = QWidget()
        action_layout = QHBoxLayout(header_actions)
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(8)
        import_button = QPushButton("Importar XML")
        import_button.setMinimumWidth(135)
        import_button.setToolTip("Importar uma NF-e de devolução (Ctrl+I)")
        import_button.clicked.connect(self.import_return_xml)
        action_layout.addWidget(import_button)
        new_button = QPushButton("+  Nova devolução")
        new_button.setObjectName("PrimaryButton")
        new_button.setMinimumWidth(165)
        new_button.clicked.connect(self.create_return)
        action_layout.addWidget(new_button)

        header.addWidget(self.title_label, 0, 0)
        header.addWidget(header_actions, 0, 1, Qt.AlignRight)
        header.addWidget(self.subtitle_label, 1, 0)
        header.addWidget(self.summary_label, 1, 1, Qt.AlignRight)
        header.setColumnStretch(0, 1)
        layout.addLayout(header)

        card = QFrame()
        card.setObjectName("ContentCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(15, 9, 15, 9)
        card_layout.setSpacing(8)

        self.toolbar_grid = QGridLayout()
        self.toolbar_grid.setContentsMargins(0, 0, 0, 0)
        self.toolbar_grid.setHorizontalSpacing(10)
        self.toolbar_grid.setVerticalSpacing(8)
        self.table_title = QLabel("Devoluções desta listagem")
        self.table_title.setObjectName("ListTitle")
        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText(
            "Buscar produto, fornecedor, motivo, protocolo, nota, chave ou recebimento"
        )
        self.search_input.setMinimumWidth(220)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(250)
        self.search_timer.timeout.connect(self.refresh_table)
        self.search_input.textChanged.connect(lambda: self.search_timer.start())
        self.filter_button = QPushButton()
        self.filter_button.setToolTip(
            "Filtrar por período, fornecedor, motivo, forma, valor ou dados incompletos"
        )
        self.filter_button.clicked.connect(self.show_filters)
        self.search_bar = QWidget()
        search_layout = QHBoxLayout(self.search_bar)
        search_layout.setContentsMargins(0, 0, 0, 0)
        search_layout.setSpacing(6)
        search_layout.addWidget(self.search_input, 1)
        search_layout.addWidget(self.filter_button)
        self.action_bar = QWidget()
        action_layout = QHBoxLayout(self.action_bar)
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(10)
        self.advance_button = QPushButton()
        self.advance_button.setProperty("primary", True)
        self.advance_button.clicked.connect(self.advance_selected)
        action_layout.addWidget(self.advance_button)
        self.details_button = QPushButton("Detalhes")
        self.details_button.setToolTip("Ver detalhes da devolução selecionada")
        self.details_button.clicked.connect(self.show_selected_details)
        action_layout.addWidget(self.details_button)
        self.more_actions = QPushButton("Mais ações")
        menu = QMenu(self.more_actions)
        menu.addAction("Editar", self.edit_selected)
        self.restore_menu_action = menu.addAction("Retornar etapa", self.restore_selected)
        menu.addSeparator()
        menu.addAction("Excluir devolução", self.delete_selected)
        self.more_actions.setMenu(menu)
        action_layout.addWidget(self.more_actions)
        self.toolbar_grid.addWidget(self.table_title, 0, 0)
        self.toolbar_grid.addWidget(self.search_bar, 0, 1)
        self.toolbar_grid.addWidget(self.action_bar, 0, 2)
        self.toolbar_grid.setColumnStretch(0, 1)
        card_layout.addLayout(self.toolbar_grid)
        self.filter_chips = QWidget()
        self.filter_chip_layout = FlowLayout(self.filter_chips)
        card_layout.addWidget(self.filter_chips)
        self._update_filter_button()

        self.model = QStandardItemModel(0, len(self.TABLE_COLUMNS), self)
        self.model.setHorizontalHeaderLabels(self.TABLE_COLUMNS)
        self.model.setSortRole(SORT_ROLE)
        for column in range(len(self.TABLE_COLUMNS)):
            self.model.setHeaderData(
                column,
                Qt.Horizontal,
                self._column_alignment_flag(
                    self._return_column_alignments[column]
                ),
                Qt.TextAlignmentRole,
            )
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.selectionModel().selectionChanged.connect(self._update_selection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(39)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(32)
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setDefaultAlignment(Qt.AlignCenter)
        header.setToolTip(
            "Clique no título para ordenar em ordem crescente ou decrescente. "
            "Arraste as divisórias para ajustar as colunas. "
            "Clique duas vezes para ajustar ao conteúdo ou use o botão direito "
            "para alinhar os textos."
        )
        header.setContextMenuPolicy(Qt.CustomContextMenu)
        header.customContextMenuRequested.connect(self._show_return_header_menu)
        header.sectionResized.connect(self._on_return_column_resized)
        header.sectionHandleDoubleClicked.connect(
            self._resize_return_column_to_contents
        )
        header.setSortIndicator(0, Qt.DescendingOrder)
        self.table.setSortingEnabled(True)
        self.column_width_save_timer = QTimer(self)
        self.column_width_save_timer.setSingleShot(True)
        self.column_width_save_timer.setInterval(250)
        self.column_width_save_timer.timeout.connect(
            self._save_return_column_widths
        )
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.doubleClicked.connect(self.show_selected_details)
        card_layout.addWidget(self.table, 1)
        self.empty_returns = ViewNotice()
        card_layout.addWidget(self.empty_returns, 1, Qt.AlignTop)

        self.table_footer_row = QHBoxLayout()
        self.table_footer = QLabel()
        self.table_footer.setObjectName("MutedText")
        self.table_footer_row.addWidget(self.table_footer, 1)
        card_layout.addLayout(self.table_footer_row)
        layout.addWidget(card, 1)
        QTimer.singleShot(0, self._initialize_return_column_widths)
        return content

    @staticmethod
    def _window_rect(rect: QRect) -> WindowRect:
        return WindowRect(rect.x(), rect.y(), rect.width(), rect.height())

    @staticmethod
    def _qt_rect(rect: WindowRect) -> QRect:
        return QRect(rect.x, rect.y, rect.width, rect.height)

    def _screen_from_saved_name(self, screen_name: str) -> QScreen:
        for screen in QApplication.screens():
            if screen.name() == screen_name:
                return screen
        return QApplication.primaryScreen()

    def _default_window_rect(self, screen: QScreen) -> WindowRect:
        available = self._window_rect(screen.availableGeometry())
        width = min(1420, round(available.width * 0.92))
        height = min(820, round(available.height * 0.90))
        candidate = WindowRect(
            x=available.x + ((available.width - width) // 2),
            y=available.y + ((available.height - height) // 2),
            width=width,
            height=height,
        )
        return fit_window_rect(
            candidate,
            available,
            minimum_width=self.minimumWidth(),
            minimum_height=self.minimumHeight(),
        )

    def restore_window_placement(self) -> None:
        screen_name = str(self.settings.value("window/screenName", ""))
        target_screen = self._screen_from_saved_name(screen_name)
        available = self._window_rect(target_screen.availableGeometry())
        normalized = NormalizedWindowRect.parse(
            self.settings.value("window/normalizedGeometry", "")
        )
        if normalized is None:
            restored = self._default_window_rect(target_screen)
        else:
            restored = restore_window_rect(
                normalized,
                available,
                minimum_width=self.minimumWidth(),
                minimum_height=self.minimumHeight(),
            )
        self.setGeometry(self._qt_rect(restored))
        self._restore_maximized = self.settings.value(
            "window/maximized", False, type=bool
        )

    def save_window_placement(self) -> None:
        geometry = self.normalGeometry() if self.isMaximized() else self.geometry()
        screen = QApplication.screenAt(geometry.center()) or self.screen()
        if screen is None:
            screen = QApplication.primaryScreen()
        normalized = normalize_window_rect(
            self._window_rect(geometry),
            self._window_rect(screen.availableGeometry()),
        )
        self.settings.setValue("window/screenName", screen.name())
        self.settings.setValue("window/normalizedGeometry", normalized.serialize())
        self.settings.setValue("window/maximized", self.isMaximized())
        self.settings.sync()

    def _fit_current_window_to_screen(self, screen: QScreen) -> None:
        if self.isMaximized() or self.isFullScreen():
            return
        fitted = fit_window_rect(
            self._window_rect(self.geometry()),
            self._window_rect(screen.availableGeometry()),
            minimum_width=self.minimumWidth(),
            minimum_height=self.minimumHeight(),
        )
        if fitted != self._window_rect(self.geometry()):
            self.setGeometry(self._qt_rect(fitted))

    def _handle_screen_changed(self, screen: QScreen) -> None:
        QTimer.singleShot(0, lambda target=screen: self._fit_current_window_to_screen(target))

    def _update_responsive_layout(self) -> None:
        if not hasattr(self, "toolbar_grid"):
            return
        compact_breakpoint = 1080 + max(
            0, self.current_font_size - DEFAULT_FONT_SIZE
        ) * 45
        compact = self.width() < compact_breakpoint
        if self._compact_layout == compact:
            return
        self._compact_layout = compact
        for widget in (self.table_title, self.search_bar, self.action_bar):
            self.toolbar_grid.removeWidget(widget)
        if compact:
            self.search_input.setMinimumWidth(190)
            self.toolbar_grid.addWidget(self.table_title, 0, 0)
            self.toolbar_grid.addWidget(self.search_bar, 0, 1)
            self.toolbar_grid.addWidget(
                self.action_bar, 1, 0, 1, 2, Qt.AlignRight
            )
            self.toolbar_grid.setColumnStretch(0, 1)
            self.toolbar_grid.setColumnStretch(1, 1)
            self.toolbar_grid.setColumnStretch(2, 0)
        else:
            self.search_input.setMinimumWidth(260)
            self.toolbar_grid.addWidget(self.table_title, 0, 0)
            self.toolbar_grid.addWidget(self.search_bar, 0, 1)
            self.toolbar_grid.addWidget(self.action_bar, 0, 2)
            self.toolbar_grid.setColumnStretch(0, 1)
            self.toolbar_grid.setColumnStretch(1, 0)
            self.toolbar_grid.setColumnStretch(2, 0)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._screen_signal_connected and self.windowHandle() is not None:
            self.windowHandle().screenChanged.connect(self._handle_screen_changed)
            self._screen_signal_connected = True
        if self._restore_maximized:
            self._restore_maximized = False
            QTimer.singleShot(0, self.showMaximized)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_responsive_layout()
        QTimer.singleShot(0, self._fit_return_table_columns)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._return_columns_manual and hasattr(self, "table"):
            self._save_return_column_widths()
        self.suppliers_page._save_column_widths()
        self.reasons_page._save_column_widths()
        self.credit_methods_page._save_column_widths()
        self.save_window_placement()
        super().closeEvent(event)

    def _install_shortcuts(self) -> None:
        shortcuts = (
            ("Ctrl+N", self.create_return),
            ("Ctrl+I", self.import_return_xml),
            ("Ctrl+1", partial(self.switch_status, STATUS_AGUARDANDO_COLETA)),
            ("Ctrl+2", partial(self.switch_status, STATUS_AGUARDANDO_CREDITO)),
            ("Ctrl+3", partial(self.switch_status, STATUS_FINALIZADA)),
            ("Ctrl+4", partial(self.show_section, "suppliers")),
            ("Ctrl+5", partial(self.show_section, "reasons")),
            ("Ctrl+6", partial(self.show_section, "appearance")),
            ("Ctrl+7", partial(self.show_section, "credit_methods")),
            ("Ctrl+8", partial(self.show_section, "data_control")),
            ("Ctrl+F", self.focus_search),
            ("Return", self.show_selected_details),
        )
        for sequence, handler in shortcuts:
            action = QAction(self)
            action.setShortcut(QKeySequence(sequence))
            action.triggered.connect(handler)
            self.addAction(action)
        self.delete_action = QAction("Excluir devolução", self.table)
        self.delete_action.setShortcut(QKeySequence("Delete"))
        self.delete_action.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.delete_action.triggered.connect(self.delete_selected)
        self.table.addAction(self.delete_action)

    def focus_search(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    @staticmethod
    def _optional_setting_int(settings: QSettings, key: str) -> int | None:
        value = str(settings.value(key, "") or "").strip()
        try:
            return int(value) if value else None
        except ValueError:
            return None

    def _read_return_filters(self) -> ReturnFilters:
        return ReturnFilters(
            registered_from=str(
                self.settings.value("filters/registered_from", "") or ""
            ),
            registered_to=str(
                self.settings.value("filters/registered_to", "") or ""
            ),
            supplier_id=self._optional_setting_int(
                self.settings, "filters/supplier_id"
            ),
            reason_id=self._optional_setting_int(
                self.settings, "filters/reason_id"
            ),
            credit_method_id=self._optional_setting_int(
                self.settings, "filters/credit_method_id"
            ),
            minimum_amount_cents=self._optional_setting_int(
                self.settings, "filters/minimum_amount_cents"
            ),
            maximum_amount_cents=self._optional_setting_int(
                self.settings, "filters/maximum_amount_cents"
            ),
            incomplete_only=self.settings.value(
                "filters/incomplete_only", False, type=bool
            ),
        )

    def _save_return_filters(self) -> None:
        values = {
            "registered_from": self.return_filters.registered_from,
            "registered_to": self.return_filters.registered_to,
            "supplier_id": self.return_filters.supplier_id,
            "reason_id": self.return_filters.reason_id,
            "credit_method_id": self.return_filters.credit_method_id,
            "minimum_amount_cents": self.return_filters.minimum_amount_cents,
            "maximum_amount_cents": self.return_filters.maximum_amount_cents,
            "incomplete_only": self.return_filters.incomplete_only,
        }
        for key, value in values.items():
            setting_key = f"filters/{key}"
            if value is None or value == "" or value is False:
                self.settings.remove(setting_key)
            else:
                self.settings.setValue(setting_key, value)
        self.settings.sync()

    def _update_filter_button(self) -> None:
        count = self.return_filters.active_count()
        self.filter_button.setText(f"Filtros ({count})" if count else "Filtros")
        self.filter_button.setProperty("filtersActive", count > 0)
        self.filter_button.style().unpolish(self.filter_button)
        self.filter_button.style().polish(self.filter_button)
        self._update_filter_chips()

    def _update_filter_chips(self) -> None:
        while self.filter_chip_layout.count():
            widget = self.filter_chip_layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        filters = self.return_filters
        chips = []
        for field, caption in (("registered_from", "Cadastro desde"), ("registered_to", "Cadastro até")):
            date = getattr(filters, field)
            if date:
                chips.append((f"{caption}: {format_date(date)}", (field,)))
        for field, caption, lookup, column in (
            ("supplier_id", "Fornecedor", self.database.get_supplier, "legal_name"),
            ("reason_id", "Motivo", self.database.get_return_reason, "name"),
            ("credit_method_id", "Recebimento", self.database.get_credit_method, "name"),
        ):
            identifier = getattr(filters, field)
            if identifier is not None:
                record = lookup(identifier)
                chips.append((f"{caption}: {record[column] if record else identifier}", (field,)))
        for field, caption in (("minimum_amount_cents", "Mínimo"), ("maximum_amount_cents", "Máximo")):
            amount = getattr(filters, field)
            if amount is not None:
                chips.append((f"{caption}: {format_currency(amount)}", (field,)))
        if filters.incomplete_only:
            chips.append(("Dados incompletos", ("incomplete_only",)))
        for label, fields in chips:
            short_label = label if len(label) <= 42 else label[:39] + "…"
            chip = QPushButton(short_label + "  ×")
            chip.setObjectName("filterChip")
            chip.setAccessibleName(f"Remover filtro: {label}")
            chip.setToolTip(chip.accessibleName())
            chip.clicked.connect(partial(self._remove_filter_chip, fields))
            self.filter_chip_layout.addWidget(chip)
        self.filter_chips.setVisible(bool(chips))
        self.filter_chip_layout.invalidate()
        self.filter_chips.updateGeometry()

    def _remove_filter_chip(self, fields) -> None:
        defaults = ReturnFilters()
        self.return_filters = replace(
            self.return_filters, **{name: getattr(defaults, name) for name in fields}
        )
        self._save_return_filters()
        self._update_filter_button()
        self.refresh_table()

    def show_filters(self) -> None:
        dialog = ReturnFiltersDialog(self.database, self.return_filters, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.return_filters = dialog.values()
        self._save_return_filters()
        self._update_filter_button()
        self.refresh_table()

    def clear_filters(self) -> None:
        self.return_filters = ReturnFilters()
        self._save_return_filters()
        self._update_filter_button()

    def switch_status(self, status: str) -> None:
        self.current_status = status
        self.pages.setCurrentWidget(self.returns_page)
        for button in self.section_buttons.values():
            button.setChecked(False)
        self.refresh_all()

    def show_section(self, section: str) -> None:
        pages = {
            "suppliers": self.suppliers_page,
            "reasons": self.reasons_page,
            "credit_methods": self.credit_methods_page,
            "data_control": self.data_control_page,
            "appearance": self.appearance_page,
        }
        page = pages[section]
        self.pages.setCurrentWidget(page)
        for button in self.nav_buttons.values():
            button.setChecked(False)
        for key, button in self.section_buttons.items():
            button.setChecked(key == section)
        if section == "suppliers":
            self.suppliers_page.refresh()
        elif section == "reasons":
            self.reasons_page.refresh()
        elif section == "credit_methods":
            self.credit_methods_page.refresh()
        elif section == "data_control":
            self.data_control_page.refresh_all()

    def _registry_changed(self) -> None:
        self.suppliers_page.refresh()
        self.reasons_page.refresh()
        self.credit_methods_page.refresh()
        self.data_control_page.refresh_all()
        self.refresh_all()
        self.statusBar().showMessage("Cadastro atualizado", 4000)

    def _data_restored(self) -> None:
        self.suppliers_page.refresh()
        self.reasons_page.refresh()
        self.credit_methods_page.refresh()
        self.refresh_all()
        self.statusBar().showMessage("Dados restaurados do backup", 6000)

    def apply_appearance(
        self, theme: str, accent: str, font_size: int, list_font_size: int
    ) -> None:
        self.current_theme = theme if theme in ("dark", "light") else DEFAULT_THEME
        self.current_accent = normalize_accent(accent)
        self.current_font_size = normalize_font_size(font_size)
        self.current_list_font_size = normalize_list_font_size(list_font_size)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(
                build_stylesheet(
                    self.current_theme,
                    self.current_accent,
                    self.current_font_size,
                    self.current_list_font_size,
                )
            )
        self.settings.setValue("appearance/theme", self.current_theme)
        self.settings.setValue("appearance/accent", self.current_accent)
        self.settings.setValue("appearance/font_size", self.current_font_size)
        self.settings.setValue(
            "appearance/list_font_size", self.current_list_font_size
        )
        self.settings.sync()
        self._update_navigation_icons()
        self._apply_text_density()

    def _apply_text_density(self) -> None:
        row_height = max(33, (self.current_list_font_size * 2) + 13)
        self.table.verticalHeader().setDefaultSectionSize(row_height)
        self.suppliers_page.table.verticalHeader().setDefaultSectionSize(row_height)
        self.reasons_page.table.verticalHeader().setDefaultSectionSize(row_height)
        self.credit_methods_page.table.verticalHeader().setDefaultSectionSize(row_height)
        self.data_control_page.quality_table.verticalHeader().setDefaultSectionSize(row_height)
        self.data_control_page.report_table.verticalHeader().setDefaultSectionSize(row_height)
        self.data_control_page.backup_table.verticalHeader().setDefaultSectionSize(row_height)
        self._compact_layout = None
        self._update_responsive_layout()
        QTimer.singleShot(0, self._fit_return_table_columns)

    @staticmethod
    def _column_alignment_flag(alignment: str):
        horizontal = {
            "left": Qt.AlignLeft,
            "center": Qt.AlignHCenter,
            "right": Qt.AlignRight,
        }.get(alignment, Qt.AlignHCenter)
        return horizontal | Qt.AlignVCenter

    def _read_return_column_alignments(self) -> list[str]:
        raw = str(
            self.settings.value("table/return_column_alignments", "") or ""
        ).strip()
        alignments = raw.split(",") if raw else []
        if len(alignments) != len(self.TABLE_COLUMNS) or any(
            alignment not in self.ALIGNMENT_KEYS for alignment in alignments
        ):
            return ["center", "left", "center", "right", "left", "center", "center", "center", "center"]
        return alignments

    def _apply_return_column_alignment(
        self, column: int, alignment: str, *, save: bool = True
    ) -> None:
        if column < 0 or column >= len(self.TABLE_COLUMNS):
            return
        if alignment not in self.ALIGNMENT_KEYS:
            alignment = "center"
        self._return_column_alignments[column] = alignment
        flag = self._column_alignment_flag(alignment)
        self.model.setHeaderData(
            column, Qt.Horizontal, flag, Qt.TextAlignmentRole
        )
        for row in range(self.model.rowCount()):
            item = self.model.item(row, column)
            if item is not None:
                item.setTextAlignment(flag)
        if save:
            self.settings.setValue(
                "table/return_column_alignments",
                ",".join(self._return_column_alignments),
            )
            self.settings.sync()

    def _read_return_column_widths(self) -> tuple[int, ...] | None:
        raw = str(
            self.settings.value("table/return_column_widths", "") or ""
        ).strip()
        if not raw:
            return None
        try:
            widths = tuple(int(value) for value in raw.split(","))
        except ValueError:
            return None
        if len(widths) != len(self.TABLE_COLUMNS) or any(
            width < 32 for width in widths
        ):
            return None
        return widths

    def _initialize_return_column_widths(self) -> None:
        if self._return_compact():
            return
        if self._saved_return_column_widths:
            self._resizing_return_columns = True
            for column, width in enumerate(self._saved_return_column_widths):
                self.table.horizontalHeader().resizeSection(column, width)
            self._resizing_return_columns = False
            return
        self._resizing_return_columns = False
        self._fit_return_table_columns(force=True)

    def _on_return_column_resized(
        self, _column: int, _old_width: int, _new_width: int
    ) -> None:
        if self._resizing_return_columns or self._return_compact():
            return
        self._return_columns_manual = True
        self.column_width_save_timer.start()

    def _save_return_column_widths(self) -> None:
        if self._return_compact():
            return
        widths = (
            self.table.horizontalHeader().sectionSize(column)
            for column in range(len(self.TABLE_COLUMNS))
        )
        self.settings.setValue(
            "table/return_column_widths", ",".join(str(width) for width in widths)
        )
        self.settings.sync()

    def _flush_return_column_widths(self) -> None:
        if self.column_width_save_timer.isActive():
            self.column_width_save_timer.stop()
            self._save_return_column_widths()

    def _resize_return_column_to_contents(self, column: int) -> None:
        if self._return_compact():
            return
        self.table.resizeColumnToContents(column)
        self._return_columns_manual = True
        self.column_width_save_timer.start()

    def _show_return_header_menu(self, position) -> None:
        if self._return_compact():
            return
        menu = QMenu(self)
        column = self.table.horizontalHeader().logicalIndexAt(position)
        fit_column = menu.addAction("Ajustar esta coluna ao conteúdo")
        fit_column.setEnabled(column >= 0)
        reset = menu.addAction("Restaurar larguras automáticas")
        menu.addSeparator()
        alignment_menu = menu.addMenu("Alinhamento do texto")
        alignment_actions = {}
        for key, label in (
            ("left", "Alinhar à esquerda"),
            ("center", "Centralizar"),
            ("right", "Alinhar à direita"),
        ):
            action = alignment_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(
                column >= 0 and self._return_column_alignments[column] == key
            )
            action.setEnabled(column >= 0)
            alignment_actions[action] = key
        reset_alignment = menu.addAction("Centralizar todas as colunas")
        selected = menu.exec(self.table.horizontalHeader().mapToGlobal(position))
        if selected == fit_column:
            if column >= 0:
                self._resize_return_column_to_contents(column)
        elif selected == reset:
            self._return_columns_manual = False
            self._saved_return_column_widths = None
            self.settings.remove("table/return_column_widths")
            self.settings.sync()
            self._fit_return_table_columns(force=True)
            self.statusBar().showMessage(
                "Larguras automáticas restauradas", 4000
            )
        elif selected in alignment_actions:
            self._apply_return_column_alignment(
                column, alignment_actions[selected]
            )
            self.statusBar().showMessage(
                f"Alinhamento da coluna {self.model.headerData(column, Qt.Horizontal)} atualizado",
                4000,
            )
        elif selected == reset_alignment:
            for target_column in range(len(self.TABLE_COLUMNS)):
                self._apply_return_column_alignment(
                    target_column, "center", save=False
                )
            self.settings.setValue(
                "table/return_column_alignments",
                ",".join(self._return_column_alignments),
            )
            self.settings.sync()
            self.statusBar().showMessage(
                "Todas as colunas foram centralizadas", 4000
            )

    def _return_compact(self) -> bool:
        columns = getattr(self.table, "compact_columns", None)
        return columns is not None and columns.compact

    def _align_return_values(self) -> None:
        column = 3
        alignment = "right" if self._return_compact() else self._return_column_alignments[column]
        flag = self._column_alignment_flag(alignment)
        self.model.setHeaderData(column, Qt.Horizontal, flag, Qt.TextAlignmentRole)
        for row in range(self.model.rowCount()):
            self.model.item(row, column).setTextAlignment(flag)

    def _fit_return_table_columns(self, *, force: bool = False) -> None:
        if not hasattr(self, "table") or self._return_compact():
            return
        if self._return_columns_manual and not force:
            return
        available = self.table.viewport().width()
        if available <= 0:
            return
        base_widths = self.TABLE_BASE_WIDTHS
        base_total = sum(base_widths)
        if available <= base_total:
            scale = available / base_total
            widths = [max(32, round(width * scale)) for width in base_widths]
        else:
            extra = available - base_total
            weight_total = sum(self.TABLE_EXTRA_WEIGHTS)
            widths = [
                width + round(extra * weight / weight_total)
                for width, weight in zip(
                    base_widths, self.TABLE_EXTRA_WEIGHTS
                )
            ]
        widths[1] += available - sum(widths)
        previous_guard = self._resizing_return_columns
        self._resizing_return_columns = True
        for column, width in enumerate(widths):
            self.table.horizontalHeader().resizeSection(column, max(32, width))
        self._resizing_return_columns = previous_guard

    def refresh_all(self) -> None:
        summary = self.database.status_summary()
        returns_active = self.pages.currentWidget() is self.returns_page
        for status, button in self.nav_buttons.items():
            button.setChecked(returns_active and status == self.current_status)
            count = summary[status]["count"]
            self.badges[status].setText(str(count))
        self.title_label.setText(STATUS_LABELS[self.current_status])
        self.subtitle_label.setText(STATUS_SUBTITLES[self.current_status])
        current = summary[self.current_status]
        pending = summary[STATUS_AGUARDANDO_COLETA]["count"] + summary[STATUS_AGUARDANDO_CREDITO]["count"]
        count = int(current["count"])
        self.summary_label.setText(
            f"{count} {'devolução' if count == 1 else 'devoluções'}  •  "
            f"{format_currency(current['amount_cents'])}  •  "
            f"{pending} pendência{'s' if pending != 1 else ''}"
        )
        self._configure_actions()
        self.refresh_table()

    def apply_platform_theme(self, colors) -> None:
        self._numbered_stages = colors["interface_style"] == "oficina_74"
        self._configure_actions()

    def _configure_actions(self) -> None:
        self.restore_menu_action.setVisible(self.current_status != STATUS_AGUARDANDO_COLETA)
        captions = {
            STATUS_AGUARDANDO_COLETA: ("01", "Aguardando coleta"),
            STATUS_AGUARDANDO_CREDITO: ("02", "Aguardando crédito"),
            STATUS_FINALIZADA: ("03", "Finalizadas"),
        }
        step, stage = captions[self.current_status]
        self.table_title.setText(f"{step} · {stage}" if self._numbered_stages else "Devoluções desta listagem")
        if self.current_status == STATUS_AGUARDANDO_COLETA:
            self.advance_button.setVisible(True)
            self.advance_button.setText("Registrar coleta  →")
            self.advance_button.setObjectName("PrimaryButton")
        elif self.current_status == STATUS_AGUARDANDO_CREDITO:
            self.advance_button.setVisible(True)
            self.advance_button.setText("Registrar recebimento  →")
            self.advance_button.setObjectName("SuccessButton")
        else:
            self.advance_button.setVisible(False)
        self.advance_button.style().unpolish(self.advance_button)
        self.advance_button.style().polish(self.advance_button)

    def refresh_table(self) -> None:
        previous_id = self.selected_return_id()
        awaiting_credit = self.current_status == STATUS_AGUARDANDO_CREDITO
        date_field = "collected_on" if awaiting_credit else "registered_on"
        self.model.setHeaderData(
            0, Qt.Horizontal, "Coleta" if awaiting_credit else "Cadastro"
        )
        self.model.setHeaderData(
            0,
            Qt.Horizontal,
            "Data de coleta do produto" if awaiting_credit else "Data de cadastro da devolução",
            Qt.ToolTipRole,
        )
        rows = self.database.list_returns(
            self.current_status,
            self.search_input.text(),
            filters=self.return_filters,
        )
        compact = self._return_compact()
        self.model.removeRows(0, self.model.rowCount())
        for record in rows:
            item_count = int(record["item_count"] or 0)
            item_quantities = str(record["item_quantities"] or "—")
            first_product = str(record["first_product"] or "—")
            products_display = (
                first_product
                if item_count <= 1
                else f"{first_product}  + {item_count - 1}"
            )
            values = (
                format_date(record[date_field]),
                products_display,
                item_quantities,
                format_currency(record["amount_cents"], record["amount_original"]),
                record["supplier_display"],
                record["reason_display"],
                record["protocol"] or "—",
                record["origin_invoice"] or "—",
                record["return_invoice"] or "—",
            )
            sort_values = (
                str(record[date_field] or ""),
                products_display.casefold(),
                item_quantities.casefold(),
                int(record["amount_cents"] or 0),
                str(record["supplier_display"] or "").casefold(),
                str(record["reason_display"] or "").casefold(),
                str(record["protocol"] or "").casefold(),
                str(record["origin_invoice"] or "").casefold(),
                str(record["return_invoice"] or "").casefold(),
            )
            items = []
            for column, value in enumerate(values):
                item = QStandardItem(str(value))
                item.setEditable(False)
                item.setToolTip(str(value))
                item.setData(sort_values[column], SORT_ROLE)
                alignment = "right" if compact and column == 3 else self._return_column_alignments[column]
                item.setTextAlignment(
                    self._column_alignment_flag(alignment)
                )
                items.append(item)
            items[0].setData(int(record["id"]), Qt.UserRole)
            self.model.appendRow(items)
        header = self.table.horizontalHeader()
        self.model.sort(
            header.sortIndicatorSection(), header.sortIndicatorOrder()
        )
        if rows:
            self.table_footer.setText(
                f"{len(rows)} registro{'s' if len(rows) != 1 else ''} exibido{'s' if len(rows) != 1 else ''}"
            )
        else:
            self.table_footer.setText("0 registros exibidos")
            self.empty_returns.set_message("Nenhuma devolução nesta etapa",
                                           "Revise os filtros ou selecione outra etapa na lateral.")
        self.empty_returns.setVisible(not rows)
        self.table.setVisible(bool(rows))
        if rows:
            selected_row = next((index for index in range(self.model.rowCount())
                                 if self.model.item(index, 0).data(Qt.UserRole) == previous_id), 0)
            self.table.selectRow(selected_row)
        self._update_selection()
        QTimer.singleShot(0, self._fit_return_table_columns)

    def selected_return_id(self) -> int | None:
        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return None
        item = self.model.item(indexes[0].row(), 0)
        return int(item.data(Qt.UserRole)) if item is not None else None

    def _update_selection(self, *_args) -> None:
        selected = self.selected_return_id() is not None
        self.details_button.setEnabled(selected)
        self.more_actions.setEnabled(selected)
        self.advance_button.setEnabled(selected)
        self.delete_action.setEnabled(selected)

    def selected_record(self) -> sqlite3.Row | None:
        return_id = self.selected_return_id()
        if return_id is None:
            QMessageBox.information(self, "Selecione uma devolução", "Selecione uma linha da listagem primeiro.")
            return None
        return self.database.get_return(return_id)

    def create_return(self) -> None:
        if not self.database.list_suppliers():
            QMessageBox.information(
                self,
                "Cadastre um fornecedor",
                "Antes da primeira devolução, cadastre o fornecedor.",
            )
            self.show_section("suppliers")
            return
        if not self.database.list_return_reasons():
            QMessageBox.information(
                self,
                "Cadastre um motivo",
                "Antes da primeira devolução, cadastre um motivo de devolução.",
            )
            self.show_section("reasons")
            return
        dialog = ReturnFormDialog(self.database, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            return_id = self.database.create_return(dialog.return_input())
        except ValueError as exc:
            QMessageBox.warning(self, "Não foi possível salvar", str(exc))
            return
        self.switch_status(STATUS_AGUARDANDO_COLETA)
        self.statusBar().showMessage(f"Devolução #{return_id} cadastrada", 5000)

    def import_return_xml(self) -> None:
        if not self.database.list_return_reasons():
            QMessageBox.information(
                self,
                "Cadastre um motivo",
                "Antes de importar uma devolução, cadastre ao menos um motivo. "
                "Ele será solicitado na conferência dos dados do XML.",
            )
            self.show_section("reasons")
            return

        initial_directory = str(
            self.settings.value("imports/last_xml_directory", "", type=str) or ""
        )
        file_path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "Selecionar NF-e de devolução",
            initial_directory,
            "Arquivos XML (*.xml)",
        )
        if not file_path:
            return
        try:
            imported = read_return_nfe(file_path)
        except NfeImportError as exc:
            QMessageBox.warning(self, "XML não aceito", str(exc))
            return

        duplicate = self.database.get_return_by_access_key(imported.access_key)
        if duplicate is not None:
            QMessageBox.information(
                self,
                "NF-e já cadastrada",
                f"Esta NF-e já pertence à devolução #{duplicate['id']} "
                f"em {STATUS_LABELS[str(duplicate['status'])]}.\n\n"
                "Nenhum novo registro foi criado.",
            )
            self.focus_return(int(duplicate["id"]), str(duplicate["status"]))
            return

        self.settings.setValue("imports/last_xml_directory", str(Path(file_path).parent))
        self.settings.sync()
        supplier = self.database.get_supplier_by_cnpj(imported.supplier_cnpj)
        supplier_created = supplier is None
        if supplier is None:
            try:
                supplier_id = self.database.create_supplier(
                    imported.supplier_name, imported.supplier_cnpj
                )
            except ValueError as exc:
                QMessageBox.warning(
                    self, "Não foi possível cadastrar o fornecedor", str(exc)
                )
                return
        else:
            supplier_id = int(supplier["id"])

        self.suppliers_page.refresh()
        dialog = ReturnFormDialog(
            self.database,
            self,
            imported=imported,
            imported_supplier_id=supplier_id,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            return_id = self.database.create_return(dialog.return_input(), source="XML")
        except ValueError as exc:
            QMessageBox.warning(self, "Não foi possível salvar", str(exc))
            return
        self.switch_status(STATUS_AGUARDANDO_COLETA)
        suffix = " e fornecedor cadastrado" if supplier_created else ""
        self.statusBar().showMessage(
            f"Devolução #{return_id} importada do XML{suffix}", 6000
        )

    def edit_selected(self) -> None:
        record = self.selected_record()
        if record is None:
            return
        dialog = ReturnFormDialog(self.database, self, record)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.database.update_return(int(record["id"]), dialog.return_input())
        except ValueError as exc:
            QMessageBox.warning(self, "Não foi possível salvar", str(exc))
            return
        self.refresh_all()
        self.statusBar().showMessage("Dados atualizados", 4000)

    def focus_return(self, return_id: int, status: str) -> None:
        self.search_input.clear()
        self.search_timer.stop()
        self.clear_filters()
        self.switch_status(status)
        for row in range(self.model.rowCount()):
            if int(self.model.item(row, 0).data(Qt.UserRole)) == return_id:
                self.table.selectRow(row)
                self.table.scrollTo(self.model.index(row, 0))
                return

    def delete_selected(self) -> None:
        if self.pages.currentWidget() is not self.returns_page:
            return
        return_id = self.selected_return_id()
        if return_id is None:
            QMessageBox.information(
                self, "Selecione uma devolução", "Selecione uma linha da listagem primeiro."
            )
            return
        try:
            record = self.database.get_return(return_id)
            if record is None:
                raise LookupError(f"Devolução {return_id} não encontrada")
            confirmation = QMessageBox(self)
            confirmation.setWindowTitle("Excluir devolução")
            confirmation.setIcon(QMessageBox.Warning)
            confirmation.setTextFormat(Qt.PlainText)
            confirmation.setText(f"Excluir definitivamente a devolução #{return_id}?")
            confirmation.setInformativeText(
                f"Fornecedor: {record['supplier_display']}\n"
                f"NF de devolução: {record['return_invoice'] or '—'}\n"
                f"Etapa: {STATUS_LABELS[str(record['status'])]}\n"
                f"Valor: {format_currency(record['amount_cents'], record['amount_original'])}\n\n"
                "Serão apagados os produtos, o histórico de etapas, os dados de coleta "
                "e crédito e todos os vínculos desta devolução.\n"
                "Os cadastros de fornecedores e motivos serão mantidos.\n\n"
                "Esta ação não pode ser desfeita pelo programa."
            )
            delete_button = confirmation.addButton(
                "Excluir definitivamente", QMessageBox.DestructiveRole
            )
            cancel_button = confirmation.addButton(QMessageBox.Cancel)
            cancel_button.setText("Cancelar")
            confirmation.setDefaultButton(cancel_button)
            confirmation.setEscapeButton(cancel_button)
            confirmation.exec()
            if confirmation.clickedButton() is not delete_button:
                return
            self.database.delete_return(return_id)
        except (LookupError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Não foi possível excluir", str(exc))
            if isinstance(exc, LookupError):
                self.refresh_all()
            return
        self.refresh_all()
        self.suppliers_page.refresh()
        self.reasons_page.refresh()
        self.statusBar().showMessage(
            f"Devolução #{return_id} e seus vínculos excluídos", 5000
        )

    def show_selected_details(self, *_args) -> None:
        record = self.selected_record()
        if record is not None:
            DetailsDialog(self.database, record, self).exec()
            self.refresh_all()

    def advance_selected(self) -> None:
        record = self.selected_record()
        if record is None:
            return
        credit = self.current_status == STATUS_AGUARDANDO_CREDITO
        balance = (
            self.database.credit_balance(int(record["id"])) if credit else None
        )
        dialog = TransitionDialog(
            self.database,
            "Registrar recebimento de crédito" if credit else "Registrar coleta",
            (
                "Confirme a data e informe como o crédito foi recebido. A devolução será movida para finalizadas."
                if credit
                else "Confirme a data da coleta. A devolução passará a aguardar o crédito do fornecedor."
            ),
            credit=credit,
            remaining_cents=(balance["remaining_cents"] if balance else None),
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        (
            event_date,
            details,
            credit_method_id,
            credit_amount_cents,
            credit_reference,
        ) = dialog.values()
        try:
            new_status = self.database.advance_status(
                int(record["id"]),
                event_date=event_date,
                details=details,
                credit_method_id=credit_method_id,
                credit_amount_cents=credit_amount_cents,
                credit_reference=credit_reference,
            )
        except (ValueError, LookupError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Não foi possível registrar", str(exc))
            return
        self.refresh_all()
        if credit and new_status == STATUS_AGUARDANDO_CREDITO:
            remaining = self.database.credit_balance(int(record["id"]))[
                "remaining_cents"
            ]
            self.statusBar().showMessage(
                f"Recebimento parcial registrado • saldo {format_currency(remaining)}",
                6000,
            )
        else:
            self.statusBar().showMessage(
                "Etapa atualizada e registrada no histórico", 5000
            )

    def restore_selected(self) -> None:
        record = self.selected_record()
        if record is None:
            return
        answer = QMessageBox.question(
            self,
            "Retornar para a etapa anterior",
            "Deseja retornar esta devolução para a etapa anterior? A correção ficará registrada no histórico.",
        )
        if answer != QMessageBox.Yes:
            return
        self.database.restore_status(int(record["id"]))
        self.refresh_all()
        self.statusBar().showMessage("Devolução retornada para a etapa anterior", 5000)
