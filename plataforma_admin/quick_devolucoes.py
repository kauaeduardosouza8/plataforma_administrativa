"""Devoluções, recebimentos, cadastros e controle de dados em Qt Quick."""

from datetime import date, datetime
from pathlib import Path
import sqlite3

from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QMainWindow

from .legado.devolucoes.backups import BackupManager
from .legado.devolucoes.constants import STATUS_AGUARDANDO_COLETA, STATUS_AGUARDANDO_CREDITO, STATUS_FINALIZADA, STATUS_LABELS
from .legado.devolucoes.data_control_page import DataControlPage, export_csv
from .legado.devolucoes.database import ReturnFilters, ReturnInput, ReturnItemInput
from .legado.devolucoes.formatting import format_currency, format_date, parse_currency
from .legado.devolucoes.nfe_xml import read_return_nfe
from .quick_hub import QuickSurface, icon_source, presentation_theme


REGISTRIES = {
    'suppliers': ('Fornecedores', 'people', 'supplier', 'legal_name'),
    'reasons': ('Motivos', 'list', 'return_reason', 'name'),
    'credit_methods': ('Recebimentos', 'card', 'credit_method', 'name'),
}
PAGES = dict(zip(STATUS_LABELS, ('box', 'return', 'tasks')))
PAGES.update({key: data[1] for key, data in REGISTRIES.items()}, data_control='database')
LABELS = dict(STATUS_LABELS)
LABELS.update({key: data[0] for key, data in REGISTRIES.items()}, data_control='Controle de dados')


def table_row(*values, **data):
    return dict(values=[str(value if value is not None else '—') for value in values], **data)


def parse_date(text):
    if not text.strip():
        return ''
    return datetime.strptime(text, '%d/%m/%Y').date().isoformat()


