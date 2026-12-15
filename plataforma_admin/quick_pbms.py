"""Fila, catálogo e recebimentos PBMS em Qt Quick."""

import sqlite3
from datetime import date

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QMainWindow

from .legado.pbms.app.importer import import_products_from_excel
from .legado.pbms.app.models import Product, Supplier, format_currency_br, positive_integer
from .legado.pbms.app.paths import IMPORT_DIR
from .legado.pbms.app.repositories import ProductRepository, ReceivedHistoryRepository, SupplierRepository
from .legado.pbms.app.services import QueueService, ReceptionService
from .legado.pbms.ui.components.search_dialog import SearchDialog
from .legado.pbms.ui.pages.dashboard_page import format_display_date
from .legado.pbms.ui.theme import get_badge_color
from .quick_hub import QuickSurface, icon_source, presentation_theme


FILTER_KEYS = ('_dashboard.filter_edit', '_catalog.prod_search_edit',
               '_catalog.sup_search_edit', '_catalog.history_page.search_edit')
CATALOG_TABS = ('Medicamentos', 'Fornecedores', 'Recebimentos')
PRODUCT_LOOKUP_BATCH = 100


def display_row(*values):
    return {'values': [str(value) for value in values]}


class PbmsModel(QObject):
    theme_changed = Signal()
    view_changed = Signal()
    rows_changed = Signal()
    queue_changed = Signal()
    lookup_changed = Signal()
    draft_changed = Signal()
    focus_search = Signal()
    request_dialog = Signal(str)
    notice = Signal(str, str)

    def __init__(self, conn, settings, parent):
        super().__init__(parent)
        self.conn, self.settings = conn, settings
        self.products, self.suppliers = ProductRepository(conn), SupplierRepository(conn)
        self.history = ReceivedHistoryRepository(conn)
        self.queue = QueueService(conn, product_repo=self.products)
        self.reception = ReceptionService(conn, supplier_repo=self.suppliers, product_repo=self.products)
        self.colors = {}
        self.page, self.tab = 'dashboard', 0
        self.filters = [''] * len(FILTER_KEYS)
        self.limit, self.offset = 500, 0
        self.has_more = False
        self.pending = []
        self.filtered = []
        self.catalog_rows = []
        self.lookup_rows = []
        self.lookup_query = ''
        self.lookup_limit = PRODUCT_LOOKUP_BATCH
        self.lookup_has_more = False
        self.available_suppliers = []
        self.error = ''
        self.compact_view = settings.value('table/compact', False, bool)
        self.refresh_queue()

    @Property('QVariantMap', notify=theme_changed)
    def theme(self):
        return self.colors

    @Property('QVariantList', notify=theme_changed)
    def navigation(self):
        return [
            dict(key=key, title=title, tooltip=tooltip, active=self.page == key, bottom=key == 'import',
                 icon=icon_source(icon, self.colors['nav_active_text' if self.page == key else 'nav_text']))
            for key, title, tooltip, icon in (
                ('dashboard', 'Aguardando recebimento', 'Fila de reposição aguardando recebimento', 'restock'),
                ('catalog', 'Catálogo', 'Catálogo de produtos e fornecedores', 'list'),
                ('import', 'Importar catálogo', 'Importar catálogo do PBMS', 'database'))]

    @Property(str, notify=view_changed)
    def currentPage(self):
        return self.page

    @Property(int, notify=view_changed)
    def catalogTab(self):
        return self.tab

    @Property(str, notify=view_changed)
    def query(self):
        return self.filters[self.query_index()]

    @Property(bool, notify=view_changed)
    def compact(self):
        return self.compact_view

    @Property('QVariantList', notify=queue_changed)
    def queueRows(self):
        rows = []
        for item in self.filtered:
            product = item.product
            description = product.description if product else f'Medicamento Cód. {item.product_code}'
            values = [format_display_date(item.added_at), item.quantity, description, item.wait_days, item.product_code]
            if not self.compact_view:
                values.append((product.active_principle if product else '') or '-')
            badge_bg, badge_ink = get_badge_color(item.wait_days)
            rows.append(dict(id=item.id, values=[str(value) for value in values],
                             description=description, notes=item.notes or '',
                             badgeColumn=3, badgeBg=badge_bg, badgeInk=badge_ink,
                             ean=product.ean if product else '', active=product.active_principle if product else '',
                             manufacturer=product.manufacturer if product else ''))
        return rows

    @Property(int, notify=queue_changed)
    def queueTotal(self):
        return len(self.pending)

    @Property('QVariantList', notify=rows_changed)
    def catalogRows(self):
        return self.catalog_rows

    @Property(bool, notify=rows_changed)
    def more(self):
        return self.has_more

    @Property(int, notify=rows_changed)
    def historyOffset(self):
        return self.offset

    @Property(str, notify=rows_changed)
    def errorMessage(self):
        return self.error

    @Property('QVariantList', notify=lookup_changed)
    def productMatches(self):
        return [dict(id=product.code, values=[product.description]) for product in self.lookup_rows]

    @Property(bool, notify=lookup_changed)
    def moreProductMatches(self):
        return self.lookup_has_more

    @Property('QVariantList', notify=draft_changed)
    def supplierChoices(self):
        return self.available_suppliers

    @Property(QUrl, constant=True)
    def importFolder(self):
        return QUrl.fromLocalFile(str(IMPORT_DIR))

    @Property(bool, constant=True)
    def hasDefaultImport(self):
        return (IMPORT_DIR / 'PRODUTOS-PBMS.xlsx').is_file()

    def query_index(self):
        return 0 if self.page == 'dashboard' else self.tab + 1

    @Slot(str, str, result=str)
    def icon(self, name, color):
        return icon_source(name, color)

    @Slot(str)
    def navigate(self, page):
        if page == 'import':
            self.request_dialog.emit('import')
        elif page in ('dashboard', 'catalog'):
            self.page = page
            self.view_changed.emit()
            self.theme_changed.emit()
            self.refresh()
            self.focus_search.emit()

    @Slot(int)
    def setCatalogTab(self, tab):
        if 0 <= tab < len(CATALOG_TABS) and tab != self.tab:
            self.tab = tab
            self.limit, self.offset = 500, 0
            self.view_changed.emit()
            self.refresh_catalog()

    @Slot(str)
    def setQuery(self, text):
        index = self.query_index()
        if self.filters[index] != text:
            self.filters[index] = text
            self.limit, self.offset = 500, 0
            self.view_changed.emit()
            if index == 0:
                self.filter_queue()

    @Slot()
    def refresh(self):
        if self.page == 'dashboard':
            self.refresh_queue()
        else:
            self.refresh_catalog()

    def refresh_queue(self):
        try:
            self.pending = self.queue.get_pending_items()
            self.error = ''
        except Exception as error:
            self.error = f'Fila indisponível. A última atualização falhou. {error}'
        self.filter_queue()

    def filter_queue(self):
        query = self.filters[0].strip().lower()
        self.filtered = [
            item for item in self.pending
            if not query or query in str(item.product_code) or item.product and (
                query in item.product.description.lower() or query in item.product.active_principle.lower())]
        self.queue_changed.emit()
        self.rows_changed.emit()

    @Slot()
    def toggleColumns(self):
        self.compact_view = not self.compact_view
        self.settings.setValue('table/compact', self.compact_view)
        self.view_changed.emit()
        self.queue_changed.emit()

    @Slot()
    def refresh_catalog(self):
        query = self.filters[self.tab + 1].strip()
        try:
            if self.tab == 2:
                records = self.history.list_history(limit=101, offset=self.offset, query=query)
                self.has_more = len(records) > 100
                rows = [
                    display_row(format_display_date(r.received_at), format_display_date(r.added_at),
                                r.product_code, r.product.description if r.product else '-', r.quantity,
                                r.supplier_name or 'Não informado', r.wait_days, r.notes or '')
                    for r in records[:100]]
            else:
                repository = self.products if self.tab == 0 else self.suppliers
                records = repository.search(query, limit=self.limit + 1) if query else repository.list_all(limit=self.limit + 1)
                self.has_more = len(records) > self.limit
                if self.tab == 0:
                    rows = [display_row(p.code, p.ean or '-', p.description, p.active_principle or '-', p.manufacturer or '-',
                                        format_currency_br(p.purchase_price), format_currency_br(p.sale_price), p.ms_registry or '-')
                            for p in records[:self.limit]]
                else:
                    rows = [display_row(s.id, s.name, s.contact or '-', s.notes or '-') for s in records[:self.limit]]
            self.catalog_rows, self.error = rows, ''
        except Exception as error:
            self.error = f'Falha ao consultar o catálogo. {error}'
        self.rows_changed.emit()

    @Slot(int)
    def moreRecords(self, direction):
        if self.tab == 2:
            self.offset = max(0, self.offset + 100 * direction)
        else:
            self.limit += 500
        self.refresh_catalog()

    @Slot(str)
    def findProducts(self, term):
        self.lookup_query = term.strip()
        self.lookup_limit = PRODUCT_LOOKUP_BATCH
        self.refresh_product_matches()

    @Slot()
    def loadMoreProducts(self):
        if self.lookup_has_more:
            self.lookup_limit += PRODUCT_LOOKUP_BATCH
            self.refresh_product_matches()

    def refresh_product_matches(self):
        try:
            records = self.products.search(self.lookup_query, limit=self.lookup_limit + 1)
            self.lookup_rows = records[:self.lookup_limit]
            self.lookup_has_more = len(records) > self.lookup_limit
        except Exception as error:
            self.lookup_rows = []
            self.lookup_has_more = False
            self.notice.emit('Falha ao consultar produtos', str(error))
        self.lookup_changed.emit()

    @Slot(result=str)
    def today(self):
        return date.today().strftime('%d/%m/%Y')

    @Slot(int, str, str, str, result=str)
    def addPending(self, code, quantity, day, notes):
        try:
            sale_date, error = SearchDialog._parse_and_validate_date(day)
            if error:
                return error
            self.queue.add_to_queue(code, quantity=positive_integer(quantity, 'Quantidade'), sale_date=sale_date, notes=notes)
        except Exception as error:
            return str(error)
        self.refresh_queue()
        return ''

    @Slot()
    def loadSuppliers(self):
        self.available_suppliers = [dict(id=0, label='(Não informado / Nenhum)')]
        try:
            self.available_suppliers.extend(
                dict(id=s.id, label=f'{s.name} ({s.contact})' if s.contact else s.name)
                for s in self.suppliers.list_all(limit=500))
        except Exception as error:
            self.available_suppliers = []
            self.notice.emit('Falha ao carregar fornecedores', str(error))
        self.draft_changed.emit()

    @Slot(int, int, str, result=str)
    def receive(self, item_id, supplier, notes):
        try:
            self.reception.receive_item(item_id, supplier_id=supplier or None, notes=notes)
        except Exception as error:
            return str(error)
        self.refresh_queue()
        return ''

    @Slot(int)
    def remove(self, item_id):
        try:
            if not self.queue.remove_from_queue(item_id):
                raise ValueError('O item não está mais na fila.')
            self.refresh_queue()
        except Exception as error:
            self.notice.emit('Erro ao Excluir', str(error))

    @Slot('QVariantMap', result='QVariantMap')
    def addProduct(self, form):
        try:
            code = int(form['code'] or '0')
            if not 0 <= code <= 999999999:
                raise ValueError('Informe um código entre 0 e 999999999.')
            if not all(0 <= form[field] <= 999999.99 for field in ('purchase', 'sale')):
                raise ValueError('Informe preços entre 0 e 999999,99.')
            if not str(form['description']).strip():
                raise ValueError('A descrição do produto é obrigatória.')
            if code <= 0:
                code = (self.conn.execute('SELECT MAX(code) FROM products').fetchone()[0] or 0) + 1
            product = Product(code, ean=form['ean'], description=form['description'],
                              active_principle=form['active'], manufacturer=form['manufacturer'],
                              purchase_price=form['purchase'], sale_price=form['sale'], ms_registry=form['registration'])
            self.products.create(product)
        except sqlite3.IntegrityError:
            self.conn.rollback()
            return dict(error='Já existe um produto com esse código.')
        except (ValueError, sqlite3.Error) as error:
            return dict(error=str(error))
        if self.page == 'catalog':
            self.refresh_catalog()
        return dict(code=product.code)

    @Slot(str, str, str, result='QVariantMap')
    def addSupplier(self, name, contact, notes):
        try:
            if not name.strip():
                raise ValueError('O nome do fornecedor é obrigatório.')
            supplier = self.suppliers.create(Supplier(name=name, contact=contact, notes=notes))
        except Exception as error:
            return dict(error=str(error))
        self.loadSuppliers()
        if self.page == 'catalog':
            self.refresh_catalog()
        return dict(id=supplier.id)

    @Slot(QUrl)
    def importCatalog(self, url):
        if url.isLocalFile():
            self.import_file(url.toLocalFile())

    @Slot()
    def importDefault(self):
        if self.hasDefaultImport:
            self.import_file(str(IMPORT_DIR / 'PRODUTOS-PBMS.xlsx'))

    def import_file(self, path):
        try:
            result = import_products_from_excel(path, self.conn)
            self.notice.emit('Importação Concluída', result.user_notification_text())
            self.refresh()
        except Exception as error:
            self.notice.emit('Erro na Importação', str(error))


