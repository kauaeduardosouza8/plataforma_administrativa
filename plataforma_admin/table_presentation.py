"""Preserva o cabeçalho completo enquanto a lista exibe as colunas essenciais."""
from PySide6.QtWidgets import QHeaderView, QPushButton


class CompactColumns:
    def __init__(self, table, settings, key, columns, stretch, full_controls=(), before_compact=None):
        self.table = table
        self.header = table.horizontalHeader()
        self.settings = settings
        self.key = key
        self.columns = columns
        self.stretch = stretch
        self.full_controls = full_controls
        self.before_compact = before_compact
        self.compact = False
        self._full_state = self.header.saveState()
        self._full_minimum = self.header.minimumSectionSize()
        self.button = QPushButton()
        self.button.clicked.connect(lambda: self.set_compact(not self.compact))
        table.compact_columns = self
        self.set_compact(settings.value(key, True, type=bool), remember=False)

    def full_header_state(self):
        return self._full_state if self.compact else self.header.saveState()

    def restore_full_header(self, state):
        if state.isEmpty():
            return
        if self.compact:
            self._full_state = state
        else:
            self.header.restoreState(state)

    def set_compact(self, compact, *, remember=True):
        if compact != self.compact:
            if compact:
                if self.before_compact:
                    self.before_compact()
                self.compact = True
                self._full_state = self.header.saveState()
                self.header.setStretchLastSection(False)
                self.header.setMinimumSectionSize(40)
                for column in range(self.header.count()):
                    self.table.setColumnHidden(column, column not in self.columns)
                    if column in self.columns:
                        mode = (QHeaderView.ResizeMode.Stretch if column in self.stretch
                                else QHeaderView.ResizeMode.ResizeToContents)
                        self.header.setSectionResizeMode(column, mode)
                if self.table.currentIndex().isValid() and self.table.isColumnHidden(self.table.currentIndex().column()):
                    row = self.table.currentIndex().row()
                    self.table.setCurrentIndex(self.table.model().index(row, self.columns[0]))
                self.table.horizontalScrollBar().setValue(0)
            else:
                self.header.setMinimumSectionSize(self._full_minimum)
                self.header.restoreState(self._full_state)
                self.compact = False
        self.button.setText('Ver todas as colunas' if compact else 'Ver colunas essenciais')
        self.button.setToolTip('Vista atual: essencial' if compact else 'Vista atual: completa')
        for control in self.full_controls:
            control.setVisible(not compact)
        if remember:
            self.settings.setValue(self.key, compact)
