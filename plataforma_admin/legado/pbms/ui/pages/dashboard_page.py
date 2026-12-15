"""
PBMS Tracker — Dashboard Page (Painel de Pendentes)
Minimalist interface maximized for vertical data density.
Shows maximum number of items without requiring scrolling, using a compact
single-row toolbar and high-density table.
"""

from __future__ import annotations

import sqlite3
from typing import List, Optional

from PySide6.QtCore import Qt, QEvent, QTimer, Signal
from PySide6.QtWidgets import QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from plataforma_admin.interface_feedback import ViewNotice
from plataforma_admin.legado.pbms.app.database import get_connection
from plataforma_admin.legado.pbms.app.importer import import_products_from_excel
from plataforma_admin.legado.pbms.app.models import PendingItem, parse_iso_datetime
from plataforma_admin.legado.pbms.app.paths import IMPORT_DIR
from plataforma_admin.legado.pbms.app.repositories import ProductRepository, SupplierRepository
from plataforma_admin.legado.pbms.app.services import QueueService, ReceptionService
from plataforma_admin.legado.pbms.ui.components.age_badge import AgeBadgeDelegate
from plataforma_admin.legado.pbms.ui.components.receive_dialog import ReceiveDialog
from plataforma_admin.legado.pbms.ui.components.search_dialog import SearchDialog


def format_display_date(dt_str: str) -> str:
    """Formats ISO datetime string to localized Brazilian format DD/MM/YYYY."""
    if not dt_str:
        return "-"
    try:
        dt = parse_iso_datetime(dt_str)
        return dt.strftime("%d/%m/%Y")
    except Exception:
        return str(dt_str)[:10]


