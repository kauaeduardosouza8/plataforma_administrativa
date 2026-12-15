"""
ui/clientes_view.py - Client Management View (Side-by-Side Convênios Corporativos Tables + Accumulated Total)
Sistema de Controle de Compras Convênios Corporativos
"""

from decimal import Decimal
from typing import Optional, Union, List, Dict, Any
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QCheckBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QMessageBox,
    QFrame,
)
from PySide6.QtCore import Qt

import plataforma_admin.legado.convenios.services as services
from plataforma_admin.legado.convenios.database import format_currency_br


class ClienteDialog(QDialog):
    """
    Modal dialog for creating or editing an employee (cliente).
    Provides strict validation, duplicate detection, and company migration impact warning.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        cliente_id: Optional[int] = None,
        db_path: Optional[Union[str, Path]] = None,
    ):
        super().__init__(parent)
        self.cliente_id = cliente_id
        self.db_path = db_path
        self.original_empresa: Optional[str] = None

        self.setWindowTitle("Editar Funcionário" if cliente_id else "Novo Funcionário")
        self.setMinimumWidth(420)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # Title
        title_label = QLabel(
            "Editar Cadastro de Funcionário" if cliente_id else "Cadastrar Novo Funcionário"
        )
        title_label.setProperty("heading", "true")
        layout.addWidget(title_label)

        # Form fields
        layout.addWidget(QLabel("Nome Completo:"))
        self.nome_input = QLineEdit(self)
        self.nome_input.setPlaceholderText("Ex: João da Silva")
        layout.addWidget(self.nome_input)

        layout.addWidget(QLabel("Número do Cartão (preserva zeros à esquerda):"))
        self.cartao_input = QLineEdit(self)
        self.cartao_input.setPlaceholderText("Ex: 001234")
        layout.addWidget(self.cartao_input)

        layout.addWidget(QLabel("Empresa de Vínculo:"))
        self.empresa_combo = QComboBox(self)
        self.empresa_combo.addItems(["ENTIDADE A", "ENTIDADE B"])
        layout.addWidget(self.empresa_combo)

        self.ativo_check = QCheckBox("Funcionário Ativo", self)
        self.ativo_check.setChecked(True)
        layout.addWidget(self.ativo_check)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancelar)

        self.btn_salvar = QPushButton("Salvar", self)
        self.btn_salvar.setProperty("primary", "true")
        self.btn_salvar.clicked.connect(self.salvar)
        btn_layout.addWidget(self.btn_salvar)

        layout.addLayout(btn_layout)

        # Load existing data if editing
        if self.cliente_id:
            self._load_cliente_data()

    def _load_cliente_data(self) -> None:
        client = services.obter_cliente(self.cliente_id, db_path=self.db_path)
        if client:
            self.nome_input.setText(client.get("nome", ""))
            self.cartao_input.setText(str(client.get("numero_cartao", "")))
            empresa = client.get("empresa", "ENTIDADE A")
            self.original_empresa = empresa
            idx = self.empresa_combo.findText(empresa)
            if idx >= 0:
                self.empresa_combo.setCurrentIndex(idx)
            self.ativo_check.setChecked(bool(client.get("ativo", 1)))

    def salvar(self) -> None:
        nome = self.nome_input.text().strip()
        cartao = self.cartao_input.text().strip()
        empresa = self.empresa_combo.currentText().strip()
        ativo = 1 if self.ativo_check.isChecked() else 0

        if not nome:
            QMessageBox.warning(self, "Campo Obrigatório", "O nome do funcionário não pode ser vazio.")
            return

        if not cartao:
            QMessageBox.warning(self, "Campo Obrigatório", "O número do cartão não pode ser vazio.")
            return

        # Check for company migration impact if editing
        if self.cliente_id and self.original_empresa and empresa != self.original_empresa:
            try:
                has_history = services.verificar_migracao_empresa(
                    self.cliente_id, empresa, db_path=self.db_path
                )
                if has_history:
                    msg = (
                        f"Atenção: O funcionário possui histórico de vendas registradas sob a empresa "
                        f"'{self.original_empresa}'.\n\n"
                        f"A alteração para '{empresa}' afetará APENAS vendas futuras. "
                        f"Todas as vendas e parcelas passadas permanecerão vinculadas à "
                        f"empresa anterior ({self.original_empresa}).\n\nDeseja confirmar a alteração?"
                    )
                    res = QMessageBox.question(
                        self,
                        "Aviso de Migração de Empresa",
                        msg,
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if res != QMessageBox.StandardButton.Yes:
                        return
            except Exception:
                pass

        try:
            services.salvar_cliente(
                id=self.cliente_id,
                nome=nome,
                numero_cartao=cartao,
                empresa=empresa,
                ativo=ativo,
                db_path=self.db_path,
            )
            self.accept()
        except ValueError as err:
            QMessageBox.warning(self, "Erro de Validação", str(err))
        except Exception as err:
            QMessageBox.critical(self, "Erro ao Salvar", f"Ocorreu um erro inesperado: {err}")


class ClientesView(QWidget):
    """
    Main management view for clients (employees).
    Features:
    - Separated side-by-side tables for each company: Convênios (Left) and ENTIDADE_B (Right).
    - Displays next to each employee's name the exact total accumulated by that employee.
    - Search by name/card, active status filter, and actions to add, edit, and deactivate clients.
    """

    def __init__(self, parent: Optional[QWidget] = None, db_path: Optional[Union[str, Path]] = None):
        super().__init__(parent)
        self.db_path = db_path
        self._ultima_tabela_ativa: Optional[QTableWidget] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        # Header & Filter Action Bar
        filter_card = QFrame(self)
        filter_card.setProperty("card", "true")
        filter_layout = QHBoxLayout(filter_card)
        filter_layout.setContentsMargins(12, 8, 12, 8)
        filter_layout.setSpacing(10)

        title = QLabel("Gerenciamento de Funcionários")
        title.setProperty("heading", "true")
        filter_layout.addWidget(title)

        filter_layout.addSpacing(8)

        filter_layout.addWidget(QLabel("Buscar:"))
        self.busca_input = QLineEdit(self)
        self.busca_input.setPlaceholderText("Digite nome ou número do cartão... (Ctrl+F)")
        self.busca_input.textChanged.connect(self.carregar_clientes)
        filter_layout.addWidget(self.busca_input, 1)

        # Retained for filter compatibility; defaults to "Todas" so both company tables stay visible
        self.empresa_filter = QComboBox(self)
        self.empresa_filter.addItems(["Todas", "ENTIDADE A", "ENTIDADE B"])
        self.empresa_filter.setVisible(False)
        self.empresa_filter.currentIndexChanged.connect(self.carregar_clientes)

        self.ativos_check = QCheckBox("Apenas Ativos", self)
        self.ativos_check.setChecked(True)
        self.ativos_check.stateChanged.connect(self.carregar_clientes)
        filter_layout.addWidget(self.ativos_check)

        self.btn_saldo_header = QPushButton("Saldo: R$ 0,00", self)
        self.btn_saldo_header.setVisible(False)

        self.btn_novo = QPushButton("+ Novo Funcionário", self)
        self.btn_novo.setProperty("primary", "true")
        self.btn_novo.clicked.connect(self._abrir_novo_dialog)
        filter_layout.addWidget(self.btn_novo)

        layout.addWidget(filter_card)

        # =====================================================================
        # Side-by-Side Company Tables: Convênios (Left) | ENTIDADE_B (Right)
        # =====================================================================
        tables_row = QHBoxLayout()
        tables_row.setContentsMargins(0, 0, 0, 0)
        tables_row.setSpacing(14)

        # --- LEFT PANEL: Convênios ---
        self.convenios_panel = QFrame(self)
        self.convenios_panel.setProperty("table_panel", "true")
        convenios_col = QVBoxLayout(self.convenios_panel)
        convenios_col.setContentsMargins(10, 10, 10, 10)
        convenios_col.setSpacing(8)

        convenios_header_bar = QHBoxLayout()
        lbl_convenios_badge = QLabel("ENTIDADE A")
        lbl_convenios_badge.setProperty("badge", "convenios")
        convenios_header_bar.addWidget(lbl_convenios_badge)

        self.convenios_info_label = QLabel("0 funcionários  •  Total Acumulado: R$ 0,00")
        self.convenios_info_label.setProperty("count_pill", "true")
        convenios_header_bar.addWidget(self.convenios_info_label)
        convenios_header_bar.addStretch()
        convenios_col.addLayout(convenios_header_bar)

        self.tabela_convenios = QTableWidget(self)
        self._configurar_tabela_empresa(self.tabela_convenios, "Nome do Funcionário")
        self.tabela_convenios.itemSelectionChanged.connect(
            lambda: self._on_selection_changed(self.tabela_convenios, self.tabela_entidade_b)
        )
        self.tabela_convenios.doubleClicked.connect(self._abrir_editar_dialog)
        convenios_col.addWidget(self.tabela_convenios, 1)

        tables_row.addWidget(self.convenios_panel, 5)

        # --- RIGHT PANEL: ENTIDADE_B ---
        self.fap_panel = QFrame(self)
        self.fap_panel.setProperty("table_panel", "true")
        fap_col = QVBoxLayout(self.fap_panel)
        fap_col.setContentsMargins(10, 10, 10, 10)
        fap_col.setSpacing(8)

        fap_header_bar = QHBoxLayout()
        lbl_fap_badge = QLabel("ENTIDADE B")
        lbl_fap_badge.setProperty("badge", "entidade_b")
        fap_header_bar.addWidget(lbl_fap_badge)

        self.fap_info_label = QLabel("0 funcionários  •  Total Acumulado: R$ 0,00")
        self.fap_info_label.setProperty("count_pill", "true")
        fap_header_bar.addWidget(self.fap_info_label)
        fap_header_bar.addStretch()
        fap_col.addLayout(fap_header_bar)

        self.tabela_entidade_b = QTableWidget(self)
        self._configurar_tabela_empresa(self.tabela_entidade_b, "Nome do Funcionário")
        self.tabela_entidade_b.itemSelectionChanged.connect(
            lambda: self._on_selection_changed(self.tabela_entidade_b, self.tabela_convenios)
        )
        self.tabela_entidade_b.doubleClicked.connect(self._abrir_editar_dialog)
        fap_col.addWidget(self.tabela_entidade_b, 1)

        tables_row.addWidget(self.fap_panel, 5)

        layout.addLayout(tables_row, 1)

        # Alias self.tabela to self.tabela_convenios for backward compatibility
        self.tabela = self.tabela_convenios
        self._ultima_tabela_ativa = self.tabela_convenios

        # Action Buttons below tables
        actions_layout = QHBoxLayout()
        actions_layout.addStretch()

        self.btn_editar = QPushButton("Editar Selecionado", self)
        self.btn_editar.clicked.connect(self._abrir_editar_dialog)
        actions_layout.addWidget(self.btn_editar)

        self.btn_desativar = QPushButton("Desativar Funcionário", self)
        self.btn_desativar.clicked.connect(self._desativar_selecionado)
        actions_layout.addWidget(self.btn_desativar)

        layout.addLayout(actions_layout)

        # Load initial data
        self.carregar_clientes()

    def _configurar_tabela_empresa(self, table: QTableWidget, header_nome: str) -> None:
        table.setColumnCount(5)
        table.setHorizontalHeaderLabels([
            header_nome,
            "Total Acumulado",
            "Nº Cartão",
            "Status",
            "Cadastrado Em",
        ])
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(28)
        table.setTextElideMode(Qt.TextElideMode.ElideNone)
        table.setWordWrap(False)
        header = table.horizontalHeader()
        header.setMinimumSectionSize(70)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        table.setColumnWidth(1, 138)  # Total Acumulado
        table.setColumnWidth(2, 102)  # Nº Cartão
        table.setColumnWidth(3, 84)   # Status
        table.setColumnWidth(4, 110)  # Cadastrado Em
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        table.setAlternatingRowColors(True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ajustar_largura_colunas_clientes(self.tabela_convenios)
        self._ajustar_largura_colunas_clientes(self.tabela_entidade_b)
        for lbl in (self.convenios_info_label, self.fap_info_label):
            lbl.setMinimumWidth(lbl.fontMetrics().horizontalAdvance(lbl.text()) + 22)

    def _ajustar_largura_colunas_clientes(self, table: QTableWidget) -> None:
        header = table.horizontalHeader()
        h_fm = header.fontMetrics()
        c_fm = table.fontMetrics()
        min_widths = {
            1: 138,  # Total Acumulado
            2: 102,  # Nº Cartão
            3: 84,   # Status
            4: 110,  # Cadastrado Em
        }
        for col, min_w in min_widths.items():
            h_item = table.horizontalHeaderItem(col)
            h_text_w = h_fm.horizontalAdvance(h_item.text()) + 24 if h_item else min_w
            hint_w = table.sizeHintForColumn(col)
            max_cell_w = 0
            for r in range(table.rowCount()):
                it = table.item(r, col)
                if it and it.text():
                    max_cell_w = max(max_cell_w, c_fm.horizontalAdvance(it.text()) + 28)
            table.setColumnWidth(col, max(min_w, h_text_w, hint_w + 28, max_cell_w))

    def _on_selection_changed(self, active_table: QTableWidget, other_table: QTableWidget) -> None:
        if active_table.selectedIndexes():
            self._ultima_tabela_ativa = active_table
            other_table.blockSignals(True)
            other_table.clearSelection()
            other_table.blockSignals(False)

    def carregar_clientes(self) -> None:
        busca = self.busca_input.text().strip() or None
        apenas_ativos = self.ativos_check.isChecked()

        try:
            clientes_convenios = services.listar_clientes(
                filtro_empresa="ENTIDADE A",
                busca=busca,
                apenas_ativos=apenas_ativos,
                db_path=self.db_path,
            )
        except Exception:
            clientes_convenios = []

        try:
            clientes_fap = services.listar_clientes(
                filtro_empresa="ENTIDADE B",
                busca=busca,
                apenas_ativos=apenas_ativos,
                db_path=self.db_path,
            )
        except Exception:
            clientes_fap = []

        soma_convenios = self._popular_tabela_clientes(self.tabela_convenios, clientes_convenios)
        self.convenios_info_label.setText(
            f"{len(clientes_convenios)} funcionários  •  Total Acumulado: {format_currency_br(soma_convenios)}"
        )

        soma_fap = self._popular_tabela_clientes(self.tabela_entidade_b, clientes_fap)
        self.fap_info_label.setText(
            f"{len(clientes_fap)} funcionários  •  Total Acumulado: {format_currency_br(soma_fap)}"
        )
        self.atualizar_saldo_header()

    def atualizar_saldo_header(self) -> None:
        from PySide6.QtCore import QSize
        from plataforma_admin.legado.convenios.ui.theme import get_theme_colors, create_mono_icon

        try:
            tema = services.obter_configuracao("tema", default="escuro", db_path=self.db_path).lower()
            resumo_saldo = services.obter_saldo_acumulado(db_path=self.db_path)
            saldo_val = Decimal(str(resumo_saldo.get("saldo_acumulado", "0.00")))
            sobras_val = Decimal(str(resumo_saldo.get("total_sobras", "0.00")))
            faltas_val = Decimal(str(resumo_saldo.get("total_faltas", "0.00")))
            qtd_fech = int(resumo_saldo.get("quantidade_fechamentos", 0))
        except Exception:
            tema = "escuro"
            saldo_val = Decimal("0.00")
            sobras_val = Decimal("0.00")
            faltas_val = Decimal("0.00")
            qtd_fech = 0

        palette = get_theme_colors(tema)
        if saldo_val > Decimal("0.00"):
            texto = f"Saldo: +{format_currency_br(saldo_val)}"
            state = "positive"
            icon_color = palette["diff_pos_fg"]
        elif saldo_val < Decimal("0.00"):
            texto = f"Saldo: -{format_currency_br(abs(saldo_val))}"
            state = "negative"
            icon_color = palette["diff_neg_fg"]
        else:
            texto = f"Saldo: {format_currency_br(Decimal('0.00'))}"
            state = "neutral"
            icon_color = palette["text_main"]

        tooltip = (
            f"Saldo Acumulado de Fechamentos: {format_currency_br(saldo_val)}\n"
            f"• Sobras Acumuladas (+): {format_currency_br(sobras_val)}\n"
            f"• Faltas Debitadas (-): {format_currency_br(faltas_val)}\n"
            f"• Fechamentos Registrados: {qtd_fech}\n"
            f"Clique para abrir o extrato detalhado."
        )

        self.btn_saldo_header.setText(texto)
        self.btn_saldo_header.setToolTip(tooltip)
        self.btn_saldo_header.setProperty("saldo_state", state)
        self.btn_saldo_header.setIcon(create_mono_icon("wallet", icon_color, 16))
        self.btn_saldo_header.setIconSize(QSize(16, 16))
        self.btn_saldo_header.style().unpolish(self.btn_saldo_header)
        self.btn_saldo_header.style().polish(self.btn_saldo_header)

    def _abrir_extrato_saldo(self) -> None:
        from plataforma_admin.legado.convenios.ui.fechamento_dialog import SaldoHistoricoDialog
        dlg = SaldoHistoricoDialog(parent=self, db_path=self.db_path)
        dlg.exec()

    def _popular_tabela_clientes(
        self, table: QTableWidget, clientes: List[Dict[str, Any]]
    ) -> Decimal:
        table.setRowCount(len(clientes))
        soma_empresa = Decimal("0.00")

        for row, c in enumerate(clientes):
            nome = str(c.get("nome", "")).strip()
            total_dec = Decimal(str(c.get("total_acumulado", Decimal("0.00"))))
            soma_empresa += total_dec
            total_fmt = c.get("total_acumulado_formatado", format_currency_br(total_dec))

            # Column 0: Nome do Funcionário (apenas o nome)
            item_nome = QTableWidgetItem(nome)
            item_nome.setData(Qt.ItemDataRole.UserRole, c.get("id"))
            item_nome.setToolTip(f"Funcionário: {nome}")
            table.setItem(row, 0, item_nome)

            # Column 1: Total Acumulado (dedicated adjacent column)
            item_total = QTableWidgetItem(total_fmt)
            item_total.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(row, 1, item_total)

            # Column 2: Cartão
            item_cartao = QTableWidgetItem(str(c.get("numero_cartao", "")))
            item_cartao.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(row, 2, item_cartao)

            # Column 3: Status
            status_text = "Ativo" if c.get("ativo", 1) else "Inativo"
            item_status = QTableWidgetItem(status_text)
            item_status.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(row, 3, item_status)

            # Column 4: Cadastrado Em
            item_data = QTableWidgetItem(str(c.get("criado_em", "")).split(" ")[0])
            item_data.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(row, 4, item_data)

        self._ajustar_largura_colunas_clientes(table)
        return soma_empresa

    def _get_selected_cliente_id(self) -> Optional[int]:
        for tbl in (self._ultima_tabela_ativa, self.tabela_convenios, self.tabela_entidade_b):
            if tbl is not None and tbl.selectedIndexes():
                row = tbl.selectedIndexes()[0].row()
                item = tbl.item(row, 0)
                if item:
                    return item.data(Qt.ItemDataRole.UserRole)
        return None

    def _abrir_novo_dialog(self) -> None:
        dlg = ClienteDialog(self, db_path=self.db_path)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.carregar_clientes()

    def _abrir_editar_dialog(self) -> None:
        cid = self._get_selected_cliente_id()
        if not cid:
            QMessageBox.information(self, "Aviso", "Selecione um funcionário em uma das tabelas para editar.")
            return
        dlg = ClienteDialog(self, cliente_id=cid, db_path=self.db_path)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.carregar_clientes()

    def _desativar_selecionado(self) -> None:
        cid = self._get_selected_cliente_id()
        if not cid:
            QMessageBox.information(self, "Aviso", "Selecione um funcionário para desativar.")
            return

        res = QMessageBox.question(
            self,
            "Confirmar Desativação",
            "Deseja realmente desativar este funcionário? Suas vendas passadas permanecerão intactas.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if res == QMessageBox.StandardButton.Yes:
            try:
                services.desativar_cliente(cid, db_path=self.db_path)
                self.carregar_clientes()
            except Exception as err:
                QMessageBox.critical(self, "Erro", f"Não foi possível desativar: {err}")
