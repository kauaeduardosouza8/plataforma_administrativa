"""Apresentação de Faturas com conferência dos campos, sem gerar documentos."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget


class InvoicePresentation(QWidget):
    def __init__(self, window, form):
        super().__init__()
        self.invoice_window = window
        self.interface_style = None
        self.wide = None
        self.box = QHBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(18)
        self.box.addWidget(form, 1)
        self.summary = QFrame()
        self.summary.setObjectName('invoiceSummary')
        self.summary.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        box = QVBoxLayout(self.summary)
        box.setContentsMargins(14, 12, 14, 12)
        box.setSpacing(8)
        heading = QLabel('Conferência da fatura')
        heading.setObjectName('invoiceSummaryTitle')
        box.addWidget(heading)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(12)
        box.addLayout(self.grid)
        self.groups = []
        self.company = self.add_field('Convênio')
        self.number = self.add_field('Número')
        self.amount = self.add_field('Valor informado')
        self.amount.setObjectName('invoiceAmount')
        self.issue = self.add_field('Emissão')
        self.due = self.add_field('Vencimento')
        self.period = self.add_field('Período')
        self.box.addWidget(self.summary)
        for entry in (window.invoice_number, window.invoice_value):
            entry.textChanged.connect(self.refresh)
        window.company_combo.currentIndexChanged.connect(self.refresh)
        for date in (window.issue_date, window.due_date, window.period_start, window.period_end):
            date.dateChanged.connect(self.refresh)
        self.reflow(False)
        self.refresh()

    def add_field(self, caption):
        group = QWidget()
        layout = QVBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        heading = QLabel(caption)
        heading.setObjectName('muted')
        layout.addWidget(heading)
        label = QLabel()
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(label)
        self.groups.append(group)
        return label

    def refresh(self, *args):
        window = self.invoice_window
        self.company.setText(window.company_combo.currentText() or 'Selecione um convênio')
        self.number.setText(window.invoice_number.text() or '—')
        self.amount.setText(window.invoice_value.text() or 'A informar')
        self.issue.setText(window.issue_date.date().toString('dd/MM/yyyy'))
        self.due.setText(window.due_date.date().toString('dd/MM/yyyy'))
        self.period.setText(window.period_start.date().toString('dd/MM/yyyy') + ' a ' +
                            window.period_end.date().toString('dd/MM/yyyy'))

    def apply_interface_style(self, style):
        self.interface_style = style
        self.reflow(self.wide)

    def reflow(self, wide):
        if wide:
            direction = (QBoxLayout.Direction.RightToLeft if self.interface_style == 'atelie'
                         else QBoxLayout.Direction.LeftToRight)
        else:
            direction = QBoxLayout.Direction.TopToBottom
        self.box.setDirection(direction)
        self.box.setAlignment(self.summary, Qt.AlignmentFlag.AlignBottom if wide else Qt.AlignmentFlag(0))
        if wide == self.wide:
            return
        self.wide = wide
        self.summary.setMinimumWidth(240 if wide else 0)
        self.summary.setMaximumWidth(310 if wide else 16777215)
        while self.grid.count():
            self.grid.takeAt(0)
        for index, group in enumerate(self.groups):
            row, column = (index, 0) if wide else divmod(index, 3)
            self.grid.addWidget(group, row, column)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow(event.size().width() >= 850)


def install_invoice_presentation(window):
    page = window.stack.widget(1)
    body = page.findChild(QWidget, 'pageBody')
    layout = body.layout()
    form = window.invoice_fields
    index = layout.indexOf(form)
    layout.removeWidget(form)
    presentation = InvoicePresentation(window, form)
    layout.insertWidget(index, presentation)
    return presentation