class DashboardPage(QWidget):
    """
    Main Dashboard view.
    Designed for maximum screen space utilization so operators can see
    as many pending items as possible without scrolling.
    """

    item_added = Signal(object)     # Emits PendingItem
    item_received = Signal(object)  # Emits ReceivedHistory

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        conn: Optional[sqlite3.Connection] = None,
        queue_service: Optional[QueueService] = None,
        reception_service: Optional[ReceptionService] = None,
    ):
        super().__init__(parent)
        self.conn = conn or (queue_service.conn if queue_service else get_connection())
        self.queue_service = queue_service or QueueService(self.conn)
        self.reception_service = reception_service or ReceptionService(self.conn)
        self.supplier_repo = SupplierRepository(self.conn)
        self.product_repo = ProductRepository(self.conn)

        self._pending_items: List[PendingItem] = []
        self._filtered_items: List[PendingItem] = []

        self._setup_ui()
        self._setup_timer()
        self.refresh_pending_items()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 8)
        main_layout.setSpacing(6)

        # -------------------------------------------------------------------
        # 1. Compact Unified Top Bar (Title + Search + Actions on ONE Row)
        # -------------------------------------------------------------------
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        # Title & Count Badge
        title_box = QHBoxLayout()
        title_box.setSpacing(8)

        self.title_label = QLabel("Aguardando recebimento", self)
        self.title_label.setStyleSheet("font-size: 13pt; font-weight: bold;")
        title_box.addWidget(self.title_label)

        self.count_badge = QLabel("0", self)
        self.count_badge.setStyleSheet("""
            background-color: #202630;
            color: #D1DFEA;
            font-weight: bold;
            font-size: 8.5pt;
            padding: 2px 7px;
            border-radius: 9px;
            border: 1px solid #2B323C;
        """)
        title_box.addWidget(self.count_badge)
        top_bar.addLayout(title_box)

        # Search Bar (Center / Flexible)
        self.filter_edit = QLineEdit(self)
        self.filter_edit.setPlaceholderText("Buscar medicamento por descrição, código ou princípio ativo...")
        self.filter_edit.setToolTip("Ctrl+F para buscar; seta para baixo abre a lista; Esc limpa a busca")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setMinimumHeight(30)
        self.filter_edit.textChanged.connect(self._apply_filter)
        self.filter_edit.installEventFilter(self)
        top_bar.addWidget(self.filter_edit, 1)

        # Right Action Buttons
        self.refresh_btn = QPushButton("↻", self)
        self.refresh_btn.setFixedSize(30, 30)
        self.refresh_btn.setStyleSheet("padding: 2px; min-height: 18px;")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.setToolTip("Atualizar lista agora")
        self.refresh_btn.clicked.connect(self.refresh_pending_items)
        top_bar.addWidget(self.refresh_btn)

        self.btn_delete_selected = QPushButton("Excluir", self)
        self.btn_delete_selected.setProperty("danger", "true")
        self.btn_delete_selected.setMinimumHeight(30)
        self.btn_delete_selected.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete_selected.setEnabled(False)
        self.btn_delete_selected.setToolTip("Excluir item selecionado (Delete na tabela; requer confirmação)")
        self.btn_delete_selected.clicked.connect(self._on_delete_selected_clicked)
        top_bar.addWidget(self.btn_delete_selected)

        self.btn_receive_selected = QPushButton("Registrar recebimento →", self)
        self.btn_receive_selected.setMinimumHeight(30)
        self.btn_receive_selected.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_receive_selected.setEnabled(False)
        self.btn_receive_selected.setToolTip("Registrar recebimento do item selecionado (Enter na tabela)")
        self.btn_receive_selected.clicked.connect(self._on_receive_selected_clicked)
        top_bar.addWidget(self.btn_receive_selected)

        self.add_button = QPushButton("+ Adicionar", self)
        self.add_button.setProperty("primary", "true")
        self.add_button.setMinimumHeight(30)
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.setToolTip("Adicionar medicamento à fila de pendentes")
        self.add_button.clicked.connect(self.open_search_dialog)
        top_bar.addWidget(self.add_button)

        self.import_btn = QPushButton("Importar XLSX", self)
        self.import_btn.setMinimumHeight(30)
        self.import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_btn.setToolTip("Importar planilha PRODUTOS-PBMS.xlsx")
        self.import_btn.clicked.connect(self._on_import_excel_clicked)
        top_bar.addWidget(self.import_btn)

        main_layout.addLayout(top_bar)

        # -------------------------------------------------------------------
        # 2. Main High-Density Table View (Takes Max Screen Height)
        # -------------------------------------------------------------------
        self.table = QTableWidget(self)
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "Data Venda",
            "Qtd",
            "Medicamento",
            "Espera",
            "Código",
            "Princípio Ativo",
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        # 28px compact row height allows maximum rows visible without scrolling
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setShowGrid(False)
        self.table.setToolTip("Setas para navegar; Enter registra recebimento; Delete exclui após confirmação")

        # Age Badge Delegate on Espera column (col 3)
        self.age_badge_delegate = AgeBadgeDelegate(self.table)
        self.table.setItemDelegateForColumn(3, self.age_badge_delegate)

        # High contrast header styling
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 92)                                         # Data Venda (DD/MM/YYYY)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 48)                                         # Qtd Vendida
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)           # Medicamento
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 68)                                         # Espera (badge)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(4, 82)                                         # Código
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)           # Princípio Ativo

        # Signals
        self.table.itemSelectionChanged.connect(self._on_table_selection_changed)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        self.table.installEventFilter(self)

        main_layout.addWidget(self.table, 1)
        self.empty_notice = ViewNotice()
        self.error_notice = ViewNotice(
            "Fila indisponível", "A última atualização falhou.",
            "Tentar novamente", self.refresh_pending_items,
        )
        main_layout.insertWidget(main_layout.indexOf(self.table), self.error_notice)
        main_layout.addWidget(self.empty_notice, 1, Qt.AlignmentFlag.AlignTop)
        self.error_notice.hide()
        self.empty_notice.hide()

        # -------------------------------------------------------------------
        # 3. Compact Single-Line Footer
        # -------------------------------------------------------------------
        footer_layout = QHBoxLayout()
        self.footer_layout = footer_layout
        footer_layout.setContentsMargins(4, 2, 4, 0)

        self.footer_count_label = QLabel("0 medicamentos na fila", self)
        self.footer_count_label.setStyleSheet("font-size: 8.5pt; color: #8B949E;")
        footer_layout.addWidget(self.footer_count_label)

        footer_layout.addStretch(1)

        auto_info = QLabel("Atualização automática 60s", self)
        auto_info.setStyleSheet("font-size: 8.5pt; color: #5A6578;")
        footer_layout.addWidget(auto_info)

        main_layout.addLayout(footer_layout)

    def _setup_timer(self) -> None:
        """Periodic auto-refresh timer every 60s."""
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(60000)
        self.refresh_timer.timeout.connect(self.refresh_pending_items)
        self.refresh_timer.start()

    def refresh_pending_items(self) -> None:
        """Fetches pending items from QueueService and re-renders table."""
        try:
            self._pending_items = self.queue_service.get_pending_items()
        except Exception as exc:
            self.error_notice.setToolTip(str(exc))
            self.error_notice.show()
            self.empty_notice.hide()
            self.table.setVisible(bool(self._filtered_items))
            return

        self.error_notice.hide()
        self._apply_filter(self.filter_edit.text())
        self._update_metrics()

    def _apply_filter(self, text: str = "") -> None:
        """Filters pending items based on search text."""
        query = text.strip().lower()
        if not query:
            self._filtered_items = list(self._pending_items)
        else:
            filtered = []
            for item in self._pending_items:
                desc = (item.product.description if item.product else "").lower()
                active = (item.product.active_principle if item.product else "").lower()
                code_str = str(item.product_code)
                if query in desc or query in active or query in code_str:
                    filtered.append(item)
            self._filtered_items = filtered

        self._populate_table(self._filtered_items)

    def _populate_table(self, items: List[PendingItem]) -> None:
        """Renders pending items rows into the table."""
        selected_rows = self.table.selectionModel().selectedRows()
        selected_cell = self.table.item(selected_rows[0].row(), 0) if selected_rows else None
        selected_id = selected_cell.data(Qt.ItemDataRole.UserRole) if selected_cell else None
        self.table.setRowCount(len(items))

        for row_idx, item in enumerate(items):
            # 0. Data da Venda
            date_str = format_display_date(item.added_at)
            date_item = QTableWidgetItem(date_str)
            date_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            date_item.setData(Qt.ItemDataRole.UserRole, item.id)
            self.table.setItem(row_idx, 0, date_item)

            # 1. Quantidade Vendida
            qty_item = QTableWidgetItem(str(getattr(item, "quantity", 1)))
            qty_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row_idx, 1, qty_item)

            # 2. Descrição / Medicamento
            desc = item.product.description if item.product else f"Medicamento Cód. {item.product_code}"
            desc_item = QTableWidgetItem(desc)
            desc_item.setToolTip(f"{desc}\nObservação: {item.notes}" if item.notes else desc)
            self.table.setItem(row_idx, 2, desc_item)

            # 3. Espera (AgeBadgeDelegate — computado da Data da Venda)
            badge_item = QTableWidgetItem()
            badge_item.setData(Qt.ItemDataRole.DisplayRole, item.wait_days)
            badge_item.setData(Qt.ItemDataRole.UserRole, item.wait_days)
            badge_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row_idx, 3, badge_item)

            # 4. Código
            code_item = QTableWidgetItem(str(item.product_code))
            code_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row_idx, 4, code_item)

            # 5. Princípio Ativo
            active = (item.product.active_principle if item.product else "-") or "-"
            active_item = QTableWidgetItem(active)
            active_item.setToolTip(active)
            self.table.setItem(row_idx, 5, active_item)

        self.table.clearSelection()
        if selected_id is not None:
            for row_idx, item in enumerate(items):
                if item.id == selected_id:
                    self.table.selectRow(row_idx)
                    break

        total = len(items)
        self.count_badge.setText(str(total))
        self.footer_count_label.setText(
            f"{total} medicamento exibido na fila" if total == 1 else f"{total} medicamentos exibidos na fila"
        )
        self.table.setVisible(bool(items))
        if hasattr(self.table, "compact_columns"):
            self.table.compact_columns.button.setVisible(bool(items))
        self.empty_notice.setVisible(not items and self.error_notice.isHidden())
        if not items:
            if self.filter_edit.text().strip():
                self.empty_notice.set_message("Nenhum medicamento encontrado", "Revise a busca para ver mais itens.")
            else:
                self.empty_notice.set_message("Fila de reposição vazia", "Use Adicionar para registrar uma reposição.")
        self._on_table_selection_changed()

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if watched is self.filter_edit:
                if key == Qt.Key.Key_Down and self.table.rowCount():
                    self.table.setFocus()
                    if not self.table.selectionModel().selectedRows():
                        self.table.selectRow(0)
                    return True
                if key == Qt.Key.Key_Escape and self.filter_edit.text():
                    self.filter_edit.clear()
                    return True
            elif watched is self.table:
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self._on_receive_selected_clicked()
                    return True
                if key == Qt.Key.Key_Delete:
                    self._on_delete_selected_clicked()
                    return True
        return super().eventFilter(watched, event)

    def _on_table_selection_changed(self) -> None:
        selected_rows = self.table.selectionModel().selectedRows()
        has_sel = len(selected_rows) > 0
        self.btn_delete_selected.setEnabled(has_sel)
        self.btn_receive_selected.setEnabled(has_sel)
        for button, primary in ((self.btn_receive_selected, has_sel), (self.add_button, not has_sel)):
            if button.property("primary") != primary:
                button.setProperty("primary", primary)
                button.style().unpolish(button)
                button.style().polish(button)

    def _get_selected_pending_item(self) -> Optional[PendingItem]:
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        row = selected_rows[0].row()
        if 0 <= row < len(self._filtered_items):
            return self._filtered_items[row]
        return None

    def _on_row_double_clicked(self, row: int, col: int) -> None:
        item = self._get_selected_pending_item()
        if item:
            self.open_receive_dialog(item)

    def _on_receive_selected_clicked(self) -> None:
        item = self._get_selected_pending_item()
        if item:
            self.open_receive_dialog(item)

    def _on_delete_selected_clicked(self) -> None:
        item = self._get_selected_pending_item()
        if item:
            self.delete_pending_item(item)

    def _update_metrics(self) -> None:
        """Updates summary statistics in header."""
        total = len(self._pending_items)
        self.count_badge.setText(str(total))

    def open_search_dialog(self) -> None:
        """Opens SearchDialog to find and add medication to queue."""
        dlg = SearchDialog(
            parent=self,
            conn=self.conn,
            queue_service=self.queue_service,
            product_repo=self.product_repo,
        )
        if dlg.exec() == SearchDialog.DialogCode.Accepted:
            added = dlg.get_added_item()
            if added:
                self.item_added.emit(added)
            self.refresh_pending_items()

    def delete_pending_item(self, item: PendingItem) -> None:
        """
        Permanently removes a pending item from the queue without creating
        any history record. Intended for items added by mistake.
        """
        desc = item.product.description if item.product else f"Cód. {item.product_code}"

        reply = QMessageBox.question(
            self,
            "Confirmar Exclusão",
            f"Deseja remover «{desc}» da fila?\n\n"
            "Esta ação não será registrada no histórico de entradas e saídas.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            self.queue_service.remove_from_queue(item.id)
            self.refresh_pending_items()
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Erro ao Excluir",
                f"Não foi possível remover o item da fila:\n{exc}",
            )

    def open_receive_dialog(self, item: PendingItem) -> None:
        """Opens ReceiveDialog to confirm delivery and supplier."""
        dlg = ReceiveDialog(
            pending_item=item,
            parent=self,
            conn=self.conn,
            reception_service=self.reception_service,
            supplier_repo=self.supplier_repo,
        )
        if dlg.exec() == ReceiveDialog.DialogCode.Accepted:
            received = dlg.get_received_history()
            if received:
                self.item_received.emit(received)
            self.refresh_pending_items()

    def _on_import_excel_clicked(self) -> None:
        """Allows importing products from XLSX directly from the dashboard header."""
        default_path = IMPORT_DIR / "PRODUTOS-PBMS.xlsx"

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Planilha de Produtos PBMS",
            str(default_path) if default_path.exists() else "",
            "Planilhas Excel (*.xlsx *.xlsm);;Todos os Arquivos (*.*)",
        )
        if not file_path:
            return

        try:
            result = import_products_from_excel(file_path, self.conn)
            QMessageBox.information(
                self,
                "Importação Concluída",
                f"Planilha importada com sucesso!\n\n"
                f"• Total de linhas lidas: {result.total_read}\n"
                f"• Produtos cadastrados/atualizados: {result.imported}\n"
                f"• Linhas ignoradas: {result.skipped}",
            )
            self.refresh_pending_items()
        except Exception as e:
            QMessageBox.critical(
                self,
                "Erro na Importação",
                f"Falha ao processar o arquivo Excel:\n{e}",
            )
