"""Indicadores da lista de uso interno, sem consultas ou cópias de valores."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget


class UsageOverview(QWidget):
    def __init__(self, cards, badge, parent=None):
        super().__init__(parent)
        self.setObjectName('usageOverview')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)
        title = QLabel('Resumo da lista')
        title.setObjectName('pageTitle')
        layout.addWidget(title)
        self.metrics = QWidget()
        self.metrics.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.grid = QGridLayout(self.metrics)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        self.cards = (badge, *cards)
        for card in self.cards:
            card.setObjectName('usageMetric')
            card.setMinimumSize(0, 104)
            card.setMaximumSize(16777215, 104)
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            card.layout().setContentsMargins(16, 12, 16, 12)
            card.layout().setSpacing(4)
            labels = card.findChildren(QLabel)
            for label, name in zip(labels, ('usageMetricValue', 'usageMetricCaption')):
                label.setObjectName(name)
                label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            labels[1].setText(labels[1].text().capitalize())
            labels[1].setWordWrap(True)
        self._columns = 0
        self._arrange(1)
        layout.addWidget(self.metrics)
        layout.addStretch(1)

    def _arrange(self, columns):
        if columns == self._columns:
            return
        self._columns = columns
        for card in self.cards:
            self.grid.removeWidget(card)
        for column in range(len(self.cards)):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)
        for index, card in enumerate(self.cards):
            self.grid.addWidget(card, index // columns, index % columns)
        self.metrics.updateGeometry()

    def resizeEvent(self, event):
        available = self.width() - self.layout().contentsMargins().left() * 2
        self._arrange(max(1, min(len(self.cards), (available + 12) // 208)))
        super().resizeEvent(event)
