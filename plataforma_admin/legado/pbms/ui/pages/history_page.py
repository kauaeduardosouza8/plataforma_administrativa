"""Read-only reception history with search and paging."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QLabel,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView,
)
from plataforma_admin.legado.pbms.app.repositories import ReceivedHistoryRepository
from plataforma_admin.legado.pbms.ui.pages.dashboard_page import format_display_date


class HistoryPage(QWidget):
    PAGE_SIZE = 100

    def __init__(self, conn, parent=None):
        super().__init__(parent)
        self.repo = ReceivedHistoryRepository(conn)
        self.offset = 0
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Buscar recebimento por produto, código, fornecedor ou observação...")
        self.search_edit.setClearButtonEnabled(True)
        toolbar.addWidget(self.search_edit, 1)
        refresh_btn = QPushButton("Atualizar", self)
        refresh_btn.clicked.connect(self.refresh)
        toolbar.addWidget(refresh_btn)
        layout.addLayout(toolbar)
        self.table = QTableWidget(self)
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels(["Recebimento", "Venda", "Código", "Medicamento", "Qtd", "Fornecedor", "Espera (dias)", "Observações"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(28)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        footer = QHBoxLayout()
        self.count_label = QLabel(self)
        footer.addWidget(self.count_label, 1)
        self.previous_btn = QPushButton("← Anteriores", self)
        self.next_btn = QPushButton("Próximos →", self)
        footer.addWidget(self.previous_btn)
        footer.addWidget(self.next_btn)
        layout.addLayout(footer)
        self.previous_btn.clicked.connect(lambda: self._navigate(-self.PAGE_SIZE))
        self.next_btn.clicked.connect(lambda: self._navigate(self.PAGE_SIZE))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._search)
        self.search_edit.textChanged.connect(lambda: self._timer.start())
        self.refresh()

    def _search(self):
        self.offset = 0
        self.refresh()

    def _navigate(self, delta):
        self.offset = max(0, self.offset + delta)
        self.refresh()

    def refresh(self):
        try:
            rows = self.repo.list_history(limit=self.PAGE_SIZE + 1, offset=self.offset, query=self.search_edit.text())
        except Exception as exc:
            self.count_label.setText("Falha ao consultar recebimentos. Pressione F5 para tentar novamente.")
            self.count_label.setToolTip(str(exc))
            return
        self.next_btn.setEnabled(len(rows) > self.PAGE_SIZE)
        self.previous_btn.setEnabled(self.offset > 0)
        rows = rows[:self.PAGE_SIZE]
        self.table.setRowCount(len(rows))
        for index, record in enumerate(rows):
            values = [format_display_date(record.received_at), format_display_date(record.added_at), record.product_code,
                      record.product.description, record.quantity, record.supplier_name or "Não informado", record.wait_days, record.notes]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(str(value))
                if column in (0, 1, 2, 4, 6):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(index, column, cell)
        self.count_label.setText(f"Recebimentos {self.offset + 1 if rows else 0} a {self.offset + len(rows)}")