class ReturnsModel(QObject):
    changed = Signal()
    rows_changed = Signal()
    options_changed = Signal()
    focus_search = Signal()
    action = Signal(str)
    notice = Signal(str, str)

    def __init__(self, db, settings, parent):
        super().__init__(parent)
        self.database, self.settings = db, settings
        self.backups = BackupManager(db.path)
        self.colors = {}
        self.page = STATUS_AGUARDANDO_COLETA
        self.search = ''
        self.registry_search = dict.fromkeys(REGISTRIES, '')
        self.filters = self.read_filters()
        self.compact_view = settings.value('table/return_compact', False, bool)
        self.records = []
        self.quality = []
        self.control_tab = 0
        self.report_key = 'suppliers'
        self.backup_rows = []
        self.report_headers, self.report_rows = [], []
        self.metrics = {}
        self.sort_column, self.reverse_sort = 0, True
        self.refresh()

    def read_filters(self):
        values = {}
        for key in ReturnFilters.__dataclass_fields__:
            value = self.settings.value('filters/' + key)
            if key in ('registered_from', 'registered_to'):
                values[key] = str(value or '')
            elif key == 'incomplete_only':
                values[key] = self.settings.value('filters/' + key, False, bool)
            else:
                try:
                    values[key] = int(value)
                except (ValueError, TypeError):
                    values[key] = None
        return ReturnFilters(**values)

    @Property('QVariantMap', notify=changed)
    def theme(self):
        return self.colors

    @Property('QVariantList', notify=changed)
    def navigation(self):
        return [dict(key=key, title=LABELS[key], tooltip=LABELS[key], active=key == self.page, bottom=False,
                     icon=icon_source(icon, self.colors['nav_active_text' if key == self.page else 'nav_text']))
                for key, icon in PAGES.items()]

    @Property(str, notify=changed)
    def currentPage(self):
        return self.page

    @Property(str, notify=changed)
    def section(self):
        return LABELS[self.page]

    @Property(str, notify=changed)
    def query(self):
        return self.registry_search.get(self.page, self.search if self.page in STATUS_LABELS else '')

    @Property('QVariantList', notify=rows_changed)
    def rows(self):
        return self.records

    @Property('QVariantMap', notify=rows_changed)
    def summary(self):
        return self.metrics

    @Property(bool, notify=changed)
    def compact(self):
        return self.compact_view

    @Property('QVariantMap', notify=changed)
    def filterValues(self):
        raw = vars(self.filters)
        return dict(raw, registered_from=format_date(raw['registered_from']) if raw['registered_from'] else '',
                    registered_to=format_date(raw['registered_to']) if raw['registered_to'] else '',
                    minimum=format_currency(raw['minimum_amount_cents']).removeprefix('R$ ') if raw['minimum_amount_cents'] is not None else '',
                    maximum=format_currency(raw['maximum_amount_cents']).removeprefix('R$ ') if raw['maximum_amount_cents'] is not None else '',
                    count=self.filters.active_count())

    @Property('QVariantMap', notify=options_changed)
    def options(self):
        return {
            'suppliers': [dict(id=r['id'], name=r['legal_name']) for r in self.database.list_suppliers()],
            'reasons': [dict(id=r['id'], name=r['name']) for r in self.database.list_return_reasons()],
            'credit_methods': [dict(id=r['id'], name=r['name']) for r in self.database.list_credit_methods()],
        }

    @Property(QUrl, notify=changed)
    def xmlFolder(self):
        folder = self.settings.value('imports/last_xml_directory', '')
        return QUrl.fromLocalFile(str(folder)) if folder else QUrl()

    @Property('QVariantMap', notify=rows_changed)
    def control(self):
        return dict(tab=self.control_tab, report=self.report_key, quality=self.quality,
                    headers=self.report_headers, reportRows=self.report_rows, backups=self.backup_rows)

    @Slot(str, str, result=str)
    def icon(self, name, ink):
        return icon_source(name, ink)

    @Slot(str)
    def navigate(self, page):
        if page in PAGES:
            self.page = page
            self.changed.emit()
            self.refresh()

    @Slot(str)
    def setQuery(self, value):
        if self.page in REGISTRIES:
            self.registry_search[self.page] = value
        else:
            self.search = value
        self.changed.emit()
        self.refresh()

    @Slot(int)
    def sort(self, column):
        if 0 <= column < 9:
            self.reverse_sort = not self.reverse_sort if self.sort_column == column else False
            self.sort_column = column
            self.refresh()

    @Slot()
    def toggleColumns(self):
        self.compact_view = not self.compact_view
        self.settings.setValue('table/return_compact', self.compact_view)
        self.changed.emit()
        self.refresh()

    @Slot('QVariantMap', result=str)
    def setFilters(self, raw):
        try:
            start, end = parse_date(raw.get('registered_from', '')), parse_date(raw.get('registered_to', ''))
            minimum = parse_currency(raw['minimum']) if raw.get('minimum') else None
            maximum = parse_currency(raw['maximum']) if raw.get('maximum') else None
            if start and end and start > end:
                raise ValueError('O início do período deve ser anterior ao fim.')
            if minimum is not None and maximum is not None and minimum > maximum:
                raise ValueError('O valor mínimo não pode superar o máximo.')
            self.filters = ReturnFilters(
                registered_from=start, registered_to=end, minimum_amount_cents=minimum, maximum_amount_cents=maximum,
                supplier_id=raw.get('supplier_id') or None, reason_id=raw.get('reason_id') or None,
                credit_method_id=raw.get('credit_method_id') or None, incomplete_only=bool(raw.get('incomplete_only')))
            self.persist_filters()
            return ''
        except (ValueError, ArithmeticError) as error:
            return str(error)

    @Slot()
    def clearFilters(self):
        self.filters = ReturnFilters()
        self.persist_filters()

    def persist_filters(self):
        for key, value in vars(self.filters).items():
            if value is None or value == '' or value is False:
                self.settings.remove('filters/' + key)
            else:
                self.settings.setValue('filters/' + key, value)
        self.settings.sync()
        self.changed.emit()
        self.refresh()

    @Slot()
    def refresh(self):
        try:
            self.metrics = self.database.status_summary()
            if self.page in STATUS_LABELS:
                self.load_returns()
            elif self.page in REGISTRIES:
                self.load_registry()
            else:
                self.load_control()
            self.rows_changed.emit()
        except (OSError, sqlite3.Error, ValueError) as error:
            self.notice.emit('Não foi possível atualizar', str(error))

    def load_returns(self):
        rows = self.database.list_returns(self.page, self.search, filters=self.filters)
        values = []
        date_key = 'collected_on' if self.page == STATUS_AGUARDANDO_CREDITO else 'registered_on'
        indices = (0, 1, 3, 4) if self.compact_view else tuple(range(9))
        for record in rows:
            item_count = int(record['item_count'] or 0)
            description = str(record['first_product'] or '—')
            if item_count > 1:
                description += f'  + {item_count - 1}'
            row = (format_date(record[date_key]), description, record['item_quantities'] or '—',
                   format_currency(record['amount_cents'], record['amount_original']), record['supplier_display'],
                   record['reason_display'], record['protocol'] or '—', record['origin_invoice'] or '—',
                   record['return_invoice'] or '—')
            sorting = list(str(value).casefold() for value in row)
            sorting[0] = record[date_key] or ''
            sorting[3] = int(record['amount_cents'] or 0)
            values.append((sorting[self.sort_column], table_row(*(row[i] for i in indices), id=record['id'])))
        self.records = [row for _, row in sorted(values, key=lambda entry: entry[0], reverse=self.reverse_sort)]

    def load_registry(self):
        if self.page == 'suppliers':
            self.records = [table_row(row['legal_name'], row['cnpj'] or '—', row['total_returns'], row['pending_returns'],
                                      format_currency(row['total_amount_cents']), id=row['id'])
                            for row in self.database.list_suppliers(self.query)]
        elif self.page == 'reasons':
            self.records = [table_row(row['name'], row['total_returns'], row['pending_returns'],
                                      format_currency(row['total_amount_cents']), id=row['id'])
                            for row in self.database.list_return_reasons(self.query)]
        else:
            self.records = [table_row(row['name'], row['usage_returns'], row['finalized_returns'],
                                      format_currency(row['total_amount_cents']), format_date(row['last_used_on']), id=row['id'])
                            for row in self.database.list_credit_methods(self.query)]

    @Slot(str, int, result='QVariantMap')
    def registry(self, kind, record_id):
        if kind not in REGISTRIES or not record_id:
            return {}
        row = getattr(self.database, 'get_' + REGISTRIES[kind][2])(record_id)
        return dict(row) if row else {}

    @Slot(str, int, str, str, result='QVariantMap')
    def saveRegistry(self, kind, record_id, name, cnpj):
        if kind not in REGISTRIES:
            return dict(error='Cadastro desconhecido.')
        args = (name, cnpj) if kind == 'suppliers' else (name,)
        try:
            noun = REGISTRIES[kind][2]
            if record_id:
                getattr(self.database, 'update_' + noun)(record_id, *args)
            else:
                record_id = getattr(self.database, 'create_' + noun)(*args)
            self.options_changed.emit()
            self.refresh()
            return dict(id=record_id)
        except (ValueError, sqlite3.Error, LookupError) as error:
            return dict(error=str(error))

    @Slot(int, str)
    def remove(self, record_id, action):
        try:
            if action == 'return':
                self.database.delete_return(record_id)
            elif action == 'restore':
                self.database.restore_status(record_id)
            elif action in REGISTRIES:
                getattr(self.database, 'delete_' + REGISTRIES[action][2])(record_id)
                self.options_changed.emit()
            self.refresh()
        except (ValueError, sqlite3.Error, LookupError) as error:
            self.notice.emit('Operação não concluída', str(error))

    @Slot(int, result='QVariantMap')
    def edit(self, record_id):
        if not record_id:
            options = self.options
            return dict(registered_on=format_date(date.today().isoformat()), items=[],
                        supplier_id=options['suppliers'][0]['id'] if options['suppliers'] else 0,
                        reason_id=options['reasons'][0]['id'] if options['reasons'] else 0)
        record = self.database.get_return(record_id)
        if not record:
            return {}
        return dict(dict(record), registered_on=format_date(record['registered_on']),
                    amount=format_currency(record['amount_cents'], record['amount_original']).removeprefix('R$ '),
                    items=[dict(item) for item in self.database.list_return_items(record_id)])

    @Slot(QUrl, result='QVariantMap')
    def importXml(self, url):
        if not url.isLocalFile():
            return dict(error='Selecione um arquivo XML local.')
        try:
            imported = read_return_nfe(url.toLocalFile())
            duplicate = self.database.get_return_by_access_key(imported.access_key)
            if duplicate:
                self.search = ''
                self.clearFilters()
                self.navigate(duplicate['status'])
                return dict(duplicate=duplicate['id'])
            self.settings.setValue('imports/last_xml_directory', str(Path(url.toLocalFile()).parent))
            supplier = self.database.get_supplier_by_cnpj(imported.supplier_cnpj)
            supplier_id = supplier['id'] if supplier else self.database.create_supplier(imported.supplier_name, imported.supplier_cnpj)
            self.options_changed.emit()
            return dict(registered_on=format_date(imported.issued_on), supplier_id=supplier_id, reason_id=0,
                        return_invoice=imported.invoice_number, origin_invoice=imported.original_invoice,
                        nfe_access_key=imported.access_key, amount=imported.total_text,
                        notes=f'Chave da NF-e importada: {imported.access_key}',
                        items=[dict(description=item.description, quantity=item.quantity, unit=item.unit,
                                    amount_cents=item.total_cents, amount_original=format_currency(item.total_cents).removeprefix('R$ ')
                                    if item.total_cents is not None else '') for item in imported.items])
        except (ValueError, OSError, sqlite3.Error) as error:
            return dict(error=str(error))

    @Slot(str, str, str, str, result='QVariantMap')
    def prepareItem(self, description, quantity, unit, amount):
        try:
            if not description.strip() or not quantity.strip():
                raise ValueError('Informe a descrição e a quantidade do produto.')
            return dict(description=description.strip(), quantity=quantity.strip(), unit=unit.strip(),
                        amount_cents=parse_currency(amount), amount_original=amount.strip())
        except (ValueError, ArithmeticError) as error:
            return dict(error=str(error))

    @Slot('QVariantList', result=str)
    def itemTotal(self, items):
        return format_currency(sum(item.get('amount_cents') or 0 for item in items)).removeprefix('R$ ') if items else ''

    @Slot(int, 'QVariantMap', result=str)
    def saveReturn(self, record_id, raw):
        try:
            supplier = self.database.get_supplier(raw.get('supplier_id') or 0)
            reason = self.database.get_return_reason(raw.get('reason_id') or 0)
            if not supplier or not reason:
                raise ValueError('Selecione fornecedor e motivo cadastrados.')
            items = tuple(ReturnItemInput(item['description'], item['quantity'], item.get('amount_cents'),
                                          item.get('amount_original', ''), item.get('unit', '')) for item in raw.get('items', ()))
            if not items or not raw['origin_invoice'].strip() or not raw['return_invoice'].strip():
                raise ValueError('Informe as notas fiscais e adicione ao menos um produto.')
            try:
                amount = parse_currency(raw['amount'])
            except ValueError:
                original = self.database.get_return(record_id) if record_id else None
                if not original or original['amount_cents'] is not None or raw['amount'].strip() != original['amount_original'].strip():
                    raise
                amount = None
            data = ReturnInput(
                product_description='; '.join(item.description for item in items),
                quantity='; '.join(f'{item.quantity} {item.unit}'.strip() for item in items),
                amount_cents=amount, amount_original=raw['amount'], reason=reason['name'], supplier=supplier['legal_name'],
                supplier_id=supplier['id'], reason_id=reason['id'], protocol=raw.get('protocol', ''),
                origin_invoice=raw['origin_invoice'], return_invoice=raw['return_invoice'],
                registered_on=parse_date(raw['registered_on']), notes=raw.get('notes', ''),
                items=items, nfe_access_key=raw.get('nfe_access_key') or '')
            if record_id:
                self.database.update_return(record_id, data)
                self.refresh()
            else:
                self.database.create_return(data, source='XML' if data.nfe_access_key else 'MANUAL')
                self.navigate(STATUS_AGUARDANDO_COLETA)
            return ''
        except (ValueError, ArithmeticError, sqlite3.Error, LookupError) as error:
            return str(error)

    @Slot(result=str)
    def today(self):
        return format_date(date.today().isoformat())

    @Slot(int, result='QVariantMap')
    def details(self, record_id):
        row = self.database.get_return(record_id)
        if not row:
            return {}
        balance = self.database.credit_balance(record_id)
        fields = (
            ('Cadastro', format_date(row['registered_on'])), ('Fornecedor', row['supplier_display']),
            ('Valor', format_currency(row['amount_cents'], row['amount_original'])), ('Motivo', row['reason_display']),
            ('Protocolo', row['protocol']), ('NF de origem', row['origin_invoice']), ('NF de devolução', row['return_invoice']),
            ('Data da coleta', format_date(row['collected_on'])), ('Último crédito', format_date(row['credit_received_on'])),
            ('Forma / referência', row['credit_reference']), ('Crédito recebido', format_currency(balance['received_cents'])),
            ('Saldo pendente', format_currency(balance['remaining_cents'])), ('Origem do registro', row['source']),
        )
        items = [table_row(item['description'], item['quantity'], item['unit'] or '—',
                           format_currency(item['amount_cents'], item['amount_original']))
                 for item in self.database.list_return_items(record_id)]
        receipts = [
            table_row(format_date(r['received_on']), r['method_snapshot'], format_currency(r['amount_cents']),
                      r['reference'] or '—', 'Estornado' if r['reversed_at'] else 'Ativo',
                      (r['reversal_reason'] if r['reversed_at'] else r['notes']) or '—',
                      id=r['id'], reversed=bool(r['reversed_at']))
            for r in self.database.list_credit_receipts(record_id)]
        history = [
            table_row(format_date(r['event_date']), STATUS_LABELS.get(r['previous_status'], 'Cadastro'),
                      STATUS_LABELS.get(r['new_status'], r['new_status']), r['details'] or '—')
            for r in self.database.history_for(record_id)]
        return dict(id=record_id, status=STATUS_LABELS[row['status']], notes=row['notes'] or '',
                    fields=[dict(label=label, value=str(value or '—')) for label, value in fields],
                    items=items, receipts=receipts, history=history,
                    remaining=format_currency(balance['remaining_cents']).removeprefix('R$ '))

    @Slot(int, str, str, int, str, str, result=str)
    def advance(self, record, day, notes, method, amount, reference):
        try:
            self.database.advance_status(record, event_date=parse_date(day), details=notes, credit_method_id=method or None,
                                         credit_amount_cents=parse_currency(amount) if method else None,
                                         credit_reference=reference)
            self.refresh()
            return ''
        except (ValueError, ArithmeticError, LookupError, sqlite3.Error) as error:
            return str(error)

    @Slot(int, str, result=str)
    def reverseCredit(self, receipt, reason):
        try:
            self.database.reverse_credit_receipt(receipt, reason)
            self.refresh()
            return ''
        except (ValueError, LookupError, sqlite3.Error) as error:
            return str(error)

    @Slot(int, str)
    def setControl(self, index, report):
        self.control_tab, self.report_key = index, report
        self.refresh()

    def load_control(self):
        if self.control_tab == 0:
            self.quality = [table_row(row['severity'], row['category'], row['return_id'], row['supplier'],
                                      STATUS_LABELS.get(row['status'], row['status']), row['description'],
                                      id=int(row.get('return_id') or 0))
                            for row in self.database.data_quality_issues()]
        elif self.control_tab == 1:
            self.report_headers, rows = DataControlPage._report_content(self, self.report_key)
            self.report_rows = [table_row(*row) for row in rows]
        else:
            self.backup_rows = [
                table_row(backup.created_at.strftime('%d/%m/%Y %H:%M'), DataControlPage._backup_kind_label(backup.kind),
                          DataControlPage._size_label(backup.size_bytes), backup.path.name, path=str(backup.path))
                for backup in self.backups.list_backups()]

    _days = staticmethod(DataControlPage._days)

    @Slot(QUrl)
    def exportReport(self, url):
        if url.isLocalFile():
            try:
                path = Path(url.toLocalFile())
                if path.suffix.lower() != '.csv':
                    path = path.with_name(path.name + '.csv')
                export_csv(path, self.report_headers, [row['values'] for row in self.report_rows])
                self.notice.emit('Relatório exportado', f'Arquivo salvo em:\n{path}')
            except OSError as error:
                self.notice.emit('Não foi possível exportar', str(error))

    @Slot(str, str)
    def backup(self, operation, filename):
        try:
            if operation == 'create':
                result = self.backups.create_backup('manual')
                self.notice.emit('Backup concluído', f'Cópia validada e salva em:\n{result.path}')
            elif operation == 'validate':
                self.backups.validate(Path(filename))
                self.notice.emit('Backup válido', 'A integridade e os vínculos do arquivo estão corretos.')
            elif operation == 'restore':
                safety = self.backups.restore(Path(filename))
                self.database.initialize()
                self.options_changed.emit()
                self.notice.emit('Backup restaurado', f'Cópia anterior preservada em:\n{safety.path}')
            self.refresh()
        except (ValueError, OSError, sqlite3.Error) as error:
            self.notice.emit('Operação de backup não concluída', str(error))


