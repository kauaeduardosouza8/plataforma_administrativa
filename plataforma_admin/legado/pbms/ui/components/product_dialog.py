"""
PBMS Tracker — Product Registration Dialog
Modal dialog for manual product creation with full validation and database persistence.
"""

from __future__ import annotations

import sqlite3
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget

from plataforma_admin.legado.pbms.app.database import get_connection
from plataforma_admin.legado.pbms.app.models import Product
from plataforma_admin.legado.pbms.app.repositories import ProductRepository


class ProductDialog(QDialog):
    """
    Modal dialog allowing the operator to manually register a new pharmaceutical product.
    Validates mandatory fields (description, code) and persists to SQLite.
    """

    product_created = Signal(object)  # Emits Product instance

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        conn: Optional[sqlite3.Connection] = None,
        product_repo: Optional[ProductRepository] = None,
    ):
        super().__init__(parent)
        self.conn = conn or (product_repo.conn if product_repo else get_connection())
        self.product_repo = product_repo or ProductRepository(self.conn)
        self._created_product: Optional[Product] = None

        self.setWindowTitle("Cadastrar Novo Produto")
        self.setMinimumWidth(480)
        self.setModal(True)

        self._setup_ui()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(16)

        form_group = QGroupBox("Dados do Medicamento", self)
        form_layout = QFormLayout(form_group)
        form_layout.setSpacing(10)

        # 1. Código (PK)
        self.code_spin = QSpinBox(self)
        self.code_spin.setRange(0, 999999999)
        self.code_spin.setSpecialValueText("Automático (Gerar Código)")
        self.code_spin.setValue(0)
        self.code_spin.setToolTip("Deixe em 'Automático' para gerar o próximo código disponível ou digite o código interno.")
        form_layout.addRow("Código:", self.code_spin)

        # 2. Código de Barras (EAN)
        self.ean_edit = QLineEdit(self)
        self.ean_edit.setPlaceholderText("Ex: 7896261001145")
        self.ean_edit.setMaxLength(14)
        form_layout.addRow("Código EAN (Barras):", self.ean_edit)

        # 3. Descrição / Nome Comercial (Obrigatório)
        self.desc_edit = QLineEdit(self)
        self.desc_edit.setPlaceholderText("Ex: DIOVAN HCT 80/12,5 MG CPR C/28")
        form_layout.addRow("Descrição *:", self.desc_edit)

        # 4. Princípio Ativo
        self.active_edit = QLineEdit(self)
        self.active_edit.setPlaceholderText("Ex: VALSARTANA + HIDROCLOROTIAZIDA")
        form_layout.addRow("Princípio Ativo:", self.active_edit)

        # 5. Fabricante / Laboratório
        self.manufacturer_edit = QLineEdit(self)
        self.manufacturer_edit.setPlaceholderText("Ex: NOVARTIS BIOCIENCIAS S.A.")
        form_layout.addRow("Fabricante:", self.manufacturer_edit)

        # 6. Preço de Custo (Entrada)
        self.purchase_spin = QDoubleSpinBox(self)
        self.purchase_spin.setRange(0.0, 999999.99)
        self.purchase_spin.setPrefix("R$ ")
        self.purchase_spin.setDecimals(2)
        self.purchase_spin.setValue(0.0)
        form_layout.addRow("Preço de Compra:", self.purchase_spin)

        # 7. Preço de Venda
        self.sale_spin = QDoubleSpinBox(self)
        self.sale_spin.setRange(0.0, 999999.99)
        self.sale_spin.setPrefix("R$ ")
        self.sale_spin.setDecimals(2)
        self.sale_spin.setValue(0.0)
        form_layout.addRow("Preço de Venda:", self.sale_spin)

        # 8. Registro MS (Anvisa)
        self.ms_edit = QLineEdit(self)
        self.ms_edit.setPlaceholderText("Ex: 1.0068.1068.001-1")
        form_layout.addRow("Registro MS:", self.ms_edit)

        main_layout.addWidget(form_group)

        # Helper note
        info_label = QLabel("* Campos com asterisco são de preenchimento obrigatório.", self)
        info_label.setProperty("class", "text-muted")
        main_layout.addWidget(info_label)

        # Button Box
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self.cancel_btn = QPushButton("Cancelar", self)
        self.cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(self.cancel_btn)

        self.save_btn = QPushButton("Salvar Produto", self)
        self.save_btn.setProperty("primary", "true")
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self.save_product)
        button_layout.addWidget(self.save_btn)

        main_layout.addLayout(button_layout)
        self.desc_edit.setFocus()

    def save_product(self) -> None:
        """
        Validates form entries and persists the new product into SQLite.
        """
        description = self.desc_edit.text().strip()
        if not description:
            QMessageBox.warning(
                self,
                "Campo Obrigatório",
                "A descrição do produto é obrigatória.",
            )
            self.desc_edit.setFocus()
            return

        ean = self.ean_edit.text().strip()
        active_principle = self.active_edit.text().strip()
        manufacturer = self.manufacturer_edit.text().strip()
        purchase_price = round(self.purchase_spin.value(), 2)
        sale_price = round(self.sale_spin.value(), 2)
        ms_registry = self.ms_edit.text().strip()
        code_val = self.code_spin.value()

        # If user left code as 0 (Automatic), calculate next positive code
        if code_val <= 0:
            cursor = self.conn.cursor()
            cursor.execute("SELECT MAX(code) FROM products")
            max_row = cursor.fetchone()
            next_code = (max_row[0] or 0) + 1 if max_row else 1
            code_val = max(1, next_code)

        try:
            prod = Product(
                code=code_val,
                ean=ean,
                description=description,
                active_principle=active_principle,
                manufacturer=manufacturer,
                purchase_price=purchase_price,
                sale_price=sale_price,
                ms_registry=ms_registry,
            )
            self.product_repo.create(prod, commit=True)
            self._created_product = prod
            self.product_created.emit(prod)
            self.accept()
        except sqlite3.IntegrityError:
            self.conn.rollback()
            QMessageBox.warning(self, "Código já cadastrado", "Já existe um produto com esse código. Informe outro código ou escolha Automático.")
            self.code_spin.setFocus()
        except Exception as e:
            QMessageBox.critical(
                self,
                "Erro ao Salvar",
                f"Não foi possível salvar o produto: {e}",
            )

    def get_product(self) -> Optional[Product]:
        """Returns the created Product instance if the dialog was accepted."""
        return self._created_product