class QuickPbmsWindow(QMainWindow):
    def __init__(self, conn, settings):
        super().__init__()
        self.surface = QuickSurface()
        self.model = PbmsModel(conn, settings, self)
        self._platform_layout = self
        self.presentation_changed = self.model.view_changed
        self.setCentralWidget(self.surface)
        self.timer = QTimer(self, interval=60000)
        self.timer.timeout.connect(self.model.refresh_queue)
        self.timer.start()
        for keys, action in (
            ('Ctrl+1', lambda: self.model.navigate('dashboard')),
            ('Ctrl+2', lambda: self.model.navigate('catalog')),
            ('Ctrl+F', self.model.focus_search.emit),
            ('Ctrl+N', lambda: self.model.request_dialog.emit('new')),
            ('F5', self.model.refresh),
            ('Alt+1', lambda: self.select_catalog_tab(0)),
            ('Alt+2', lambda: self.select_catalog_tab(1)),
        ):
            QShortcut(QKeySequence(keys), self, activated=action)

    def select_catalog_tab(self, index):
        if self.model.page == 'catalog':
            self.model.setCatalogTab(index)
            self.model.focus_search.emit()

    def open_queue(self):
        self.model.navigate('dashboard')
        self.model.setQuery('')
        self.surface.rootObject().scrollQueueTop()

    def apply_quick_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        if self.surface.source().isEmpty():
            self.surface.load_scene('Pbms.qml', pbms=self.model)
        self.model.theme_changed.emit()

    def refresh_icons(self, dark=None):
        pass

    def capture_presentation(self):
        return dict(version=1, navigation=self.model.page,
                    filters={key: value[:512] for key, value in zip(FILTER_KEYS, self.model.filters)},
                    catalog_tab=self.model.tab, tables={}, splitters={}, scrolls={})

    def restore_presentation(self, state):
        filters = state.get('filters')
        if isinstance(filters, dict):
            self.model.filters = [filters[key][:512] if isinstance(filters.get(key), str) else '' for key in FILTER_KEYS]
        tab = state.get('catalog_tab')
        if type(tab) is int and 0 <= tab < len(CATALOG_TABS):
            self.model.tab = tab
        self.model.navigate('catalog' if state.get('navigation') == 'catalog' else 'dashboard')