class QuickReturnsWindow(QMainWindow):
    def __init__(self, db, settings):
        super().__init__()
        self.surface = QuickSurface()
        self.model = ReturnsModel(db, settings, self)
        self._platform_layout = self
        self.presentation_changed = self.model.changed
        self.setCentralWidget(self.surface)
        for key, callback in (
            ('Ctrl+F', self.model.focus_search.emit), ('Ctrl+N', lambda: self.model.action.emit('new')),
            ('Ctrl+I', lambda: self.model.action.emit('import')), ('F5', self.model.refresh),
        ):
            QShortcut(QKeySequence(key), self, activated=callback)

    def open_credit_queue(self):
        self.model.search = ''
        self.model.clearFilters()
        self.model.navigate(STATUS_AGUARDANDO_CREDITO)

    def apply_quick_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        if self.surface.source().isEmpty():
            self.surface.load_scene('Devolucoes.qml', returns=self.model)
        self.model.changed.emit()

    def refresh_icons(self, dark=None):
        pass

    def capture_presentation(self):
        return dict(version=1, navigation=self.model.page, filters={'search_input': self.model.search[:512]},
                    tables={}, splitters={}, scrolls={})

    def restore_presentation(self, state):
        filters = state.get('filters')
        if isinstance(filters, dict) and isinstance(filters.get('search_input'), str):
            self.model.search = filters['search_input'][:512]
        self.model.navigate(state.get('navigation', STATUS_AGUARDANDO_COLETA))
