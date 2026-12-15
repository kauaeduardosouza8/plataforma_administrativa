from __future__ import annotations

from collections.abc import Callable
import sqlite3

from PySide6.QtCore import QSettings, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .database import Database
from .formatting import format_currency, format_date
from .theme import (
    ACCENT_PRESETS,
    FONT_SIZE_PRESETS,
    LIST_FONT_SIZE_PRESETS,
    contrast_text_color,
    normalize_accent,
    normalize_font_size,
    normalize_list_font_size,
)
from .validators import format_cnpj


SORT_ROLE = int(Qt.UserRole) + 1


class SupplierDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, record=None):
        super().__init__(parent)
        self.setWindowTitle("Editar fornecedor" if record else "Novo fornecedor")
        self.setMinimumWidth(500)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(15)
        title = QLabel("Editar fornecedor" if record else "Cadastrar fornecedor")
        title.setObjectName("Title")
        root.addWidget(title)
        subtitle = QLabel("Informe somente a razão social e o CNPJ.")
        subtitle.setObjectName("MutedText")
        root.addWidget(subtitle)
        form = QFormLayout()
        form.setVerticalSpacing(11)
        self.legal_name = QLineEdit()
        self.legal_name.setPlaceholderText("Razão social completa")
        self.cnpj = QLineEdit()
        self.cnpj.setInputMask("00.000.000/0000-00;_")
        form.addRow("Razão social", self.legal_name)
        form.addRow("CNPJ", self.cnpj)
        root.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Save)
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        save = buttons.button(QDialogButtonBox.Save)
        save.setText("Salvar fornecedor")
        save.setObjectName("PrimaryButton")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root.addWidget(buttons)
        if record:
            self.legal_name.setText(str(record["legal_name"]))
            self.cnpj.setText(format_cnpj(str(record["cnpj"])))
        self.legal_name.setFocus()

    def values(self) -> tuple[str, str]:
        return self.legal_name.text().strip(), self.cnpj.text().strip()


class ReasonDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, record=None):
        super().__init__(parent)
        self.setWindowTitle("Editar motivo" if record else "Novo motivo")
        self.setMinimumWidth(460)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(15)
        title = QLabel("Editar motivo" if record else "Cadastrar motivo")
        title.setObjectName("Title")
        root.addWidget(title)
        subtitle = QLabel(
            "Use um nome curto e claro, como AVARIA ou VALIDADE. "
            "Não inclua a data no motivo."
        )
        subtitle.setObjectName("MutedText")
        root.addWidget(subtitle)
        self.name = QLineEdit()
        self.name.setPlaceholderText("MOTIVO DA DEVOLUÇÃO")
        self.name.textEdited.connect(self._uppercase_name)
        root.addWidget(self.name)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Save)
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        save = buttons.button(QDialogButtonBox.Save)
        save.setText("Salvar motivo")
        save.setObjectName("PrimaryButton")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self._validate_and_accept)
        root.addWidget(buttons)
        if record:
            self.name.setText(str(record["name"]))
        self.name.setFocus()

    def value(self) -> str:
        return self.name.text().strip()

    def _uppercase_name(self, text: str) -> None:
        uppercase = text.upper()
        if uppercase == text:
            return
        cursor_position = self.name.cursorPosition()
        self.name.setText(uppercase)
        self.name.setCursorPosition(cursor_position)

    def _validate_and_accept(self) -> None:
        if not self.value():
            QMessageBox.warning(
                self, "Campo obrigatório", "Informe o motivo da devolução."
            )
            self.name.setFocus()
            return
        self.accept()


class CreditMethodDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, record=None):
        super().__init__(parent)
        editing = record is not None
        self.setWindowTitle(
            "Editar forma de recebimento" if editing else "Nova forma de recebimento"
        )
        self.setMinimumWidth(480)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(15)
        title = QLabel(
            "Editar forma de recebimento"
            if editing
            else "Cadastrar forma de recebimento"
        )
        title.setObjectName("Title")
        root.addWidget(title)
        subtitle = QLabel(
            "Use um nome curto que identifique como o crédito foi recebido. "
            "A edição não altera o texto já gravado no histórico."
        )
        subtitle.setObjectName("MutedText")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Ex.: PIX, depósito ou crédito em conta")
        root.addWidget(self.name)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Save)
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        save = buttons.button(QDialogButtonBox.Save)
        save.setText("Salvar forma")
        save.setObjectName("PrimaryButton")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self._validate_and_accept)
        root.addWidget(buttons)
        if record is not None:
            self.name.setText(str(record["name"]))
        self.name.setFocus()

    def value(self) -> str:
        return self.name.text().strip()

    def _validate_and_accept(self) -> None:
        if not self.value():
            QMessageBox.warning(
                self, "Campo obrigatório", "Informe a forma de recebimento."
            )
            self.name.setFocus()
            return
        self.accept()


