"""Estado de consulta e apresentação. Não serializa cadastros ou rascunhos de operações."""
import logging

from PySide6.QtCore import QByteArray, QDate, QTimer, Qt
from PySide6.QtWidgets import QComboBox, QDateEdit, QHeaderView, QLineEdit, QScrollArea, QSplitter, QTableView

LOG = logging.getLogger(__name__)

FILTERS = {
    'cmed': ('input',),
    'convenios': ('search', 'client_search', 'month'),
    'devolucoes': ('search_input',),
    'tarefas': ('search_filter_input', 'category_filter', 'priority_filter', 'reminder_status_filter'),
    'faturas': ('company_search', 'history_search'),
    'uso_interno': ('active_search', 'history_search', 'product_search', 'product_category_filter',
                    'category_search', 'category_status_filter'),
    'pbms': ('_dashboard.filter_edit', '_catalog.prod_search_edit', '_catalog.sup_search_edit'),
    'precificador': ('groups_search', 'rules_search'),
}


def resolve(window, path):
    obj = window
    for name in path.split('.'):
        obj = getattr(obj, name, None)
        if obj is None:
            return None
    return obj


def stable_path(widget, root):
    parts = []
    while widget is not root:
        parent = widget.parentWidget()
        if parent is None:
            return None
        siblings = [child for child in parent.children() if type(child) is type(widget)]
        parts.append(f'{widget.metaObject().className()}:{siblings.index(widget)}:{widget.objectName()}')
        widget = parent
    return '/'.join(reversed(parts))


def encode(data):
    return bytes(data.toBase64()).decode('ascii')


def decode(text):
    if not isinstance(text, str) or len(text) > 100_000:
        return QByteArray()
    return QByteArray.fromBase64(text.encode('ascii', errors='ignore'))


def capture_module(key, window):
    if hasattr(window, 'capture_presentation'):
        return window.capture_presentation()
    frame = window._platform_layout
    result = {'version': 1, 'navigation': frame.current, 'filters': {},
              'tables': {}, 'splitters': {}, 'scrolls': {}}
    for name in FILTERS[key]:
        widget = resolve(window, name)
        if isinstance(widget, QLineEdit):
            value = widget.text()[:512]
        elif isinstance(widget, QComboBox):
            data = widget.currentData()
            value = {'data': data if isinstance(data, (str, int, float, bool, type(None))) else None,
                     'text': widget.currentText()}
        elif isinstance(widget, QDateEdit):
            value = widget.date().toString(Qt.DateFormat.ISODate)
        else:
            continue
        result['filters'][name] = value
    for table in frame.findChildren(QTableView):
        path = stable_path(table, frame)
        if path is not None and table.model() is not None:
            header = table.horizontalHeader()
            compact = getattr(table, 'compact_columns', None)
            header_state = compact.full_header_state() if compact else header.saveState()
            result['tables'][path] = {'header': encode(header_state),
                'columns': table.model().columnCount(), 'scroll': table.verticalScrollBar().value(),
                'sort': header.sortIndicatorSection(), 'order': header.sortIndicatorOrder().value}
    for splitter in frame.findChildren(QSplitter):
        result['splitters'][stable_path(splitter, frame)] = encode(splitter.saveState())
    for scroll in frame.findChildren(QScrollArea):
        result['scrolls'][stable_path(scroll, frame)] = [scroll.horizontalScrollBar().value(),
                                                        scroll.verticalScrollBar().value()]
    if key == 'tarefas':
        result['date'] = window.selected_date.isoformat()
        result['tools'] = bool(window.task_tools_visible)
        result['reminder_tools'] = bool(window.reminder_tools_visible)
        result['calendar_visible'] = bool(window._calendar_visible)
    elif key == 'pbms':
        result['catalog_tab'] = window._catalog.tabs.currentIndex()
    elif key == 'precificador':
        result['date'] = window.history_calendar.selectedDate().toString(Qt.DateFormat.ISODate)
        result['ncm_tab'] = window.ncm_management_tabs.currentIndex()
    return result


