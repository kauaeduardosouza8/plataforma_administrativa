"""
ui/fechamento_dialog.py - Financial Closing & Difference Reconciliation Dialog
Sistema de Controle de Compras Convênios Corporativos
"""

import datetime
from decimal import Decimal
from typing import Optional, Union
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QTextEdit,
    QPushButton,
    QMessageBox,
    QFrame,
)
from PySide6.QtCore import Qt

import plataforma_admin.legado.convenios.services as services
from plataforma_admin.legado.convenios.database import format_currency_br, parse_currency_br, reconcile_closing


class FechamentoDialog(QDialog):
    """
    Dialog for performing and recording monthly financial reconciliation for the unified total
    of both companies (Convênios + ENTIDADE_B).
    Compares expected unified total against amount received, computing difference
    and status ('Sobra', 'Falta', 'Conferido').
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        competencia: Optional[str] = None,
        empresa: str = "UNIFICADO",
        db_path: Optional[Union[str, Path]] = None,
    ):
        super().__init__(parent)
        self.db_path = db_path

        self.setWindowTitle("Fechamento Financeiro Mensal Unificado (Convênios + ENTIDADE_B)")
        self.setMinimumWidth(520)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # Title
        title_label = QLabel("Fechamento & Conciliação Unificada (Convênios + ENTIDADE_B)")
        title_label.setProperty("heading", "true")
        layout.addWidget(title_label)

        # Form Card
        form_card = QFrame(self)
        form_card.setProperty("card", "true")
        form_layout = QVBoxLayout(form_card)
        form_layout.setSpacing(10)

        # Competência & Escopo Unificado Row
        top_row = QHBoxLayout()

        comp_col = QVBoxLayout()
        comp_col.addWidget(QLabel("Competência (AAAA-MM):"))
        self.competencia_input = QLineEdit(self)
        default_comp = competencia or datetime.date.today().strftime("%Y-%m")
        self.competencia_input.setText(default_comp)
        self.competencia_input.textChanged.connect(self._recalcular_esperado)
        comp_col.addWidget(self.competencia_input)
        top_row.addLayout(comp_col)

        emp_col = QVBoxLayout()
        emp_col.addWidget(QLabel("Empresas (Unificado):"))
        self.empresa_combo = QComboBox(self)
        self.empresa_combo.addItems(["Convênios + ENTIDADE_B (Unificado)"])
        self.empresa_combo.setEnabled(False)
        emp_col.addWidget(self.empresa_combo)
        top_row.addLayout(emp_col)

        form_layout.addLayout(top_row)

        # Breakdown Card (Convênios | ENTIDADE_B | Unificado Bruto)
        breakdown_card = QFrame(self)
        breakdown_card.setProperty("summary_box", "true")
        breakdown_layout = QHBoxLayout(breakdown_card)
        breakdown_layout.setContentsMargins(10, 8, 10, 8)
        breakdown_layout.setSpacing(12)

        self.lbl_resumo_convenios = QLabel("Convênios Líq.: R$ 0,00\n(Bruto: R$ 0,00)", self)
        self.lbl_resumo_convenios.setAlignment(Qt.AlignmentFlag.AlignCenter)
        breakdown_layout.addWidget(self.lbl_resumo_convenios, 1)

        self.lbl_resumo_fap = QLabel("ENTIDADE_B Líq.: R$ 0,00\n(Bruto: R$ 0,00)", self)
        self.lbl_resumo_fap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        breakdown_layout.addWidget(self.lbl_resumo_fap, 1)

        self.lbl_resumo_bruto_uni = QLabel("Total Bruto (100%):\nR$ 0,00", self)
        self.lbl_resumo_bruto_uni.setAlignment(Qt.AlignmentFlag.AlignCenter)
        breakdown_layout.addWidget(self.lbl_resumo_bruto_uni, 1)

        form_layout.addWidget(breakdown_card)

        # Esperado Unificado vs Recebido
        vals_row = QHBoxLayout()

        esp_col = QVBoxLayout()
        esp_col.addWidget(QLabel("Total Unificado Esperado (Líq. configurado):"))
        self.valor_esperado_label = QLabel("R$ 0,00", self)
        self.valor_esperado_label.setStyleSheet("font-size: 16px; font-weight: 700;")
        esp_col.addWidget(self.valor_esperado_label)
        vals_row.addLayout(esp_col)

        rec_col = QVBoxLayout()
        rec_col.addWidget(QLabel("Valor Unificado Recebido (R$):"))
        self.valor_recebido_input = QLineEdit(self)
        self.valor_recebido_input.setPlaceholderText("Ex: 2450,00")
        self.valor_recebido_input.textChanged.connect(self._recalcular_diferenca)
        rec_col.addWidget(self.valor_recebido_input)
        vals_row.addLayout(rec_col)

        form_layout.addLayout(vals_row)

        # Reconciled Difference & Status Badge
        diff_card = QFrame(self)
        diff_card.setProperty("card", "true")
        diff_layout = QHBoxLayout(diff_card)

        d_text_col = QVBoxLayout()
        d_text_col.addWidget(QLabel("Diferença Unificada (Recebido - Esperado):"))
        self.diferenca_label = QLabel("R$ 0,00", self)
        self.diferenca_label.setStyleSheet("font-size: 16px; font-weight: 700;")
        d_text_col.addWidget(self.diferenca_label)
        diff_layout.addLayout(d_text_col)

        diff_layout.addStretch()

        s_col = QVBoxLayout()
        s_col.addWidget(QLabel("Situação:"))
        self.situacao_badge = QLabel("Conferido", self)
        self.situacao_badge.setStyleSheet(
            "background-color: #DCFCE7; color: #166534; border: 1px solid #86EFAC; "
            "border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 13px;"
        )
        s_col.addWidget(self.situacao_badge)
        diff_layout.addLayout(s_col)

        form_layout.addWidget(diff_card)

        # Observações
        form_layout.addWidget(QLabel("Observações do Fechamento Unificado:"))
        self.observacao_input = QLineEdit(self)
        self.observacao_input.setPlaceholderText("Notas ou justificativa de eventual diferença...")
        form_layout.addWidget(self.observacao_input)

        layout.addWidget(form_card)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btn_cancelar = QPushButton("Cancelar", self)
        self.btn_cancelar.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_cancelar)

        self.btn_salvar = QPushButton("Salvar Fechamento", self)
        self.btn_salvar.setProperty("primary", "true")
        self.btn_salvar.clicked.connect(self.salvar)
        btn_layout.addWidget(self.btn_salvar)

        layout.addLayout(btn_layout)

        self.valor_esperado_dec = Decimal("0.00")
        self.valor_bruto_unificado_dec = Decimal("0.00")
        self._recalcular_esperado()

    def _recalcular_esperado(self) -> None:
        comp = self.competencia_input.text().strip()
        if not comp or len(comp) < 7:
            return

        try:
            resumo = services.obter_resumo_unificado_competencia(comp, db_path=self.db_path)
            br_convenios = Decimal(str(resumo.get("total_bruto_convenios", "0.00")))
            liq_convenios = Decimal(str(resumo.get("total_liquido_convenios", "0.00")))
            br_fap = Decimal(str(resumo.get("total_bruto_entidade_b", "0.00")))
            liq_fap = Decimal(str(resumo.get("total_liquido_entidade_b", "0.00")))
            self.valor_bruto_unificado_dec = Decimal(str(resumo.get("total_bruto_unificado", "0.00")))
            self.valor_esperado_dec = Decimal(str(resumo.get("total_liquido_unificado", "0.00")))

            self.lbl_resumo_convenios.setText(
                f"Convênios Líq.: {format_currency_br(liq_convenios)}\n(Bruto: {format_currency_br(br_convenios)})"
            )
            self.lbl_resumo_fap.setText(
                f"ENTIDADE_B Líq.: {format_currency_br(liq_fap)}\n(Bruto: {format_currency_br(br_fap)})"
            )
            self.lbl_resumo_bruto_uni.setText(
                f"Total Bruto (100%):\n{format_currency_br(self.valor_bruto_unificado_dec)}"
            )
            self.valor_esperado_label.setText(format_currency_br(self.valor_esperado_dec))

            # Check if there is already a saved unified closing for this competency
            fechamento = services.obter_fechamento_unificado(comp, db_path=self.db_path)
            self.valor_recebido_input.blockSignals(True)
            if fechamento:
                rec_saved = Decimal(str(fechamento.get("valor_recebido", "0.00")))
                self.valor_recebido_input.setText(f"{rec_saved:.2f}".replace(".", ","))
                self.observacao_input.setText(str(fechamento.get("observacao", "")))
            else:
                self.valor_recebido_input.setText(f"{self.valor_esperado_dec:.2f}".replace(".", ","))
                self.observacao_input.setText("")
            self.valor_recebido_input.blockSignals(False)

            self._recalcular_diferenca()
        except Exception:
            pass

    def _recalcular_diferenca(self) -> None:
        rec_str = self.valor_recebido_input.text().strip()
        if not rec_str:
            self.diferenca_label.setText("R$ 0,00")
            self.situacao_badge.setText("Pendente")
            return

        try:
            rec_dec = parse_currency_br(rec_str)
            diferenca, situacao = reconcile_closing(rec_dec, self.valor_esperado_dec)

            self.diferenca_label.setText(format_currency_br(diferenca))

            if situacao == "Conferido":
                self.situacao_badge.setText("Conferido")
                self.situacao_badge.setStyleSheet(
                    "background-color: #DCFCE7; color: #166534; border: 1px solid #86EFAC; "
                    "border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 13px;"
                )
            elif situacao == "Sobra":
                self.situacao_badge.setText("Sobra (+)")
                self.situacao_badge.setStyleSheet(
                    "background-color: #DBEAFE; color: #1E40AF; border: 1px solid #93C5FD; "
                    "border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 13px;"
                )
            else:
                self.situacao_badge.setText("Falta (-)")
                self.situacao_badge.setStyleSheet(
                    "background-color: #FEE2E2; color: #991B1B; border: 1px solid #FCA5A5; "
                    "border-radius: 4px; padding: 4px 10px; font-weight: 700; font-size: 13px;"
                )
        except Exception:
            self.diferenca_label.setText("Valor inválido")

    def salvar(self) -> None:
        comp = self.competencia_input.text().strip()
        rec_str = self.valor_recebido_input.text().strip()
        obs = self.observacao_input.text().strip()

        if not rec_str:
            QMessageBox.warning(self, "Campo Obrigatório", "Informe o valor recebido.")
            return

        try:
            rec_dec = parse_currency_br(rec_str)
            services.salvar_fechamento_unificado(
                competencia=comp,
                valor_recebido=rec_dec,
                observacao=obs,
                db_path=self.db_path,
                valor_esperado=self.valor_esperado_dec,
            )
            QMessageBox.information(self, "Sucesso", "Fechamento unificado registrado com sucesso!")
            self.accept()
        except ValueError as err:
            QMessageBox.warning(self, "Erro de Validação", str(err))
        except Exception as err:
            QMessageBox.critical(self, "Erro ao Salvar", f"Ocorreu um erro: {err}")


class SaldoHistoricoDialog(QDialog):
    """
    Modal dialog displaying the accumulated financial balance (Sistema de Saldo)
    with full history of monthly closings:
    - Credits (+) when a closing has 'Sobra'
    - Debits (-) when a closing has 'Falta'
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        db_path: Optional[Union[str, Path]] = None,
    ):
        super().__init__(parent)
        self.db_path = db_path

        self.setWindowTitle("Extrato do Saldo Acumulado de Fechamentos")
        self.setMinimumSize(640, 420)
        self.setModal(True)

        from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        title_label = QLabel("Sistema de Saldo Acumulado (Sobras & Faltas)")
        title_label.setProperty("heading", "true")
        layout.addWidget(title_label)

        info_resumo = services.obter_saldo_acumulado(db_path=self.db_path)
        saldo_atual = info_resumo["saldo_acumulado"]
        total_sobras = info_resumo["total_sobras"]
        total_faltas = info_resumo["total_faltas"]
        historico = info_resumo["historico"]

        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)

        card_sobras = QFrame(self)
        card_sobras.setProperty("summary_box", "true")
        l_sobras = QVBoxLayout(card_sobras)
        lbl_s_title = QLabel("Total Acumulado em Sobras (+)")
        lbl_s_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_s_val = QLabel(f"+{format_currency_br(total_sobras)}")
        lbl_s_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_s_val.setStyleSheet("font-weight: 700; font-size: 14px; color: #4ADE80;")
        l_sobras.addWidget(lbl_s_title)
        l_sobras.addWidget(lbl_s_val)
        cards_row.addWidget(card_sobras, 1)

        card_faltas = QFrame(self)
        card_faltas.setProperty("summary_box", "true")
        l_faltas = QVBoxLayout(card_faltas)
        lbl_f_title = QLabel("Total Debitado em Faltas (-)")
        lbl_f_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_f_val = QLabel(f"-{format_currency_br(total_faltas)}")
        lbl_f_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_f_val.setStyleSheet("font-weight: 700; font-size: 14px; color: #FB7185;")
        l_faltas.addWidget(lbl_f_title)
        l_faltas.addWidget(lbl_f_val)
        cards_row.addWidget(card_faltas, 1)

        card_saldo = QFrame(self)
        card_saldo.setProperty("summary_box", "true")
        l_saldo = QVBoxLayout(card_saldo)
        lbl_tot_title = QLabel("Saldo Acumulado Atual")
        lbl_tot_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prefix = "+" if saldo_atual > Decimal("0.00") else ""
        lbl_tot_val = QLabel(f"{prefix}{format_currency_br(saldo_atual)}")
        lbl_tot_val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_tot_val.setStyleSheet("font-weight: 800; font-size: 15px;")
        l_saldo.addWidget(lbl_tot_title)
        l_saldo.addWidget(lbl_tot_val)
        cards_row.addWidget(card_saldo, 1)

        layout.addLayout(cards_row)

        self.tabela_historico = QTableWidget(self)
        self.tabela_historico.setColumnCount(5)
        self.tabela_historico.setHorizontalHeaderLabels([
            "Competência",
            "Esperado (Líq.)",
            "Recebido",
            "Movimento (Sobra / Falta)",
            "Saldo Acumulado",
        ])
        self.tabela_historico.verticalHeader().setVisible(False)
        self.tabela_historico.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.tabela_historico.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tabela_historico.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tabela_historico.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tabela_historico.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.tabela_historico.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tabela_historico.setRowCount(len(historico))

        for row, item in enumerate(historico):
            comp_str = f"{item['competencia']} ({item['competencia_display']})"
            esp_str = format_currency_br(item["valor_esperado"])
            rec_str = format_currency_br(item["valor_recebido"])
            dif_dec = item["diferenca"]
            sit = item["situacao"]
            if dif_dec > Decimal("0.00"):
                mov_str = f"+{format_currency_br(dif_dec)} ({sit})"
            elif dif_dec < Decimal("0.00"):
                mov_str = f"-{format_currency_br(abs(dif_dec))} ({sit})"
            else:
                mov_str = f"R$ 0,00 ({sit})"
            saldo_pos_str = format_currency_br(item["saldo_apos"])

            for col, text in enumerate([comp_str, esp_str, rec_str, mov_str, saldo_pos_str]):
                cell = QTableWidgetItem(text)
                cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tabela_historico.setItem(row, col, cell)

        layout.addWidget(self.tabela_historico, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_fechar = QPushButton("Fechar", self)
        btn_fechar.setProperty("primary", "true")
        btn_fechar.clicked.connect(self.accept)
        btn_row.addWidget(btn_fechar)
        layout.addLayout(btn_row)