class RegistryPage(QWidget):
    changed = Signal()
    ALIGNMENT_KEYS = ("left", "center", "right")

    def __init__(
        self,
        database: Database,
        settings: QSettings | None = None,
        *,
        eyebrow: str,
        title: str,
        subtitle: str,
        new_label: str,
        columns: tuple[str, ...],
        alignment_key: str,
    ):
        super().__init__()
        self.database = database
        self.settings = settings or QSettings(
            "Plataforma Administrativa", "Controle de Devoluções"
        )
        self.columns = columns
        self.alignment_settings_key = (
            f"table/{alignment_key}_column_alignments"
        )
        self.width_settings_key = f"table/{alignment_key}_column_widths"
        self.column_alignments = self._read_column_alignments()
        self._saved_column_widths = self._read_column_widths()
        self._resizing_columns = True
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 6, 0, 0)
        root.setSpacing(10)
        header = QHBoxLayout()
        copy = QVBoxLayout()
        eyebrow_label = QLabel(eyebrow)
        eyebrow_label.setObjectName("Eyebrow")
        title_label = QLabel(title)
        title_label.setObjectName("Title")
        subtitle_label = QLabel(subtitle)
        subtitle_label.setObjectName("Subtitle")
        copy.addWidget(eyebrow_label)
        copy.addWidget(title_label)
        copy.addWidget(subtitle_label)
        header.addLayout(copy, 1)
        new_button = QPushButton(new_label)
        new_button.setObjectName("PrimaryButton")
        new_button.clicked.connect(self.create_item)
        header.addWidget(new_button, 0, Qt.AlignTop)
        root.addLayout(header)

        self.summary = QLabel()
        self.summary.setObjectName("SummaryText")
        root.addWidget(self.summary)

        card = QFrame()
        card.setObjectName("ContentCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(15, 12, 15, 12)
        toolbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("SearchInput")
        self.search.setPlaceholderText("Buscar cadastro")
        self.search.textChanged.connect(self.refresh)
        toolbar.addWidget(self.search, 1)
        edit_button = QPushButton("Editar selecionado")
        edit_button.clicked.connect(self.edit_selected)
        toolbar.addWidget(edit_button)
        self.delete_button = QPushButton("Excluir")
        self.delete_button.setToolTip("Excluir o cadastro selecionado, se não houver devoluções vinculadas")
        self.delete_button.clicked.connect(self.delete_selected)
        toolbar.addWidget(self.delete_button)
        card_layout.addLayout(toolbar)
        self.model = QStandardItemModel(0, len(columns), self)
        self.model.setHorizontalHeaderLabels(columns)
        self.model.setSortRole(SORT_ROLE)
        for column in range(len(columns)):
            self.model.setHeaderData(
                column,
                Qt.Horizontal,
                self._alignment_flag(self.column_alignments[column]),
                Qt.TextAlignmentRole,
            )
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.selectionModel().selectionChanged.connect(self._update_delete_button)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(39)
        table_header = self.table.horizontalHeader()
        table_header.setSectionResizeMode(QHeaderView.Interactive)
        table_header.setStretchLastSection(False)
        table_header.setDefaultAlignment(Qt.AlignCenter)
        table_header.setContextMenuPolicy(Qt.CustomContextMenu)
        table_header.customContextMenuRequested.connect(
            self._show_column_alignment_menu
        )
        table_header.setToolTip(
            "Clique no título para ordenar em ordem crescente ou decrescente. "
            "Arraste as divisórias para ajustar a largura. "
            "Clique com o botão direito para alinhar o texto."
        )
        table_header.setSortIndicator(0, Qt.AscendingOrder)
        table_header.sectionResized.connect(self._on_column_resized)
        self.column_width_save_timer = QTimer(self)
        self.column_width_save_timer.setSingleShot(True)
        self.column_width_save_timer.setInterval(250)
        self.column_width_save_timer.timeout.connect(self._save_column_widths)
        self.table.setSortingEnabled(True)
        self.table.doubleClicked.connect(self.edit_selected)
        card_layout.addWidget(self.table, 1)
        self.footer = QLabel()
        self.footer.setObjectName("MutedText")
        card_layout.addWidget(self.footer)
        root.addWidget(card, 1)
        QTimer.singleShot(0, self._initialize_column_widths)

    @staticmethod
    def _alignment_flag(alignment: str):
        horizontal = {
            "left": Qt.AlignLeft,
            "center": Qt.AlignHCenter,
            "right": Qt.AlignRight,
        }.get(alignment, Qt.AlignHCenter)
        return horizontal | Qt.AlignVCenter

    def _read_column_alignments(self) -> list[str]:
        raw = str(
            self.settings.value(self.alignment_settings_key, "") or ""
        ).strip()
        alignments = raw.split(",") if raw else []
        if len(alignments) != len(self.columns) or any(
            alignment not in self.ALIGNMENT_KEYS for alignment in alignments
        ):
            return ["center"] * len(self.columns)
        return alignments

    def _save_column_alignments(self) -> None:
        self.settings.setValue(
            self.alignment_settings_key, ",".join(self.column_alignments)
        )
        self.settings.sync()

    def _read_column_widths(self) -> tuple[int, ...] | None:
        raw = str(self.settings.value(self.width_settings_key, "") or "").strip()
        if not raw:
            return None
        try:
            widths = tuple(int(value) for value in raw.split(","))
        except ValueError:
            return None
        if len(widths) != len(self.columns) or any(width < 32 for width in widths):
            return None
        return widths

    def _initialize_column_widths(self) -> None:
        if self._saved_column_widths:
            for column, width in enumerate(self._saved_column_widths):
                self.table.horizontalHeader().resizeSection(column, width)
        else:
            self._fit_column_widths()
        self._resizing_columns = False

    def _fit_column_widths(self) -> None:
        self._resizing_columns = True
        self.table.resizeColumnsToContents()
        table_header = self.table.horizontalHeader()
        widths = [
            max(32, table_header.sectionSize(column))
            for column in range(len(self.columns))
        ]
        available = self.table.viewport().width()
        if available > sum(widths):
            widths[0] += available - sum(widths)
        for column, width in enumerate(widths):
            table_header.resizeSection(column, width)
        self._resizing_columns = False

    def _on_column_resized(
        self, _column: int, _old_width: int, _new_width: int
    ) -> None:
        if not self._resizing_columns:
            self.column_width_save_timer.start()

    def _save_column_widths(self) -> None:
        table_header = self.table.horizontalHeader()
        widths = (
            table_header.sectionSize(column) for column in range(len(self.columns))
        )
        self.settings.setValue(
            self.width_settings_key, ",".join(str(width) for width in widths)
        )
        self.settings.sync()

    def _apply_column_alignment(
        self, column: int, alignment: str, *, save: bool = True
    ) -> None:
        if column < 0 or column >= len(self.columns):
            return
        if alignment not in self.ALIGNMENT_KEYS:
            alignment = "center"
        self.column_alignments[column] = alignment
        flag = self._alignment_flag(alignment)
        self.model.setHeaderData(
            column, Qt.Horizontal, flag, Qt.TextAlignmentRole
        )
        for row in range(self.model.rowCount()):
            item = self.model.item(row, column)
            if item is not None:
                item.setTextAlignment(flag)
        if save:
            self._save_column_alignments()

    def _show_column_alignment_menu(self, position) -> None:
        table_header = self.table.horizontalHeader()
        column = table_header.logicalIndexAt(position)
        if column < 0:
            return
        menu = QMenu(self)
        alignment_actions = {}
        for key, label in (
            ("left", "Alinhar à esquerda"),
            ("center", "Centralizar"),
            ("right", "Alinhar à direita"),
        ):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self.column_alignments[column] == key)
            alignment_actions[action] = key
        menu.addSeparator()
        reset_alignment = menu.addAction("Centralizar todas as colunas")
        selected = menu.exec(table_header.mapToGlobal(position))
        if selected in alignment_actions:
            self._apply_column_alignment(
                column, alignment_actions[selected]
            )
        elif selected == reset_alignment:
            for target_column in range(len(self.columns)):
                self._apply_column_alignment(
                    target_column, "center", save=False
                )
            self._save_column_alignments()

    def selected_id(self) -> int | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Selecione um cadastro", "Selecione uma linha primeiro.")
            return None
        return int(self.model.item(rows[0].row(), 0).data(Qt.UserRole))

    def _populate(
        self,
        rows,
        value_builder: Callable,
        sort_value_builder: Callable | None = None,
    ) -> None:
        self.model.removeRows(0, self.model.rowCount())
        total_returns = 0
        total_pending = 0
        for record in rows:
            values = value_builder(record)
            sort_values = (
                sort_value_builder(record)
                if sort_value_builder is not None
                else tuple(
                    value if isinstance(value, (int, float)) else str(value).casefold()
                    for value in values
                )
            )
            items = []
            for column, value in enumerate(values):
                item = QStandardItem(str(value))
                item.setTextAlignment(
                    self._alignment_flag(self.column_alignments[column])
                )
                item.setToolTip(str(value))
                item.setData(sort_values[column], SORT_ROLE)
                items.append(item)
            items[0].setData(int(record["id"]), Qt.UserRole)
            self.model.appendRow(items)
            total_returns += int(record["total_returns"])
            total_pending += int(record["pending_returns"])
        table_header = self.table.horizontalHeader()
        self.model.sort(
            table_header.sortIndicatorSection(),
            table_header.sortIndicatorOrder(),
        )
        self.summary.setText(
            f"{len(rows)} cadastro{'s' if len(rows) != 1 else ''}  •  "
            f"{total_returns} {'devolução' if total_returns == 1 else 'devoluções'} vinculada"
            f"{'s' if total_returns != 1 else ''}  •  "
            f"{total_pending} pendência{'s' if total_pending != 1 else ''}"
        )
        self.footer.setText(f"{len(rows)} cadastro{'s' if len(rows) != 1 else ''} exibido{'s' if len(rows) != 1 else ''}")
        if rows:
            self.table.selectRow(0)
        self._update_delete_button()

    def _update_delete_button(self, *_args) -> None:
        self.delete_button.setEnabled(bool(self.table.selectionModel().selectedRows()))

    def _delete_selected(self, label: str, get_record: Callable, delete_record: Callable, name_key: str) -> None:
        record_id = self.selected_id()
        if record_id is None:
            return
        try:
            record = get_record(record_id)
            if record is None:
                raise LookupError(f"Cadastro de {label} não encontrado")
            dialog = QMessageBox(self)
            dialog.setWindowTitle(f"Excluir {label}")
            dialog.setIcon(QMessageBox.Warning)
            dialog.setTextFormat(Qt.PlainText)
            dialog.setText(f"Excluir o cadastro de {label}?\n{record[name_key]}")
            dialog.setInformativeText(
                "Somente cadastros sem devoluções vinculadas podem ser excluídos. "
                "Nenhuma devolução será apagada.\n\nEsta ação não pode ser desfeita."
            )
            delete_button = dialog.addButton("Excluir", QMessageBox.DestructiveRole)
            cancel = dialog.addButton(QMessageBox.Cancel)
            cancel.setText("Cancelar")
            dialog.setDefaultButton(cancel)
            dialog.setEscapeButton(cancel)
            dialog.exec()
            if dialog.clickedButton() is not delete_button:
                return
            delete_record(record_id)
        except (ValueError, LookupError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Não foi possível excluir", str(exc))
            if isinstance(exc, LookupError):
                self.refresh()
            return
        self.refresh()
        self.changed.emit()

    def delete_selected(self) -> None:
        raise NotImplementedError

    def create_item(self) -> None:
        raise NotImplementedError

    def edit_selected(self, *_args) -> None:
        raise NotImplementedError

    def refresh(self) -> None:
        raise NotImplementedError


class SuppliersPage(RegistryPage):
    def delete_selected(self) -> None:
        self._delete_selected(
            "fornecedor", self.database.get_supplier, self.database.delete_supplier, "legal_name"
        )

    def __init__(
        self, database: Database, settings: QSettings | None = None
    ):
        super().__init__(
            database,
            settings,
            eyebrow="CADASTROS",
            title="Fornecedores",
            subtitle="Cadastre fornecedores e acompanhe sua participação nas devoluções.",
            new_label="+  Novo fornecedor",
            columns=("Razão social", "CNPJ", "Devoluções", "Pendentes", "Valor acumulado"),
            alignment_key="suppliers",
        )
        self.refresh()

    def refresh(self) -> None:
        rows = self.database.list_suppliers(self.search.text())
        self._populate(
            rows,
            lambda record: (
                record["legal_name"],
                format_cnpj(record["cnpj"]),
                record["total_returns"],
                record["pending_returns"],
                format_currency(record["total_amount_cents"]),
            ),
            lambda record: (
                str(record["legal_name"]).casefold(),
                str(record["cnpj"]),
                int(record["total_returns"]),
                int(record["pending_returns"]),
                int(record["total_amount_cents"]),
            ),
        )

    def create_item(self) -> None:
        dialog = SupplierDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.database.create_supplier(*dialog.values())
        except ValueError as exc:
            QMessageBox.warning(self, "Não foi possível salvar", str(exc))
            return
        self.refresh()
        self.changed.emit()

    def edit_selected(self, *_args) -> None:
        item_id = self.selected_id()
        if item_id is None:
            return
        record = self.database.get_supplier(item_id)
        dialog = SupplierDialog(self, record)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.database.update_supplier(item_id, *dialog.values())
        except ValueError as exc:
            QMessageBox.warning(self, "Não foi possível salvar", str(exc))
            return
        self.refresh()
        self.changed.emit()


class ReasonsPage(RegistryPage):
    def delete_selected(self) -> None:
        self._delete_selected(
            "motivo", self.database.get_return_reason, self.database.delete_return_reason, "name"
        )

    def __init__(
        self, database: Database, settings: QSettings | None = None
    ):
        super().__init__(
            database,
            settings,
            eyebrow="CADASTROS",
            title="Motivos de devolução",
            subtitle="Padronize os motivos para comparar ocorrências e valores.",
            new_label="+  Novo motivo",
            columns=("Motivo", "Devoluções", "Pendentes", "Valor acumulado"),
            alignment_key="reasons",
        )
        self.refresh()

    def refresh(self) -> None:
        rows = self.database.list_return_reasons(self.search.text())
        self._populate(
            rows,
            lambda record: (
                record["name"],
                record["total_returns"],
                record["pending_returns"],
                format_currency(record["total_amount_cents"]),
            ),
            lambda record: (
                str(record["name"]).casefold(),
                int(record["total_returns"]),
                int(record["pending_returns"]),
                int(record["total_amount_cents"]),
            ),
        )

    def create_item(self) -> None:
        dialog = ReasonDialog(self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.database.create_return_reason(dialog.value())
            except ValueError as exc:
                QMessageBox.warning(dialog, "Não foi possível salvar", str(exc))
                dialog.name.setFocus()
                dialog.name.selectAll()
                continue
            self.refresh()
            self.changed.emit()
            return

    def edit_selected(self, *_args) -> None:
        item_id = self.selected_id()
        if item_id is None:
            return
        record = self.database.get_return_reason(item_id)
        dialog = ReasonDialog(self, record)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.database.update_return_reason(item_id, dialog.value())
            except ValueError as exc:
                QMessageBox.warning(dialog, "Não foi possível salvar", str(exc))
                dialog.name.setFocus()
                dialog.name.selectAll()
                continue
            self.refresh()
            self.changed.emit()
            return


class CreditMethodsPage(RegistryPage):
    COLUMN_BASE_WIDTHS = (210, 95, 85, 120, 95)
    COLUMN_EXTRA_WEIGHTS = (3.0, 0.5, 0.4, 0.8, 0.5)

    def __init__(
        self, database: Database, settings: QSettings | None = None
    ):
        super().__init__(
            database,
            settings,
            eyebrow="CADASTROS",
            title="Formas de recebimento",
            subtitle=(
                "Gerencie as opções usadas ao finalizar uma devolução. "
                "Formas com histórico podem ser editadas, mas não excluídas."
            ),
            new_label="+  Nova forma",
            columns=(
                "Forma de recebimento",
                "Situação",
                "Devoluções",
                "Valor recebido",
                "Último uso",
            ),
            alignment_key="credit_methods",
        )
        self.delete_button.setToolTip(
            "Excluir a forma selecionada somente quando ela ainda não foi usada"
        )
        self.refresh()

    def _fit_column_widths(self) -> None:
        self._resizing_columns = True
        available = max(1, self.table.viewport().width())
        base_total = sum(self.COLUMN_BASE_WIDTHS)
        if available <= base_total:
            scale = available / base_total
            widths = [
                max(48, round(width * scale)) for width in self.COLUMN_BASE_WIDTHS
            ]
        else:
            extra = available - base_total
            weight_total = sum(self.COLUMN_EXTRA_WEIGHTS)
            widths = [
                width + round(extra * weight / weight_total)
                for width, weight in zip(
                    self.COLUMN_BASE_WIDTHS, self.COLUMN_EXTRA_WEIGHTS
                )
            ]
        widths[0] += available - sum(widths)
        for column, width in enumerate(widths):
            self.table.horizontalHeader().resizeSection(column, max(48, width))
        self._resizing_columns = False

    def refresh(self) -> None:
        rows = self.database.list_credit_methods(self.search.text())
        self._populate(
            rows,
            lambda record: (
                record["name"],
                "Em uso" if int(record["usage_returns"]) else "Sem uso",
                record["usage_returns"],
                format_currency(record["total_amount_cents"]),
                format_date(record["last_used_on"]),
            ),
            lambda record: (
                str(record["name"]).casefold(),
                1 if int(record["usage_returns"]) else 0,
                int(record["usage_returns"]),
                int(record["total_amount_cents"]),
                str(record["last_used_on"] or ""),
            ),
        )
        used = sum(1 for record in rows if int(record["usage_returns"]))
        linked_returns = sum(int(record["usage_returns"]) for record in rows)
        unused = len(rows) - used
        self.summary.setText(
            f"{len(rows)} forma{'s' if len(rows) != 1 else ''}  •  "
            f"{used} em uso  •  {unused} sem uso  •  "
            f"{linked_returns} {'devolução com recebimento' if linked_returns == 1 else 'devoluções com recebimento'}"
        )

    def create_item(self) -> None:
        dialog = CreditMethodDialog(self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.database.create_credit_method(dialog.value())
            except (ValueError, sqlite3.Error) as exc:
                QMessageBox.warning(dialog, "Não foi possível salvar", str(exc))
                dialog.name.setFocus()
                dialog.name.selectAll()
                continue
            self.refresh()
            self.changed.emit()
            return

    def edit_selected(self, *_args) -> None:
        method_id = self.selected_id()
        if method_id is None:
            return
        record = self.database.get_credit_method(method_id)
        if record is None:
            QMessageBox.warning(
                self, "Cadastro não encontrado", "A forma de recebimento não existe mais."
            )
            self.refresh()
            return
        dialog = CreditMethodDialog(self, record)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.database.update_credit_method(method_id, dialog.value())
            except (ValueError, LookupError, sqlite3.Error) as exc:
                QMessageBox.warning(dialog, "Não foi possível salvar", str(exc))
                if isinstance(exc, LookupError):
                    self.refresh()
                    return
                dialog.name.setFocus()
                dialog.name.selectAll()
                continue
            self.refresh()
            self.changed.emit()
            return

    def delete_selected(self) -> None:
        self._delete_selected(
            "forma de recebimento",
            self.database.get_credit_method,
            self.database.delete_credit_method,
            "name",
        )

class AppearancePage(QWidget):
    appearance_changed = Signal(str, str, int, int)

    def __init__(
        self, theme: str, accent: str, font_size: int, list_font_size: int
    ):
        super().__init__()
        self.current_theme = theme
        self.current_accent = normalize_accent(accent)
        self.current_font_size = normalize_font_size(font_size)
        self.current_list_font_size = normalize_list_font_size(list_font_size)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("AppearanceScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(0, 6, 0, 0)
        root.setSpacing(10)
        eyebrow = QLabel("PERSONALIZAÇÃO")
        eyebrow.setObjectName("Eyebrow")
        title = QLabel("Aparência")
        title.setObjectName("Title")
        subtitle = QLabel("Ajuste o tema, a cor de destaque e o tamanho dos textos.")
        subtitle.setObjectName("Subtitle")
        root.addWidget(eyebrow)
        root.addWidget(title)
        root.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("ContentCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 14, 18, 14)
        card_layout.setSpacing(10)
        card_layout.addWidget(QLabel("Tema"))
        theme_row = QHBoxLayout()
        self.theme_group = QButtonGroup(self)
        self.theme_group.setExclusive(True)
        self.theme_buttons: dict[str, QPushButton] = {}
        for label, value in (("Escuro", "dark"), ("Claro", "light")):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setProperty("themeValue", value)
            button.setChecked(value == self.current_theme)
            button.clicked.connect(lambda _checked=False, selected=value: self._set_theme(selected))
            self.theme_group.addButton(button)
            self.theme_buttons[value] = button
            theme_row.addWidget(button)
        theme_row.addStretch()
        card_layout.addLayout(theme_row)

        card_layout.addWidget(QLabel("Tamanho dos textos"))
        size_grid = QGridLayout()
        size_grid.setHorizontalSpacing(12)
        size_grid.setVerticalSpacing(8)
        size_grid.addWidget(QLabel("Interface"), 0, 0)
        font_row = QHBoxLayout()
        font_row.setSpacing(8)
        self.font_group = QButtonGroup(self)
        self.font_group.setExclusive(True)
        self.font_buttons: dict[int, QPushButton] = {}
        for label, size in FONT_SIZE_PRESETS:
            button = QPushButton(f"{label}  ·  {size}px")
            button.setCheckable(True)
            button.setChecked(size == self.current_font_size)
            button.clicked.connect(
                lambda _checked=False, selected=size: self._set_font_size(selected)
            )
            self.font_group.addButton(button)
            self.font_buttons[size] = button
            font_row.addWidget(button)
        font_row.addStretch()
        size_grid.addLayout(font_row, 0, 1)

        size_grid.addWidget(QLabel("Listagens"), 1, 0)
        list_font_row = QHBoxLayout()
        list_font_row.setSpacing(8)
        self.list_font_group = QButtonGroup(self)
        self.list_font_group.setExclusive(True)
        self.list_font_buttons: dict[int, QPushButton] = {}
        for label, size in LIST_FONT_SIZE_PRESETS:
            button = QPushButton(f"{label}  ·  {size}px")
            button.setCheckable(True)
            button.setChecked(size == self.current_list_font_size)
            button.clicked.connect(
                lambda _checked=False, selected=size: self._set_list_font_size(
                    selected
                )
            )
            self.list_font_group.addButton(button)
            self.list_font_buttons[size] = button
            list_font_row.addWidget(button)
        list_font_row.addStretch()
        size_grid.addLayout(list_font_row, 1, 1)
        card_layout.addLayout(size_grid)
        list_hint = QLabel(
            "As colunas são redistribuídas automaticamente para reduzir a rolagem lateral."
        )
        list_hint.setObjectName("MutedText")
        card_layout.addWidget(list_hint)

        card_layout.addWidget(QLabel("Cor de destaque"))
        colors = QGridLayout()
        colors.setHorizontalSpacing(10)
        colors.setVerticalSpacing(6)
        for index, (label, value) in enumerate(ACCENT_PRESETS):
            button = QPushButton(f"●  {label}")
            button.setStyleSheet(
                f"QPushButton {{ color: {contrast_text_color(value)}; background: {value}; border-color: {value}; }}"
            )
            button.clicked.connect(lambda _checked=False, selected=value: self._set_accent(selected))
            colors.addWidget(button, index // 3, index % 3)
        custom = QPushButton("Escolher outra cor…")
        custom.clicked.connect(self._choose_custom_color)
        colors.addWidget(custom, 2, 0, 1, 3)
        card_layout.addLayout(colors)
        self.preview = QLabel()
        self.preview.setObjectName("MutedText")
        card_layout.addWidget(self.preview)
        root.addWidget(card)
        root.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll)
        self._update_preview()

    def _set_theme(self, theme: str) -> None:
        self.current_theme = theme
        if theme in self.theme_buttons:
            self.theme_buttons[theme].setChecked(True)
        self._emit()

    def _set_accent(self, accent: str) -> None:
        self.current_accent = normalize_accent(accent)
        self._emit()

    def _set_font_size(self, font_size: int) -> None:
        self.current_font_size = normalize_font_size(font_size)
        if self.current_font_size in self.font_buttons:
            self.font_buttons[self.current_font_size].setChecked(True)
        self._emit()

    def _set_list_font_size(self, font_size: int) -> None:
        self.current_list_font_size = normalize_list_font_size(font_size)
        if self.current_list_font_size in self.list_font_buttons:
            self.list_font_buttons[self.current_list_font_size].setChecked(True)
        self._emit()

    def _choose_custom_color(self) -> None:
        color = QColorDialog.getColor(QColor(self.current_accent), self, "Cor de destaque")
        if color.isValid():
            self._set_accent(color.name().upper())

    def _emit(self) -> None:
        self._update_preview()
        self.appearance_changed.emit(
            self.current_theme,
            self.current_accent,
            self.current_font_size,
            self.current_list_font_size,
        )

    def _update_preview(self) -> None:
        theme_label = "Escuro" if self.current_theme == "dark" else "Claro"
        self.preview.setText(
            f"Tema atual: {theme_label}  •  Destaque: {self.current_accent}  •  "
            f"Interface: {self.current_font_size}px  •  "
            f"Listagens: {self.current_list_font_size}px"
        )
