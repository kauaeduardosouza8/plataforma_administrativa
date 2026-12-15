"""Listas de consumo, produtos e categorias com apresentação Qt Quick."""

from datetime import datetime
import math
import sqlite3

from PySide6.QtCore import QObject, Property, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow

from .legado.uso_interno.main import DATE_FORMAT, contrast_text, display_quantity, normalize_barcode
from .quick_hub import QuickSurface, icon_source, presentation_theme


PAGES = (
    ('active', 'Lista ativa', 'tasks', 'Lista ativa de consumo'),
    ('history', 'Histórico', 'history', 'Histórico de listas de consumo'),
    ('products', 'Produtos', 'box', 'Cadastro de produtos'),
    ('categories', 'Categorias', 'list', 'Categorias de produtos'),
    ('overview', 'Resumo da lista', 'chart', 'Resumo da lista'),
)
FILTERS = dict(active='active_search', history='history_search', products='product_search',
               categories='category_search')


def row_data(record_id, *values, **extra):
    return dict(id=record_id, values=[str(value) for value in values], **extra)


class UsageModel(QObject):
    changed = Signal()
    rows_changed = Signal()
    draft_changed = Signal()
    notice = Signal(str, str)
    focus = Signal(str)

    def __init__(self, db, parent):
        super().__init__(parent)
        self.db = db
        self.colors = {}
        self.page = 'active'
        self.filters = dict.fromkeys(FILTERS, '')
        self.category_id = 0
        self.status_index = 0
        self.current_rows = []
        self.detail_rows = []
        self.metrics = {}
        self.entries = dict(barcode='', description='', quantity='')
        self.history_id = 0
        self.refresh()

    @Property('QVariantMap', notify=changed)
    def theme(self):
        return self.colors

    @Property(str, notify=changed)
    def currentPage(self):
        return self.page

    @Property('QVariantList', notify=changed)
    def navigation(self):
        return [dict(key=key, title=title, tooltip=hint, active=key == self.page, bottom=False,
                     icon=icon_source(icon, self.colors['nav_active_text' if self.page == key else 'nav_text']))
                for key, title, icon, hint in PAGES]

    @Property('QVariantList', notify=rows_changed)
    def rows(self):
        return self.current_rows

    @Property('QVariantList', notify=rows_changed)
    def details(self):
        return self.detail_rows

    @Property('QVariantMap', notify=rows_changed)
    def summary(self):
        return self.metrics

    @Property(str, notify=changed)
    def query(self):
        return self.filters.get(self.page, '')

    @Property(int, notify=changed)
    def categoryFilter(self):
        return self.category_id

    @Property(int, notify=changed)
    def statusFilter(self):
        return self.status_index

    @Property('QVariantList', notify=rows_changed)
    def categories(self):
        return [dict(id=row[0], name=row[1], color=row[2]) for row in self.db.active_categories()]

    @Property('QVariantMap', notify=draft_changed)
    def draft(self):
        return self.entries

    @Slot(str, str, result=str)
    def icon(self, name, color):
        return icon_source(name, color)

    @Slot(str)
    def navigate(self, key):
        if key in {entry[0] for entry in PAGES}:
            self.page = key
            self.changed.emit()
            self.refresh()
            self.focus.emit('barcode' if key == 'active' else 'list')

    @Slot(str)
    def setQuery(self, text):
        if self.page in self.filters and self.filters[self.page] != text:
            self.filters[self.page] = text
            self.changed.emit()
            self.refresh()

    @Slot(int)
    def setCategoryFilter(self, value):
        if value != self.category_id:
            self.category_id = value
            self.changed.emit()
            self.refresh()

    @Slot(int)
    def setStatusFilter(self, value):
        if value in (0, 1, 2) and value != self.status_index:
            self.status_index = value
            self.changed.emit()
            self.refresh()

    def item_rows(self, list_id, search=''):
        return [row_data(item_id, barcode or '—', description, category, display_quantity(quantity), launched,
                         copyText=barcode or '')
                for item_id, barcode, description, category, quantity, launched in self.db.items(list_id, search)]

    @Slot()
    def refresh(self):
        try:
            list_id, number, opened = self.db.active_list()
            count, quantity, closed = self.db.stats()
            try:
                age = (datetime.now().date() - datetime.strptime(opened, DATE_FORMAT).date()).days
            except (TypeError, ValueError):
                age = 0
            self.metrics = dict(id=list_id, number=number, opened=opened, count=count,
                                quantity=display_quantity(quantity), closed=closed, age=max(0, age))
            search = self.query.strip()
            if self.page == 'active':
                self.current_rows = self.item_rows(list_id, search)
            elif self.page == 'history':
                self.current_rows = [row_data(row[0], row[1], row[2], row[3] or '—', row[4])
                                     for row in self.db.history(search)]
                if self.history_id not in {row['id'] for row in self.current_rows}:
                    self.history_id = 0
                self.detail_rows = self.item_rows(self.history_id) if self.history_id else []
            elif self.page == 'products':
                self.current_rows = [
                    row_data(row[0], row[1], row[2], row[4], row[6], display_quantity(row[7]), row[8] or '—',
                             copyText=row[1], badgeColumn=2, badgeBg=row[5], badgeInk=contrast_text(row[5]),
                             badgeText=True,
                             category=row[3], description=row[2])
                    for row in self.db.products(search, self.category_id or None)]
            elif self.page == 'categories':
                self.current_rows = [
                    row_data(row[0], row[1], row[2] or '—', row[3], 'Ativa' if row[4] else 'Inativa', row[6],
                             badgeColumn=2, badgeBg=row[3], badgeInk=contrast_text(row[3]), badgeText=True,
                             active=bool(row[4]), system=bool(row[5]), count=row[6], description=row[2] or '')
                    for row in self.db.categories(search, include_inactive=self.status_index != 1)
                    if self.status_index != 2 or not row[4]]
            self.rows_changed.emit()
        except (sqlite3.Error, RuntimeError, TypeError) as error:
            self.notice.emit('Falha ao atualizar Uso interno', str(error))

    @Slot(int)
    def selectHistory(self, value):
        self.history_id = value
        self.detail_rows = self.item_rows(value)
        self.rows_changed.emit()

    @Slot(str, str)
    def setDraft(self, field, value):
        if field in self.entries and self.entries[field] != value:
            self.entries[field] = value
            self.draft_changed.emit()

    @Slot(str)
    def copyBarcode(self, value):
        if value:
            QApplication.clipboard().setText(value)

    @Slot(result='QVariantMap')
    def lookup(self):
        barcode = normalize_barcode(self.entries['barcode'])
        if not barcode:
            return {}
        product = self.db.product_by_barcode(barcode)
        if product is None:
            return dict(barcode=barcode, description=self.entries['description'], missing=True)
        self.entries.update(barcode=product[1], description=product[2])
        self.draft_changed.emit()
        return dict(barcode=product[1], description=product[2])

    @Slot(result='QVariantMap')
    def addItem(self):
        try:
            quantity = float(self.entries['quantity'].strip().replace(',', '.'))
            if not math.isfinite(quantity) or quantity <= 0:
                raise ValueError
        except ValueError:
            return dict(error='Informe um número maior que zero, por exemplo: 1 ou 0,5.', field='quantity')
        try:
            product = self.lookup()
            if product.get('missing'):
                return product
            description = self.entries['description'].strip()
            if not description:
                return dict(error='Informe a descrição do produto.', field='description')
            self.db.add_item(self.db.active_list()[0], self.entries['barcode'], description, quantity)
        except (sqlite3.Error, ValueError) as error:
            return dict(error=str(error))
        self.entries = dict.fromkeys(self.entries, '')
        self.draft_changed.emit()
        self.refresh()
        return {}

    @Slot(int, str)
    def confirm(self, record_id, operation):
        try:
            if operation == 'remove':
                if not self.db.remove_item(record_id):
                    raise ValueError('O item já não pertence à lista ativa.')
            elif operation == 'delete':
                self.db.delete_product(record_id)
            elif operation == 'close':
                if self.db.active_list()[0] != record_id or not self.db.stats()[0]:
                    raise ValueError('A lista ativa está vazia ou foi alterada.')
                self.db.close_active_list(record_id)
                self.notice.emit('Baixa realizada', 'Lista fechada e nova lista aberta com sucesso.')
            self.refresh()
        except (sqlite3.Error, RuntimeError, ValueError) as error:
            self.notice.emit('Operação não concluída', str(error))

    @Slot(int, str, str, int, result='QVariantMap')
    def saveProduct(self, product_id, barcode, description, category_id):
        try:
            if product_id:
                product = self.db.update_product(product_id, barcode, description, category_id or None)
            else:
                product = self.db.create_product(barcode, description, category_id or None)
            self.refresh()
            return dict(id=product[0], barcode=product[1], description=product[2], category=product[5])
        except sqlite3.IntegrityError:
            return dict(error='Já existe um produto com esse código de barras.')
        except (sqlite3.Error, ValueError) as error:
            return dict(error=str(error))

    @Slot(int, str, str, str, result='QVariantMap')
    def saveCategory(self, category_id, name, description, color):
        try:
            category = (self.db.update_category(category_id, name, description, color) if category_id
                        else self.db.create_category(name, description, color))
            self.refresh()
            return dict(id=category[0])
        except (sqlite3.Error, ValueError) as error:
            return dict(error=str(error))

    @Slot(int, bool, int, result=str)
    def changeCategoryStatus(self, category_id, active, replacement):
        try:
            self.db.set_category_active(category_id, active, replacement or None)
            if not active and self.category_id == category_id:
                self.category_id = 0
                self.changed.emit()
            self.refresh()
            return ''
        except (sqlite3.Error, ValueError) as error:
            return str(error)


class QuickUsageWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.surface = QuickSurface()
        self.model = UsageModel(db, self)
        self._platform_layout = self
        self.presentation_changed = self.model.changed
        self.draft_changed = self.model.draft_changed
        self.setCentralWidget(self.surface)
        for index, key in enumerate(('active', 'history', 'products', 'categories', 'overview'), 1):
            QShortcut(QKeySequence(f'Ctrl+{index}'), self, activated=lambda page=key: self.model.navigate(page))
        QShortcut(QKeySequence('Ctrl+F'), self, activated=lambda: self.model.focus.emit('search'))
        self.timer = QTimer(self, interval=60000)
        self.timer.timeout.connect(self.update_summary)
        self.timer.start()

    def update_summary(self):
        if self.model.page == 'overview':
            self.model.refresh()

    def draft_name(self):
        return 'Novo lançamento' if any(value.strip() for value in self.model.entries.values()) else ''

    def apply_quick_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        if self.surface.source().isEmpty():
            self.surface.load_scene('UsoInterno.qml', usage=self.model)
        self.model.changed.emit()

    def refresh_icons(self, dark=None):
        pass

    def capture_presentation(self):
        filters = {name: self.model.filters[page][:512] for page, name in FILTERS.items()}
        filters.update(product_category_filter=dict(data=self.model.category_id),
                       category_status_filter=dict(data=self.model.status_index))
        return dict(version=1, navigation=self.model.page, filters=filters, tables={}, splitters={}, scrolls={})

    def restore_presentation(self, state):
        filters = state.get('filters')
        if isinstance(filters, dict):
            for page, name in FILTERS.items():
                if isinstance(filters.get(name), str):
                    self.model.filters[page] = filters[name][:512]
            for name, setter in (('product_category_filter', self.model.setCategoryFilter),
                                 ('category_status_filter', self.model.setStatusFilter)):
                saved = filters.get(name)
                if isinstance(saved, dict) and type(saved.get('data')) is int:
                    setter(saved['data'])
        self.model.navigate(state.get('navigation', 'active'))
