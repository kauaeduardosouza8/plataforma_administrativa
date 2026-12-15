"""Feedback de tela compartilhado pela plataforma."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class ViewNotice(QFrame):
    def __init__(self, title='', detail='', action_label='', action=None):
        super().__init__()
        self.setObjectName('viewNotice')
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 12, 16, 12)
        box.setSpacing(6)
        self.title = QLabel()
        self.title.setObjectName('viewNoticeTitle')
        self.detail = QLabel()
        self.detail.setObjectName('muted')
        for label in (self.title, self.detail):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            box.addWidget(label)
        if action:
            row = QHBoxLayout()
            self.action = QPushButton(action_label)
            self.action.setProperty('primary', True)
            self.action.clicked.connect(action)
            row.addWidget(self.action)
            row.addStretch(1)
            box.addLayout(row)
        self.set_message(title, detail)

    def set_message(self, title, detail):
        self.title.setText(title)
        self.detail.setText(detail)
        self.setAccessibleName(title)
        self.setAccessibleDescription(detail)
