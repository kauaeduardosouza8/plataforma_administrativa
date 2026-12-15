from __future__ import annotations

from datetime import date
import sqlite3
from typing import Mapping

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QInputDialog,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .constants import STATUS_LABELS
from .database import Database, ReturnFilters, ReturnInput, ReturnItemInput
from .formatting import format_currency, format_date, parse_currency
from .nfe_xml import NfeReturnData
from .window_placement import WindowRect, fit_window_rect


class ReturnFiltersDialog(QDialog):
    def __init__(
        self,
        database: Database,
        filters: ReturnFilters,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.database = database
        self._filters = filters
        self.setWindowTitle("Filtrar devoluções")
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(14)
        heading = QLabel("Filtros da listagem")
        heading.setObjectName("Title")
        root.addWidget(heading)
        explanation = QLabel(
            "Combine os critérios abaixo. A pesquisa por texto continua sendo aplicada junto com estes filtros."
        )
        explanation.setObjectName("MutedText")
        explanation.setWordWrap(True)
        root.addWidget(explanation)

        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.from_enabled, self.registered_from = self._date_control(
            "A partir de", filters.registered_from
        )
        self.to_enabled, self.registered_to = self._date_control(
            "Até", filters.registered_to
        )
        form.addRow("Cadastro", self._paired_dates())

        self.supplier = QComboBox()
        self.supplier.addItem("Todos os fornecedores", None)
        for row in database.list_suppliers():
            self.supplier.addItem(str(row["legal_name"]), int(row["id"]))
        self._select_data(self.supplier, filters.supplier_id)
        form.addRow("Fornecedor", self.supplier)

        self.reason = QComboBox()
        self.reason.addItem("Todos os motivos", None)
        for row in database.list_return_reasons():
            self.reason.addItem(str(row["name"]), int(row["id"]))
        self._select_data(self.reason, filters.reason_id)
        form.addRow("Motivo", self.reason)

        self.credit_method = QComboBox()
        self.credit_method.addItem("Todas as formas", None)
        for row in database.list_credit_methods():
            self.credit_method.addItem(str(row["name"]), int(row["id"]))
        self._select_data(self.credit_method, filters.credit_method_id)
        form.addRow("Forma de recebimento", self.credit_method)

        amounts = QWidget()
        amounts_layout = QHBoxLayout(amounts)
        amounts_layout.setContentsMargins(0, 0, 0, 0)
        amounts_layout.setSpacing(8)
        self.minimum_amount = QLineEdit()
        self.minimum_amount.setPlaceholderText("Mínimo")
        self.maximum_amount = QLineEdit()
        self.maximum_amount.setPlaceholderText("Máximo")
        if filters.minimum_amount_cents is not None:
            self.minimum_amount.setText(
                format_currency(filters.minimum_amount_cents).replace("R$", "").strip()
            )
        if filters.maximum_amount_cents is not None:
            self.maximum_amount.setText(
                format_currency(filters.maximum_amount_cents).replace("R$", "").strip()
            )
        amounts_layout.addWidget(self.minimum_amount)
        amounts_layout.addWidget(QLabel("até"))
        amounts_layout.addWidget(self.maximum_amount)
        form.addRow("Valor", amounts)

        self.incomplete_only = QCheckBox(
            "Somente registros com dados essenciais incompletos"
        )
        self.incomplete_only.setChecked(filters.incomplete_only)
        form.addRow("Qualidade", self.incomplete_only)
        root.addLayout(form)

        footer = QHBoxLayout()
        clear_button = QPushButton("Limpar filtros")
        clear_button.clicked.connect(self._clear)
        footer.addWidget(clear_button)
        footer.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        buttons.button(QDialogButtonBox.Ok).setText("Aplicar filtros")
        buttons.button(QDialogButtonBox.Ok).setObjectName("PrimaryButton")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self._validate)
        footer.addWidget(buttons)
        root.addLayout(footer)

    def _date_control(self, label: str, iso_value: str) -> tuple[QCheckBox, QDateEdit]:
        enabled = QCheckBox(label)
        editor = QDateEdit(QDate.currentDate())
        editor.setCalendarPopup(True)
        editor.setDisplayFormat("dd/MM/yyyy")
        if iso_value:
            parsed = QDate.fromString(iso_value, "yyyy-MM-dd")
            if parsed.isValid():
                editor.setDate(parsed)
                enabled.setChecked(True)
        editor.setEnabled(enabled.isChecked())
        enabled.toggled.connect(editor.setEnabled)
        return enabled, editor

    def _paired_dates(self) -> QWidget:
        widget = QWidget()
        layout = QGridLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(8)
        layout.addWidget(self.from_enabled, 0, 0)
        layout.addWidget(self.registered_from, 0, 1)
        layout.addWidget(self.to_enabled, 1, 0)
        layout.addWidget(self.registered_to, 1, 1)
        layout.setColumnStretch(1, 1)
        return widget

    @staticmethod
    def _select_data(combo: QComboBox, value: int | None) -> None:
        if value is not None:
            index = combo.findData(value)
            if index >= 0:
                combo.setCurrentIndex(index)

    def _clear(self) -> None:
        self.from_enabled.setChecked(False)
        self.to_enabled.setChecked(False)
        self.supplier.setCurrentIndex(0)
        self.reason.setCurrentIndex(0)
        self.credit_method.setCurrentIndex(0)
        self.minimum_amount.clear()
        self.maximum_amount.clear()
        self.incomplete_only.setChecked(False)

    def _optional_amount(self, field: QLineEdit) -> int | None:
        if not field.text().strip():
            return None
        return parse_currency(field.text())

    def _validate(self) -> None:
        registered_from = (
            self.registered_from.date().toString("yyyy-MM-dd")
            if self.from_enabled.isChecked()
            else ""
        )
        registered_to = (
            self.registered_to.date().toString("yyyy-MM-dd")
            if self.to_enabled.isChecked()
            else ""
        )
        if registered_from and registered_to and registered_from > registered_to:
            QMessageBox.warning(
                self, "Período inválido", "A data inicial não pode ser posterior à data final."
            )
            return
        try:
            minimum = self._optional_amount(self.minimum_amount)
            maximum = self._optional_amount(self.maximum_amount)
        except ValueError as exc:
            QMessageBox.warning(self, "Valor inválido", str(exc))
            return
        if minimum is not None and maximum is not None and minimum > maximum:
            QMessageBox.warning(
                self, "Faixa inválida", "O valor mínimo não pode superar o valor máximo."
            )
            return
        self._filters = ReturnFilters(
            registered_from=registered_from,
            registered_to=registered_to,
            supplier_id=self.supplier.currentData(),
            reason_id=self.reason.currentData(),
            credit_method_id=self.credit_method.currentData(),
            minimum_amount_cents=minimum,
            maximum_amount_cents=maximum,
            incomplete_only=self.incomplete_only.isChecked(),
        )
        self.accept()

    def values(self) -> ReturnFilters:
        return self._filters


