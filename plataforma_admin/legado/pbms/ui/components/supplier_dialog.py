"""
PBMS Tracker — Supplier Registration Dialog
Modal dialog for manual distributor/supplier creation with validation and database persistence.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from plataforma_admin.legado.pbms.app.database import get_connection
from plataforma_admin.legado.pbms.app.models import Supplier
from plataforma_admin.legado.pbms.app.repositories import SupplierRepository


class SupplierDialog(QDialog):
    """
    Modal dialog allowing the operator to register a new supplier/distributor.
    Validates mandatory supplier name and persists to SQLite.
    """

    supplier_created = Signal(object)  # Emits Supplier instance

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        conn: Optional[sqlite3.Connection] = None,
        supplier_repo: Optional[SupplierRepository] = None,
    ):
        super().__init__(parent)
        self.conn = conn or (supplier_repo.conn if supplier_repo else get_connection())
        self.supplier_repo = supplier_repo or SupplierRepository(self.conn)
        self._created_supplier: Optional[Supplier] = None

        self.setWindowTitle("Cadastrar Novo Fornecedor")
        self.setMinimumWidth(440)
        self.setModal(True)

        self._setup_ui()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(16)

        form_group = QGroupBox("Dados do Fornecedor / Distribuidor", self)
        form_layout = QFormLayout(form_group)
        form_layout.setSpacing(10)

        # 1. Nome (Obrigatório)
        self.name_edit = QLineEdit(self)
        self.name_edit.setPlaceholderText("Ex: Distribuidora Exemplo Ltda")
        form_layout.addRow("Nome do Fornecedor *:", self.name_edit)

        # 2. Contato
        self.contact_edit = QLineEdit(self)
        self.contact_edit.setPlaceholderText("Ex: (00) 0000-0000 / pedidos@exemplo.com.br")
        form_layout.addRow("Contato (Tel/E-mail):", self.contact_edit)

        # 3. Observações
        self.notes_edit = QTextEdit(self)
        self.notes_edit.setPlaceholderText("Condições de entrega, prazos, faturamento, etc.")
        self.notes_edit.setMaximumHeight(90)
        form_layout.addRow("Observações:", self.notes_edit)

        main_layout.addWidget(form_group)

        # Helper note
        info_label = QLabel("* O nome do fornecedor é obrigatório.", self)
        info_label.setProperty("class", "text-muted")
        main_layout.addWidget(info_label)

        # Button Box
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self.cancel_btn = QPushButton("Cancelar", self)
        self.cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("Salvar Fornecedor", self)
        self.save_btn.setProperty("primary", "true")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self.save_supplier)
        button_layout.addWidget(self.save_btn)

        main_layout.addLayout(button_layout)
        self.name_edit.setFocus()

    def save_supplier(self) -> None:
        """
        Validates form inputs and inserts a new Supplier record.
        """
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(
                self,
                "Campo Obrigatório",
                "O nome do fornecedor é obrigatório.",
            )
            self.name_edit.setFocus()
            return

        contact = self.contact_edit.text().strip()
        notes = self.notes_edit.toPlainText().strip()

        try:
            supplier = Supplier(
                name=name,
                contact=contact,
                notes=notes,
            )
            saved = self.supplier_repo.create(supplier, commit=True)
            self._created_supplier = saved
            self.supplier_created.emit(saved)
            self.accept()
        except Exception as e:
            QMessageBox.critical(
                self,
                "Erro ao Salvar",
                f"Não foi possível salvar o fornecedor: {e}",
            )

    def get_supplier(self) -> Optional[Supplier]:
        """Returns the created Supplier instance if accepted."""
        return self._created_supplier
