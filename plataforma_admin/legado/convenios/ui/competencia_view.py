"""
ui/competencia_view.py - Organic Side-by-Side Monthly Competency & Auditing Screen
Sistema de Controle de Compras Convênios Corporativos
"""

import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Union, Dict, Any, List
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget,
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
    QFrame,
    QDialog,
    QMessageBox,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush, QShortcut, QKeySequence

import plataforma_admin.legado.convenios.services as services
from plataforma_admin.legado.convenios.database import format_currency_br, format_competencia_display
from plataforma_admin.legado.convenios.ui.theme import get_theme_colors
from plataforma_admin.legado.convenios.ui.fechamento_dialog import FechamentoDialog
from plataforma_admin.legado.convenios.ui.nova_venda_dialog import NovaVendaDialog


class CompetenciaView(QWidget):
    """
    Monthly accounting & auditing screen combining:
    1. Organic rounded design with full Dark Mode & Light Mode support (PBMS Tracker aesthetic).
    2. Exact side-by-side spreadsheet organization:
       - Left Table:  [✓ | NOME : Convênios    | V. TOTAL | V.PARC | X.PARC | N.PARC]
       - Right Table: [✓ | NOME : ENTIDADE_B | V. TOTAL | V.PARC | X.PARC | N.PARC]
       - Soft rose tint on final installments (numero_parcela == total_parcelas), adapting to Dark/Light mode.
       - Action button to exclude a registered launch (Excluir Lançamento).
       - Bottom 3-Column Summary Footer:
         Left (TOTAL BR. / TOTAL LIQ. Convênios) | Center (TOTAL / Recebido / Diferença) | Right (TOTAL BR. / TOTAL LIQ. ENTIDADE_B)
    """

    TAXA_LIQUIDA = Decimal("0.90")

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        db_path: Optional[Union[str, Path]] = None,
    ):
        super().__init__(parent)
        self.db_path = db_path
        self.competencia_atual = datetime.date.today().strftime("%Y-%m")
        self._total_center_liquido = Decimal("0.00")
        self._ultima_tabela_ativa: Optional[QTableWidget] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        # =====================================================================
        # 1. Top Organic Action Bar (Competência, Search, Excluir, Fechamento & + Nova Venda)
        # =====================================================================
        ctrl_card = QFrame(self)
        ctrl_card.setProperty("card", "true")
        ctrl_layout = QHBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(10, 6, 10, 6)
        ctrl_layout.setSpacing(6)

        # Month navigator (minimalist monochrome chevrons)
        self.btn_mes_ant = QPushButton("", self)
        self.btn_mes_ant.setFixedWidth(32)
        self.btn_mes_ant.setToolTip("Mês anterior (Alt+← ou PageUp)")
        self.btn_mes_ant.clicked.connect(self._mes_anterior)
        ctrl_layout.addWidget(self.btn_mes_ant)

        self.competencia_combo = QComboBox(self)
        self.competencia_combo.setEditable(True)
        self.competencia_combo.setMinimumWidth(98)
        self.competencia_combo.setToolTip("Selecionar competência (Alt+← / Alt+→ para alternar)")
        self.competencia_combo.currentTextChanged.connect(self._on_competencia_changed)
        ctrl_layout.addWidget(self.competencia_combo)

        self.btn_mes_prox = QPushButton("", self)
        self.btn_mes_prox.setFixedWidth(32)
        self.btn_mes_prox.setToolTip("Próximo mês (Alt+→ ou PageDown)")
        self.btn_mes_prox.clicked.connect(self._mes_proximo)
        ctrl_layout.addWidget(self.btn_mes_prox)

        # Header Balance Pill + Icon positioned in top-left corner immediately next to month selector
        self.btn_saldo_header = QPushButton("Saldo: R$ 0,00", self)
        self.btn_saldo_header.setProperty("saldo_pill", "true")
        self.btn_saldo_header.setProperty("saldo_state", "neutral")
        self.btn_saldo_header.setToolTip("Saldo acumulado de fechamentos (Sobras e Faltas). Clique para ver o extrato.")
        self.btn_saldo_header.clicked.connect(self._abrir_extrato_saldo)
        ctrl_layout.addWidget(self.btn_saldo_header)

        self.comp_label = QLabel("", self)
        self.comp_label.setProperty("comp_pill", "true")
        ctrl_layout.addWidget(self.comp_label)

        self.geral_metric_counts = QLabel("0 parcelas", self)
        self.geral_metric_counts.setProperty("count_pill", "true")
        ctrl_layout.addWidget(self.geral_metric_counts)

        # Organic Search bar (Ctrl+F / F5)
        self.busca_input = QLineEdit(self)
        self.busca_input.setPlaceholderText("Buscar funcionário por nome ou cartão... (Ctrl+F)")
        self.busca_input.setMinimumWidth(140)
        self.busca_input.textChanged.connect(self._recarregar_tabelas)
        ctrl_layout.addWidget(self.busca_input, 1)

        # Hidden for compatibility (checkbox and text for pending clients removed from UI as requested)
        self.pendentes_check = QCheckBox(self)
        self.pendentes_check.setChecked(False)
        self.pendentes_check.setVisible(False)

        # Action button: Excluir Lançamento
        self.btn_excluir_lancamento = QPushButton("Excluir Lançamento", self)
        self.btn_excluir_lancamento.setProperty("danger", "true")
        self.btn_excluir_lancamento.setToolTip("Excluir o lançamento selecionado na tabela (Atalho: Delete)")
        self.btn_excluir_lancamento.clicked.connect(self.excluir_lancamento_selecionado)
        ctrl_layout.addWidget(self.btn_excluir_lancamento)

        # Action pills on the right (monochrome icons, zero colorful emojis)
        self.btn_novo_cliente_top = QPushButton("+ Cliente", self)
        self.btn_novo_cliente_top.setToolTip("Cadastrar Novo Funcionário (Atalho: Ctrl+N ou F2)")
        self.btn_novo_cliente_top.clicked.connect(self._abrir_novo_cliente_direto)
        ctrl_layout.addWidget(self.btn_novo_cliente_top)

        self.btn_fechamento = QPushButton("Registrar fechamento →", self)
        self.btn_fechamento.setProperty("soft_pill", "true")
        self.btn_fechamento.setToolTip("Abrir conferência e fechamento financeiro do mês")
        self.btn_fechamento.clicked.connect(self._abrir_fechamento)
        ctrl_layout.addWidget(self.btn_fechamento)

        self.btn_nova_venda_top = QPushButton("+ Nova Venda", self)
        self.btn_nova_venda_top.setProperty("primary", "true")
        self.btn_nova_venda_top.setToolTip("Registrar nova venda parcelada (Atalho: F3)")
        self.btn_nova_venda_top.clicked.connect(self._abrir_nova_venda_direto)
        ctrl_layout.addWidget(self.btn_nova_venda_top)

        layout.addWidget(ctrl_card)

        # =====================================================================
        # 2. Main Side-by-Side Tables Container (Convênios Left | Gap | ENTIDADE_B Right)
        # =====================================================================
        tables_row = QHBoxLayout()
        tables_row.setContentsMargins(0, 0, 0, 0)
        tables_row.setSpacing(14)

        # --- LEFT PANEL: Convênios ---
        convenios_panel = QFrame(self)
        convenios_panel.setProperty("table_panel", "true")
        convenios_col = QVBoxLayout(convenios_panel)
        convenios_col.setContentsMargins(10, 10, 10, 10)
        convenios_col.setSpacing(8)

        convenios_header_bar = QHBoxLayout()
        lbl_convenios_badge = QLabel("ENTIDADE A")
        lbl_convenios_badge.setProperty("badge", "convenios")
        convenios_header_bar.addWidget(lbl_convenios_badge)

        self.convenios_metric_counts = QLabel("Conferidos: 0 de 0  •  Pendentes: 0")
        self.convenios_metric_counts.setProperty("count_pill", "true")
        convenios_header_bar.addWidget(self.convenios_metric_counts)
        convenios_header_bar.addStretch()
        convenios_col.addLayout(convenios_header_bar)

        self.tabela_convenios = QTableWidget(self)
        self._setup_spreadsheet_table(self.tabela_convenios, "NOME : Convênios")
        self.tabela_convenios.itemSelectionChanged.connect(
            lambda: self._on_table_selection_changed(self.tabela_convenios, self.tabela_entidade_b)
        )
        convenios_col.addWidget(self.tabela_convenios, 1)

        tables_row.addWidget(convenios_panel, 5)

        # --- RIGHT PANEL: ENTIDADE_B ---
        fap_panel = QFrame(self)
        fap_panel.setProperty("table_panel", "true")
        fap_col = QVBoxLayout(fap_panel)
        fap_col.setContentsMargins(10, 10, 10, 10)
        fap_col.setSpacing(8)

        fap_header_bar = QHBoxLayout()
        lbl_fap_badge = QLabel("ENTIDADE B")
        lbl_fap_badge.setProperty("badge", "entidade_b")
        fap_header_bar.addWidget(lbl_fap_badge)

        self.fap_metric_counts = QLabel("Conferidos: 0 de 0  •  Pendentes: 0")
        self.fap_metric_counts.setProperty("count_pill", "true")
        fap_header_bar.addWidget(self.fap_metric_counts)
        fap_header_bar.addStretch()
        fap_col.addLayout(fap_header_bar)

        self.tabela_entidade_b = QTableWidget(self)
        self._setup_spreadsheet_table(self.tabela_entidade_b, "NOME : ENTIDADE_B")
        self.tabela_entidade_b.itemSelectionChanged.connect(
            lambda: self._on_table_selection_changed(self.tabela_entidade_b, self.tabela_convenios)
        )
        fap_col.addWidget(self.tabela_entidade_b, 1)

        tables_row.addWidget(fap_panel, 5)

        layout.addLayout(tables_row, 1)

        # =====================================================================
        # 3. Bottom Summary Bar (Left BR/LIQ | Center TOTAL | Right BR/LIQ)
        # =====================================================================
        footer_frame = QFrame(self)
        footer_frame.setProperty("card", "true")
        footer_layout = QHBoxLayout(footer_frame)
        footer_layout.setContentsMargins(16, 8, 16, 8)
        footer_layout.setSpacing(14)

        # --- Left Totals Box (Convênios: TOTAL BR. / TOTAL LIQ.) ---
        convenios_footer_wrap = QHBoxLayout()
        convenios_footer_wrap.addStretch(1)

        self.convenios_totals_box = QFrame(self)
        self.convenios_totals_box.setProperty("summary_box", "true")
        convenios_grid = QVBoxLayout(self.convenios_totals_box)
        convenios_grid.setContentsMargins(2, 2, 2, 2)
        convenios_grid.setSpacing(1)

        # Row 1: TOTAL BR.
        row_convenios_br = QHBoxLayout()
        row_convenios_br.setContentsMargins(0, 0, 0, 0)
        row_convenios_br.setSpacing(0)
        lbl_a_br = QLabel("TOTAL BR.")
        lbl_a_br.setMinimumSize(96, 28)
        lbl_a_br.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_a_br.setProperty("summary_label", "true")
        self.convenios_metric_total = QLabel("R$ 0,00")
        self.convenios_metric_total.setMinimumSize(114, 28)
        self.convenios_metric_total.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.convenios_metric_total.setProperty("summary_value", "true")
        row_convenios_br.addWidget(lbl_a_br)
        row_convenios_br.addWidget(self.convenios_metric_total)
        convenios_grid.addLayout(row_convenios_br)

        # Row 2: TOTAL LIQ.
        row_convenios_liq = QHBoxLayout()
        row_convenios_liq.setContentsMargins(0, 0, 0, 0)
        row_convenios_liq.setSpacing(0)
        lbl_a_liq = QLabel("TOTAL LIQ.")
        lbl_a_liq.setMinimumSize(96, 28)
        lbl_a_liq.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_a_liq.setProperty("summary_label", "true")
        self.convenios_metric_liquido = QLabel("R$ 0,00")
        self.convenios_metric_liquido.setMinimumSize(114, 28)
        self.convenios_metric_liquido.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.convenios_metric_liquido.setProperty("summary_value", "true")
        row_convenios_liq.addWidget(lbl_a_liq)
        row_convenios_liq.addWidget(self.convenios_metric_liquido)
        convenios_grid.addLayout(row_convenios_liq)

        convenios_footer_wrap.addWidget(self.convenios_totals_box)
        convenios_footer_wrap.addStretch(1)
        footer_layout.addLayout(convenios_footer_wrap, 5)

        # --- Center Total Column (TOTAL / R$ 449,87 / Recebido / -R$ 449,87) ---
        self.center_total_box = QFrame(self)
        self.center_total_box.setMinimumWidth(138)
        self.center_total_box.setProperty("summary_box", "true")
        center_grid = QVBoxLayout(self.center_total_box)
        center_grid.setContentsMargins(2, 2, 2, 2)
        center_grid.setSpacing(0)

        lbl_center_header = QLabel("TOTAL")
        lbl_center_header.setMinimumHeight(24)
        lbl_center_header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_center_header.setProperty("summary_header_center", "true")
        center_grid.addWidget(lbl_center_header)

        self.geral_metric_total = QLabel("R$ 0,00")
        self.geral_metric_total.setMinimumHeight(26)
        self.geral_metric_total.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.geral_metric_total.setProperty("summary_value", "true")
        center_grid.addWidget(self.geral_metric_total)

        self.valor_pago_center_input = QLineEdit(self)
        self.valor_pago_center_input.setMinimumHeight(24)
        self.valor_pago_center_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.valor_pago_center_input.setPlaceholderText("R$ Recebido")
        self.valor_pago_center_input.setProperty("summary_input", "true")
        self.valor_pago_center_input.setToolTip("Informe o valor unificado recebido (Convênios + ENTIDADE_B)")
        self.valor_pago_center_input.textChanged.connect(self._recalcular_diferenca_central)
        self.valor_pago_center_input.editingFinished.connect(self._salvar_fechamento_central)
        center_grid.addWidget(self.valor_pago_center_input)

        self.center_diff_label = QLabel("-R$ 0,00")
        self.center_diff_label.setMinimumHeight(26)
        self.center_diff_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.center_diff_label.setProperty("diff_state", "negative")
        center_grid.addWidget(self.center_diff_label)

        footer_layout.addWidget(self.center_total_box)

        # --- Right Totals Box (ENTIDADE_B: TOTAL BR. / TOTAL LIQ.) ---
        fap_footer_wrap = QHBoxLayout()
        fap_footer_wrap.addStretch(1)

        self.fap_totals_box = QFrame(self)
        self.fap_totals_box.setProperty("summary_box", "true")
        fap_grid = QVBoxLayout(self.fap_totals_box)
        fap_grid.setContentsMargins(2, 2, 2, 2)
        fap_grid.setSpacing(1)

        # Row 1: TOTAL BR.
        row_fap_br = QHBoxLayout()
        row_fap_br.setContentsMargins(0, 0, 0, 0)
        row_fap_br.setSpacing(0)
        lbl_f_br = QLabel("TOTAL BR.")
        lbl_f_br.setMinimumSize(96, 28)
        lbl_f_br.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_f_br.setProperty("summary_label", "true")
        self.fap_metric_total = QLabel("R$ 0,00")
        self.fap_metric_total.setMinimumSize(114, 28)
        self.fap_metric_total.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fap_metric_total.setProperty("summary_value", "true")
        row_fap_br.addWidget(lbl_f_br)
        row_fap_br.addWidget(self.fap_metric_total)
        fap_grid.addLayout(row_fap_br)

        # Row 2: TOTAL LIQ.
        row_fap_liq = QHBoxLayout()
        row_fap_liq.setContentsMargins(0, 0, 0, 0)
        row_fap_liq.setSpacing(0)
        lbl_f_liq = QLabel("TOTAL LIQ.")
        lbl_f_liq.setMinimumSize(96, 28)
        lbl_f_liq.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_f_liq.setProperty("summary_label", "true")
        self.fap_metric_liquido = QLabel("R$ 0,00")
        self.fap_metric_liquido.setMinimumSize(114, 28)
        self.fap_metric_liquido.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fap_metric_liquido.setProperty("summary_value", "true")
        row_fap_liq.addWidget(lbl_f_liq)
        row_fap_liq.addWidget(self.fap_metric_liquido)
        fap_grid.addLayout(row_fap_liq)

        fap_footer_wrap.addWidget(self.fap_totals_box)
        fap_footer_wrap.addStretch(1)
        footer_layout.addLayout(fap_footer_wrap, 5)

        layout.addWidget(footer_frame)

        # Keyboard shortcut Delete -> excluir_lancamento_selecionado
        self._del_shortcut = QShortcut(QKeySequence("Delete"), self)
        self._del_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._del_shortcut.activated.connect(self.excluir_lancamento_selecionado)

        # Apply monochrome vector icons and load data
        self._aplicar_icones_monocromaticos()
        self._carregar_lista_competencias()
        self.carregar_competencia(self.competencia_atual)

    def _on_table_selection_changed(self, active_table: QTableWidget, other_table: QTableWidget) -> None:
        if active_table.selectedIndexes():
            self._ultima_tabela_ativa = active_table
            other_table.blockSignals(True)
            other_table.clearSelection()
            other_table.blockSignals(False)

    def _obter_tema_ativo(self) -> str:
        try:
            return services.obter_configuracao("tema", default="escuro", db_path=self.db_path).lower()
        except Exception:
            return "escuro"

    def _aplicar_icones_monocromaticos(self) -> None:
        from PySide6.QtCore import QSize
        from plataforma_admin.legado.convenios.ui.theme import create_mono_icon

        palette = get_theme_colors(self._obter_tema_ativo())
        fg = palette["text_main"]

        self.btn_mes_ant.setIcon(create_mono_icon("chevron_left", fg, 16))
        self.btn_mes_ant.setIconSize(QSize(16, 16))
        self.btn_mes_prox.setIcon(create_mono_icon("chevron_right", fg, 16))
        self.btn_mes_prox.setIconSize(QSize(16, 16))

        self.btn_excluir_lancamento.setIcon(create_mono_icon("trash", "#F87171", 16))
        self.btn_excluir_lancamento.setIconSize(QSize(16, 16))

        self.btn_novo_cliente_top.setIcon(create_mono_icon("user_plus", fg, 16))
        self.btn_novo_cliente_top.setIconSize(QSize(16, 16))

        self.btn_nova_venda_top.setIcon(create_mono_icon("plus", "#FFFFFF", 16))
        self.btn_nova_venda_top.setIconSize(QSize(16, 16))

    def atualizar_tema(self) -> None:
        """Called when user changes theme/accent so monochrome icons and row brushes refresh."""
        self._aplicar_icones_monocromaticos()
        self._recarregar_tabelas()
        self._ajustar_textos_resolucao()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._ajustar_textos_resolucao()

    def _ajustar_textos_resolucao(self) -> None:
        """
        Dynamically adjusts labels, buttons, summary boxes, and table columns
        according to current font metrics and interface resolution so no text is ever clipped.
        """
        try:
            # 1. Adjust top bar buttons & pills so texts never get truncated
            for btn in (
                self.btn_saldo_header,
                self.btn_excluir_lancamento,
                self.btn_novo_cliente_top,
                self.btn_fechamento,
                self.btn_nova_venda_top,
            ):
                fm = btn.fontMetrics()
                txt_w = fm.horizontalAdvance(btn.text())
                icon_extra = 24 if not btn.icon().isNull() else 0
                btn.setMinimumWidth(txt_w + icon_extra + 24)

            for lbl in (
                self.comp_label,
                self.geral_metric_counts,
                self.convenios_metric_counts,
                self.fap_metric_counts,
            ):
                fm = lbl.fontMetrics()
                lbl.setMinimumWidth(fm.horizontalAdvance(lbl.text()) + 22)

            # 2. Adjust footer summary value boxes so large monetary values fit completely
            for val_lbl in (
                self.convenios_metric_total,
                self.convenios_metric_liquido,
                self.fap_metric_total,
                self.fap_metric_liquido,
            ):
                fm = val_lbl.fontMetrics()
                val_lbl.setMinimumWidth(max(118, fm.horizontalAdvance(val_lbl.text()) + 28))

            center_w = max(
                156,
                self.geral_metric_total.fontMetrics().horizontalAdvance(self.geral_metric_total.text()) + 34,
                self.center_diff_label.fontMetrics().horizontalAdvance(self.center_diff_label.text()) + 34,
                self.valor_pago_center_input.fontMetrics().horizontalAdvance(
                    self.valor_pago_center_input.text() or self.valor_pago_center_input.placeholderText()
                ) + 34,
            )
            self.center_total_box.setMinimumWidth(center_w)

            # 3. Adjust table column widths proportionally to resolution and content
            self._ajustar_largura_colunas_valor(self.tabela_convenios)
            self._ajustar_largura_colunas_valor(self.tabela_entidade_b)
        except Exception:
            pass

    def _setup_spreadsheet_table(self, table: QTableWidget, nome_header: str) -> None:
        """
        Configures each table with the exact spreadsheet columns:
        [✓ | NOME : Convênios(FAP) | V. TOTAL | V.PARC | X.PARC | N.PARC]
        with responsive column sizing that adapts to any monitor resolution.
        """
        table.setColumnCount(6)
        table.setHorizontalHeaderLabels([
            "✓",
            nome_header,
            "V. TOTAL",
            "V.PARC",
            "X.PARC",
            "N.PARC",
        ])
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(28)
        table.setAlternatingRowColors(False)
        table.setShowGrid(True)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)

        table.setTextElideMode(Qt.TextElideMode.ElideNone)
        table.setWordWrap(False)

        header = table.horizontalHeader()
        header.setMinimumSectionSize(36)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        table.setColumnWidth(0, 36)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)

        table.setColumnWidth(2, 124)  # V. TOTAL
        table.setColumnWidth(3, 120)  # V.PARC
        table.setColumnWidth(4, 68)   # X.PARC
        table.setColumnWidth(5, 74)   # N.PARC
        table.itemChanged.connect(self._on_item_changed)

    def _ajustar_largura_colunas_valor(self, table: QTableWidget) -> None:
        """
        Ensures value and installment columns always have generous width so header and cell values
        are never hidden or truncated when selecting a row or resizing the window.
        """
        header = table.horizontalHeader()
        h_fm = header.fontMetrics()
        c_fm = table.fontMetrics()

        min_widths = {
            0: 36,
            2: 124,  # V. TOTAL
            3: 120,  # V.PARC
            4: 68,   # X.PARC
            5: 74,   # N.PARC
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
            extra_pad = 28 if col in (2, 3) else 18
            target_w = max(min_w, h_text_w, hint_w + extra_pad, max_cell_w)
            table.setColumnWidth(col, target_w)

    def _carregar_lista_competencias(self) -> None:
        comps = services.listar_competencias_existentes(db_path=self.db_path)
        if self.competencia_atual not in comps:
            comps.append(self.competencia_atual)
            comps.sort()

        self.competencia_combo.blockSignals(True)
        self.competencia_combo.clear()
        self.competencia_combo.addItems(comps)
        idx = self.competencia_combo.findText(self.competencia_atual)
        if idx >= 0:
            self.competencia_combo.setCurrentIndex(idx)
        else:
            self.competencia_combo.setEditText(self.competencia_atual)
        self.competencia_combo.blockSignals(False)

    def carregar_competencia(self, competencia: str) -> None:
        clean = str(competencia).strip()[:7]
        self.competencia_atual = clean
        self.comp_label.setText(format_competencia_display(clean).upper())

        self.competencia_combo.blockSignals(True)
        idx = self.competencia_combo.findText(clean)
        if idx >= 0:
            self.competencia_combo.setCurrentIndex(idx)
        else:
            self.competencia_combo.setEditText(clean)
        self.competencia_combo.blockSignals(False)

        self._recarregar_tabelas()

    def _on_competencia_changed(self, text: str) -> None:
        clean = text.strip()[:7]
        if len(clean) == 7 and "-" in clean:
            self.carregar_competencia(clean)

    def _mes_anterior(self) -> None:
        try:
            parts = self.competencia_atual.split("-")
            y, m = int(parts[0]), int(parts[1])
            m -= 1
            if m < 1:
                m = 12
                y -= 1
            nova = f"{y:04d}-{m:02d}"
            self.carregar_competencia(nova)
        except Exception:
            pass

    def _mes_proximo(self) -> None:
        try:
            parts = self.competencia_atual.split("-")
            y, m = int(parts[0]), int(parts[1])
            m += 1
            if m > 12:
                m = 1
                y += 1
            nova = f"{y:04d}-{m:02d}"
            self.carregar_competencia(nova)
        except Exception:
            pass

    def _recarregar_tabelas(self) -> None:
        busca = self.busca_input.text().strip() or None
        apenas_pend = True if self.pendentes_check.isChecked() else None

        # 1. Load Convênios
        try:
            parcelas_convenios = services.listar_parcelas_competencia(
                competencia=self.competencia_atual,
                empresa="ENTIDADE A",
                busca=busca,
                apenas_pendentes=apenas_pend,
                db_path=self.db_path,
            )
        except Exception:
            parcelas_convenios = []

        self._popular_tabela(self.tabela_convenios, parcelas_convenios)

        # 2. Load ENTIDADE_B
        try:
            parcelas_fap = services.listar_parcelas_competencia(
                competencia=self.competencia_atual,
                empresa="ENTIDADE B",
                busca=busca,
                apenas_pendentes=apenas_pend,
                db_path=self.db_path,
            )
        except Exception:
            parcelas_fap = []

        self._popular_tabela(self.tabela_entidade_b, parcelas_fap)

        # 3. Update summary metrics
        self._atualizar_metricas()

    def _popular_tabela(self, table: QTableWidget, parcelas: List[Dict[str, Any]]) -> None:
        table.blockSignals(True)
        table.setRowCount(len(parcelas))

        palette = get_theme_colors(self._obter_tema_ativo())
        last_bg = QBrush(QColor(palette["row_last_bg"]))
        last_fg = QBrush(QColor(palette["row_last_fg"]))
        normal_bg = QBrush(QColor(palette["row_normal_bg"]))
        normal_fg = QBrush(QColor(palette["row_normal_fg"]))

        for row, p in enumerate(parcelas):
            pid = p["id"]
            vid = p.get("venda_id")
            conferido = bool(p.get("conferido", 0))
            num_p = int(p.get("numero_parcela", 1))
            tot_p = int(p.get("total_parcelas", 1))
            is_last_installment = (num_p == tot_p)

            row_bg = last_bg if is_last_installment else normal_bg
            row_fg = last_fg if is_last_installment else normal_fg

            # Col 0: Checkbox (Conferido)
            check_item = QTableWidgetItem()
            check_item.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            check_item.setCheckState(
                Qt.CheckState.Checked if conferido else Qt.CheckState.Unchecked
            )
            check_item.setData(Qt.ItemDataRole.UserRole, pid)
            check_item.setData(Qt.ItemDataRole.UserRole + 1, vid)
            check_item.setBackground(row_bg)
            check_item.setForeground(row_fg)
            table.setItem(row, 0, check_item)

            # Col 1: NOME : Convênios Corporativos (Uppercase)
            nome_str = str(p.get("cliente_nome", "")).upper()
            cartao_str = str(p.get("numero_cartao", ""))
            nome_item = QTableWidgetItem(nome_str)
            nome_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            nome_item.setData(Qt.ItemDataRole.UserRole, pid)
            nome_item.setData(Qt.ItemDataRole.UserRole + 1, vid)
            nome_item.setToolTip(f"Funcionário: {nome_str} | Cartão: {cartao_str}")
            nome_item.setBackground(row_bg)
            nome_item.setForeground(row_fg)
            table.setItem(row, 1, nome_item)

            # Col 2: V. TOTAL
            val_total_dec = Decimal(str(p.get("valor_total", "0.00")))
            vtot_item = QTableWidgetItem(format_currency_br(val_total_dec))
            vtot_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            vtot_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            vtot_item.setBackground(row_bg)
            vtot_item.setForeground(row_fg)
            table.setItem(row, 2, vtot_item)

            # Col 3: V.PARC
            val_p_dec = Decimal(str(p.get("valor", "0.00")))
            vparc_item = QTableWidgetItem(format_currency_br(val_p_dec))
            vparc_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            vparc_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            vparc_item.setBackground(row_bg)
            vparc_item.setForeground(row_fg)
            table.setItem(row, 3, vparc_item)

            # Col 4: X.PARC (Total de parcelas)
            xparc_item = QTableWidgetItem(str(tot_p))
            xparc_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            xparc_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            xparc_item.setBackground(row_bg)
            xparc_item.setForeground(row_fg)
            table.setItem(row, 4, xparc_item)

            # Col 5: N.PARC (e.g. 2/2, 1/2)
            nparc_item = QTableWidgetItem(f"{num_p}/{tot_p}")
            nparc_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            nparc_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            nparc_item.setBackground(row_bg)
            nparc_item.setForeground(row_fg)
            if is_last_installment:
                nparc_item.setToolTip("Última parcela desta compra")
            table.setItem(row, 5, nparc_item)

        self._ajustar_largura_colunas_valor(table)
        table.blockSignals(False)

    def excluir_lancamento_selecionado(self) -> None:
        """Excludes the currently selected launch (sale/installments) from either Convênios or ENTIDADE_B table."""
        target_table = None
        for tbl in (self._ultima_tabela_ativa, self.tabela_convenios, self.tabela_entidade_b):
            if tbl is not None and tbl.selectedIndexes():
                target_table = tbl
                break

        if target_table is None or not target_table.selectedIndexes():
            QMessageBox.information(
                self,
                "Selecionar Lançamento",
                "Selecione um lançamento em uma das tabelas (Convênios ou ENTIDADE_B) para excluir.",
            )
            return

        row = target_table.selectedIndexes()[0].row()
        item0 = target_table.item(row, 0)
        item_nome = target_table.item(row, 1)
        item_vtot = target_table.item(row, 2)
        item_nparc = target_table.item(row, 5)

        if not item0:
            return

        pid = item0.data(Qt.ItemDataRole.UserRole)
        vid = item0.data(Qt.ItemDataRole.UserRole + 1)
        nome_str = item_nome.text() if item_nome else "Funcionário"
        vtot_str = item_vtot.text() if item_vtot else ""
        nparc_str = item_nparc.text() if item_nparc else ""

        res = QMessageBox.question(
            self,
            "Confirmar Exclusão de Lançamento",
            f"Deseja realmente excluir o lançamento de:\n\n"
            f"• Funcionário: {nome_str}\n"
            f"• Valor Total: {vtot_str} (Parcela {nparc_str})\n\n"
            f"Esta ação removerá o lançamento e suas parcelas vinculadas.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if res == QMessageBox.StandardButton.Yes:
            try:
                services.excluir_lancamento(parcela_id=pid, venda_id=vid, db_path=self.db_path)
                self._carregar_lista_competencias()
                self.carregar_competencia(self.competencia_atual)
                parent = self.window()
                if parent and hasattr(parent, "clientes_view"):
                    parent.clientes_view.carregar_clientes()
            except Exception as err:
                QMessageBox.critical(self, "Erro ao Excluir", f"Não foi possível excluir o lançamento:\n{err}")

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            pid = item.data(Qt.ItemDataRole.UserRole)
            if pid:
                is_checked = item.checkState() == Qt.CheckState.Checked
                try:
                    services.atualizar_auditoria_parcela(
                        parcela_id=pid,
                        conferido=is_checked,
                        db_path=self.db_path,
                    )
                    self._atualizar_metricas()
                except Exception as err:
                    print(f"Erro ao salvar auditoria: {err}")

    def _atualizar_metricas(self) -> None:
        try:
            res_convenios = services.obter_resumo_competencia(
                self.competencia_atual, "ENTIDADE A", db_path=self.db_path
            )
            tot_convenios_br = res_convenios.get("total_esperado", Decimal("0.00"))
            tot_convenios_liq = (tot_convenios_br * self.TAXA_LIQUIDA).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            conf_convenios = res_convenios.get("total_conferido", 0)
            pend_convenios = res_convenios.get("total_pendente", 0)
            cnt_convenios = res_convenios.get("total_parcelas", 0)

            self.convenios_metric_total.setText(format_currency_br(tot_convenios_br))
            self.convenios_metric_liquido.setText(format_currency_br(tot_convenios_liq))
            self.convenios_metric_counts.setText(
                f"Conferidos: {conf_convenios} de {cnt_convenios}  •  Pendentes: {pend_convenios}"
            )

            res_fap = services.obter_resumo_competencia(
                self.competencia_atual, "ENTIDADE B", db_path=self.db_path
            )
            tot_fap_br = res_fap.get("total_esperado", Decimal("0.00"))
            tot_fap_liq = (tot_fap_br * self.TAXA_LIQUIDA).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            conf_fap = res_fap.get("total_conferido", 0)
            pend_fap = res_fap.get("total_pendente", 0)
            cnt_fap = res_fap.get("total_parcelas", 0)

            self.fap_metric_total.setText(format_currency_br(tot_fap_br))
            self.fap_metric_liquido.setText(format_currency_br(tot_fap_liq))
            self.fap_metric_counts.setText(
                f"Conferidos: {conf_fap} de {cnt_fap}  •  Pendentes: {pend_fap}"
            )

            tot_geral_br = tot_convenios_br + tot_fap_br
            tot_geral_liq = (tot_geral_br * self.TAXA_LIQUIDA).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            cnt_geral = cnt_convenios + cnt_fap

            self._total_center_liquido = tot_geral_liq
            self.geral_metric_total.setText(format_currency_br(tot_geral_liq))
            self.geral_metric_total.setToolTip(
                f"Total Líquido Unificado (configurado): {format_currency_br(tot_geral_liq)} | "
                f"Total Bruto Unificado (100%): {format_currency_br(tot_geral_br)}"
            )
            self.geral_metric_counts.setText(f"{cnt_geral} parcelas")

            # Load saved unified closing (Convênios + ENTIDADE_B) for current competency
            fechamento_uni = services.obter_fechamento_unificado(
                self.competencia_atual, db_path=self.db_path
            )
            self.valor_pago_center_input.blockSignals(True)
            if fechamento_uni and fechamento_uni.get("valor_recebido") is not None:
                rec_saved = Decimal(str(fechamento_uni["valor_recebido"]))
                self.valor_pago_center_input.setText(format_currency_br(rec_saved))
            else:
                self.valor_pago_center_input.setText("")
            self.valor_pago_center_input.blockSignals(False)

            self._recalcular_diferenca_central()
            self._atualizar_saldo_header()
        except Exception:
            pass

    def _atualizar_saldo_header(self) -> None:
        from PySide6.QtCore import QSize
        from plataforma_admin.legado.convenios.ui.theme import create_mono_icon

        try:
            resumo_saldo = services.obter_saldo_acumulado(db_path=self.db_path)
            saldo_val = Decimal(str(resumo_saldo.get("saldo_acumulado", "0.00")))
            sobras_val = Decimal(str(resumo_saldo.get("total_sobras", "0.00")))
            faltas_val = Decimal(str(resumo_saldo.get("total_faltas", "0.00")))
            qtd_fech = int(resumo_saldo.get("quantidade_fechamentos", 0))
        except Exception:
            saldo_val = Decimal("0.00")
            sobras_val = Decimal("0.00")
            faltas_val = Decimal("0.00")
            qtd_fech = 0

        palette = get_theme_colors(self._obter_tema_ativo())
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
        self._ajustar_textos_resolucao()

    def _abrir_extrato_saldo(self) -> None:
        from plataforma_admin.legado.convenios.ui.fechamento_dialog import SaldoHistoricoDialog
        dlg = SaldoHistoricoDialog(parent=self, db_path=self.db_path)
        dlg.exec()

    def _salvar_fechamento_central(self) -> None:
        raw = self.valor_pago_center_input.text().strip()
        if not raw:
            return
        try:
            from plataforma_admin.legado.convenios.database import parse_currency_br
            rec_dec = parse_currency_br(raw)
            if rec_dec >= Decimal("0.00"):
                services.salvar_fechamento_unificado(
                    competencia=self.competencia_atual,
                    valor_recebido=rec_dec,
                    db_path=self.db_path,
                    valor_esperado=self._total_center_liquido,
                )
                self.valor_pago_center_input.blockSignals(True)
                self.valor_pago_center_input.setText(format_currency_br(rec_dec))
                self.valor_pago_center_input.blockSignals(False)
                self._recalcular_diferenca_central()
                self._atualizar_saldo_header()
        except Exception:
            pass

    def _recalcular_diferenca_central(self) -> None:
        raw = self.valor_pago_center_input.text().strip()
        clean = raw.replace("R$", "").replace(" ", "").replace(".", "").replace(",", ".")
        try:
            recebido = Decimal(clean) if clean else Decimal("0.00")
        except Exception:
            recebido = Decimal("0.00")

        diff = recebido - self._total_center_liquido
        if diff < Decimal("0.00"):
            abs_fmt = format_currency_br(abs(diff))
            self.center_diff_label.setText(f"-{abs_fmt}")
            self.center_diff_label.setProperty("diff_state", "negative")
        elif diff > Decimal("0.00"):
            self.center_diff_label.setText(f"+{format_currency_br(diff)}")
            self.center_diff_label.setProperty("diff_state", "positive")
        else:
            self.center_diff_label.setText(format_currency_br(Decimal("0.00")))
            self.center_diff_label.setProperty("diff_state", "positive")

        # Re-polish dynamic property so QSS updates immediately
        self.center_diff_label.style().unpolish(self.center_diff_label)
        self.center_diff_label.style().polish(self.center_diff_label)

    def _abrir_fechamento(self) -> None:
        dlg = FechamentoDialog(
            parent=self,
            competencia=self.competencia_atual,
            empresa="UNIFICADO",
            db_path=self.db_path,
        )
        dlg.exec()
        self._atualizar_metricas()

    def _abrir_nova_venda_direto(self) -> None:
        dlg = NovaVendaDialog(self, db_path=self.db_path)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._carregar_lista_competencias()
            self.carregar_competencia(self.competencia_atual)
            parent = self.window()
            if parent and hasattr(parent, "clientes_view"):
                parent.clientes_view.carregar_clientes()

    def _abrir_novo_cliente_direto(self) -> None:
        from plataforma_admin.legado.convenios.ui.clientes_view import ClienteDialog
        dlg = ClienteDialog(self, db_path=self.db_path)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._recarregar_tabelas()
            parent = self.window()
            if parent and hasattr(parent, "clientes_view"):
                parent.clientes_view.carregar_clientes()

    def alternar_foco_tabelas(self) -> None:
        """Toggles keyboard focus between the left Convênios table and right ENTIDADE_B table (F6 / Ctrl+Tab)."""
        if self.tabela_convenios.hasFocus():
            self.tabela_entidade_b.setFocus()
            if self.tabela_entidade_b.rowCount() > 0 and self.tabela_entidade_b.currentRow() < 0:
                self.tabela_entidade_b.selectRow(0)
        else:
            self.tabela_convenios.setFocus()
            if self.tabela_convenios.rowCount() > 0 and self.tabela_convenios.currentRow() < 0:
                self.tabela_convenios.selectRow(0)
