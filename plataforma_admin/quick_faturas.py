"""Convênios, emissão, histórico e armazenamento de Faturas em Qt Quick."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
import sqlite3

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QMainWindow

from .legado.faturas import database, main as service
from .legado.faturas.document_service import InvoiceRequest
from .legado.faturas.validators import (
    automatic_invoice_number, company_invoice_dates, format_brl, parse_brl, validate_invoice_dates,
)
from .quick_hub import QuickSurface, icon_source, presentation_theme


PAGES = (
    ('companies', 'Convênios', 'people', 'Cadastrar e consultar convênios'),
    ('invoice', 'Gerar fatura', 'receipt', 'Gerar fatura'),
    ('history', 'Histórico', 'history', 'Histórico de faturas'),
    ('settings', 'Configurações', 'settings', 'Configurações de Faturas'),
)


def date_text(value):
    return value.strftime('%d/%m/%Y')


def parse_date(text):
    value = datetime.strptime(text, '%d/%m/%Y').date()
    if not 2000 <= value.year <= 2100:
        raise ValueError('A data precisa estar entre 2000 e 2100.')
    return value


class FaturasModel(QObject):
    theme_changed = Signal()
    page_changed = Signal()
    rows_changed = Signal()
    draft_changed = Signal()
    settings_changed = Signal()
    focus_search = Signal()
    action = Signal(str)
    notice = Signal(str, str)

    def __init__(self, paths, window):
        super().__init__(window)
        self.paths, self.window = paths, window
        self.colors = {}
        self.page = 'invoice'
        self.filters = {'companies': '', 'history': ''}
        self.orders = {'companies': (0, False), 'history': (0, True)}
        self.company_rows, self.history_rows, self.options = [], [], []
        self.company_id = 0
        today = date.today()
        self.form = dict(issue=date_text(today), due=date_text(today + timedelta(days=10)),
                         start=date_text(today.replace(day=1)), end=date_text(today), number='', value='')
        self.preview = ''
        self.status = ''
        self.refresh_options()

    @Property('QVariantMap', notify=theme_changed)
    def theme(self):
        return self.colors

    @Property('QVariantList', notify=page_changed)
    def navigation(self):
        return [dict(key=key, title=title, tooltip=hint, active=self.page == key, bottom=key == 'settings',
                     icon=icon_source(icon, self.colors['nav_active_text' if self.page == key else 'nav_text']))
                for key, title, icon, hint in PAGES]

    @Property(str, notify=page_changed)
    def currentPage(self):
        return self.page

    @Property('QVariantList', notify=rows_changed)
    def rows(self):
        return self.company_rows if self.page == 'companies' else self.history_rows

    @Property(str, notify=rows_changed)
    def query(self):
        return self.filters.get(self.page, '')

    @Property('QVariantList', notify=draft_changed)
    def companies(self):
        return self.options

    @Property(int, notify=draft_changed)
    def companyId(self):
        return self.company_id

    @Property('QVariantMap', notify=draft_changed)
    def draft(self):
        return self.form

    @Property(str, notify=draft_changed)
    def companyPreview(self):
        return self.preview

    @Property(str, notify=draft_changed)
    def statusText(self):
        return self.status

    @Property('QVariantMap', constant=True)
    def folders(self):
        return {key: str(value) for key, value in dict(data=self.paths.data_dir, backups=self.paths.backup_dir,
                                                       output=self.paths.output_dir).items()}

    @Slot(str, str, result=str)
    def icon(self, name, color):
        return icon_source(name, color)

    @Slot(str)
    def navigate(self, page):
        if page not in {entry[0] for entry in PAGES}:
            return
        self.page = page
        self.page_changed.emit()
        self.refresh()
        self.settings_changed.emit()

    @Slot()
    def refresh(self):
        try:
            if self.page == 'invoice':
                self.refresh_options()
            elif self.page == 'companies':
                self.refresh_companies()
            elif self.page == 'history':
                self.refresh_history()
        except (sqlite3.Error, OSError) as error:
            self.notice.emit('Falha ao atualizar', str(error))

    @Slot(str)
    def setQuery(self, query):
        if self.page in self.filters and self.filters[self.page] != query:
            self.filters[self.page] = query
            self.refresh()
            self.settings_changed.emit()

    @Slot(int)
    def sortColumn(self, column):
        if self.page not in self.orders or not self.rows:
            return
        previous, reverse = self.orders[self.page]
        self.orders[self.page] = (column, not reverse if column == previous else False)
        self.refresh()

    def sorted_rows(self, page, values):
        column, reverse = self.orders[page]
        return [row for _, row in sorted(values, key=lambda item: item[0][column], reverse=reverse)]

    def refresh_companies(self):
        entries = database.list_companies(self.filters['companies'], self.paths.database)
        values = []
        for entry in entries:
            columns = [entry['sacado'], entry['codigo_erp'] or 'Pendente', entry['cnpj'] or '',
                       service.billing_period_label(entry), service.billing_due_label(entry)]
            values.append((tuple(value.casefold() for value in columns), dict(id=entry['id'], values=columns)))
        self.company_rows = self.sorted_rows('companies', values)
        self.rows_changed.emit()

    def refresh_history(self):
        rows = database.list_invoices(self.filters['history'], self.paths.database)
        entries = []
        for row in rows:
            amount = row['valor_centavos']
            values = [service.display_created_at(row['criado_em']), row['numero'] or '—', row['sacado_snapshot'],
                      format_brl(Decimal(amount) / 100) if amount is not None else '—',
                      service.display_iso_date(row['data_emissao']), service.display_iso_date(row['data_vencimento']),
                      'Legado preservado' if row['status'] == 'legado' else 'Gerada']
            sorting = (row['criado_em'], row['numero'] or '', row['sacado_snapshot'].casefold(),
                       amount if amount is not None else -1, row['data_emissao'] or '',
                       row['data_vencimento'] or '', row['status'])
            entries.append((sorting, dict(id=row['id'], file=row['caminho_arquivo'], values=values)))
        self.history_rows = self.sorted_rows('history', entries)
        self.rows_changed.emit()

    def refresh_options(self):
        companies = database.list_companies(db_path=self.paths.database)
        self.options = [dict(id=row['id'], name=f"{row['sacado']} — {row['cnpj'] or 'sem CNPJ'}") for row in companies]
        ids = [item['id'] for item in self.options]
        self.selectCompany(self.company_id if self.company_id in ids else next(iter(ids), 0))

    @Slot(int)
    def selectCompany(self, company_id):
        self.company_id = company_id
        company = self.company(company_id)
        if not company:
            self.preview = 'Cadastre um convênio antes de gerar a fatura.'
        else:
            self.preview = (
                f"{company['endereco'] or '-'} | {company['cidade_estado'] or '-'} | CEP: {company['cep'] or '-'}\n"
                f"Telefone: {company['telefone'] or '-'} | CNPJ: {company['cnpj'] or '-'} | IE: {company['ie'] or '-'}\n"
                f"Código ERP: {company['codigo_erp'] or 'PENDENTE'} | Período: {service.billing_period_label(company)} | "
                f"{service.billing_due_label(company)}")
        self.apply_defaults(company)
        self.draft_changed.emit()

    def apply_defaults(self, company):
        self.form['number'] = ''
        if not company:
            return
        try:
            issue = parse_date(self.form['issue'])
            self.form['number'] = automatic_invoice_number(issue, company.get('codigo_erp') or '')
            days = [company.get(key) for key in ('periodo_dia_inicio', 'periodo_dia_fim', 'vencimento_dia')]
            if all(day is not None for day in days):
                start, end, due = company_invoice_dates(issue, *map(int, days))
                self.form.update(start=date_text(start), end=date_text(end), due=date_text(due))
        except ValueError:
            pass

    @Slot(int, result='QVariantMap')
    def company(self, company_id):
        row = database.get_company(company_id, self.paths.database) if company_id else None
        return dict(row) if row else {}

    @Slot(int, 'QVariantMap', result=str)
    def saveCompany(self, company_id, raw):
        try:
            original = self.company(company_id)
            if company_id and not original:
                raise ValueError('O convênio selecionado não foi encontrado.')
            data = service.validated_company(raw, original, self.paths.database)
            if company_id:
                database.update_company(company_id, data, self.paths.database)
            else:
                database.insert_company(data, self.paths.database)
            self.refresh_companies()
            self.refresh_options()
            return ''
        except (ValueError, OSError, sqlite3.Error, LookupError) as error:
            return str(error)

    @Slot(int)
    def deleteCompany(self, company_id):
        try:
            database.delete_company(company_id, self.paths.database)
            self.refresh_companies()
            self.refresh_options()
        except (OSError, sqlite3.Error, LookupError) as error:
            self.notice.emit('Não foi possível excluir o convênio', str(error))

    @Slot(str, str)
    def setField(self, field, value):
        if field in self.form and field != 'number' and self.form[field] != value:
            self.form[field] = value
            self.draft_changed.emit()

    @Slot(str)
    def setIssue(self, value):
        self.form['issue'] = value
        self.apply_defaults(self.company(self.company_id))
        self.draft_changed.emit()

    @Slot()
    def formatAmount(self):
        try:
            self.setField('value', format_brl(parse_brl(self.form['value'])).removeprefix('R$ '))
        except ValueError:
            pass

    @Slot(result=str)
    def generate(self):
        company = self.company(self.company_id)
        if not company:
            return 'Selecione um convênio cadastrado.'
        if not company.get('codigo_erp') or any(company.get(key) is None for key in
                ('periodo_dia_inicio', 'periodo_dia_fim', 'vencimento_dia')):
            return 'Complete o código ERP, o período de vendas e o dia de vencimento no cadastro do convênio.'
        try:
            value = parse_brl(self.form['value'])
            issue, due, start, end = (parse_date(self.form[key]) for key in ('issue', 'due', 'start', 'end'))
            if not self.form['number'].strip():
                return 'Informe o código ERP do convênio para compor o número da fatura.'
            validate_invoice_dates(issue, due, start, end)
            generated = service.save_invoice(
                self.paths, InvoiceRequest(company=company, invoice_number=self.form['number'], value=value,
                                           issue_date=issue, due_date=due, period_start=start, period_end=end))
        except (ValueError, FileNotFoundError, sqlite3.Error, OSError) as error:
            return str(error)
        self.status = f'Fatura gerada e registrada:\n{generated.path}'
        self.setField('value', '')
        self.window.open_path(generated.path.parent)
        self.notice.emit('Fatura gerada', f'Arquivo criado sem sobrescrever versões anteriores:\n\n{generated.path}')
        return ''

    @Slot(str)
    def openFolder(self, key):
        folder = self.folders.get(key)
        if folder:
            self.window.open_path(Path(folder))

    @Slot(int)
    def openInvoice(self, index):
        if 0 <= index < len(self.history_rows):
            path = Path(self.history_rows[index]['file'])
            try:
                if not self.window.resolve_document(path).is_file():
                    raise FileNotFoundError(f'O arquivo do histórico não está disponível:\n{path}')
                self.window.open_path(path)
            except OSError as error:
                self.notice.emit('Arquivo não encontrado', str(error))

    @Slot()
    def backup(self):
        try:
            target = service.manual_backup(self.paths)
            self.notice.emit('Backup concluído', f'Backup íntegro criado em:\n{target}')
        except (OSError, sqlite3.Error) as error:
            self.notice.emit('Não foi possível criar o backup', str(error))


class QuickFaturasWindow(QMainWindow):
    open_path = staticmethod(service.MainWindow.open_path)
    resolve_document = staticmethod(Path)

    def __init__(self, paths):
        super().__init__()
        self.surface = QuickSurface()
        self.model = FaturasModel(paths, self)
        self._platform_layout = self
        self.presentation_changed = self.model.settings_changed
        self.draft_changed = self.model.draft_changed
        self.setCentralWidget(self.surface)
        for sequence, callback in (
            ('Ctrl+N', self.new_company), ('Ctrl+S', lambda: self.model.action.emit('save')),
            ('Ctrl+F', self.focus_search), ('F5', self.model.refresh), ('Alt+G', self.generate),
        ):
            QShortcut(QKeySequence(sequence), self, activated=callback)

    def new_company(self):
        if self.model.page != 'companies':
            self.model.navigate('companies')
        else:
            self.model.action.emit('new')

    def focus_search(self):
        if self.model.page not in ('companies', 'history'):
            self.model.navigate('companies')
        self.model.focus_search.emit()

    def generate(self):
        if self.model.page != 'invoice':
            self.model.navigate('invoice')
        else:
            self.model.action.emit('generate')

    def draft_name(self):
        return 'Emissão de fatura' if self.model.form['value'].strip() else ''

    def apply_quick_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        if self.surface.source().isEmpty():
            self.surface.load_scene('Faturas.qml', invoices=self.model)
        self.model.page_changed.emit()
        self.model.theme_changed.emit()

    def refresh_icons(self, dark=None):
        pass

    def capture_presentation(self):
        return dict(version=1, navigation=self.model.page,
                    filters={'company_search': self.model.filters['companies'][:512],
                             'history_search': self.model.filters['history'][:512]},
                    tables={}, splitters={}, scrolls={})

    def restore_presentation(self, state):
        filters = state.get('filters')
        if isinstance(filters, dict):
            for page, key in (('companies', 'company_search'), ('history', 'history_search')):
                if isinstance(filters.get(key), str):
                    self.model.filters[page] = filters[key][:512]
        self.model.navigate(state.get('navigation', 'invoice'))
