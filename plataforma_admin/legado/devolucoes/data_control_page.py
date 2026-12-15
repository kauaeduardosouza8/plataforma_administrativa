from __future__ import annotations

import csv
import sqlite3
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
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

from .backups import BackupManager
from .constants import STATUS_LABELS
from .database import Database
from .formatting import format_currency, format_date


def export_csv(
    path: str | Path, headers: tuple[str, ...], rows: list[tuple[str, ...]]
) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(headers)
        writer.writerows(rows)
    return target


class DataControlPage(QWidget):
    open_return = Signal(int, str)
    data_changed = Signal()

    REPORTS = (
        ("suppliers", "Desempenho por fornecedor"),
        ("reasons", "Ocorrências por motivo"),
        ("credit_methods", "Recebimentos por forma"),
        ("aging", "Pendências por idade"),
    )

    def __init__(self, database: Database, parent: QWidget | None = None):
        super().__init__(parent)
        self.database = database
        self.backups = BackupManager(database.path)
        self._report_headers: tuple[str, ...] = ()
        self._report_rows: list[tuple[str, ...]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 0)
        root.setSpacing(8)
        heading = QLabel("Controle de dados")
        heading.setObjectName("Title")
        root.addWidget(heading)
        subtitle = QLabel(
            "Revise inconsistências sem alterações automáticas, acompanhe indicadores e proteja o banco de dados."
        )
        subtitle.setObjectName("Subtitle")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_quality_tab(), "Qualidade")
        self.tabs.addTab(self._build_reports_tab(), "Relatórios")
        self.tabs.addTab(self._build_backups_tab(), "Backups")
        self.tabs.currentChanged.connect(self._tab_changed)
        root.addWidget(self.tabs, 1)
        self.refresh_all()

    def _base_table(self) -> QTableWidget:
        table = QTableWidget()
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setAlternatingRowColors(True)
        return table

    def _build_quality_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 12, 10, 10)
        toolbar = QHBoxLayout()
        self.quality_summary = QLabel()
        self.quality_summary.setObjectName("SummaryText")
        toolbar.addWidget(self.quality_summary)
        toolbar.addStretch()
        self.quality_search = QLineEdit()
        self.quality_search.setPlaceholderText("Buscar apontamento")
        self.quality_search.setClearButtonEnabled(True)
        self.quality_search.textChanged.connect(self.refresh_quality)
        toolbar.addWidget(self.quality_search)
        open_button = QPushButton("Abrir devolução")
        open_button.clicked.connect(self._open_quality_return)
        toolbar.addWidget(open_button)
        refresh_button = QPushButton("Revisar agora")
        refresh_button.clicked.connect(self.refresh_quality)
        toolbar.addWidget(refresh_button)
        layout.addLayout(toolbar)
        explanation = QLabel(
            "Esta análise é somente leitura: nenhum cadastro é corrigido ou excluído automaticamente."
        )
        explanation.setObjectName("MutedText")
        layout.addWidget(explanation)
        self.quality_table = self._base_table()
        self.quality_table.setColumnCount(6)
        self.quality_table.setHorizontalHeaderLabels(
            ("Nº", "Gravidade", "Categoria", "Fornecedor", "Cadastro", "Apontamento")
        )
        self.quality_table.horizontalHeader().setSectionResizeMode(
            5, QHeaderView.Stretch
        )
        self.quality_table.doubleClicked.connect(self._open_quality_return)
        layout.addWidget(self.quality_table, 1)
        return page

    def _build_reports_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 12, 10, 10)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Relatório"))
        self.report_selector = QComboBox()
        for key, label in self.REPORTS:
            self.report_selector.addItem(label, key)
        self.report_selector.currentIndexChanged.connect(self.refresh_report)
        toolbar.addWidget(self.report_selector)
        toolbar.addStretch()
        self.report_summary = QLabel()
        self.report_summary.setObjectName("SummaryText")
        toolbar.addWidget(self.report_summary)
        export_button = QPushButton("Exportar CSV")
        export_button.clicked.connect(self._export_report)
        toolbar.addWidget(export_button)
        layout.addLayout(toolbar)
        self.report_table = self._base_table()
        layout.addWidget(self.report_table, 1)
        return page

    def _build_backups_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 12, 10, 10)
        toolbar = QHBoxLayout()
        self.backup_summary = QLabel()
        self.backup_summary.setObjectName("SummaryText")
        toolbar.addWidget(self.backup_summary)
        toolbar.addStretch()
        create_button = QPushButton("Criar backup agora")
        create_button.setObjectName("PrimaryButton")
        create_button.clicked.connect(self._create_backup)
        toolbar.addWidget(create_button)
        validate_button = QPushButton("Validar selecionado")
        validate_button.clicked.connect(self._validate_backup)
        toolbar.addWidget(validate_button)
        restore_button = QPushButton("Restaurar selecionado")
        restore_button.clicked.connect(self._restore_backup)
        toolbar.addWidget(restore_button)
        layout.addLayout(toolbar)
        explanation = QLabel(
            "Backups automáticos são criados diariamente. Antes de migrações e restaurações, o programa cria uma cópia adicional de segurança."
        )
        explanation.setObjectName("MutedText")
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        self.backup_table = self._base_table()
        self.backup_table.setColumnCount(4)
        self.backup_table.setHorizontalHeaderLabels(
            ("Data", "Tipo", "Tamanho", "Arquivo")
        )
        self.backup_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        layout.addWidget(self.backup_table, 1)
        return page

    def refresh_all(self) -> None:
        self.refresh_quality()
        self.refresh_report()
        self.refresh_backups()

    def _tab_changed(self, index: int) -> None:
        if index == 0:
            self.refresh_quality()
        elif index == 1:
            self.refresh_report()
        else:
            self.refresh_backups()

    def refresh_quality(self) -> None:
        issues = self.database.data_quality_issues()
        term = self.quality_search.text().strip().casefold()
        if term:
            issues = [
                item
                for item in issues
                if term
                in " ".join(
                    str(item[key])
                    for key in ("return_id", "severity", "category", "supplier", "description")
                ).casefold()
            ]
        critical = sum(item["severity"] == "Crítico" for item in issues)
        self.quality_summary.setText(
            f"{len(issues)} apontamento{'s' if len(issues) != 1 else ''}  •  {critical} crítico{'s' if critical != 1 else ''}"
        )
        self.quality_table.setRowCount(len(issues))
        for row_index, issue in enumerate(issues):
            values = (
                issue["return_id"],
                issue["severity"],
                issue["category"],
                issue["supplier"],
                format_date(str(issue["registered_on"])),
                issue["description"],
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.UserRole, int(issue["return_id"]))
                    item.setData(Qt.UserRole + 1, str(issue["status"]))
                self.quality_table.setItem(row_index, column, item)
        self.quality_table.resizeColumnsToContents()
        self.quality_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        if issues:
            self.quality_table.selectRow(0)

    def _open_quality_return(self, *_args) -> None:
        selected = self.quality_table.selectionModel().selectedRows()
        if not selected:
            QMessageBox.information(
                self, "Selecione um apontamento", "Selecione uma linha da análise primeiro."
            )
            return
        item = self.quality_table.item(selected[0].row(), 0)
        self.open_return.emit(
            int(item.data(Qt.UserRole)), str(item.data(Qt.UserRole + 1))
        )

    @staticmethod
    def _days(value) -> str:
        return "—" if value is None else f"{float(value):.1f}".replace(".", ",")

    def _report_content(self, key: str) -> tuple[tuple[str, ...], list[tuple[str, ...]]]:
        if key == "suppliers":
            headers = (
                "Fornecedor", "Devoluções", "Pendentes", "Valor total",
                "Saldo pendente", "Média coleta (dias)", "Média conclusão (dias)",
            )
            rows = [
                (
                    str(row["name"]), str(row["total_returns"]), str(row["pending_returns"]),
                    format_currency(row["total_amount_cents"]),
                    format_currency(row["pending_amount_cents"]),
                    self._days(row["average_collection_days"]),
                    self._days(row["average_completion_days"]),
                )
                for row in self.database.report_by_supplier()
            ]
        elif key == "reasons":
            headers = ("Motivo", "Devoluções", "Pendentes", "Valor total", "Valor pendente")
            rows = [
                (
                    str(row["name"]), str(row["total_returns"]), str(row["pending_returns"]),
                    format_currency(row["total_amount_cents"]),
                    format_currency(row["pending_amount_cents"]),
                )
                for row in self.database.report_by_reason()
            ]
        elif key == "credit_methods":
            headers = ("Forma", "Devoluções", "Finalizadas", "Valor recebido", "Último uso")
            rows = [
                (
                    str(row["name"]), str(row["usage_returns"]), str(row["finalized_returns"]),
                    format_currency(row["total_amount_cents"]), format_date(row["last_used_on"]),
                )
                for row in self.database.list_credit_methods()
            ]
        else:
            headers = ("Idade da pendência", "Devoluções", "Saldo pendente")
            rows = [
                (str(row["name"]), str(row["count"]), format_currency(int(row["amount_cents"])))
                for row in self.database.report_aging()
            ]
        return headers, rows

    def refresh_report(self, *_args) -> None:
        key = str(self.report_selector.currentData() or "suppliers")
        self._report_headers, self._report_rows = self._report_content(key)
        self.report_table.setColumnCount(len(self._report_headers))
        self.report_table.setHorizontalHeaderLabels(self._report_headers)
        self.report_table.setRowCount(len(self._report_rows))
        for row_index, row in enumerate(self._report_rows):
            for column, value in enumerate(row):
                self.report_table.setItem(row_index, column, QTableWidgetItem(value))
        self.report_table.resizeColumnsToContents()
        if self._report_headers:
            self.report_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.report_summary.setText(
            f"{len(self._report_rows)} linha{'s' if len(self._report_rows) != 1 else ''}"
        )

    def _export_report(self) -> None:
        label = str(self.report_selector.currentText()).lower().replace(" ", "_")
        default = f"relatorio_{label}_{datetime.now():%Y%m%d}.csv"
        path, _selected = QFileDialog.getSaveFileName(
            self, "Exportar relatório", default, "Arquivo CSV (*.csv)"
        )
        if not path:
            return
        if Path(path).suffix.lower() != ".csv":
            path += ".csv"
        try:
            export_csv(path, self._report_headers, self._report_rows)
        except OSError as exc:
            QMessageBox.warning(self, "Não foi possível exportar", str(exc))
            return
        QMessageBox.information(
            self, "Relatório exportado", f"Arquivo salvo em:\n{path}"
        )

    @staticmethod
    def _backup_kind_label(kind: str) -> str:
        if kind == "automatico":
            return "Automático diário"
        if kind == "manual":
            return "Manual"
        if kind == "antes-restauracao":
            return "Antes da restauração"
        if kind.startswith("antes-migracao-v"):
            return "Antes da migração (v" + kind.rsplit("v", 1)[1] + ")"
        return kind

    @staticmethod
    def _size_label(size_bytes: int) -> str:
        if size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB".replace(".", ",")
        return f"{size_bytes / (1024 * 1024):.1f} MB".replace(".", ",")

    def refresh_backups(self) -> None:
        backups = self.backups.list_backups()
        availability = "disponível" if len(backups) == 1 else "disponíveis"
        self.backup_summary.setText(
            f"{len(backups)} backup{'s' if len(backups) != 1 else ''} {availability}"
        )
        self.backup_table.setRowCount(len(backups))
        for row_index, backup in enumerate(backups):
            values = (
                backup.created_at.strftime("%d/%m/%Y %H:%M"),
                self._backup_kind_label(backup.kind),
                self._size_label(backup.size_bytes),
                backup.path.name,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.UserRole, str(backup.path))
                self.backup_table.setItem(row_index, column, item)
        if backups:
            self.backup_table.selectRow(0)

    def _selected_backup(self) -> Path | None:
        selected = self.backup_table.selectionModel().selectedRows()
        if not selected:
            QMessageBox.information(
                self, "Selecione um backup", "Selecione uma linha da listagem primeiro."
            )
            return None
        return Path(str(self.backup_table.item(selected[0].row(), 0).data(Qt.UserRole)))

    def _create_backup(self) -> None:
        try:
            backup = self.backups.create_backup("manual")
        except (OSError, sqlite3.Error, ValueError) as exc:
            QMessageBox.warning(self, "Não foi possível criar o backup", str(exc))
            return
        self.refresh_backups()
        QMessageBox.information(
            self, "Backup concluído", f"Cópia validada e salva em:\n{backup.path}"
        )

    def _validate_backup(self) -> None:
        selected = self._selected_backup()
        if selected is None:
            return
        try:
            self.backups.validate(selected)
        except (OSError, sqlite3.Error, ValueError) as exc:
            QMessageBox.warning(self, "Backup inválido", str(exc))
            return
        QMessageBox.information(
            self, "Backup válido", "A integridade e os vínculos do arquivo estão corretos."
        )

    def _restore_backup(self) -> None:
        selected = self._selected_backup()
        if selected is None:
            return
        answer = QMessageBox.warning(
            self,
            "Restaurar backup",
            "A restauração substituirá os dados atuais pelos dados desta cópia. "
            "Antes disso, o programa criará automaticamente um backup do estado atual.\n\n"
            "Deseja continuar?",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if answer != QMessageBox.Yes:
            return
        try:
            safety = self.backups.restore(selected)
            self.database.initialize()
        except (OSError, sqlite3.Error, ValueError) as exc:
            QMessageBox.warning(self, "Não foi possível restaurar", str(exc))
            return
        self.refresh_all()
        self.data_changed.emit()
        QMessageBox.information(
            self,
            "Backup restaurado",
            "Os dados foram restaurados com sucesso. A situação anterior foi preservada em:\n"
            f"{safety.path}",
        )
