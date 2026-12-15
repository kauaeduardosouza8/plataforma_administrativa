"""Reorganiza linhas de controles em múltiplas linhas conforme a área disponível."""
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtWidgets import (QBoxLayout, QHBoxLayout, QLayout, QLineEdit,
                              QSizePolicy, QWidget)


class FlowLayout(QLayout):
    def __init__(self, parent):
        super().__init__(parent)
        self.items = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(8)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, index):
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation.Horizontal

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.arrange(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.arrange(rect, True)

    def minimumSize(self):
        size = QSize(0, 0)
        for item in self.items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        return size

    def sizeHint(self):
        return QSize(400, self.heightForWidth(400))

    def arrange(self, rect, apply):
        rows, row, used = [], [], 0
        available = max(1, rect.width())
        for item in self.items:
            if item.isEmpty():
                continue
            size = item.sizeHint().expandedTo(item.minimumSize())
            width = min(size.width(), available)
            if row and used + self.spacing() + width > available:
                rows.append(row)
                row, used = [], 0
            row.append((item, width, size.height()))
            used += width + (self.spacing() if len(row) > 1 else 0)
        if row:
            rows.append(row)
        y = rect.y()
        for row in rows:
            free = max(0, available - sum(w for _, w, _ in row) - self.spacing() * (len(row) - 1))
            flexible = [item for item, _, _ in row if item.widget() and
                        item.widget().sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Expanding]
            extra = free // len(flexible) if flexible else 0
            height = max(h for _, _, h in row)
            x = rect.x()
            for item, width, item_height in row:
                width += extra if item in flexible else 0
                if apply:
                    item.setGeometry(QRect(x, y, width, height))
                x += width + self.spacing()
            y += height + self.spacing()
        return max(0, y - rect.y() - (self.spacing() if rows else 0))


def wrap_controls(root, anchor):
    """Troca apenas a linha que contém o controle indicado; tabelas não são afetadas."""
    def find(parent):
        for index in range(parent.count()):
            item = parent.itemAt(index)
            child = item.layout()
            widget = item.widget()
            if child:
                found = find(child)
                if found:
                    return found
                if isinstance(child, QHBoxLayout) and any(child.itemAt(i).widget() is anchor or
                    (child.itemAt(i).widget() and child.itemAt(i).widget().isAncestorOf(anchor)) for i in range(child.count())):
                    return parent, index, child
            elif widget and widget.layout() and (widget is anchor or widget.isAncestorOf(anchor)):
                found = find(widget.layout())
                if found:
                    return found
        return None
    if not anchor or not root.layout():
        return
    found = find(root.layout())
    if not found:
        return
    parent, index, old = found
    if not isinstance(parent, QBoxLayout):
        return
    controls = []
    while old.count():
        item = old.takeAt(0)
        if item.widget():
            controls.append(item.widget())
        elif item.layout():
            nested = item.layout()
            nested.setParent(None)
            widget = QWidget()
            widget.setLayout(nested)
            controls.append(widget)
    parent.removeItem(old)
    old.setParent(None)
    old.deleteLater()
    container = QWidget()
    container.setObjectName('responsiveControls')
    flow = FlowLayout(container)
    for widget in controls:
        flow.addWidget(widget)
    parent.insertWidget(index, container)
