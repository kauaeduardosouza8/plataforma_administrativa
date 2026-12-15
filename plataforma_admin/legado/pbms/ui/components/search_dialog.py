"""
PBMS Tracker — Search & Add Medication Dialog
Modal dialog for searching catalog by name, active principle, or EAN barcode
and enqueuing into the pending replenishment queue.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, QEvent, QTimer, Signal
from PySide6.QtWidgets import QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from plataforma_admin.legado.pbms.app.database import get_connection
from plataforma_admin.legado.pbms.app.models import PendingItem, Product
from plataforma_admin.legado.pbms.app.repositories import ProductRepository
from plataforma_admin.legado.pbms.app.services import QueueService
from plataforma_admin.legado.pbms.ui.components.product_dialog import ProductDialog


class SearchDialog(QDialog):
    """
    Search and addition dialog for PBM queue.
    Enables instant search across product description, active principle, and EAN barcode.
    Provides immediate creation path if the medication is not yet in catalog.
    """

    item_added = Signal(object)        # Emits PendingItem
    product_selected = Signal(object)  # Emits Product

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        conn: Optional[sqlite3.Connection] = None,
        queue_service: Optional[QueueService] = None,
        product_repo: Optional[ProductRepository] = None,
    ):
        super().__init__(parent)
        self.conn = conn or (queue_service.conn if queue_service else get_connection())
        self.product_repo = product_repo or ProductRepository(self.conn)
        self.queue_service = queue_service or QueueService(self.conn, product_repo=self.product_repo)

        self._added_item: Optional[PendingItem] = None
        self._selected_product: Optional[Product] = None
        self._current_products: List[Product] = []

        self.setWindowTitle("Adicionar Medicamento à Fila de Reposição")
        self.setMinimumSize(560, 520)
        self.resize(640, 600)
        self.setSizeGripEnabled(True)
        self.setModal(True)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self._execute_search)

        self._setup_ui()
        self._execute_search()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(12)

        # Header / Instruction
        header_label = QLabel("Buscar medicamento pelo nome:", self)
        header_label.setStyleSheet("font-weight: 600; font-size: 11pt;")
        main_layout.addWidget(header_label)

        # Search Bar Row
        search_row = QHBoxLayout()
        search_row.setSpacing(8)

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Digite o nome do medicamento...")
        self.search_edit.setToolTip("Enter ou seta para baixo abre os resultados")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._on_search_text_changed)
        self.search_edit.returnPressed.connect(self._search_and_focus_results)
        self.search_edit.installEventFilter(self)
        search_row.addWidget(self.search_edit, 1)

        self.search_btn = QPushButton("Buscar", self)
        self.search_btn.clicked.connect(self._execute_search)
        search_row.addWidget(self.search_btn)

        self.new_product_btn = QPushButton("+ Cadastrar Novo", self)
        self.new_product_btn.setToolTip("Cadastrar um medicamento não encontrado e adicioná-lo à fila.")
        self.new_product_btn.clicked.connect(self._open_new_product_dialog)
        self.btn_register_new = self.new_product_btn
        search_row.addWidget(self.new_product_btn)

        main_layout.addLayout(search_row)

        # Results Table — only "Descrição / Medicamento" visible
        self.table = QTableWidget(self)
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "Código",
            "Código EAN",
            "Descrição / Medicamento",
            "Princípio Ativo",
            "Fabricante",
            "Preço Venda",
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setToolTip("Setas para escolher; Enter segue para a quantidade")
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        self.table.installEventFilter(self)

        # Show only the description column; the others remain for data storage
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnHidden(0, True)   # Código
        self.table.setColumnHidden(1, True)   # Código EAN
        self.table.setColumnHidden(3, True)   # Princípio Ativo
        self.table.setColumnHidden(4, True)   # Fabricante
        self.table.setColumnHidden(5, True)   # Preço Venda

        # Guarantee the results list never collapses when the window is small
        # or when extra rows (sale date) appear during the add workflow.
        self.table.setMinimumHeight(240)
        main_layout.addWidget(self.table, 1)

        # Sale details: request the date only after product and quantity.
        sale_details_row = QHBoxLayout()
        sale_details_row.setSpacing(14)

        # 1. Quantidade vendida (caixa de texto)
        qty_box = QHBoxLayout()
        qty_box.setSpacing(6)
        qty_lbl = QLabel("Qtd Vendida:", self)
        qty_lbl.setStyleSheet("font-weight: 600;")
        self.qty_edit = QLineEdit("1", self)
        self.qty_edit.setFixedWidth(65)
        self.qty_edit.setMinimumHeight(28)
        self.qty_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qty_edit.setPlaceholderText("Qtd")
        self.qty_edit.setToolTip("Digite a quantidade vendida; Enter abre o campo de data")
        self.qty_edit.installEventFilter(self)
        self.qty_edit.textEdited.connect(self._reset_date_entry)
        qty_box.addWidget(qty_lbl)
        qty_box.addWidget(self.qty_edit)
        sale_details_row.addLayout(qty_box)

        # 2. Initially hidden, empty date field ready for keyboard entry.
        self.date_box = QWidget(self)
        date_box = QHBoxLayout(self.date_box)
        date_box.setContentsMargins(0, 0, 0, 0)
        date_box.setSpacing(6)
        date_lbl = QLabel("Data da Venda:", self)
        date_lbl.setStyleSheet("font-weight: 600;")
        self.date_edit = QLineEdit(self.date_box)
        self.date_edit.setFixedWidth(110)
        self.date_edit.setMinimumHeight(28)
        self.date_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.date_edit.setPlaceholderText("DD/MM/AAAA")
        self.date_edit.setToolTip("Digite DD/MM/AAAA ou DDMMAAAA; Enter grava o lançamento")
        self.date_edit.installEventFilter(self)
        date_box.addWidget(date_lbl)
        date_box.addWidget(self.date_edit)
        sale_details_row.addWidget(self.date_box)
        self.date_box.hide()

        sale_details_row.addStretch(1)
        main_layout.addLayout(sale_details_row)

        # Queue notes input
        notes_row = QHBoxLayout()
        notes_label = QLabel("Observações (opcional):", self)
        self.notes_edit = QLineEdit(self)
        self.notes_edit.setPlaceholderText("Ex: Cupom PBM nº 12345, cliente aguarda reposição com urgência...")
        self.notes_edit.setMinimumHeight(28)
        self.notes_edit.installEventFilter(self)
        notes_row.addWidget(notes_label)
        notes_row.addWidget(self.notes_edit, 1)
        main_layout.addLayout(notes_row)

        # Bottom Bar: Results count + Action buttons
        bottom_layout = QHBoxLayout()

        self.count_label = QLabel("0 produtos encontrados", self)
        self.count_label.setProperty("class", "text-muted")
        bottom_layout.addWidget(self.count_label)

        bottom_layout.addStretch()

        self.cancel_btn = QPushButton("Fechar", self)
        self.cancel_btn.clicked.connect(self.reject)
        bottom_layout.addWidget(self.cancel_btn)

        self.add_btn = QPushButton("+ Adicionar à Fila", self)
        self.add_btn.setProperty("primary", "true")
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self.confirm_selection)
        bottom_layout.addWidget(self.add_btn)

        main_layout.addLayout(bottom_layout)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.search_edit.setFocus()

    def _ensure_table_visible(self) -> None:
        """Grow the dialog (within the screen) so the results list stays visible."""
        layout = self.layout()
        if layout is None:
            return
        layout.activate()
        needed = layout.minimumSize()
        width = max(self.width(), needed.width())
        height = max(self.height(), needed.height())
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            width = min(width, avail.width())
            height = min(height, avail.height())
        if (width, height) != (self.width(), self.height()):
            self.resize(width, height)
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.table.scrollTo(rows[0])

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._ensure_table_visible()

    def _reset_date_entry(self) -> None:
        self.date_box.hide()
        self.date_edit.clear()
        self.add_btn.setText("+ Adicionar à Fila")

    def _focus_quantity(self) -> None:
        if self.table.selectionModel().selectedRows():
            self.qty_edit.setFocus()
            self.qty_edit.selectAll()

    def _search_and_focus_results(self) -> None:
        self._search_timer.stop()
        self._execute_search()
        self._focus_first_result()

    def _focus_first_result(self) -> None:
        if self.table.rowCount():
            self.table.setFocus()
            if not self.table.selectionModel().selectedRows():
                self.table.selectRow(0)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.KeyPress:
            if watched is self.search_edit and event.key() == Qt.Key.Key_Down:
                self._search_and_focus_results()
                return True
            if watched is self.table and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._focus_quantity()
                return True
            if watched in (self.qty_edit, self.date_edit, self.notes_edit) and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.confirm_selection()
                return True
        return super().eventFilter(watched, event)

    def _on_search_text_changed(self, text: str) -> None:
        self._reset_date_entry()
        self._search_timer.stop()
        self._search_timer.start()

    def _execute_search(self) -> None:
        """Queries product repository and updates table view."""
        query = self.search_edit.text().strip()
        try:
            if query:
                self._current_products = self.product_repo.search(query, limit=100)
            else:
                self._current_products = self.product_repo.list_all(limit=100)
        except Exception as exc:
            self._current_products = []
            self._populate_table([])
            self.count_label.setText("Falha ao consultar produtos. Tente buscar novamente.")
            self.count_label.setToolTip(str(exc))
            return

        self._populate_table(self._current_products)

    def _populate_table(self, products: List[Product]) -> None:
        self.table.setRowCount(len(products))
        for row_idx, p in enumerate(products):
            code_item = QTableWidgetItem(str(p.code))
            code_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            code_item.setData(Qt.ItemDataRole.UserRole, p.code)

            ean_item = QTableWidgetItem(p.ean or "-")
            ean_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            desc_item = QTableWidgetItem(p.description)
            active_item = QTableWidgetItem(p.active_principle or "-")
            manuf_item = QTableWidgetItem(p.manufacturer or "-")

            price_str = f"R$ {p.sale_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            price_item = QTableWidgetItem(price_str)
            price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            self.table.setItem(row_idx, 0, code_item)
            self.table.setItem(row_idx, 1, ean_item)
            self.table.setItem(row_idx, 2, desc_item)
            self.table.setItem(row_idx, 3, active_item)
            self.table.setItem(row_idx, 4, manuf_item)
            self.table.setItem(row_idx, 5, price_item)

        self.table.clearSelection()

        total = len(products)
        self.count_label.setText(f"{total} produto encontrado" if total == 1 else f"{total} produtos encontrados")
        self.add_btn.setEnabled(False)

    def _on_selection_changed(self) -> None:
        self._reset_date_entry()
        selected_rows = self.table.selectionModel().selectedRows()
        self.add_btn.setEnabled(len(selected_rows) > 0)

    def _on_row_double_clicked(self, row: int, col: int) -> None:
        self._focus_quantity()

    @property
    def qty_spin(self):
        """Backward compatibility helper for tests or external callers."""
        class _SpinBoxCompat:
            def __init__(self, edit: QLineEdit):
                self._edit = edit
            def value(self) -> int:
                try:
                    return int(self._edit.text().strip())
                except Exception:
                    return 1
            def setValue(self, v: int) -> None:
                self._edit.setText(str(v))
        return _SpinBoxCompat(self.qty_edit)

    def _validate_quantity(self) -> Optional[int]:
        """Validate quantity before requesting the sale date."""
        qty_text = self.qty_edit.text().strip()
        if not qty_text:
            QMessageBox.warning(
                self,
                "Quantidade Obrigatória",
                "Por favor, digite a quantidade vendida (número inteiro maior que zero)."
            )
            self.qty_edit.setFocus()
            self.qty_edit.selectAll()
            return None

        try:
            qty_val = int(qty_text)
        except ValueError:
            QMessageBox.warning(
                self,
                "Quantidade Inválida",
                f"O valor '{qty_text}' não é uma quantidade válida.\n\n"
                "Digite um número inteiro positivo (ex: 1, 2, 5...)."
            )
            self.qty_edit.setFocus()
            self.qty_edit.selectAll()
            return None

        if qty_val <= 0:
            QMessageBox.warning(
                self,
                "Quantidade Inválida",
                "A quantidade vendida deve ser maior que zero (mínimo: 1)."
            )
            self.qty_edit.setFocus()
            self.qty_edit.selectAll()
            return None

        if qty_val > 99999:
            QMessageBox.warning(
                self,
                "Quantidade Muito Alta",
                "A quantidade informada é muito alta (limite máximo: 99.999)."
            )
            self.qty_edit.setFocus()
            self.qty_edit.selectAll()
            return None

        return qty_val

    def _validate_inputs(self) -> Optional[Tuple[int, date]]:
        """Validate quantity and date, focusing invalid fields for correction."""
        qty_val = self._validate_quantity()
        if qty_val is None:
            return None

        date_text = self.date_edit.text().strip()
        if not date_text:
            QMessageBox.warning(
                self,
                "Data Obrigatória",
                "Por favor, digite a data da venda no formato DD/MM/AAAA (ex: 11/09/2026)."
            )
            self.date_edit.setFocus()
            self.date_edit.selectAll()
            return None

        parsed_date, date_err = self._parse_and_validate_date(date_text)
        if date_err or parsed_date is None:
            QMessageBox.warning(
                self,
                "Data da Venda Inválida",
                date_err or "A data digitada é inválida."
            )
            self.date_edit.setFocus()
            self.date_edit.selectAll()
            return None

        return qty_val, parsed_date

    @staticmethod
    def _parse_and_validate_date(date_str: str) -> Tuple[Optional[date], Optional[str]]:
        """
        Parses and validates a Brazilian or standard date string.
        Accepts:
        - DD/MM/YYYY or DD/MM/YY
        - DD-MM-YYYY or DD-MM-YY
        - DD.MM.YYYY or DD.MM.YY
        - DDMMAAAA or DDMMAA (continuous digits)
        - YYYY-MM-DD (ISO)

        Performs strict calendar validation (rejects invalid days/months, leap year checks)
        and verifies that the date is not in the future.
        """
        s = date_str.strip()
        if not s:
            return None, "A data da venda não pode ser vazia."

        # Support continuous digits: DDMMAAAA (8 digits) or DDMMAA (6 digits)
        if s.isdigit():
            if len(s) == 8:
                s = f"{s[:2]}/{s[2:4]}/{s[4:]}"
            elif len(s) == 6:
                s = f"{s[:2]}/{s[2:4]}/{s[4:]}"
            else:
                return None, (
                    f"A data digitada '{date_str}' possui formato numérico inválido.\n\n"
                    "Use o formato DD/MM/AAAA (ex: 11/09/2026 ou 11092026)."
                )

        formats = (
            "%d/%m/%Y",
            "%d/%m/%y",
            "%d-%m-%Y",
            "%d-%m-%y",
            "%d.%m.%Y",
            "%d.%m.%y",
            "%Y-%m-%d",
        )

        parsed_dt: Optional[datetime] = None
        for fmt in formats:
            try:
                parsed_dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue

        if parsed_dt is None:
            return None, (
                f"A data '{date_str}' não foi reconhecida como uma data válida.\n\n"
                "Por favor, use o formato DD/MM/AAAA (ex: 11/09/2026)."
            )

        d = parsed_dt.date()

        # Sanity check on year
        if d.year < 1990 or d.year > 2100:
            return None, (
                f"O ano {d.year} está fora do intervalo aceitável (1990–2100).\n"
                "Por favor, digite uma data válida."
            )

        # Future date check (sales receipts are from today or the past)
        today = datetime.now().date()
        if d > today:
            return None, (
                f"A data informada ({d.strftime('%d/%m/%Y')}) está no futuro.\n\n"
                "A data da venda deve ser igual ou anterior à data atual."
            )

        return d, None

    def confirm_selection(self) -> None:
        """Request the sale date, then save after explicit date confirmation."""
        if self._added_item is not None:
            return
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.warning(self, "Seleção Necessária", "Selecione um medicamento na tabela para adicionar à fila.")
            return

        row_idx = selected_rows[0].row()
        if row_idx < 0 or row_idx >= len(self._current_products):
            return

        self._search_timer.stop()
        if self.date_box.isHidden():
            if self._validate_quantity() is None:
                return
            self.date_box.show()
            self._ensure_table_visible()
            self.add_btn.setText("Confirmar Lançamento")
            self.date_edit.setFocus()
            self.date_edit.selectAll()
            return

        validated = self._validate_inputs()
        if validated is None:
            return
        qty, sale_date = validated

        product = self._current_products[row_idx]
        notes = self.notes_edit.text().strip()

        try:
            pending_item = self.queue_service.add_to_queue(
                product.code,
                notes=notes,
                quantity=qty,
                sale_date=sale_date,
            )
            self._added_item = pending_item
            self._selected_product = product
            self.item_added.emit(pending_item)
            self.product_selected.emit(product)
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Erro ao Enfileirar", f"Não foi possível adicionar o produto à fila: {e}")

    def _open_new_product_dialog(self) -> None:
        """Register a medication, then follow the quantity and date workflow."""
        dlg = ProductDialog(parent=self, conn=self.conn, product_repo=self.product_repo)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_prod = dlg.get_product()
            if new_prod:
                self.search_edit.setText(new_prod.description)
                self._search_timer.stop()
                self._current_products = [new_prod]
                self._populate_table(self._current_products)
                self.select_product(new_prod.code)
                self._ensure_table_visible()
                self._focus_quantity()

    def get_added_item(self) -> Optional[PendingItem]:
        """Returns the PendingItem added to queue, if accepted."""
        return self._added_item

    def get_selected_product(self) -> Optional[Product]:
        """Returns the Product that was added."""
        return self._selected_product

    # =========================================================================
    # Test Compatibility Aliases
    # =========================================================================
    def perform_search(self, query: str) -> None:
        """Filter products by query immediately."""
        self.search_edit.setText(query)
        self._execute_search()

    def get_search_results(self) -> List[Product]:
        """Return currently filtered products."""
        return list(self._current_products)

    def select_product(self, code: int) -> None:
        """Selects the row corresponding to product_code."""
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == code:
                self.table.selectRow(r)
                return

    def add_selected_to_queue(self) -> None:
        """Convenience trigger for confirmation."""
        self.confirm_selection()

    def open_product_dialog(self) -> None:
        """Alias for opening product dialog."""
        self._open_new_product_dialog()