def restore_module(key, window, state):
    if not isinstance(state, dict) or state.get('version') != 1:
        return
    if hasattr(window, 'restore_presentation'):
        window.restore_presentation(state)
        return
    frame = window._platform_layout
    filters = state.get('filters', {})
    if not isinstance(filters, dict):
        filters = {}
    for name in FILTERS[key]:
        if name not in filters:
            continue
        value, widget = filters[name], resolve(window, name)
        if isinstance(widget, QLineEdit) and isinstance(value, str):
            widget.setText(value[:512])
        elif isinstance(widget, QComboBox) and isinstance(value, dict):
            index = widget.findData(value.get('data')) if value.get('data') is not None else -1
            if index < 0:
                index = widget.findText(str(value.get('text', '')))
            if index >= 0:
                widget.setCurrentIndex(index)
        elif isinstance(widget, QDateEdit) and isinstance(value, str):
            date = QDate.fromString(value, Qt.DateFormat.ISODate)
            if date.isValid():
                widget.setDate(date)
    if key == 'tarefas':
        date = QDate.fromString(str(state.get('date', '')), Qt.DateFormat.ISODate)
        if date.isValid():
            window.calendar.setSelectedDate(date)
            window._on_calendar_date_clicked(date)
        window._set_task_tools_visible(bool(state.get('tools', window.task_tools_visible)), animate=False)
        window.reminder_tools_visible = bool(state.get('reminder_tools', window.reminder_tools_visible))
        window._update_task_columns_visibility()
        if state.get('calendar_visible') is False and window._calendar_visible:
            window._toggle_calendar()
    elif key == 'precificador':
        date = QDate.fromString(str(state.get('date', '')), Qt.DateFormat.ISODate)
        if date.isValid():
            window.history_calendar.setSelectedDate(date)
        index = state.get('ncm_tab')
        if isinstance(index, int) and 0 <= index < window.ncm_management_tabs.count():
            window.ncm_management_tabs.setCurrentIndex(index)
    elif key == 'pbms' and isinstance(state.get('catalog_tab'), int):
        index = state['catalog_tab']
        if 0 <= index < window._catalog.tabs.count():
            window._catalog.tabs.setCurrentIndex(index)
    # Somente destinos que representam páginas são restaurados. Nunca abrir diálogos,
    # limpar dados, importar planilhas ou repetir uma operação ao reiniciar.
    destination = frame.destinations.get(state.get('navigation'))
    if destination and not destination.action:
        frame.navigate(destination.key)
    tables = state.get('tables', {})
    if isinstance(tables, dict):
        for table in frame.findChildren(QTableView):
            saved = tables.get(stable_path(table, frame))
            if not isinstance(saved, dict) or table.model() is None or saved.get('columns') != table.model().columnCount():
                continue
            header = table.horizontalHeader()
            compact = getattr(table, 'compact_columns', None)
            if compact:
                compact.restore_full_header(decode(saved.get('header')))
            else:
                header.restoreState(decode(saved.get('header')))
            # O estado Qt inclui medidas da janela anterior. Invalidar somente o
            # cálculo das colunas expansíveis, conservando as larguras manuais.
            for column in range(header.count()):
                if header.sectionResizeMode(column) == QHeaderView.ResizeMode.Stretch:
                    header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
                    header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
            if table.isSortingEnabled() and isinstance(saved.get('sort'), int):
                column = saved['sort']
                if 0 <= column < table.model().columnCount():
                    order = Qt.SortOrder.DescendingOrder if saved.get('order') == 1 else Qt.SortOrder.AscendingOrder
                    table.sortByColumn(column, order)
            if isinstance(saved.get('scroll'), int):
                table.verticalScrollBar().setValue(saved['scroll'])
    splitters = state.get('splitters', {})
    if isinstance(splitters, dict):
        for splitter in frame.findChildren(QSplitter):
            splitter.restoreState(decode(splitters.get(stable_path(splitter, frame))))
    scrolls = state.get('scrolls', {})
    def restore_scrolls():
        if not isinstance(scrolls, dict):
            return
        for scroll in frame.findChildren(QScrollArea):
            position = scrolls.get(stable_path(scroll, frame))
            if isinstance(position, list) and len(position) == 2 and all(isinstance(n, int) for n in position):
                scroll.horizontalScrollBar().setValue(position[0])
                scroll.verticalScrollBar().setValue(position[1])
    # Os limites da rolagem só ficam definidos após o cálculo do layout restaurado.
    QTimer.singleShot(0, frame, restore_scrolls)


def restore_module_safely(key, window, state):
    try:
        restore_module(key, window, state)
    except (TypeError, ValueError, AttributeError, RuntimeError, KeyError):
        LOG.exception('Preferências de apresentação inválidas para %s; mantendo padrões disponíveis', key)
