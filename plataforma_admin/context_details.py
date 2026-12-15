"""Detalhes da seleção, ao lado da tabela ou abaixo dela em áreas estreitas."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QBoxLayout, QFrame, QGridLayout, QLabel, QSizePolicy


class ContextDetails(QFrame):
    def __init__(self, layout, table, title, captions):
        host = table.parentWidget()
        super().__init__(host)
        self.setObjectName('contextDetails')
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        index = layout.indexOf(table)
        layout.removeWidget(table)
        self.split = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.split.addWidget(table, 1)
        self.split.addWidget(self)
        layout.insertLayout(index, self.split, 1)
        self.heading = QLabel(title)
        self.heading.setObjectName('contextTitle')
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(12, 8, 12, 8)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(4)
        self.fields = []
        for caption in captions:
            label = QLabel(caption)
            label.setObjectName('contextCaption')
            value = QLabel()
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.fields.append((label, value))
        self.wide = None
        host.installEventFilter(self)
        self.reflow(host.width())
        self.hide()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize:
            self.reflow(event.size().width())
        return super().eventFilter(watched, event)

    def reflow(self, width):
        wide = width >= 880
        if wide == self.wide:
            return
        self.wide = wide
        self.split.setDirection(QBoxLayout.Direction.LeftToRight if wide
                                else QBoxLayout.Direction.TopToBottom)
        self.split.setAlignment(self, Qt.AlignmentFlag.AlignTop if wide else Qt.AlignmentFlag(0))
        self.setMinimumWidth(215 if wide else 0)
        self.setMaximumWidth(240 if wide else 16777215)
        while self.grid.count():
            self.grid.takeAt(0)
        self.grid.addWidget(self.heading, 0, 0, 1, 1 if wide else len(self.fields))
        for index, (label, value) in enumerate(self.fields):
            row, column = (1 + 2 * index, 0) if wide else (1, index)
            self.grid.addWidget(label, row, column)
            self.grid.addWidget(value, row + 1, column)

    def show_values(self, values=()):
        for (_, label), value in zip(self.fields, values):
            label.setText(value)
        self.setVisible(bool(values))
