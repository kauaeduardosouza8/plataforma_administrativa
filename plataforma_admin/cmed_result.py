"""Resultado da CMED: campos de leitura com ações de cópia locais."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QVBoxLayout,
)

from .icons import MonochromeToolButton


class CmedResult(QFrame):
    def __init__(self, copy_field, copy_summary, parent=None):
        super().__init__(parent)
        self.setObjectName('cmedResult')
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.copy_field_buttons = {}
        self._copy_field = copy_field
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        product, self.name = self._field('Produto', title=False)
        self.name.setObjectName('cmedProduct')
        layout.addWidget(product)
        presentation, self.presentation = self._field('Apresentação')
        layout.addWidget(presentation)

        self.details = QGridLayout()
        self.details.setContentsMargins(0, 0, 0, 0)
        self.details.setSpacing(10)
        self.details.setColumnStretch(0, 1)
        self.details.setColumnStretch(1, 1)
        manufacturer, self.lab = self._field('Fabricante')
        registration, self.reg = self._field('Registro MS')
        pmc, self.pmc = self._field('PMC')
        pmvg, self.pmvg = self._field('PMVG')
        self.pmc_info = self._price_info(pmc, self.pmc)
        self.pmvg_info = self._price_info(pmvg, self.pmvg)
        self.fields = (manufacturer, registration, pmc, pmvg)
        self._columns = None
        self._arrange(2)
        layout.addLayout(self.details)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.addStretch()
        self.copy_summary_button = QPushButton('Copiar resumo')
        self.copy_summary_button.clicked.connect(copy_summary)
        actions.addWidget(self.copy_summary_button)
        layout.addLayout(actions)

    def _field(self, caption, title=True):
        frame = QFrame()
        frame.setObjectName('cmedField' if title else 'cmedProductRow')
        layout = QVBoxLayout(frame)
        margins = (12, 9, 12, 9) if title else (0, 0, 0, 0)
        layout.setContentsMargins(*margins)
        layout.setSpacing(4)
        if title:
            label = QLabel(caption)
            label.setObjectName('cmedCaption')
            layout.addWidget(label)
        row = QHBoxLayout()
        row.setSpacing(8)
        value = QLabel()
        value.setTextFormat(Qt.TextFormat.PlainText)
        value.setWordWrap(True)
        value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        value.setMinimumWidth(0)
        value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        value.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(value, 1)
        button = MonochromeToolButton('copy')
        button.setObjectName('cmedCopyButton')
        button.setFixedSize(32, 32)
        button.setIconSize(QSize(18, 18))
        button.setToolTip(f'Copiar {caption}')
        button.setAccessibleName(f'Copiar {caption}')
        button.clicked.connect(lambda checked=False: self._copy_field(caption, value.text()))
        self.copy_field_buttons[caption] = button
        row.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(row)
        return frame, value

    @staticmethod
    def _price_info(frame, value):
        value.setObjectName('cmedPrice')
        info = QLabel()
        info.setObjectName('cmedCaption')
        info.setWordWrap(True)
        frame.layout().addWidget(info)
        return info

    def _arrange(self, columns):
        if self._columns == columns:
            return
        self._columns = columns
        for frame in self.fields:
            self.details.removeWidget(frame)
        for index, frame in enumerate(self.fields):
            self.details.addWidget(frame, index // columns, index % columns)
        self.details.setColumnStretch(1, 1 if columns == 2 else 0)
        self.layout().invalidate()
        self.updateGeometry()

    def resizeEvent(self, event):
        self._arrange(1 if self.width() < 620 else 2)
        super().resizeEvent(event)

    def sizeHint(self):
        # Os valores flexíveis não devem calcular sua altura como se cada campo
        # tivesse só a largura da legenda; isso criava grandes espaços vazios.
        width = max(620, self.width())
        return QSize(700, self.heightForWidth(width))
