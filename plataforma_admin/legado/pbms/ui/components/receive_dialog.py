"""
PBMS Tracker — Item Reception Dialog
Modal dialog for marking a pending PBM queue item as received, selecting distributor,
and recording reception notes.
"""

from __future__ import annotations

import sqlite3
from html import escape
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget

from plataforma_admin.legado.pbms.app.database import get_connection
from plataforma_admin.legado.pbms.app.models import PendingItem, ReceivedHistory
from plataforma_admin.legado.pbms.app.repositories import SupplierRepository
from plataforma_admin.legado.pbms.app.services import ReceptionService
from plataforma_admin.legado.pbms.ui.components.age_badge import AgeBadge
from plataforma_admin.legado.pbms.ui.components.supplier_dialog import SupplierDialog


class ReceiveDialog(QDialog):
    """
    Modal dialog for confirming physical reception of a medication in the PBM queue.
    Associates the delivery with a registered supplier and persists to received_history.
    """

    item_received = Signal(object)  # Emits ReceivedHistory instance

    def __init__(
        self,
        pending_item: PendingItem,
        parent: Optional[QWidget] = None,
        conn: Optional[sqlite3.Connection] = None,
        reception_service: Optional[ReceptionService] = None,
        supplier_repo: Optional[SupplierRepository] = None,
    ):
        super().__init__(parent)
        self.pending_item = pending_item
        self.conn = conn or (reception_service.conn if reception_service else get_connection())
        self.supplier_repo = supplier_repo or SupplierRepository(self.conn)
        self.reception_service = reception_service or ReceptionService(self.conn, supplier_repo=self.supplier_repo)
        self._received_history: Optional[ReceivedHistory] = None

        self.setWindowTitle("Confirmar Recebimento de Medicamento")
        self.setMinimumWidth(500)
        self.setModal(True)

        self._setup_ui()
        self._load_suppliers()
        self.supplier_combo.setFocus()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(16)

        # 1. Product Summary Box
        info_group = QGroupBox("Detalhes do Produto Solicitado", self)
        info_layout = QVBoxLayout(info_group)
        info_layout.setSpacing(8)

        # Top line: Description and Age Badge
        top_row = QHBoxLayout()
        desc_text = (
            self.pending_item.product.description
            if self.pending_item.product
            else f"Produto Cód. {self.pending_item.product_code}"
        )
        desc_label = QLabel(f"<b>{escape(desc_text)}</b>", self)
        desc_label.setWordWrap(True)
        top_row.addWidget(desc_label, 1)

        # Wait days badge
        wait_days = self.pending_item.wait_days
        badge_box = QHBoxLayout()
        badge_box.setSpacing(6)
        self.age_badge = AgeBadge(wait_days, self)
        days_str = f"{wait_days} dia em espera" if wait_days == 1 else f"{wait_days} dias em espera"
        days_label = QLabel(days_str, self)
        days_label.setStyleSheet("font-weight: 600;")
        badge_box.addWidget(self.age_badge)
        badge_box.addWidget(days_label)
        top_row.addLayout(badge_box)

        info_layout.addLayout(top_row)

        # Additional metadata details
        meta_layout = QFormLayout()
        meta_layout.setSpacing(6)

        meta_layout.addRow("Quantidade Vendida:", QLabel(f"<b>{getattr(self.pending_item, 'quantity', 1)} un.</b>", self))
        if self.pending_item.product:
            if self.pending_item.product.ean:
                meta_layout.addRow("Código de Barras (EAN):", QLabel(self.pending_item.product.ean, self))
            if self.pending_item.product.active_principle:
                meta_layout.addRow("Princípio Ativo:", QLabel(self.pending_item.product.active_principle, self))
            if self.pending_item.product.manufacturer:
                meta_layout.addRow("Fabricante:", QLabel(self.pending_item.product.manufacturer, self))

        meta_layout.addRow("Data da Venda PBM:", QLabel(str(self.pending_item.added_at)[:10], self))
        info_layout.addLayout(meta_layout)

        main_layout.addWidget(info_group)

        # 2. Reception Form
        form_group = QGroupBox("Dados do Recebimento", self)
        form_layout = QFormLayout(form_group)
        form_layout.setSpacing(10)

        # Supplier Selector + Add button
        supplier_row = QHBoxLayout()
        self.supplier_combo = QComboBox(self)
        self.supplier_combo.setToolTip("Selecione o fornecedor que entregou o produto.")
        supplier_row.addWidget(self.supplier_combo, 1)

        self.add_supplier_btn = QPushButton("+ Novo Fornecedor", self)
        self.add_supplier_btn.setToolTip("Cadastrar um novo fornecedor rapidamente.")
        self.add_supplier_btn.clicked.connect(self._open_new_supplier_dialog)
        supplier_row.addWidget(self.add_supplier_btn)

        form_layout.addRow("Fornecedor / Distribuidor:", supplier_row)

        # Reception Notes
        self.notes_edit = QLineEdit(self)
        self.notes_edit.setPlaceholderText("Ex: Lote 123456, NF 9876, entrega pontual")
        form_layout.addRow("Observações (opcional):", self.notes_edit)

        main_layout.addWidget(form_group)

        # 3. Action Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.cancel_btn = QPushButton("Cancelar", self)
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self.cancel_btn)

        self.confirm_btn = QPushButton("Confirmar Recebimento", self)
        self.confirm_btn.setProperty("primary", "true")
        self.confirm_btn.setDefault(True)
        self.confirm_btn.clicked.connect(self.confirm_reception)
        btn_layout.addWidget(self.confirm_btn)

        main_layout.addLayout(btn_layout)

    def _load_suppliers(self, selected_supplier_id: Optional[int] = None) -> None:
        """Populates the suppliers combobox from SupplierRepository."""
        self.supplier_combo.clear()
        self.supplier_combo.addItem("(Não informado / Nenhum)", None)

        try:
            suppliers = self.supplier_repo.list_all(limit=500)
            select_idx = 0
            for idx, sup in enumerate(suppliers, start=1):
                display = f"{sup.name}" + (f" ({sup.contact})" if sup.contact else "")
                self.supplier_combo.addItem(display, sup.id)
                if selected_supplier_id is not None and sup.id == selected_supplier_id:
                    select_idx = idx
            self.supplier_combo.setCurrentIndex(select_idx)
        except Exception as exc:
            self.supplier_combo.clear()
            self.supplier_combo.addItem("Falha ao carregar fornecedores", None)
            self.supplier_combo.setToolTip(str(exc))
            self.confirm_btn.setEnabled(False)
            return
        self.confirm_btn.setEnabled(True)

    def _open_new_supplier_dialog(self) -> None:
        """Opens quick SupplierDialog to register a distributor immediately."""
        dlg = SupplierDialog(parent=self, conn=self.conn, supplier_repo=self.supplier_repo)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_sup = dlg.get_supplier()
            if new_sup and new_sup.id:
                self._load_suppliers(selected_supplier_id=new_sup.id)

    def confirm_reception(self) -> None:
        """Processes the reception via ReceptionService and closes dialog."""
        if not self.pending_item.id:
            QMessageBox.critical(self, "Erro", "Item pendente sem identificador válido.")
            return

        supplier_id = self.supplier_combo.currentData()
        notes = self.notes_edit.text().strip()

        try:
            history = self.reception_service.receive_item(
                pending_item_id=self.pending_item.id,
                supplier_id=supplier_id,
                notes=notes,
            )
            self._received_history = history
            self.item_received.emit(history)
            self.accept()
        except Exception as e:
            QMessageBox.critical(
                self,
                "Erro no Recebimento",
                f"Falha ao registrar recebimento: {e}",
            )

    def get_received_history(self) -> Optional[ReceivedHistory]:
        """Returns the created ReceivedHistory record if accepted."""
        return self._received_history
