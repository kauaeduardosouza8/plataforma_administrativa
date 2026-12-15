"""
PBMS Tracker — Catalog Page (Cadastros de Produtos e Fornecedores)
Dual-tab view managing products and suppliers.
Features XLSX spreadsheet importation with openpyxl, manual registrations,
search filtering, and responsive tables.
"""

from __future__ import annotations

import os
import sqlite3
from typing import List, Optional

from PySide6.QtCore import Qt, QEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from plataforma_admin.legado.pbms.app.database import get_connection
from plataforma_admin.legado.pbms.app.importer import import_products_from_excel
from plataforma_admin.legado.pbms.app.models import ImportResult, Product, Supplier
from plataforma_admin.legado.pbms.app.repositories import ProductRepository, SupplierRepository
from plataforma_admin.legado.pbms.app.paths import IMPORT_DIR
from plataforma_admin.legado.pbms.ui.components.product_dialog import ProductDialog
from plataforma_admin.legado.pbms.ui.components.supplier_dialog import SupplierDialog
from plataforma_admin.legado.pbms.ui.pages.history_page import HistoryPage


class CatalogPage(QWidget):
    """
    Catalog view (R3) with two tabs:
    1. Produtos: List of all products, search bar, "+ Novo Produto" dialog,
       and "Importar Planilha XLSX" button calling openpyxl importer.
    2. Fornecedores: List of all suppliers, search bar, and "+ Novo Fornecedor" dialog.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        conn: Optional[sqlite3.Connection] = None,
        product_repo: Optional[ProductRepository] = None,
        supplier_repo: Optional[SupplierRepository] = None,
    ):
        super().__init__(parent)
        self.conn = conn or (product_repo.conn if product_repo else get_connection())
        self.product_repo = product_repo or ProductRepository(self.conn)
        self.supplier_repo = supplier_repo or SupplierRepository(self.conn)

        self._current_products: List[Product] = []
        self._current_suppliers: List[Supplier] = []
        self._product_limit = 500
        self._supplier_limit = 500

        self._setup_ui()
        self.refresh_products()
        self.refresh_suppliers()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 8)
        main_layout.setSpacing(8)

        # Top Page Header (Compact)
        header_layout = QHBoxLayout()
        header_layout.setSpacing(12)

        title_label = QLabel("Catálogo de Produtos & Fornecedores", self)
        title_label.setStyleSheet("font-size: 13pt; font-weight: bold;")
        header_layout.addWidget(title_label)

        header_layout.addStretch(1)

        # Header Action Buttons
        self.import_btn_top = QPushButton("Importar Planilha XLSX", self)
        self.import_btn_top.setMinimumHeight(30)
        self.import_btn_top.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn_top.clicked.connect(self._on_import_excel_clicked)
        header_layout.addWidget(self.import_btn_top)

        self.new_prod_btn_top = QPushButton("+ Novo Produto", self)
        self.new_prod_btn_top.setProperty("primary", "true")
        self.new_prod_btn_top.setMinimumHeight(30)
        self.new_prod_btn_top.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_prod_btn_top.clicked.connect(self._open_new_product_dialog)
        header_layout.addWidget(self.new_prod_btn_top)

        main_layout.addLayout(header_layout)

        # Tab Widget
        self.tabs = QTabWidget(self)

        # Tab 1: Produtos
        self.products_tab = QWidget()
        self._setup_products_tab()
        self.tabs.addTab(self.products_tab, "Medicamentos")

        # Tab 2: Fornecedores
        self.suppliers_tab = QWidget()
        self._setup_suppliers_tab()
        self.tabs.addTab(self.suppliers_tab, "Fornecedores")
        self.history_page = HistoryPage(self.conn, self)
        self.tabs.addTab(self.history_page, "Recebimentos")
        self.tabs.setTabToolTip(0, "Alt+1: medicamentos")
        self.tabs.setTabToolTip(1, "Alt+2: fornecedores")
        self.tabs.currentChanged.connect(lambda _: self.refresh_current_tab())

        main_layout.addWidget(self.tabs, 1)

    # -------------------------------------------------------------------------
    # TAB 1: PRODUTOS
    # -------------------------------------------------------------------------
    def _setup_products_tab(self) -> None:
        tab_layout = QVBoxLayout(self.products_tab)
        tab_layout.setContentsMargins(8, 8, 8, 6)
        tab_layout.setSpacing(6)

        # Action Bar
        action_bar = QHBoxLayout()
        action_bar.setSpacing(8)

        self.prod_search_edit = QLineEdit(self.products_tab)
        self.prod_search_edit.setPlaceholderText("Buscar por descrição, princípio ativo, código de barras (EAN) ou código...")
        self.prod_search_edit.setToolTip("Ctrl+F para buscar; seta para baixo abre a lista")
        self.prod_search_edit.setClearButtonEnabled(True)
        self.prod_search_edit.setMinimumHeight(30)
        self.prod_search_edit.textChanged.connect(self._on_prod_search_changed)
        self.prod_search_edit.installEventFilter(self)
        action_bar.addWidget(self.prod_search_edit, 1)

        self.refresh_prod_btn = QPushButton("Atualizar", self.products_tab)
        self.refresh_prod_btn.setMinimumHeight(30)
        self.refresh_prod_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_prod_btn.clicked.connect(self.refresh_products)
        action_bar.addWidget(self.refresh_prod_btn)

        tab_layout.addLayout(action_bar)

        # Products Table
        self.prod_table = QTableWidget(self.products_tab)
        self.prod_table.setColumnCount(8)
        self.prod_table.setHorizontalHeaderLabels([
            "Código",
            "EAN (Barras)",
            "Descrição / Nome Comercial",
            "Princípio Ativo",
            "Fabricante / Laboratório",
            "Preço Compra",
            "Preço Venda",
            "Registro MS",
        ])
        self.prod_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.prod_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.prod_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.prod_table.setAlternatingRowColors(True)
        self.prod_table.verticalHeader().setVisible(False)
        self.prod_table.verticalHeader().setDefaultSectionSize(28)

        header = self.prod_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)

        tab_layout.addWidget(self.prod_table, 1)

        # Footer
        footer = QHBoxLayout()
        self.prod_count_label = QLabel("0 produtos cadastrados", self.products_tab)
        self.prod_count_label.setProperty("class", "text-muted")
        footer.addWidget(self.prod_count_label)
        self.more_products_btn = QPushButton("Carregar mais produtos", self.products_tab)
        self.more_products_btn.clicked.connect(self._load_more_products)
        footer.addWidget(self.more_products_btn)
        tab_layout.addLayout(footer)

    def _on_prod_search_changed(self, text: str) -> None:
        self._product_limit = 500
        self.refresh_products()

    def _load_more_products(self):
        self._product_limit += 500
        self.refresh_products()

    def refresh_products(self) -> None:
        """Fetches products matching search filter and updates table."""
        query = self.prod_search_edit.text().strip()
        try:
            if query:
                self._current_products = self.product_repo.search(query, limit=self._product_limit + 1)
            else:
                self._current_products = self.product_repo.list_all(limit=self._product_limit + 1)
        except Exception as exc:
            self.prod_count_label.setText("Falha ao consultar produtos. Pressione F5 para tentar novamente.")
            self.prod_count_label.setToolTip(str(exc))
            return

        self.more_products_btn.setVisible(len(self._current_products) > self._product_limit)
        self._current_products = self._current_products[:self._product_limit]
        self._populate_products_table(self._current_products)

    def _populate_products_table(self, products: List[Product]) -> None:
        self.prod_table.setRowCount(len(products))

        for row_idx, p in enumerate(products):
            code_item = QTableWidgetItem(str(p.code))
            code_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            ean_item = QTableWidgetItem(p.ean or "-")
            ean_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            desc_item = QTableWidgetItem(p.description)
            active_item = QTableWidgetItem(p.active_principle or "-")
            manuf_item = QTableWidgetItem(p.manufacturer or "-")

            cost_str = f"R$ {p.purchase_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            cost_item = QTableWidgetItem(cost_str)
            cost_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            sale_str = f"R$ {p.sale_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            sale_item = QTableWidgetItem(sale_str)
            sale_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            ms_item = QTableWidgetItem(p.ms_registry or "-")
            ms_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.prod_table.setItem(row_idx, 0, code_item)
            self.prod_table.setItem(row_idx, 1, ean_item)
            self.prod_table.setItem(row_idx, 2, desc_item)
            self.prod_table.setItem(row_idx, 3, active_item)
            self.prod_table.setItem(row_idx, 4, manuf_item)
            self.prod_table.setItem(row_idx, 5, cost_item)
            self.prod_table.setItem(row_idx, 6, sale_item)
            self.prod_table.setItem(row_idx, 7, ms_item)

        total = len(products)
        self.prod_count_label.setText(
            f"{total} produto exibido" if total == 1 else f"{total} produtos exibidos"
        )

    def _open_new_product_dialog(self) -> None:
        dlg = ProductDialog(parent=self, conn=self.conn, product_repo=self.product_repo)
        if dlg.exec() == ProductDialog.DialogCode.Accepted:
            self.refresh_products()

    def _on_import_excel_clicked(self) -> None:
        """Prompts user for Excel file or uses default project spreadsheet."""
        # Find default path if it exists
        default_file = ""
        candidate = IMPORT_DIR / "PRODUTOS-PBMS.xlsx"

        initial_dir = str(candidate.parent) if candidate.exists() else os.getcwd()

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Planilha de Produtos PBM",
            initial_dir,
            "Planilhas Excel (*.xlsx *.xlsm);;Todos os Arquivos (*.*)",
        )

        if not file_path:
            # Check if default file exists and operator accepts importing it
            if candidate.exists():
                reply = QMessageBox.question(
                    self,
                    "Importar Planilha Padrão",
                    f"Nenhum arquivo foi selecionado. Deseja importar a planilha padrão do projeto?\n\n{candidate.name}",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    file_path = str(candidate)
                else:
                    return
            else:
                return

        self.import_excel_file(file_path)

    def import_excel_file(self, file_path: str) -> Optional[ImportResult]:
        """
        Executes spreadsheet import with openpyxl, shows notification dialog,
        and refreshes product table.
        """
        try:
            result = import_products_from_excel(file_path, self.conn)
            QMessageBox.information(
                self,
                "Importação Concluída",
                result.user_notification_text(),
            )
            self.refresh_products()
            return result
        except Exception as e:
            QMessageBox.critical(
                self,
                "Erro na Importação",
                f"Ocorreu um erro ao importar a planilha:\n{e}",
            )
            return None

    # -------------------------------------------------------------------------
    # TAB 2: FORNECEDORES
    # -------------------------------------------------------------------------
    def _setup_suppliers_tab(self) -> None:
        tab_layout = QVBoxLayout(self.suppliers_tab)
        tab_layout.setContentsMargins(12, 12, 12, 12)
        tab_layout.setSpacing(12)

        # Action Bar
        action_bar = QHBoxLayout()
        action_bar.setSpacing(10)

        self.sup_search_edit = QLineEdit(self.suppliers_tab)
        self.sup_search_edit.setPlaceholderText("Buscar fornecedor por nome ou contato...")
        self.sup_search_edit.setToolTip("Ctrl+F para buscar; seta para baixo abre a lista")
        self.sup_search_edit.setClearButtonEnabled(True)
        self.sup_search_edit.textChanged.connect(self._on_sup_search_changed)
        self.sup_search_edit.installEventFilter(self)
        action_bar.addWidget(self.sup_search_edit, 1)

        self.new_sup_btn = QPushButton("+ Novo Fornecedor", self.suppliers_tab)
        self.new_sup_btn.setProperty("primary", "true")
        self.new_sup_btn.setToolTip("Cadastrar novo fornecedor / distribuidor")
        self.new_sup_btn.clicked.connect(self._open_new_supplier_dialog)
        action_bar.addWidget(self.new_sup_btn)

        self.refresh_sup_btn = QPushButton("Atualizar", self.suppliers_tab)
        self.refresh_sup_btn.clicked.connect(self.refresh_suppliers)
        action_bar.addWidget(self.refresh_sup_btn)

        tab_layout.addLayout(action_bar)

        # Suppliers Table
        self.sup_table = QTableWidget(self.suppliers_tab)
        self.sup_table.setColumnCount(4)
        self.sup_table.setHorizontalHeaderLabels([
            "ID",
            "Nome do Fornecedor / Distribuidor",
            "Contato (Tel/E-mail)",
            "Observações",
        ])
        self.sup_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.sup_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.sup_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.sup_table.setAlternatingRowColors(True)
        self.sup_table.verticalHeader().setVisible(False)
        self.sup_table.verticalHeader().setDefaultSectionSize(28)

        header = self.sup_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        tab_layout.addWidget(self.sup_table, 1)

        # Footer
        footer = QHBoxLayout()
        self.sup_count_label = QLabel("0 fornecedores cadastrados", self.suppliers_tab)
        self.sup_count_label.setProperty("class", "text-muted")
        footer.addWidget(self.sup_count_label)
        self.more_suppliers_btn = QPushButton("Carregar mais fornecedores", self.suppliers_tab)
        self.more_suppliers_btn.clicked.connect(self._load_more_suppliers)
        footer.addWidget(self.more_suppliers_btn)
        tab_layout.addLayout(footer)

    def _on_sup_search_changed(self, text: str) -> None:
        self._supplier_limit = 500
        self.refresh_suppliers()

    def _load_more_suppliers(self):
        self._supplier_limit += 500
        self.refresh_suppliers()

    def refresh_suppliers(self) -> None:
        """Fetches suppliers matching search filter and updates table."""
        query = self.sup_search_edit.text().strip()
        try:
            if query:
                self._current_suppliers = self.supplier_repo.search(query, limit=self._supplier_limit + 1)
            else:
                self._current_suppliers = self.supplier_repo.list_all(limit=self._supplier_limit + 1)
        except Exception as exc:
            self.sup_count_label.setText("Falha ao consultar fornecedores. Pressione F5 para tentar novamente.")
            self.sup_count_label.setToolTip(str(exc))
            return

        self.more_suppliers_btn.setVisible(len(self._current_suppliers) > self._supplier_limit)
        self._current_suppliers = self._current_suppliers[:self._supplier_limit]
        self._populate_suppliers_table(self._current_suppliers)

    def _populate_suppliers_table(self, suppliers: List[Supplier]) -> None:
        self.sup_table.setRowCount(len(suppliers))

        for row_idx, s in enumerate(suppliers):
            id_item = QTableWidgetItem(str(s.id or "-"))
            id_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            name_item = QTableWidgetItem(s.name)
            contact_item = QTableWidgetItem(s.contact or "-")
            notes_item = QTableWidgetItem(s.notes or "-")

            self.sup_table.setItem(row_idx, 0, id_item)
            self.sup_table.setItem(row_idx, 1, name_item)
            self.sup_table.setItem(row_idx, 2, contact_item)
            self.sup_table.setItem(row_idx, 3, notes_item)

        total = len(suppliers)
        self.sup_count_label.setText(
            f"{total} fornecedor cadastrado" if total == 1 else f"{total} fornecedores cadastrados"
        )

    def _open_new_supplier_dialog(self) -> None:
        dlg = SupplierDialog(parent=self, conn=self.conn, supplier_repo=self.supplier_repo)
        if dlg.exec() == SupplierDialog.DialogCode.Accepted:
            self.refresh_suppliers()

    def current_search_edit(self) -> QLineEdit:
        if self.tabs.currentIndex() == 2:
            return self.history_page.search_edit
        return self.prod_search_edit if self.tabs.currentIndex() == 0 else self.sup_search_edit

    def refresh_current_tab(self) -> None:
        if self.tabs.currentIndex() == 0:
            self.refresh_products()
        elif self.tabs.currentIndex() == 1:
            self.refresh_suppliers()
        else:
            self.history_page.refresh()

    def open_new_entry(self) -> None:
        if self.tabs.currentIndex() == 0:
            self._open_new_product_dialog()
        elif self.tabs.currentIndex() == 1:
            self._open_new_supplier_dialog()

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Down:
            table = None
            if watched is self.prod_search_edit:
                table = self.prod_table
            elif watched is self.sup_search_edit:
                table = self.sup_table
            if table is not None and table.rowCount():
                table.setFocus()
                if not table.selectionModel().selectedRows():
                    table.selectRow(0)
                return True
        return super().eventFilter(watched, event)