class ReturnFormDialog(QDialog):
    def __init__(
        self,
        database: Database,
        parent: QWidget | None = None,
        record: Mapping | None = None,
        *,
        imported: NfeReturnData | None = None,
        imported_supplier_id: int | None = None,
    ):
        super().__init__(parent)
        self.database = database
        self.record = record
        self.imported = imported
        self._nfe_access_key = (
            str(record["nfe_access_key"])
            if record is not None and "nfe_access_key" in record.keys()
            else imported.access_key
            if imported is not None
            else ""
        )
        self._items: list[ReturnItemInput] = []
        self._editing_item_index: int | None = None
        self.setWindowTitle(
            "Editar devolução"
            if record
            else "Conferir devolução importada"
            if imported
            else "Nova devolução"
        )
        self.setObjectName("ReturnFormDialog")
        self.setMinimumSize(640, 380)
        self.resize(900, 620)
        self.setModal(True)
        self._screen_tracking = False
        # Keep the chosen font and theme; compact only this form's controls.
        self.setStyleSheet("""
QDialog#ReturnFormDialog QLineEdit,
QDialog#ReturnFormDialog QComboBox,
QDialog#ReturnFormDialog QDateEdit,
QDialog#ReturnFormDialog QTextEdit { padding: 4px 8px; }
QDialog#ReturnFormDialog QPushButton { min-height: 30px; padding: 0 12px; }
QScrollArea#ReturnFormScroll { border: none; background: transparent; }
QWidget#ReturnFormBody { background: transparent; }
""")

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        title = QLabel(
            "Editar dados da devolução"
            if record
            else "Conferir devolução importada"
            if imported
            else "Cadastrar devolução"
        )
        title.setObjectName("ListTitle")
        root.addWidget(title)

        self.form_scroll = QScrollArea()
        self.form_scroll.setObjectName("ReturnFormScroll")
        self.form_scroll.setWidgetResizable(True)
        self.form_scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        body.setObjectName("ReturnFormBody")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 4, 0)
        body_layout.setSpacing(8)
        self.form_scroll.setWidget(body)
        root.addWidget(self.form_scroll, 1)
        if imported:
            subtitle = QLabel("Confira os dados da NF-e e preencha os campos faltantes.")
            subtitle.setObjectName("MutedText")
            subtitle.setWordWrap(True)
            body_layout.addWidget(subtitle)

        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(6)
        body_layout.addLayout(form)

        self.registered_on = QDateEdit(QDate.currentDate())
        self.registered_on.setCalendarPopup(True)
        self.registered_on.setDisplayFormat("dd/MM/yyyy")
        self.amount = QLineEdit()
        self.amount.setPlaceholderText("Calculado pelos produtos")
        self.reason = QComboBox()
        self.reason.setEditable(False)
        self.supplier = QComboBox()
        self.supplier.setEditable(False)
        for combo in (self.reason, self.supplier):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(16)
            combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._populate_registries()
        self.protocol = QLineEdit()
        self.protocol.setPlaceholderText("Opcional")
        self.origin_invoice = QLineEdit()
        self.return_invoice = QLineEdit()
        self.notes = QTextEdit()
        self.notes.setPlaceholderText("Informações adicionais (opcional)")
        self.notes.setFixedHeight(56)

        self._add_field(form, 0, 0, "Data do cadastro", self.registered_on)
        self._add_field(form, 0, 1, "Fornecedor", self.supplier)
        self._add_field(form, 0, 2, "Motivo", self.reason)
        self._add_field(form, 1, 0, "Protocolo", self.protocol)
        self._add_field(form, 1, 1, "Nota fiscal de origem", self.origin_invoice)
        self._add_field(form, 1, 2, "Nº da nota de devolução", self.return_invoice)
        form.setColumnStretch(0, 1)
        form.setColumnStretch(1, 2)
        form.setColumnStretch(2, 2)

        body_layout.addWidget(self._build_products_card(), 1)

        lower_form = QGridLayout()
        lower_form.setHorizontalSpacing(12)
        lower_form.setVerticalSpacing(6)
        self._add_field(lower_form, 0, 0, "Valor total da devolução", self.amount)
        self._add_field(lower_form, 0, 1, "Observações", self.notes)
        lower_form.setColumnStretch(0, 1)
        lower_form.setColumnStretch(1, 2)
        body_layout.addLayout(lower_form)

        # The footer stays outside the scroll area, even on a small monitor.
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Save)
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        save_button = buttons.button(QDialogButtonBox.Save)
        save_button.setText("Salvar devolução")
        save_button.setObjectName("PrimaryButton")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self._validate_and_accept)
        root.addWidget(buttons)

        if record:
            self._populate(record)
        elif imported:
            self._populate_import(imported, imported_supplier_id)
        if imported:
            self.reason.setFocus()
        else:
            self.item_description.setFocus()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        handle = self.windowHandle()
        if handle is not None and not self._screen_tracking:
            handle.screenChanged.connect(self._fit_to_screen)
            self._screen_tracking = True
        QTimer.singleShot(0, self._fit_to_screen)

    def _fit_to_screen(self, *_args) -> None:
        screen = self.screen()
        if screen is None:
            return
        available = screen.availableGeometry()
        frame = self.frameGeometry()
        extra_width = max(0, frame.width() - self.width())
        extra_height = max(0, frame.height() - self.height())
        parent = self.parentWidget()
        center = parent.frameGeometry().center() if parent is not None else available.center()
        fitted = fit_window_rect(
            WindowRect(
                center.x() - frame.width() // 2,
                center.y() - frame.height() // 2,
                frame.width(),
                frame.height(),
            ),
            WindowRect(available.x(), available.y(), available.width(), available.height()),
            minimum_width=640 + extra_width,
            minimum_height=380 + extra_height,
        )
        width = max(1, fitted.width - extra_width)
        height = max(1, fitted.height - extra_height)
        self.setMinimumSize(min(640, width), min(380, height))
        self.resize(width, height)
        self.move(fitted.x, fitted.y)

    @staticmethod
    def _add_field(layout: QGridLayout, row: int, column: int, label: str, widget: QWidget, span: int = 1) -> None:
        container = QWidget()
        inner = QVBoxLayout(container)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(3)
        inner.addWidget(QLabel(label))
        inner.addWidget(widget)
        layout.addWidget(container, row, column, 1, span)

    def _populate(self, record: Mapping) -> None:
        date_value = QDate.fromString(str(record["registered_on"]), "yyyy-MM-dd")
        if date_value.isValid():
            self.registered_on.setDate(date_value)
        self.amount.setText(
            format_currency(record["amount_cents"], str(record["amount_original"])).replace("R$ ", "")
        )
        reason_index = self.reason.findData(record["reason_id"])
        supplier_index = self.supplier.findData(record["supplier_id"])
        if reason_index >= 0:
            self.reason.setCurrentIndex(reason_index)
        if supplier_index >= 0:
            self.supplier.setCurrentIndex(supplier_index)
        self.protocol.setText(str(record["protocol"]))
        self.origin_invoice.setText(str(record["origin_invoice"]))
        self.return_invoice.setText(str(record["return_invoice"]))
        self.notes.setPlainText(str(record["notes"]))
        rows = self.database.list_return_items(int(record["id"]))
        self._items = [
            ReturnItemInput(
                description=str(item["description"]),
                quantity=str(item["quantity"]),
                unit=str(item["unit"]),
                amount_cents=item["amount_cents"],
                amount_original=str(item["amount_original"]),
            )
            for item in rows
        ]
        self._refresh_products_table()

    def _build_products_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("ContentCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        heading = QLabel(
            "Produtos importados da NF-e" if self.imported else "Produtos da devolução"
        )
        heading.setStyleSheet("font-weight: 650;")
        layout.addWidget(heading)

        editor = QGridLayout()
        editor.setHorizontalSpacing(9)
        editor.setVerticalSpacing(5)
        self.item_description = QLineEdit()
        self.item_description.setPlaceholderText("Descrição do produto")
        self.item_quantity = QLineEdit()
        self.item_quantity.setPlaceholderText("Ex.: 1 ou 0,5")
        self.item_quantity.setMaximumWidth(100)
        self.item_unit = QLineEdit()
        self.item_unit.setPlaceholderText("UND")
        self.item_unit.setMaximumWidth(70)
        self.item_amount = QLineEdit()
        self.item_amount.setPlaceholderText("Ex.: 159,90")
        self.item_amount.setMaximumWidth(120)
        editor.addWidget(QLabel("Descrição"), 0, 0)
        editor.addWidget(QLabel("Quantidade"), 0, 1)
        editor.addWidget(QLabel("Unidade"), 0, 2)
        editor.addWidget(QLabel("Valor"), 0, 3)
        editor.addWidget(self.item_description, 1, 0)
        editor.addWidget(self.item_quantity, 1, 1)
        editor.addWidget(self.item_unit, 1, 2)
        editor.addWidget(self.item_amount, 1, 3)
        self.add_item_button = QPushButton("Adicionar produto")
        self.add_item_button.setObjectName("PrimaryButton")
        self.add_item_button.clicked.connect(self._add_or_update_item)
        editor.addWidget(self.add_item_button, 1, 4)
        editor.setColumnStretch(0, 1)
        layout.addLayout(editor)

        self.products_table = QTableWidget(0, 4)
        self.products_table.setMinimumHeight(128)
        self.products_table.setHorizontalHeaderLabels(
            ("Produto", "Quantidade", "Unidade", "Valor")
        )
        self.products_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.products_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.products_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.products_table.verticalHeader().setVisible(False)
        self.products_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.products_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.products_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.products_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.products_table.doubleClicked.connect(self._edit_selected_item)
        layout.addWidget(self.products_table, 1)

        actions = QHBoxLayout()
        self.items_caption = QLabel("Nenhum produto adicionado")
        self.items_caption.setObjectName("MutedText")
        actions.addWidget(self.items_caption)
        actions.addStretch()
        edit = QPushButton("Editar selecionado")
        edit.clicked.connect(self._edit_selected_item)
        actions.addWidget(edit)
        remove = QPushButton("Remover selecionado")
        remove.clicked.connect(self._remove_selected_item)
        actions.addWidget(remove)
        layout.addLayout(actions)
        return card

    def _populate_import(
        self, imported: NfeReturnData, supplier_id: int | None
    ) -> None:
        date_value = QDate.fromString(imported.issued_on, "yyyy-MM-dd")
        if date_value.isValid():
            self.registered_on.setDate(date_value)
        self._items = [
            ReturnItemInput(
                description=item.description,
                quantity=item.quantity,
                unit=item.unit,
                amount_cents=item.total_cents,
                amount_original=(
                    format_currency(item.total_cents).replace("R$ ", "")
                    if item.total_cents is not None
                    else ""
                ),
            )
            for item in imported.items
        ]
        self._refresh_products_table()
        self.amount.setText(imported.total_text)
        self.return_invoice.setText(imported.invoice_number)
        self.origin_invoice.setText(imported.original_invoice)
        supplier_index = self.supplier.findData(supplier_id)
        if supplier_index >= 0:
            self.supplier.setCurrentIndex(supplier_index)
        self.reason.setPlaceholderText("Selecione o motivo")
        self.reason.setCurrentIndex(-1)
        if imported.access_key:
            self.notes.setPlainText(f"Chave da NF-e importada: {imported.access_key}")

    def _add_or_update_item(self) -> None:
        description = self.item_description.text().strip()
        quantity = self.item_quantity.text().strip()
        if not description:
            QMessageBox.warning(self, "Produto incompleto", "Informe a descrição do produto.")
            self.item_description.setFocus()
            return
        if not quantity:
            QMessageBox.warning(self, "Produto incompleto", "Informe a quantidade do produto.")
            self.item_quantity.setFocus()
            return
        try:
            amount_cents = parse_currency(self.item_amount.text())
        except ValueError as exc:
            QMessageBox.warning(self, "Valor inválido", str(exc))
            self.item_amount.setFocus()
            return
        item = ReturnItemInput(
            description=description,
            quantity=quantity,
            unit=self.item_unit.text().strip(),
            amount_cents=amount_cents,
            amount_original=self.item_amount.text().strip(),
        )
        if self._editing_item_index is None:
            self._items.append(item)
        else:
            self._items[self._editing_item_index] = item
        self._clear_item_editor()
        self._refresh_products_table()
        self._recalculate_total()

    def _selected_item_index(self) -> int | None:
        rows = self.products_table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def _edit_selected_item(self, *_args) -> None:
        index = self._selected_item_index()
        if index is None:
            QMessageBox.information(self, "Selecione um produto", "Selecione o produto que deseja editar.")
            return
        item = self._items[index]
        self._editing_item_index = index
        self.item_description.setText(item.description)
        self.item_quantity.setText(item.quantity)
        self.item_unit.setText(item.unit)
        self.item_amount.setText(
            format_currency(item.amount_cents, item.amount_original).replace("R$ ", "")
        )
        self.add_item_button.setText("Atualizar produto")
        self.item_description.setFocus()
        self.item_description.selectAll()

    def _remove_selected_item(self) -> None:
        index = self._selected_item_index()
        if index is None:
            QMessageBox.information(self, "Selecione um produto", "Selecione o produto que deseja remover.")
            return
        self._items.pop(index)
        self._clear_item_editor()
        self._refresh_products_table()
        self._recalculate_total()

    def _clear_item_editor(self) -> None:
        self._editing_item_index = None
        for field in (
            self.item_description,
            self.item_quantity,
            self.item_unit,
            self.item_amount,
        ):
            field.clear()
        self.add_item_button.setText("Adicionar produto")

    def _refresh_products_table(self) -> None:
        self.products_table.setRowCount(len(self._items))
        for row, item in enumerate(self._items):
            values = (
                item.description,
                item.quantity,
                item.unit or "—",
                format_currency(item.amount_cents, item.amount_original),
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column in (1, 3):
                    cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.products_table.setItem(row, column, cell)
        count = len(self._items)
        self.items_caption.setText(
            f"{count} produto{'s' if count != 1 else ''} nesta devolução"
            if count
            else "Nenhum produto adicionado"
        )
        if count:
            self.products_table.selectRow(min(count - 1, self.products_table.rowCount() - 1))

    def _recalculate_total(self) -> None:
        if self.imported or (self.record and str(self.record["source"]) == "XML"):
            return
        if not self._items:
            self.amount.clear()
            return
        if any(item.amount_cents is None for item in self._items):
            return
        total = sum(int(item.amount_cents or 0) for item in self._items)
        self.amount.setText(format_currency(total).replace("R$ ", ""))

    def _validate_and_accept(self) -> None:
        required = (
            (self.reason.currentText(), "Informe o motivo."),
            (self.supplier.currentText(), "Informe o fornecedor."),
            (self.origin_invoice.text(), "Informe a nota fiscal de origem."),
            (self.return_invoice.text(), "Informe o número da nota de devolução."),
        )
        for value, message in required:
            if not value.strip():
                QMessageBox.warning(self, "Campo obrigatório", message)
                return
        if not self._items:
            QMessageBox.warning(
                self, "Produtos necessários", "Adicione ao menos um produto à devolução."
            )
            self.item_description.setFocus()
            return
        if any(
            field.text().strip()
            for field in (
                self.item_description,
                self.item_quantity,
                self.item_unit,
                self.item_amount,
            )
        ):
            QMessageBox.warning(
                self,
                "Produto não adicionado",
                "Conclua a inclusão do produto usando o botão Adicionar ou Atualizar produto.",
            )
            return
        if self.reason.currentData() is None:
            QMessageBox.warning(
                self,
                "Motivo não cadastrado",
                "Cadastre um motivo de devolução antes de salvar.",
            )
            return
        if self.supplier.currentData() is None:
            QMessageBox.warning(
                self,
                "Fornecedor não cadastrado",
                "Cadastre um fornecedor antes de salvar.",
            )
            return
        try:
            parse_currency(self.amount.text())
        except ValueError as exc:
            if not (
                self.record
                and self.record["amount_cents"] is None
                and self.amount.text().strip() == str(self.record["amount_original"]).strip()
            ):
                QMessageBox.warning(self, "Valor inválido", str(exc))
                return
        self.accept()

    def return_input(self) -> ReturnInput:
        try:
            amount_cents = parse_currency(self.amount.text())
            amount_original = self.amount.text().strip()
        except ValueError:
            amount_cents = None
            amount_original = self.amount.text().strip()
        descriptions = "; ".join(item.description for item in self._items)
        quantities = "; ".join(
            f"{item.quantity} {item.unit}".strip() for item in self._items
        )
        return ReturnInput(
            registered_on=self.registered_on.date().toString("yyyy-MM-dd"),
            product_description=descriptions,
            quantity=quantities,
            amount_cents=amount_cents,
            amount_original=amount_original,
            reason=self.reason.currentText(),
            supplier=self.supplier.currentText(),
            protocol=self.protocol.text(),
            origin_invoice=self.origin_invoice.text(),
            return_invoice=self.return_invoice.text(),
            notes=self.notes.toPlainText(),
            supplier_id=int(self.supplier.currentData()),
            reason_id=int(self.reason.currentData()),
            items=tuple(self._items),
            nfe_access_key=self._nfe_access_key,
        )

    def _populate_registries(self) -> None:
        self.supplier.clear()
        suppliers = self.database.list_suppliers()
        if not suppliers:
            self.supplier.addItem("Cadastre um fornecedor primeiro", None)
        else:
            for supplier in suppliers:
                self.supplier.addItem(str(supplier["legal_name"]), int(supplier["id"]))
        self.reason.clear()
        reasons = self.database.list_return_reasons()
        if not reasons:
            self.reason.addItem("Cadastre um motivo primeiro", None)
        else:
            for reason in reasons:
                self.reason.addItem(str(reason["name"]), int(reason["id"]))


class TransitionDialog(QDialog):
    def __init__(
        self,
        database: Database,
        title: str,
        description: str,
        *,
        credit: bool = False,
        remaining_cents: int | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.database = database
        self.credit = credit
        self.remaining_cents = remaining_cents
        self._credit_amount_cents: int | None = None
        self.setWindowTitle(title)
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(14)
        heading = QLabel(title)
        heading.setObjectName("Title")
        root.addWidget(heading)
        copy = QLabel(description)
        copy.setObjectName("MutedText")
        copy.setWordWrap(True)
        root.addWidget(copy)

        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.event_date = QDateEdit(QDate.currentDate())
        self.event_date.setCalendarPopup(True)
        self.event_date.setDisplayFormat("dd/MM/yyyy")
        form.addRow("Data", self.event_date)
        self.credit_method = QComboBox()
        self.credit_method.setPlaceholderText("Selecione a forma de recebimento")
        if credit:
            method_row = QWidget()
            method_layout = QHBoxLayout(method_row)
            method_layout.setContentsMargins(0, 0, 0, 0)
            method_layout.setSpacing(8)
            method_layout.addWidget(self.credit_method, 1)
            self.new_credit_method_button = QPushButton("+ Cadastrar nova")
            self.new_credit_method_button.setToolTip("Cadastrar outra forma de recebimento")
            self.new_credit_method_button.clicked.connect(self._create_credit_method)
            method_layout.addWidget(self.new_credit_method_button)
            form.addRow(QLabel("Forma de recebimento"))
            form.addRow(method_row)
            self._populate_credit_methods()
            self.credit_amount = QLineEdit()
            self.credit_amount.setPlaceholderText("0,00")
            if remaining_cents is not None:
                self.credit_amount.setText(
                    format_currency(remaining_cents).replace("R$", "").strip()
                )
                self.credit_amount.setToolTip(
                    f"Saldo pendente: {format_currency(remaining_cents)}"
                )
            form.addRow("Valor recebido", self.credit_amount)
            self.credit_reference = QLineEdit()
            self.credit_reference.setPlaceholderText(
                "Nº do boleto, comprovante ou referência opcional"
            )
            form.addRow("Referência", self.credit_reference)
        self.details = QTextEdit()
        self.details.setFixedHeight(74)
        self.details.setPlaceholderText("Observação opcional")
        form.addRow("Observação", self.details)
        root.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        ok = buttons.button(QDialogButtonBox.Ok)
        ok.setText("Confirmar")
        ok.setObjectName("SuccessButton")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self._validate)
        root.addWidget(buttons)

    def _validate(self) -> None:
        if self.credit and self.credit_method.currentData() is None:
            QMessageBox.warning(self, "Forma necessária", "Selecione como o crédito foi recebido.")
            return
        if self.credit:
            try:
                amount = parse_currency(self.credit_amount.text())
            except ValueError as exc:
                QMessageBox.warning(self, "Valor inválido", str(exc))
                self.credit_amount.setFocus()
                return
            if self.remaining_cents is not None and amount > self.remaining_cents:
                QMessageBox.warning(
                    self,
                    "Valor acima do saldo",
                    f"O valor informado excede o saldo pendente de {format_currency(self.remaining_cents)}.",
                )
                self.credit_amount.setFocus()
                return
            self._credit_amount_cents = amount
        self.accept()

    def _populate_credit_methods(self, selected_id: int | None = None) -> None:
        self.credit_method.clear()
        for method in self.database.list_credit_methods():
            self.credit_method.addItem(str(method["name"]), int(method["id"]))
        if selected_id is not None:
            self.credit_method.setCurrentIndex(self.credit_method.findData(selected_id))
        else:
            self.credit_method.setCurrentIndex(-1)

    def _create_credit_method(self) -> None:
        name, accepted = QInputDialog.getText(
            self, "Nova forma de recebimento", "Nome da forma de recebimento"
        )
        if not accepted:
            return
        try:
            method_id = self.database.create_credit_method(name)
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Não foi possível cadastrar", str(exc))
            return
        self._populate_credit_methods(method_id)

    def values(self) -> tuple[str, str, int | None, int | None, str]:
        return (
            self.event_date.date().toString("yyyy-MM-dd"),
            self.details.toPlainText().strip(),
            int(self.credit_method.currentData()) if self.credit_method.currentData() is not None else None,
            self._credit_amount_cents if self.credit else None,
            self.credit_reference.text().strip() if self.credit else "",
        )


class DetailsDialog(QDialog):
    def __init__(self, database: Database, record: Mapping, parent: QWidget | None = None):
        super().__init__(parent)
        self.database = database
        self.return_id = int(record["id"])
        self.setWindowTitle("Detalhes da devolução")
        self.resize(820, 700)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(15)

        item_count = int(record["item_count"] or 0)
        title = QLabel(
            f"Devolução #{record['id']}  •  {item_count} "
            f"{'produto' if item_count == 1 else 'produtos'}"
        )
        title.setObjectName("Title")
        title.setWordWrap(True)
        root.addWidget(title)
        stage = QLabel(STATUS_LABELS[str(record["status"])])
        stage.setObjectName("Badge")
        stage.setMaximumWidth(190)
        root.addWidget(stage)

        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(9)
        balance = database.credit_balance(self.return_id)
        details = (
            ("Cadastro", format_date(record["registered_on"])),
            ("Fornecedor", record["supplier_display"]),
            ("Valor", format_currency(record["amount_cents"], record["amount_original"])),
            ("Motivo", record["reason_display"]),
            ("Protocolo", record["protocol"] or "—"),
            ("NF de origem", record["origin_invoice"] or "—"),
            ("NF de devolução", record["return_invoice"] or "—"),
            ("Data da coleta", format_date(record["collected_on"])),
            ("Data do último crédito", format_date(record["credit_received_on"])),
            ("Forma / referência do crédito", record["credit_reference"] or "—"),
            ("Crédito recebido", format_currency(balance["received_cents"])),
            ("Saldo pendente", format_currency(balance["remaining_cents"])),
            ("Origem do registro", record["source"]),
        )
        for index, (label, value) in enumerate(details):
            row = index // 2
            column = (index % 2) * 2
            label_widget = QLabel(label)
            label_widget.setObjectName("CardCaption")
            value_widget = QLabel(str(value))
            value_widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value_widget.setWordWrap(True)
            grid.addWidget(label_widget, row, column)
            grid.addWidget(value_widget, row, column + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        root.addLayout(grid)

        root.addWidget(QLabel("Produtos desta devolução"))
        product_rows = database.list_return_items(int(record["id"]))
        products = QTableWidget(len(product_rows), 4)
        products.setHorizontalHeaderLabels(("Produto", "Quantidade", "Unidade", "Valor"))
        products.verticalHeader().setVisible(False)
        products.setEditTriggers(QAbstractItemView.NoEditTriggers)
        products.setSelectionBehavior(QAbstractItemView.SelectRows)
        products.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        products.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        products.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        products.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        for row_index, item in enumerate(product_rows):
            values = (
                item["description"],
                item["quantity"],
                item["unit"] or "—",
                format_currency(item["amount_cents"], item["amount_original"]),
            )
            for column, value in enumerate(values):
                products.setItem(row_index, column, QTableWidgetItem(str(value)))
        products.setFixedHeight(min(190, 42 + (len(product_rows) * 31)))
        root.addWidget(products)

        if record["notes"]:
            root.addWidget(QLabel("Observações"))
            notes = QLabel(str(record["notes"]))
            notes.setObjectName("MutedText")
            notes.setWordWrap(True)
            notes.setTextInteractionFlags(Qt.TextSelectableByMouse)
            root.addWidget(notes)

        receipts = database.list_credit_receipts(self.return_id)
        if receipts:
            receipt_heading = QHBoxLayout()
            receipt_heading.addWidget(QLabel("Recebimentos de crédito"))
            receipt_heading.addStretch()
            reverse_button = QPushButton("Estornar selecionado")
            reverse_button.setToolTip(
                "Preserva o lançamento e reabre o saldo da devolução"
            )
            reverse_button.clicked.connect(self._reverse_selected_receipt)
            receipt_heading.addWidget(reverse_button)
            root.addLayout(receipt_heading)
            self.receipts_table = QTableWidget(len(receipts), 6)
            self.receipts_table.setHorizontalHeaderLabels(
                ("Data", "Forma", "Valor", "Referência", "Situação", "Observação")
            )
            self.receipts_table.verticalHeader().setVisible(False)
            self.receipts_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            self.receipts_table.setSelectionBehavior(QAbstractItemView.SelectRows)
            self.receipts_table.setSelectionMode(QAbstractItemView.SingleSelection)
            for row_index, receipt in enumerate(receipts):
                values = (
                    format_date(receipt["received_on"]),
                    receipt["method_snapshot"],
                    format_currency(receipt["amount_cents"]),
                    receipt["reference"] or "—",
                    "Estornado" if receipt["reversed_at"] else "Ativo",
                    receipt["reversal_reason"]
                    if receipt["reversed_at"]
                    else receipt["notes"] or "—",
                )
                for column, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    if column == 0:
                        item.setData(Qt.UserRole, int(receipt["id"]))
                        item.setData(Qt.UserRole + 1, receipt["reversed_at"] is not None)
                    self.receipts_table.setItem(row_index, column, item)
            self.receipts_table.horizontalHeader().setStretchLastSection(True)
            self.receipts_table.setFixedHeight(min(180, 42 + len(receipts) * 31))
            root.addWidget(self.receipts_table)

        root.addWidget(QLabel("Histórico de movimentações"))
        history = database.history_for(int(record["id"]))
        table = QTableWidget(len(history), 4)
        table.setHorizontalHeaderLabels(["Data", "Etapa anterior", "Nova etapa", "Detalhes"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        for row_index, event in enumerate(history):
            values = (
                format_date(event["event_date"]),
                STATUS_LABELS.get(event["previous_status"], "Cadastro"),
                STATUS_LABELS.get(event["new_status"], event["new_status"]),
                event["details"] or "—",
            )
            for column, value in enumerate(values):
                table.setItem(row_index, column, QTableWidgetItem(str(value)))
        table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(table, 1)

        close_button = QPushButton("Fechar")
        close_button.clicked.connect(self.accept)
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(close_button)
        root.addLayout(footer)

    def _reverse_selected_receipt(self) -> None:
        rows = self.receipts_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(
                self, "Selecione um recebimento", "Selecione uma linha para estornar."
            )
            return
        first = self.receipts_table.item(rows[0].row(), 0)
        if bool(first.data(Qt.UserRole + 1)):
            QMessageBox.information(
                self, "Recebimento estornado", "Este lançamento já está estornado."
            )
            return
        reason, accepted = QInputDialog.getText(
            self,
            "Motivo do estorno",
            "Informe por que este recebimento deve ser estornado:",
        )
        if not accepted:
            return
        try:
            self.database.reverse_credit_receipt(int(first.data(Qt.UserRole)), reason)
        except (ValueError, LookupError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Não foi possível estornar", str(exc))
            return
        QMessageBox.information(
            self,
            "Recebimento estornado",
            "O lançamento foi preservado como estornado e o saldo foi recalculado.",
        )
        self.accept()
