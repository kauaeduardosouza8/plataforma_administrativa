"""
ui/nova_venda_dialog.py - New Sale Dialog & Inline Fast Employee Registration
Sistema de Controle de Compras Convênios Corporativos
"""

import datetime
from decimal import Decimal
from typing import Optional, Union, Dict, Any, List
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QSpinBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QMessageBox,
    QFrame,
    QSizePolicy,
)
from PySide6.QtCore import Qt

import plataforma_admin.legado.convenios.services as services
from plataforma_admin.legado.convenios.database import format_currency_br, format_date_br


class CadastroRapidoDialog(QDialog):
    """
    Inline modal allowing immediate employee registration from the Nova Venda screen.
    Returns directly to the sale form with the new employee auto-selected (Section 53).
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        db_path: Optional[Union[str, Path]] = None,
    ):
        super().__init__(parent)
        self.db_path = db_path
        self.novo_cliente_id: Optional[int] = None

        self.setWindowTitle("Cadastro Rápido de Funcionário")
        self.setMinimumWidth(380)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("Cadastrar Novo Funcionário")
        title.setProperty("heading", "true")
        layout.addWidget(title)

        layout.addWidget(QLabel("Nome Completo:"))
        self.nome_input = QLineEdit(self)
        self.nome_input.setPlaceholderText("Ex: Carlos Lima")
        layout.addWidget(self.nome_input)

        layout.addWidget(QLabel("Número do Cartão:"))
        self.cartao_input = QLineEdit(self)
        self.cartao_input.setPlaceholderText("Ex: 112233")
        layout.addWidget(self.cartao_input)

        layout.addWidget(QLabel("Empresa de Vínculo:"))
        self.empresa_combo = QComboBox(self)
        self.empresa_combo.addItems(["ENTIDADE A", "ENTIDADE B"])
        layout.addWidget(self.empresa_combo)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancelar)

        self.btn_salvar = QPushButton("Salvar e Selecionar", self)
        self.btn_salvar.setProperty("primary", "true")
        self.btn_salvar.clicked.connect(self.salvar)
        btn_layout.addWidget(self.btn_salvar)

        layout.addLayout(btn_layout)

    def salvar(self) -> None:
        nome = self.nome_input.text().strip()
        cartao = self.cartao_input.text().strip()
        empresa = self.empresa_combo.currentText().strip()

        if not nome:
            QMessageBox.warning(self, "Campo Obrigatório", "O nome do funcionário não pode ser vazio.")
            return

        if not cartao:
            QMessageBox.warning(self, "Campo Obrigatório", "O número do cartão não pode ser vazio.")
            return

        try:
            cid = services.salvar_cliente(
                id=None,
                nome=nome,
                numero_cartao=cartao,
                empresa=empresa,
                ativo=1,
                db_path=self.db_path,
            )
            self.novo_cliente_id = cid

            # Automatically update and select in parent NovaVendaDialog
            parent = self.parent()
            if parent and hasattr(parent, "_recarregar_clientes"):
                parent._recarregar_clientes(selecionar_id=cid)

            self.accept()
        except ValueError as err:
            QMessageBox.warning(self, "Erro de Validação", str(err))
        except Exception as err:
            QMessageBox.critical(self, "Erro ao Cadastrar", f"Ocorreu um erro: {err}")


class NovaVendaDialog(QDialog):
    """
    Dialog for registering a new purchase.
    Features:
    - Side-by-side 2-column layout (Form on Left | Full Installment Schedule on Right)
      eliminating the need to scroll to inspect all information.
    - Company filter ("Todas", "ENTIDADE A", "ENTIDADE B") to filter employees during registration.
    - "1° Vencimento" field label.
    - Historical company locking from client, real-time installment preview, and exact cent calculation.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        db_path: Optional[Union[str, Path]] = None,
    ):
        super().__init__(parent)
        self.db_path = db_path

        self.setWindowTitle("Nova Venda / Compra Parcelada")
        self._ajustar_dimensoes_responsivas()
        self.setModal(True)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(14, 12, 14, 12)
        root_layout.setSpacing(10)

        # Header Row
        header_row = QHBoxLayout()
        title_label = QLabel("Registro de Venda Parcelada")
        title_label.setProperty("heading", "true")
        header_row.addWidget(title_label)
        header_row.addStretch()
        subtitle_label = QLabel("Visualização completa lado a lado sem necessidade de rolagem")
        subtitle_label.setProperty("subtitle", "true")
        header_row.addWidget(subtitle_label)
        root_layout.addLayout(header_row)

        # Main Side-by-Side Body (Left: Form & Filters | Right: Full Schedule Preview)
        body_layout = QHBoxLayout()
        body_layout.setSpacing(12)

        # =====================================================================
        # LEFT COLUMN: Filter, Employee Selection & Purchase Parameters
        # =====================================================================
        left_panel = QFrame(self)
        left_panel.setProperty("card", "true")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(12, 12, 12, 12)
        left_layout.setSpacing(10)

        # 1. Company Filter + Quick Client Registration Button
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        lbl_filtro_emp = QLabel("Filtrar por Empresa:")
        filter_row.addWidget(lbl_filtro_emp)

        self.filtro_empresa_combo = QComboBox(self)
        self.filtro_empresa_combo.addItems(["Todas", "ENTIDADE A", "ENTIDADE B"])
        self.filtro_empresa_combo.setToolTip("Filtra a lista de funcionários por empresa")
        self.filtro_empresa_combo.currentIndexChanged.connect(self._on_filtro_empresa_changed)
        filter_row.addWidget(self.filtro_empresa_combo, 1)

        self.btn_novo_cliente = QPushButton("+ Cadastrar Novo", self)
        self.btn_novo_cliente.setToolTip("Cadastrar rapidamente um novo funcionário")
        self.btn_novo_cliente.clicked.connect(self._abrir_cadastro_rapido)
        filter_row.addWidget(self.btn_novo_cliente)

        left_layout.addLayout(filter_row)

        # 2. Employee Selector
        left_layout.addWidget(QLabel("Funcionário / Beneficiário:"))
        self.cliente_combo = QComboBox(self)
        self.cliente_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.cliente_combo.currentIndexChanged.connect(self._on_cliente_changed)
        left_layout.addWidget(self.cliente_combo)

        # 3. Company Badge (Locked read-only)
        badge_layout = QHBoxLayout()
        badge_layout.setSpacing(8)
        badge_layout.addWidget(QLabel("Empresa de Cobrança (bloqueada):"))
        self.empresa_badge = QLineEdit(self)
        self.empresa_badge.setReadOnly(True)
        self.empresa_badge.setEnabled(False)
        self.empresa_badge.setPlaceholderText("Selecione um funcionário...")
        badge_layout.addWidget(self.empresa_badge, 1)
        left_layout.addLayout(badge_layout)

        # Divider line
        divider = QFrame(self)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFrameShadow(QFrame.Shadow.Sunken)
        left_layout.addWidget(divider)

        # 4. Purchase Details Grid (Valor Total | Nº de Parcelas | 1° Vencimento)
        form_grid = QGridLayout()
        form_grid.setHorizontalSpacing(10)
        form_grid.setVerticalSpacing(6)

        form_grid.addWidget(QLabel("Valor Total (R$):"), 0, 0)
        self.valor_input = QLineEdit(self)
        self.valor_input.setPlaceholderText("Ex: 300,00")
        self.valor_input.textChanged.connect(self._atualizar_previa)
        form_grid.addWidget(self.valor_input, 1, 0)

        form_grid.addWidget(QLabel("Nº de Parcelas:"), 0, 1)
        self.parcelas_spin = QSpinBox(self)
        self.parcelas_spin.setRange(1, 72)
        self.parcelas_spin.setValue(1)
        self.parcelas_spin.valueChanged.connect(self._atualizar_previa)
        form_grid.addWidget(self.parcelas_spin, 1, 1)

        self.lbl_primeiro_vencimento = QLabel("1° Vencimento")
        form_grid.addWidget(self.lbl_primeiro_vencimento, 2, 0, 1, 2)
        self.competencia_input = QLineEdit(self)
        hoje = datetime.date.today()
        self.competencia_input.setText(hoje.strftime("%Y-%m"))
        self.competencia_input.setPlaceholderText("AAAA-MM (Vencimento dia 10)")
        self.competencia_input.textChanged.connect(self._atualizar_previa)
        form_grid.addWidget(self.competencia_input, 3, 0, 1, 2)

        left_layout.addLayout(form_grid)
        left_layout.addStretch(1)

        # 5. Summary Banner inside Left Panel
        summary_box = QFrame(self)
        summary_box.setProperty("summary_box", "true")
        summary_box_layout = QHBoxLayout(summary_box)
        summary_box_layout.setContentsMargins(10, 8, 10, 8)
        self.soma_parcelas_label = QLabel("Total das parcelas: R$ 0,00", self)
        self.soma_parcelas_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.soma_parcelas_label.setStyleSheet("font-weight: 700; font-size: 13px;")
        summary_box_layout.addWidget(self.soma_parcelas_label)
        left_layout.addWidget(summary_box)

        body_layout.addWidget(left_panel, 4)

        # =====================================================================
        # RIGHT COLUMN: Full Installment Schedule Preview (No Scrolling Needed)
        # =====================================================================
        right_panel = QFrame(self)
        right_panel.setProperty("card", "true")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(8)

        lbl_previa = QLabel("Prévia do Cronograma de Parcelas (Vencimento fixo dia 10):")
        lbl_previa.setStyleSheet("font-weight: 700;")
        right_layout.addWidget(lbl_previa)

        self.tabela_previa = QTableWidget(self)
        self.tabela_previa.setColumnCount(4)
        self.tabela_previa.setHorizontalHeaderLabels([
            "Parcela",
            "Vencimento",
            "Competência",
            "Valor da Parcela",
        ])
        self.tabela_previa.verticalHeader().setVisible(False)
        self.tabela_previa.verticalHeader().setDefaultSectionSize(24)
        self.tabela_previa.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.tabela_previa.setWordWrap(False)
        self.tabela_previa.horizontalHeader().setMinimumSectionSize(72)
        self.tabela_previa.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.tabela_previa.setColumnWidth(0, 76)
        self.tabela_previa.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tabela_previa.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tabela_previa.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tabela_previa.setAlternatingRowColors(True)
        self.tabela_previa.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        right_layout.addWidget(self.tabela_previa, 1)

        body_layout.addWidget(right_panel, 5)
        root_layout.addLayout(body_layout, 1)

        # =====================================================================
        # BOTTOM BAR: Action Buttons
        # =====================================================================
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancelar)

        self.btn_salvar = QPushButton("Salvar Venda", self)
        self.btn_salvar.setProperty("primary", "true")
        self.btn_salvar.clicked.connect(self.salvar)
        btn_layout.addWidget(self.btn_salvar)

        root_layout.addLayout(btn_layout)

        # Initial load
        self._recarregar_clientes()
        self._atualizar_previa()

    def _ajustar_dimensoes_responsivas(self) -> None:
        """Adjusts dialog dimensions proportionally to the active monitor without overflowing."""
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            w = min(920, max(720, int(avail.width() * 0.68)))
            h = min(540, max(440, int(avail.height() * 0.66)))
            self.resize(w, h)
            self.setMinimumSize(min(700, avail.width() - 40), min(420, avail.height() - 40))
        else:
            self.resize(880, 500)
            self.setMinimumSize(700, 420)

    def _on_filtro_empresa_changed(self, _index: int = 0) -> None:
        self._recarregar_clientes()

    def _recarregar_clientes(self, selecionar_id: Optional[int] = None) -> None:
        # If selecionar_id is given (e.g., from CadastroRapidoDialog), ensure the company filter allows it
        if selecionar_id is not None:
            try:
                novo_c = services.obter_cliente(selecionar_id, db_path=self.db_path)
                if novo_c:
                    filtro_atual = self.filtro_empresa_combo.currentText().strip()
                    if filtro_atual not in ("Todas", novo_c.get("empresa", "")):
                        self.filtro_empresa_combo.blockSignals(True)
                        self.filtro_empresa_combo.setCurrentIndex(0)  # "Todas"
                        self.filtro_empresa_combo.blockSignals(False)
            except Exception:
                pass

        filtro_emp = self.filtro_empresa_combo.currentText().strip()
        if filtro_emp == "Todas":
            filtro_emp_param = None
        else:
            filtro_emp_param = filtro_emp

        self.cliente_combo.blockSignals(True)
        self.cliente_combo.clear()

        try:
            clientes = services.listar_clientes(
                filtro_empresa=filtro_emp_param,
                apenas_ativos=True,
                db_path=self.db_path,
            )
        except Exception:
            clientes = []

        select_idx = 0
        for idx, c in enumerate(clientes):
            nome = c.get("nome", "")
            cartao = c.get("numero_cartao", "")
            empresa = c.get("empresa", "")
            cid = c.get("id")
            display_text = f"{nome} (Cartão: {cartao} - {empresa})"
            self.cliente_combo.addItem(
                display_text,
                userData={"id": cid, "empresa": empresa, "nome": nome, "cartao": cartao},
            )
            if selecionar_id and cid == selecionar_id:
                select_idx = idx

        self.cliente_combo.blockSignals(False)
        if self.cliente_combo.count() > 0:
            self.cliente_combo.setCurrentIndex(select_idx)
            self._on_cliente_changed(select_idx)
        else:
            self.empresa_badge.setText("")

    def _on_cliente_changed(self, index: int) -> None:
        if index < 0 or index >= self.cliente_combo.count():
            self.empresa_badge.setText("")
            return

        data = self.cliente_combo.itemData(index)
        if isinstance(data, dict):
            empresa = data.get("empresa", "")
            self.empresa_badge.setText(empresa)
        else:
            text = self.cliente_combo.itemText(index)
            if "ENTIDADE B" in text:
                self.empresa_badge.setText("ENTIDADE B")
            elif "ENTIDADE A" in text:
                self.empresa_badge.setText("ENTIDADE A")
            else:
                self.empresa_badge.setText("")

    def _abrir_cadastro_rapido(self) -> None:
        dlg = CadastroRapidoDialog(self, db_path=self.db_path)
        dlg.exec()

    def _atualizar_previa(self) -> None:
        valor_str = self.valor_input.text().strip()
        num_parcelas = self.parcelas_spin.value()
        comp = self.competencia_input.text().strip()

        if not valor_str or not comp:
            self.tabela_previa.setRowCount(0)
            self.soma_parcelas_label.setText("Total das parcelas: R$ 0,00")
            return

        try:
            previa = services.calcular_previa_parcelas(valor_str, num_parcelas, comp)
            self.tabela_previa.setRowCount(len(previa))

            # Dynamically fit row height so all installments remain visible without scrolling
            avail_h = max(240, self.tabela_previa.viewport().height() or 300)
            row_h = max(18, min(26, avail_h // max(1, len(previa))))
            self.tabela_previa.verticalHeader().setDefaultSectionSize(row_h)

            total_sum = Decimal("0.00")
            for row, p in enumerate(previa):
                # Col 0: Parcela (1/3)
                p_text = f"{p['numero_parcela']}/{p['total_parcelas']}"
                item_p = QTableWidgetItem(p_text)
                item_p.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabela_previa.setItem(row, 0, item_p)

                # Col 1: Vencimento (e.g. 10/11/2026)
                venc_text = p.get("vencimento_br", format_date_br(p["vencimento"]))
                item_v = QTableWidgetItem(venc_text)
                item_v.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabela_previa.setItem(row, 1, item_v)

                # Col 2: Competência (e.g. 2026-11)
                item_c = QTableWidgetItem(p["competencia"])
                item_c.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabela_previa.setItem(row, 2, item_c)

                # Col 3: Valor (e.g. R$ 100,00)
                val_dec = Decimal(p["valor"])
                total_sum += val_dec
                val_text = p.get("valor_formatado", format_currency_br(val_dec))
                item_val = QTableWidgetItem(val_text)
                item_val.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabela_previa.setItem(row, 3, item_val)

            self.soma_parcelas_label.setText(f"Total das parcelas: {format_currency_br(total_sum)}")
        except Exception:
            self.tabela_previa.setRowCount(0)
            self.soma_parcelas_label.setText("Total das parcelas: R$ 0,00")

    def salvar(self) -> None:
        if self.cliente_combo.currentIndex() < 0 or self.cliente_combo.count() == 0:
            QMessageBox.warning(self, "Aviso", "Selecione um funcionário para a venda.")
            return

        data = self.cliente_combo.itemData(self.cliente_combo.currentIndex())
        if not data or "id" not in data:
            QMessageBox.warning(self, "Aviso", "Selecione um funcionário válido.")
            return

        cid = data["id"]
        valor_str = self.valor_input.text().strip()
        num_parcelas = self.parcelas_spin.value()
        comp = self.competencia_input.text().strip()

        if not valor_str:
            QMessageBox.warning(self, "Campo Obrigatório", "Informe o valor total da venda.")
            return

        try:
            services.registrar_venda(
                cliente_id=cid,
                valor_total=valor_str,
                num_parcelas=num_parcelas,
                competencia_inicial=comp,
                descricao="",
                db_path=self.db_path,
            )
            self.accept()
        except ValueError as err:
            QMessageBox.warning(self, "Erro de Validação", str(err))
        except Exception as err:
            QMessageBox.critical(self, "Erro ao Registrar Venda", f"Ocorreu um erro: {err}")
