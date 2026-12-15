"""Aplicação PySide6 para cadastro de convênios e emissão de faturas."""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sqlite3
import sys
from datetime import date, datetime
from decimal import Decimal
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QByteArray, QDate, QLocale, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QIcon, QImage, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import plataforma_admin.legado.faturas.database as database
from plataforma_admin.legado.faturas.app_paths import AppPaths, build_paths, ensure_storage, load_preferences, save_preferences_atomic
from plataforma_admin.legado.faturas.document_service import InvoiceRequest, generate_invoice
from plataforma_admin.legado.faturas.validators import automatic_invoice_number, company_invoice_dates, format_brl, normalize_cnpj, parse_brl, standardize_company_data, validate_billing_cycle, validate_cnpj
from plataforma_admin.legado.faturas.validators import validate_invoice_dates


LOGGER = logging.getLogger("gerador_faturas")
DEFAULT_ACCENT = "#5C6BC0"
SORT_ROLE = int(Qt.ItemDataRole.UserRole) + 1
WINDOWS_APP_USER_MODEL_ID = "PlataformaAdmin.GeradorDeFaturas"


def configure_windows_app_identity() -> None:
    """Evita que o Windows agrupe o programa sob o ícone genérico do Python."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            WINDOWS_APP_USER_MODEL_ID
        )
    except (AttributeError, OSError):
        LOGGER.info("Não foi possível definir a identidade visual do Windows")


def configure_application_icon(application: QApplication, paths: AppPaths) -> bool:
    if not paths.icon.is_file():
        return False
    icon = QIcon(str(paths.icon))
    if icon.isNull():
        return False
    application.setWindowIcon(icon)
    return True


def setup_logging(paths: AppPaths) -> None:
    paths.log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        paths.log_dir / "gerador_faturas.log",
        maxBytes=1_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOGGER.setLevel(logging.INFO)
    LOGGER.handlers.clear()
    LOGGER.addHandler(handler)


def row_to_dict(row) -> dict:
    return {key: row[key] for key in row.keys()}


class SortableTableItem(QTableWidgetItem):
    def __init__(self, text: str, sort_value):
        super().__init__(text)
        self.setData(SORT_ROLE, sort_value)

    def __lt__(self, other) -> bool:
        if isinstance(other, QTableWidgetItem):
            left = self.data(SORT_ROLE)
            right = other.data(SORT_ROLE)
            if left is not None and right is not None:
                return left < right
        return super().__lt__(other)


def validated_company(raw, company, db_path):
    data = standardize_company_data(raw)
    if not data["sacado"]:
        raise ValueError("Informe o nome do sacado.")
    if not data["codigo_erp"]:
        raise ValueError("Informe o código utilizado no ERP.")
    validate_billing_cycle(data["periodo_dia_inicio"], data["periodo_dia_fim"], data["vencimento_dia"])
    company_id = int(company["id"]) if company else None
    cnpj = normalize_cnpj(data["cnpj"])
    original_cnpj = normalize_cnpj(str(company.get("cnpj") or "")) if company else ""
    if cnpj and not validate_cnpj(cnpj) and cnpj != original_cnpj:
        raise ValueError("Revise os dígitos do CNPJ antes de salvar.")
    if cnpj and database.cnpj_in_use(cnpj, company_id, db_path):
        raise ValueError("Este CNPJ já pertence a outro convênio.")
    if database.erp_code_in_use(data["codigo_erp"], company_id, db_path):
        raise ValueError("Este código ERP já pertence a outro convênio.")
    return data


def save_invoice(paths, request):
    generated = generate_invoice(paths.template, paths.output_dir, request)
    database.record_invoice(
        request.company, request.invoice_number.strip(), request.value, request.issue_date,
        request.due_date, request.period_start, request.period_end,
        generated.path.resolve(), generated.sha256, paths.database,
    )
    return generated


def manual_backup(paths):
    today_backup = paths.backup_dir / f"convenios_{date.today():%Y-%m-%d}.sqlite3"
    if not today_backup.exists():
        return database.create_daily_backup(paths)
    count = len(list(paths.backup_dir.glob('convenios_manual_*'))) + 1
    manual = paths.backup_dir / f"convenios_manual_{date.today():%Y-%m-%d}_{count}.sqlite3"
    source = sqlite3.connect(paths.database)
    try:
        target = sqlite3.connect(manual)
        try:
            source.backup(target)
            if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("Falha na integridade do backup.")
        finally:
            target.close()
    finally:
        source.close()
    return manual


class CompanyDialog(QDialog):
    """Fluxo focado e independente para cadastrar ou editar um convênio."""

    def __init__(self, db_path: Path, company: dict | None = None, parent=None):
        super().__init__(parent)
        self.db_path = db_path
        self.company = company
        self.company_id = int(company["id"]) if company else None
        self.saved_data: dict | None = None
        self.setWindowTitle("Editar convênio" if company else "Novo cadastro")
        self.setModal(True)
        self.setMinimumWidth(660)

        layout = QVBoxLayout(self)
        title = QLabel("Editar cadastro da empresa" if company else "Cadastrar nova empresa")
        title.setObjectName("dialogTitle")
        layout.addWidget(title)
        help_text = QLabel(
            "Os dados serão padronizados ao salvar. O ciclo define os dias das vendas e o "
            "vencimento no mês seguinte à emissão."
        )
        help_text.setObjectName("muted")
        help_text.setWordWrap(True)
        layout.addWidget(help_text)

        form = QFormLayout()
        form.setSpacing(10)
        self.fields: dict[str, QLineEdit] = {}
        for key, label in (
            ("sacado", "Nome do sacado *"),
            ("codigo_erp", "Código ERP *"),
            ("cnpj", "CNPJ"),
            ("endereco", "Endereço"),
            ("cidade_estado", "Cidade/Estado"),
            ("cep", "CEP"),
            ("telefone", "Telefone"),
            ("ie", "Inscrição Estadual"),
        ):
            edit = QLineEdit()
            edit.setClearButtonEnabled(True)
            self.fields[key] = edit
            form.addRow(label, edit)
        self.fields["codigo_erp"].setPlaceholderText("Ex.: 14")
        self.fields["cnpj"].setInputMask("00.000.000/0000-00;_")
        self.fields["cep"].setInputMask("00000-000;_")
        self.fields["telefone"].setPlaceholderText("(51) 99999-9999")

        cycle = QWidget()
        cycle_layout = QHBoxLayout(cycle)
        cycle_layout.setContentsMargins(0, 0, 0, 0)
        self.period_start_day = QSpinBox()
        self.period_end_day = QSpinBox()
        self.due_day = QSpinBox()
        for widget in (self.period_start_day, self.period_end_day, self.due_day):
            widget.setRange(1, 31)
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.period_start_day.setValue(1)
        self.period_end_day.setValue(31)
        self.due_day.setValue(10)
        cycle_layout.addWidget(QLabel("Do dia"))
        cycle_layout.addWidget(self.period_start_day)
        cycle_layout.addWidget(QLabel("ao dia"))
        cycle_layout.addWidget(self.period_end_day)
        cycle_layout.addSpacing(18)
        cycle_layout.addWidget(QLabel("vence dia"))
        cycle_layout.addWidget(self.due_day)
        form.addRow("Ciclo mensal *", cycle)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Salvar cadastro")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if company:
            for key, edit in self.fields.items():
                edit.setText(str(company.get(key) or ""))
            self.period_start_day.setValue(int(company.get("periodo_dia_inicio") or 1))
            self.period_end_day.setValue(int(company.get("periodo_dia_fim") or 31))
            self.due_day.setValue(int(company.get("vencimento_dia") or 10))
        self.fields["sacado"].setFocus()

    def _validate_and_accept(self) -> None:
        raw = {key: edit.text() for key, edit in self.fields.items()}
        raw.update(
            periodo_dia_inicio=self.period_start_day.value(),
            periodo_dia_fim=self.period_end_day.value(),
            vencimento_dia=self.due_day.value(),
        )
        try:
            self.saved_data = validated_company(raw, self.company, self.db_path)
        except ValueError as error:
            QMessageBox.warning(self, "Revise o cadastro", str(error))
            return
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, paths: AppPaths, preferences: dict):
        super().__init__()
        self.paths = paths
        self.preferences = preferences
        self.selected_company_id: int | None = None
        self.current_invoice_paths: list[Path] = []
        self.accent = str(preferences.get("cor_destaque", DEFAULT_ACCENT))
        self.theme = str(preferences.get("tema", "dark"))
        self.wallpaper_accent = bool(preferences.get("usar_cor_wallpaper", True))

        self.setWindowTitle("Gerador de Faturas de Convênios")
        self.setMinimumSize(980, 640)
        self.resize(1180, 760)
        if not QApplication.windowIcon().isNull():
            self.setWindowIcon(QApplication.windowIcon())

        self._build_ui()
        self._create_actions()
        self._restore_window_state()
        if self.wallpaper_accent:
            wallpaper_color = self._wallpaper_color()
            if wallpaper_color:
                self.accent = wallpaper_color
        self.apply_theme()
        self.refresh_companies()
        self.refresh_company_combo()
        self.refresh_history()
        self.company_table.setFocus(Qt.FocusReason.OtherFocusReason)

    def _build_ui(self) -> None:
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(224)
        side_layout = QVBoxLayout(self.sidebar)
        side_layout.setContentsMargins(16, 22, 16, 18)
        side_layout.setSpacing(8)

        self.brand_icon = QLabel()
        self.brand_icon.setObjectName("brandIcon")
        self.brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brand_icon.setFixedSize(62, 62)
        logo = QIcon(str(self.paths.icon)).pixmap(56, 56)
        if not logo.isNull():
            self.brand_icon.setPixmap(
                logo.scaled(
                    56, 56,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        self.brand_icon.setToolTip("Gerador de Faturas")
        side_layout.addWidget(self.brand_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        side_layout.addSpacing(24)

        self.navigation = QButtonGroup(self)
        self.navigation.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        for index, text in enumerate(("Convênios", "Gerar fatura", "Histórico", "Configurações")):
            button = QPushButton(text)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setMinimumHeight(42)
            button.clicked.connect(lambda checked=False, page=index: self.show_page(page))
            self.navigation.addButton(button, index)
            self.nav_buttons.append(button)
            side_layout.addWidget(button)
        self.nav_buttons[0].setChecked(True)
        side_layout.addStretch(1)

        self.storage_label = QLabel(f"Dados protegidos em\n{paths_short(self.paths.data_dir)}")
        self.storage_label.setObjectName("muted")
        self.storage_label.setWordWrap(True)
        self.storage_label.setToolTip(str(self.paths.data_dir))
        side_layout.addWidget(self.storage_label)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_companies_page())
        self.stack.addWidget(self._build_invoice_page())
        self.stack.addWidget(self._build_history_page())
        self.stack.addWidget(self._build_settings_page())

        content = QFrame()
        content.setObjectName("content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 20, 24, 18)
        content_layout.addWidget(self.stack)

        root_layout.addWidget(self.sidebar)
        root_layout.addWidget(content, 1)
        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Pronto")

    def _page_header(self, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        outer_layout = QHBoxLayout(page)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)
        body = QWidget()
        body.setObjectName("pageBody")
        body.setMaximumWidth(1060)
        body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.addStretch(1)
        outer_layout.addWidget(body, 20)
        outer_layout.addStretch(1)
        heading = QLabel(title)
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)
        if subtitle:
            description = QLabel(subtitle)
            description.setObjectName("muted")
            layout.addWidget(description)
        layout.addSpacing(10)
        return page, layout

    def _build_companies_page(self) -> QWidget:
        page, layout = self._page_header(
            "Convênios", "Selecione um cadastro para editar ou crie uma nova empresa em uma tela dedicada."
        )
        buttons = QHBoxLayout()
        self.new_company_button = QPushButton("Novo cadastro")
        self.new_company_button.setObjectName("primaryButton")
        self.new_company_button.clicked.connect(self.insert_company)
        self.update_company_button = QPushButton("Editar")
        self.update_company_button.clicked.connect(self.update_company)
        self.delete_company_button = QPushButton("Excluir selecionado")
        self.delete_company_button.setObjectName("dangerButton")
        self.delete_company_button.clicked.connect(self.delete_company)
        for button in (self.new_company_button, self.update_company_button, self.delete_company_button):
            buttons.addWidget(button)
        buttons.addStretch(1)

        search_row = QHBoxLayout()
        search_label = QLabel("Pesquisar")
        self.company_search = QLineEdit()
        self.company_search.setPlaceholderText("Nome, CNPJ ou cidade — Ctrl+F")
        self.company_search.setClearButtonEnabled(True)
        self.company_search.textChanged.connect(self.refresh_companies)
        search_row.addWidget(search_label)
        search_row.addWidget(self.company_search, 1)

        self.company_table = QTableWidget(0, 5)
        self.company_table.setHorizontalHeaderLabels(
            ("Sacado", "Código ERP", "CNPJ", "Período", "Vencimento")
        )
        self._configure_table(self.company_table, stretch_column=0)
        company_header = self.company_table.horizontalHeader()
        for column, width in ((1, 86), (2, 138), (3, 122), (4, 158)):
            company_header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            self.company_table.setColumnWidth(column, width)
        self.company_table.itemSelectionChanged.connect(self.load_selected_company)

        layout.addLayout(buttons)
        layout.addSpacing(4)
        layout.addLayout(search_row)
        layout.addWidget(self.company_table, 1)
        return page

    def _build_invoice_page(self) -> QWidget:
        page, layout = self._page_header("Gerar fatura", "")
        self.invoice_fields = QWidget()
        fields = QVBoxLayout(self.invoice_fields)
        fields.setContentsMargins(0, 0, 0, 0)

        def section(title):
            group = QGroupBox(title)
            group.setObjectName("invoiceFieldGroup")
            fields.addWidget(group)
            form = QFormLayout(group)
            form.setSpacing(6)
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            return form

        form = section("Convênio")
        self.company_combo = QComboBox()
        self.company_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.company_combo.setMinimumContentsLength(24)
        self.company_combo.currentIndexChanged.connect(self.update_company_preview)
        form.addRow("Seleção *", self.company_combo)
        self.invoice_company_error = self._add_invoice_error(form, self.company_combo)

        self.company_preview = QLabel("Selecione um convênio.")
        self.company_preview.setObjectName("preview")
        self.company_preview.setWordWrap(True)
        self.company_preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow("Dados", self.company_preview)

        self.invoice_number = QLineEdit()
        self.invoice_number.setReadOnly(True)
        self.invoice_number.setMaxLength(40)
        self.invoice_number.setMaximumWidth(280)
        self.invoice_number.setPlaceholderText("Preenchido automaticamente pelo convênio")
        form.addRow("Número da fatura *", self.invoice_number)
        self.invoice_number_error = self._add_invoice_error(form, self.invoice_number)

        form = section("Período e vencimento")
        today = QDate.currentDate()
        self.issue_date = self._date_edit(today)
        self.due_date = self._date_edit(today.addDays(10))
        self.period_start = self._date_edit(QDate(today.year(), today.month(), 1))
        self.period_end = self._date_edit(today)
        for field in (self.issue_date, self.due_date, self.period_start, self.period_end):
            field.setMaximumWidth(155)
        self.issue_date.dateChanged.connect(self.apply_company_invoice_defaults)
        form.addRow("Data de emissão *", self.issue_date)
        form.addRow("Data de vencimento *", self.due_date)
        self.invoice_due_error = self._add_invoice_error(form, self.issue_date, self.due_date)

        period_widget = QWidget()
        period_layout = QHBoxLayout(period_widget)
        period_layout.setContentsMargins(0, 0, 0, 0)
        period_layout.addWidget(self.period_start)
        period_layout.addWidget(QLabel("até"))
        period_layout.addWidget(self.period_end)
        period_layout.addStretch(1)
        form.addRow("Período *", period_widget)
        self.invoice_period_error = self._add_invoice_error(form, self.period_start, self.period_end)

        form = section("Valor da emissão")
        self.invoice_value = QLineEdit()
        self.invoice_value.setClearButtonEnabled(True)
        self.invoice_value.setMaxLength(20)
        self.invoice_value.setMaximumWidth(220)
        self.invoice_value.setInputMethodHints(Qt.InputMethodHint.ImhFormattedNumbersOnly)
        self.invoice_value.editingFinished.connect(self.normalize_invoice_value)
        form.addRow("Valor *", self.invoice_value)
        self.invoice_value_error = self._add_invoice_error(form, self.invoice_value)

        action_row = QHBoxLayout()
        self.generate_button = QPushButton("Gerar documento")
        self.generate_button.setObjectName("primaryButton")
        self.generate_button.setMinimumHeight(44)
        self.generate_button.clicked.connect(self.generate_document)
        open_output = QPushButton("Abrir pasta de faturas")
        open_output.clicked.connect(lambda: self.open_path(self.paths.output_dir))
        action_row.addWidget(self.generate_button, 1)
        action_row.addWidget(open_output)

        self.invoice_status = QLabel("")
        self.invoice_status.setWordWrap(True)
        self.invoice_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.invoice_fields)
        layout.addLayout(action_row)
        layout.addWidget(self.invoice_status)
        layout.addStretch(1)
        return page

    @staticmethod
    def _add_invoice_error(form, *fields):
        label = QLabel()
        label.setObjectName("invoiceFieldError")
        label.setWordWrap(True)
        form.addRow(label)
        label.hide()
        for field in fields:
            if isinstance(field, QComboBox):
                changed = field.currentIndexChanged
            elif isinstance(field, QDateEdit):
                changed = field.dateChanged
            else:
                changed = field.textChanged
            changed.connect(label.hide)
        return label

    @staticmethod
    def _show_invoice_error(label, field, message):
        label.setText(message)
        label.show()
        field.setFocus()

    def _build_history_page(self) -> QWidget:
        page, layout = self._page_header(
            "Histórico", "Consulte as novas emissões e os documentos legados preservados."
        )
        row = QHBoxLayout()
        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText("Pesquisar por convênio ou número")
        self.history_search.setClearButtonEnabled(True)
        self.history_search.textChanged.connect(self.refresh_history)
        open_button = QPushButton("Abrir selecionada")
        open_button.clicked.connect(self.open_selected_invoice)
        folder_button = QPushButton("Abrir pasta")
        folder_button.clicked.connect(lambda: self.open_path(self.paths.output_dir))
        row.addWidget(self.history_search, 1)
        row.addWidget(open_button)
        row.addWidget(folder_button)

        self.history_table = QTableWidget(0, 7)
        self.history_table.setHorizontalHeaderLabels(
            ("Gerada em", "Número", "Sacado", "Valor", "Emissão", "Vencimento", "Situação")
        )
        self._configure_table(self.history_table, stretch_column=2)
        self.history_table.doubleClicked.connect(self.open_selected_invoice)
        layout.addLayout(row)
        layout.addWidget(self.history_table, 1)
        return page

    def _build_settings_page(self) -> QWidget:
        page, layout = self._page_header(
            "Configurações", "Aparência, armazenamento e recursos de recuperação."
        )
        appearance = QGroupBox("Aparência")
        appearance_form = QFormLayout(appearance)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Escuro", "dark")
        self.theme_combo.addItem("Claro", "light")
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(self.theme)))
        self.theme_combo.currentIndexChanged.connect(self.change_theme)
        self.wallpaper_check = QCheckBox("Usar uma cor extraída do papel de parede")
        self.wallpaper_check.setChecked(self.wallpaper_accent)
        self.wallpaper_check.toggled.connect(self.toggle_wallpaper_accent)
        choose_color = QPushButton("Escolher cor de destaque")
        choose_color.clicked.connect(self.choose_accent)
        appearance_form.addRow("Tema", self.theme_combo)
        appearance_form.addRow("Destaque", choose_color)
        appearance_form.addRow("", self.wallpaper_check)

        storage = QGroupBox("Armazenamento e recuperação")
        storage_layout = QVBoxLayout(storage)
        data_label = QLabel(f"Dados: {self.paths.data_dir}\nBackups: {self.paths.backup_dir}")
        data_label.setWordWrap(True)
        data_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        buttons = QHBoxLayout()
        open_data = QPushButton("Abrir dados")
        open_data.clicked.connect(lambda: self.open_path(self.paths.data_dir))
        open_backups = QPushButton("Abrir backups")
        open_backups.clicked.connect(lambda: self.open_path(self.paths.backup_dir))
        create_backup = QPushButton("Criar backup agora")
        create_backup.clicked.connect(self.create_backup_now)
        buttons.addWidget(open_data)
        buttons.addWidget(open_backups)
        buttons.addWidget(create_backup)
        buttons.addStretch(1)
        storage_layout.addWidget(data_label)
        storage_layout.addLayout(buttons)

        layout.addWidget(appearance)
        layout.addWidget(storage)
        layout.addStretch(1)
        return page

    @staticmethod
    def _date_edit(value: QDate) -> QDateEdit:
        widget = QDateEdit(value)
        widget.setCalendarPopup(True)
        widget.setDisplayFormat("dd/MM/yyyy")
        widget.setMinimumDate(QDate(2000, 1, 1))
        widget.setMaximumDate(QDate(2100, 12, 31))
        return widget

    @staticmethod
    def _configure_table(table: QTableWidget, stretch_column: int) -> None:
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.setSortingEnabled(True)
        table.verticalHeader().setVisible(False)
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        for column in range(table.columnCount()):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)

    def _create_actions(self) -> None:
        actions = (
            ("Nova", QKeySequence.StandardKey.New, self.insert_company),
            ("Salvar", QKeySequence.StandardKey.Save, self._save_shortcut),
            ("Pesquisar", QKeySequence.StandardKey.Find, self.focus_search),
            ("Atualizar", QKeySequence.StandardKey.Refresh, self.refresh_current_page),
        )
        for text, shortcut, callback in actions:
            action = QAction(text, self)
            action.setShortcut(shortcut)
            action.triggered.connect(callback)
            self.addAction(action)
        delete_action = QAction("Excluir", self)
        delete_action.setShortcut(QKeySequence(Qt.Key.Key_Delete))
        delete_action.triggered.connect(self.delete_company)
        self.addAction(delete_action)
        generate_action = QAction("Gerar", self)
        generate_action.setShortcut(QKeySequence("Alt+G"))
        generate_action.triggered.connect(self.generate_document)
        self.addAction(generate_action)

    def show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.nav_buttons[index].setChecked(True)
        if index == 0:
            self.refresh_companies()
            self.company_table.setFocus()
        elif index == 1:
            self.refresh_company_combo()
            self.invoice_value.setFocus()
        elif index == 2:
            self.refresh_history()
            self.history_table.setFocus()

    def refresh_current_page(self) -> None:
        index = self.stack.currentIndex()
        if index == 0:
            self.refresh_companies()
        elif index == 1:
            self.refresh_company_combo()
        elif index == 2:
            self.refresh_history()

    def focus_search(self) -> None:
        if self.stack.currentIndex() == 2:
            self.history_search.setFocus()
            self.history_search.selectAll()
        else:
            self.show_page(0)
            self.company_search.setFocus()
            self.company_search.selectAll()

    def _save_shortcut(self) -> None:
        if self.stack.currentIndex() == 0:
            if self.selected_company_id is None:
                self.insert_company()
            else:
                self.update_company()
        elif self.stack.currentIndex() == 1:
            self.generate_document()

    def insert_company(self) -> None:
        if self.stack.currentIndex() != 0:
            self.show_page(0)
            return
        dialog = CompanyDialog(self.paths.database, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.saved_data is None:
            return
        try:
            database.insert_company(dialog.saved_data, self.paths.database)
        except (sqlite3.Error, OSError) as error:
            self._show_operation_error("Não foi possível cadastrar o convênio.", error)
            return
        self.clear_company_form()
        self.refresh_companies()
        self.refresh_company_combo()
        self.statusBar().showMessage("Convênio cadastrado.", 4000)

    def update_company(self) -> None:
        if self.selected_company_id is None:
            QMessageBox.information(self, "Seleção necessária", "Selecione um convênio e clique em Editar.")
            return
        row = database.get_company(self.selected_company_id, self.paths.database)
        if row is None:
            QMessageBox.warning(self, "Cadastro indisponível", "O convênio selecionado não foi encontrado.")
            return
        dialog = CompanyDialog(self.paths.database, row_to_dict(row), self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.saved_data is None:
            return
        try:
            database.update_company(self.selected_company_id, dialog.saved_data, self.paths.database)
        except (sqlite3.Error, OSError, LookupError) as error:
            self._show_operation_error("Não foi possível atualizar o convênio.", error)
            return
        self.clear_company_form()
        self.refresh_companies()
        self.refresh_company_combo()
        self.statusBar().showMessage("Convênio atualizado.", 4000)

    def delete_company(self) -> None:
        if self.stack.currentIndex() != 0 or self.selected_company_id is None:
            return
        company = database.get_company(self.selected_company_id, self.paths.database)
        if company is None:
            return
        answer = QMessageBox.question(
            self,
            "Excluir convênio",
            f"Excluir '{company['sacado']}'?\n\nAs faturas já geradas permanecerão no histórico.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            database.delete_company(self.selected_company_id, self.paths.database)
        except (sqlite3.Error, OSError, LookupError) as error:
            self._show_operation_error("Não foi possível excluir o convênio.", error)
            return
        self.clear_company_form()
        self.refresh_companies()
        self.refresh_company_combo()
        self.statusBar().showMessage("Convênio excluído; histórico preservado.", 5000)

    def clear_company_form(self) -> None:
        self.selected_company_id = None
        self.company_table.clearSelection()
        self.company_table.setFocus()

    def refresh_companies(self, *_args) -> None:
        try:
            rows = database.list_companies(self.company_search.text(), self.paths.database)
        except (sqlite3.Error, OSError) as error:
            self._show_operation_error("Não foi possível carregar os convênios.", error)
            return
        self.company_table.setSortingEnabled(False)
        self.company_table.setRowCount(len(rows))
        for row_index, company in enumerate(rows):
            values = (
                company["sacado"], company["codigo_erp"] or "Pendente", company["cnpj"] or "",
                billing_period_label(company), billing_due_label(company),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, int(company["id"]))
                else:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if column == 2 and value and not validate_cnpj(str(value)):
                    item.setToolTip("CNPJ com dígitos verificadores inválidos — revise o cadastro.")
                    item.setForeground(QColor("#D97706"))
                self.company_table.setItem(row_index, column, item)
        self.company_table.setSortingEnabled(True)
        self.company_table.sortItems(0, Qt.SortOrder.AscendingOrder)

    def load_selected_company(self) -> None:
        row = self.company_table.currentRow()
        if row < 0:
            return
        first_item = self.company_table.item(row, 0)
        if first_item is None:
            return
        company_id = first_item.data(Qt.ItemDataRole.UserRole)
        company = database.get_company(int(company_id), self.paths.database)
        if company is None:
            return
        self.selected_company_id = int(company["id"])

    def refresh_company_combo(self) -> None:
        current_id = self.company_combo.currentData()
        companies = database.list_companies(db_path=self.paths.database)
        self.company_combo.blockSignals(True)
        self.company_combo.clear()
        for company in companies:
            cnpj = company["cnpj"] or "sem CNPJ"
            self.company_combo.addItem(f"{company['sacado']} — {cnpj}", int(company["id"]))
        if current_id is not None:
            index = self.company_combo.findData(current_id)
            if index >= 0:
                self.company_combo.setCurrentIndex(index)
        self.company_combo.blockSignals(False)
        self.update_company_preview()

    def selected_invoice_company(self) -> dict | None:
        company_id = self.company_combo.currentData()
        if company_id is None:
            return None
        row = database.get_company(int(company_id), self.paths.database)
        return row_to_dict(row) if row else None

    def update_company_preview(self, *_args) -> None:
        company = self.selected_invoice_company()
        if not company:
            self.company_preview.setText("Cadastre um convênio antes de gerar a fatura.")
            self.invoice_number.clear()
            return
        cycle = billing_period_label(company)
        due = billing_due_label(company)
        self.company_preview.setText(
            f"{company['endereco'] or '-'} | {company['cidade_estado'] or '-'} | CEP: {company['cep'] or '-'}\n"
            f"Telefone: {company['telefone'] or '-'} | CNPJ: {company['cnpj'] or '-'} | IE: {company['ie'] or '-'}\n"
            f"Código ERP: {company['codigo_erp'] or 'PENDENTE'} | Período: {cycle} | {due}"
        )
        self.apply_company_invoice_defaults()

    def apply_company_invoice_defaults(self, *_args) -> None:
        company = self.selected_invoice_company()
        if not company:
            self.invoice_number.clear()
            return
        reference = self._python_date(self.issue_date)
        try:
            self.invoice_number.setText(automatic_invoice_number(reference, company.get("codigo_erp") or ""))
        except ValueError:
            self.invoice_number.clear()
        cycle_values = (
            company.get("periodo_dia_inicio"), company.get("periodo_dia_fim"), company.get("vencimento_dia")
        )
        if any(value is None for value in cycle_values):
            return
        period_start, period_end, due_date = company_invoice_dates(
            reference, int(cycle_values[0]), int(cycle_values[1]), int(cycle_values[2])
        )
        self.period_start.setDate(QDate(period_start.year, period_start.month, period_start.day))
        self.period_end.setDate(QDate(period_end.year, period_end.month, period_end.day))
        self.due_date.setDate(QDate(due_date.year, due_date.month, due_date.day))

    def normalize_invoice_value(self) -> None:
        text = self.invoice_value.text().strip()
        if not text:
            return
        try:
            value = parse_brl(text)
        except ValueError:
            return
        self.invoice_value.setText(format_brl(value).removeprefix("R$ "))

    @staticmethod
    def _python_date(widget: QDateEdit) -> date:
        value = widget.date()
        return date(value.year(), value.month(), value.day())

    def generate_document(self) -> None:
        if self.stack.currentIndex() != 1:
            self.show_page(1)
            return
        company = self.selected_invoice_company()
        if company is None:
            self._show_invoice_error(self.invoice_company_error, self.company_combo,
                                     "Selecione um convênio cadastrado.")
            return
        if not company.get("codigo_erp") or any(
            company.get(key) is None
            for key in ("periodo_dia_inicio", "periodo_dia_fim", "vencimento_dia")
        ):
            self._show_invoice_error(
                self.invoice_company_error, self.company_combo,
                "Complete o código ERP, o período de vendas e o dia de vencimento no cadastro do convênio.",
            )
            return
        try:
            invoice_value = parse_brl(self.invoice_value.text())
        except ValueError as error:
            self._show_invoice_error(self.invoice_value_error, self.invoice_value, str(error))
            self.invoice_value.selectAll()
            return
        request = InvoiceRequest(
            company=company,
            invoice_number=self.invoice_number.text(),
            value=invoice_value,
            issue_date=self._python_date(self.issue_date),
            due_date=self._python_date(self.due_date),
            period_start=self._python_date(self.period_start),
            period_end=self._python_date(self.period_end),
        )
        if not request.invoice_number.strip():
            self._show_invoice_error(self.invoice_number_error, self.invoice_number,
                                     "Informe o código ERP do convênio para compor o número da fatura.")
            return
        try:
            validate_invoice_dates(request.issue_date, request.due_date, request.period_start, request.period_end)
        except ValueError as error:
            if request.due_date < request.issue_date:
                self._show_invoice_error(self.invoice_due_error, self.due_date, str(error))
            else:
                self._show_invoice_error(self.invoice_period_error, self.period_end, str(error))
            return
        try:
            generated = save_invoice(self.paths, request)
        except (ValueError, FileNotFoundError) as error:
            QMessageBox.warning(self, "Revise os dados", str(error))
            return
        except Exception as error:
            self._show_operation_error("Não foi possível gerar a fatura.", error)
            return

        self.invoice_status.setText(f"Fatura gerada e registrada:\n{generated.path}")
        self.current_invoice_paths.append(generated.path)
        self.refresh_history()
        self.statusBar().showMessage("Fatura gerada com segurança.", 5000)
        self.open_path(generated.path.parent)
        QMessageBox.information(self, "Fatura gerada", f"Arquivo criado sem sobrescrever versões anteriores:\n\n{generated.path}")
        self.invoice_value.clear()
        self.invoice_value.setFocus()

    def refresh_history(self, *_args) -> None:
        try:
            rows = database.list_invoices(self.history_search.text(), self.paths.database)
        except (sqlite3.Error, OSError) as error:
            self._show_operation_error("Não foi possível carregar o histórico.", error)
            return
        self.history_table.setSortingEnabled(False)
        self.history_table.setRowCount(len(rows))
        for row_index, invoice in enumerate(rows):
            created = display_created_at(invoice["criado_em"])
            value = ""
            if invoice["valor_centavos"] is not None:
                value = format_brl(Decimal(invoice["valor_centavos"]) / 100)
            values = (
                created, invoice["numero"] or "—", invoice["sacado_snapshot"], value or "—",
                display_iso_date(invoice["data_emissao"]), display_iso_date(invoice["data_vencimento"]),
                "Legado preservado" if invoice["status"] == "legado" else "Gerada",
            )
            sort_values = (
                invoice["criado_em"], invoice["numero"] or "", invoice["sacado_snapshot"],
                invoice["valor_centavos"] if invoice["valor_centavos"] is not None else -1,
                invoice["data_emissao"] or "", invoice["data_vencimento"] or "", invoice["status"],
            )
            for column, value_text in enumerate(values):
                item = SortableTableItem(str(value_text), sort_values[column])
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, invoice["caminho_arquivo"])
                if column == 3:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                elif column != 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.history_table.setItem(row_index, column, item)
        self.history_table.setSortingEnabled(True)
        self.history_table.sortItems(0, Qt.SortOrder.DescendingOrder)

    def open_selected_invoice(self, *_args) -> None:
        row = self.history_table.currentRow()
        if row < 0:
            return
        path_value = self.history_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        path = Path(path_value)
        if not path.exists():
            QMessageBox.warning(self, "Arquivo não encontrado", f"O histórico foi preservado, mas o arquivo não está mais neste caminho:\n{path}")
            return
        self.open_path(path)

    @staticmethod
    def open_path(path: Path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))

    def change_theme(self) -> None:
        self.theme = str(self.theme_combo.currentData())
        self.apply_theme()
        self.save_preferences()

    def toggle_wallpaper_accent(self, enabled: bool) -> None:
        self.wallpaper_accent = enabled
        if enabled:
            color = self._wallpaper_color()
            if color:
                self.accent = color
        self.apply_theme()
        self.save_preferences()

    def choose_accent(self) -> None:
        color = QColorDialog.getColor(QColor(self.accent), self, "Cor de destaque")
        if not color.isValid():
            return
        self.wallpaper_check.setChecked(False)
        self.wallpaper_accent = False
        self.accent = color.name()
        self.apply_theme()
        self.save_preferences()

    @staticmethod
    def _wallpaper_color() -> str | None:
        if os.name != "nt":
            return None
        buffer = ctypes.create_unicode_buffer(2048)
        try:
            ok = ctypes.windll.user32.SystemParametersInfoW(0x0073, len(buffer), buffer, 0)
        except (AttributeError, OSError):
            return None
        try:
            if not ok or not Path(buffer.value).is_file():
                return None
            image = QImage(buffer.value)
        except OSError:
            LOGGER.info("Papel de parede indisponível para leitura")
            return None
        if image.isNull():
            return None
        image = image.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        buckets: dict[tuple[int, int, int], list[int]] = {}
        for x in range(image.width()):
            for y in range(image.height()):
                color = QColor(image.pixel(x, y))
                maximum = max(color.red(), color.green(), color.blue())
                minimum = min(color.red(), color.green(), color.blue())
                saturation = maximum - minimum
                if saturation < 38 or maximum < 55 or maximum > 245:
                    continue
                key = (color.red() // 32, color.green() // 32, color.blue() // 32)
                weight = saturation + abs(maximum - 150)
                bucket = buckets.setdefault(key, [0, 0, 0, 0])
                bucket[0] += color.red() * weight
                bucket[1] += color.green() * weight
                bucket[2] += color.blue() * weight
                bucket[3] += weight
        if not buckets:
            return None
        best = max(buckets.values(), key=lambda item: item[3])
        return QColor(best[0] // best[3], best[1] // best[3], best[2] // best[3]).name()

    def apply_theme(self) -> None:
        dark = self.theme == "dark"
        background = "#15161A" if dark else "#F5F6FA"
        card = "#1D1E23" if dark else "#FFFFFF"
        text = "#F2F3F5" if dark else "#25272D"
        muted = "#9B9EA7" if dark else "#68707C"
        border = "#34363E" if dark else "#DDE1E8"
        field = "#25272D" if dark else "#FAFBFC"
        hover = QColor(self.accent).darker(112).name()
        self.setStyleSheet(
            f"""
            QMainWindow, #content {{ background: {background}; color: {text}; }}
            QWidget {{ color: {text}; font-family: 'Segoe UI'; font-size: 10pt; }}
            #sidebar {{ background: {card}; border-right: 1px solid {border}; }}
            #brandIcon {{ background: transparent; border: none; }}
            #pageTitle {{ font-size: 21pt; font-weight: 700; }}
            #muted {{ color: {muted}; }}
            #preview {{ color: {muted}; padding: 8px; background: {background}; border-radius: 6px; }}
            QGroupBox {{ background: {card}; border: 1px solid {border}; border-radius: 9px; margin-top: 10px; padding: 12px; font-weight: 600; }}
            QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; }}
            QLineEdit, QComboBox, QDateEdit {{ background: {field}; border: 1px solid {border}; border-radius: 6px; padding: 7px; min-height: 20px; selection-background-color: {self.accent}; }}
            QLineEdit:focus, QComboBox:focus, QDateEdit:focus {{ border: 1px solid {self.accent}; }}
            QPushButton {{ background: {field}; border: 1px solid {border}; border-radius: 7px; padding: 8px 13px; }}
            QPushButton:hover {{ border-color: {self.accent}; }}
            #primaryButton {{ background: {self.accent}; color: white; border-color: {self.accent}; font-weight: 600; }}
            #primaryButton:hover {{ background: {hover}; }}
            #dangerButton {{ background: #A53A35; color: white; border-color: #A53A35; }}
            #navButton {{ text-align: left; border: none; background: transparent; padding: 10px 12px; }}
            #navButton:hover {{ background: {background}; }}
            #navButton:checked {{ background: {self.accent}; color: white; font-weight: 600; }}
            QTableWidget {{ background: {card}; alternate-background-color: {field}; border: 1px solid {border}; border-radius: 8px; gridline-color: {border}; selection-background-color: {self.accent}; selection-color: white; }}
            QHeaderView::section {{ background: {field}; color: {text}; border: none; border-bottom: 1px solid {border}; padding: 8px; font-weight: 600; }}
            QStatusBar {{ background: {card}; color: {muted}; border-top: 1px solid {border}; }}
            """
        )

    def create_backup_now(self) -> None:
        try:
            backup = manual_backup(self.paths)
        except Exception as error:
            self._show_operation_error("Não foi possível criar o backup.", error)
            return
        QMessageBox.information(self, "Backup concluído", f"Backup íntegro criado em:\n{backup}")

    def save_preferences(self) -> None:
        self.preferences.update(
            {
                "tema": self.theme,
                "cor_destaque": self.accent,
                "usar_cor_wallpaper": self.wallpaper_accent,
                "geometria_qt": bytes(self.saveGeometry().toBase64()).decode("ascii"),
                "janela_maximizada": self.isMaximized(),
            }
        )
        try:
            save_preferences_atomic(self.paths, self.preferences)
        except OSError as error:
            LOGGER.exception("Falha ao salvar preferências")
            self.statusBar().showMessage(f"Preferências não foram salvas: {error}", 7000)

    def _restore_window_state(self) -> None:
        encoded = self.preferences.get("geometria_qt")
        if encoded:
            try:
                self.restoreGeometry(QByteArray.fromBase64(encoded.encode("ascii")))
            except (ValueError, TypeError):
                LOGGER.warning("Geometria de janela inválida ignorada")
        if self.preferences.get("janela_maximizada", False):
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def closeEvent(self, event) -> None:
        self.save_preferences()
        super().closeEvent(event)

    def _show_operation_error(self, message: str, error: Exception) -> None:
        LOGGER.exception("%s %s", message, error)
        QMessageBox.critical(
            self,
            "Operação não concluída",
            f"{message}\n\nOs dados existentes foram preservados. Consulte o arquivo de log se o problema continuar.",
        )


def paths_short(path: Path) -> str:
    text = str(path)
    return text if len(text) <= 42 else "…" + text[-41:]


def billing_period_label(company) -> str:
    start = company["periodo_dia_inicio"]
    end = company["periodo_dia_fim"]
    if start is None or end is None:
        return "Pendente"
    return f"dia {int(start):02d} ao dia {int(end):02d}"


def billing_due_label(company) -> str:
    due = company["vencimento_dia"]
    return "Vencimento pendente" if due is None else f"Vence dia {int(due):02d} do próximo mês"


def display_iso_date(value: str | None) -> str:
    if not value:
        return "—"
    try:
        return date.fromisoformat(value).strftime("%d/%m/%Y")
    except ValueError:
        return value


def display_created_at(value: str | None) -> str:
    if not value:
        return "—"
    try:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        return parsed.strftime("%d/%m/%Y %H:%M")
    except (ValueError, TypeError):
        return value[:16].replace("T", " ")


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Gerador de faturas de convênios")
    parser.add_argument("--data-dir", help="Diretório de dados alternativo (testes/suporte)")
    parser.add_argument("--smoke-test", action="store_true", help="Inicializa e encerra automaticamente")
    parser.add_argument("--screenshot", help="Salva uma captura da janela e encerra (validação visual)")
    parser.add_argument("--screenshot-dir", help="Salva capturas de todas as páginas e encerra")
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    configure_windows_app_identity()
    application = QApplication(sys.argv[:1])
    application.setApplicationName("Gerador de Faturas")
    application.setApplicationDisplayName("Gerador de Faturas")
    application.setOrganizationName("Plataforma Administrativa")
    application.setStyle("Fusion")
    QLocale.setDefault(QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil))

    try:
        paths = ensure_storage(build_paths(arguments.data_dir))
        setup_logging(paths)
        database.create_daily_backup(paths)
        database.initialize_database(paths.database)
        database.import_legacy_documents(paths.output_dir, paths.database)
        if database.integrity_check(paths.database) != "ok":
            raise sqlite3.DatabaseError("A verificação de integridade do banco falhou.")
    except Exception as error:
        logging.exception("Falha na inicialização")
        QMessageBox.critical(
            None,
            "Não foi possível iniciar",
            f"O programa não alterou o banco original.\n\nDetalhes: {error}",
        )
        return 1

    configure_application_icon(application, paths)
    window = MainWindow(paths, load_preferences(paths))
    window.show()
    if arguments.screenshot_dir:
        def save_all_screenshots() -> None:
            destination = Path(arguments.screenshot_dir)
            destination.mkdir(parents=True, exist_ok=True)
            names = ("convenios", "gerar", "historico", "configuracoes")
            for index, name in enumerate(names):
                window.show_page(index)
                application.processEvents()
                window.grab().save(str(destination / f"{index + 1}-{name}.png"))
            application.quit()
        QTimer.singleShot(800, save_all_screenshots)
    elif arguments.screenshot:
        def save_screenshot() -> None:
            destination = Path(arguments.screenshot)
            destination.parent.mkdir(parents=True, exist_ok=True)
            window.grab().save(str(destination))
            application.quit()
        QTimer.singleShot(800, save_screenshot)
    elif arguments.smoke_test:
        QTimer.singleShot(500, application.quit)
    return application.exec()


if __name__ == '__main__':
    raise SystemExit('Inicie a plataforma pelo Iniciar.cmd da pasta raiz.')
