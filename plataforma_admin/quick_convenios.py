"""Conferência, cadastros e fechamento de Convênios em Qt Quick."""

from datetime import date, datetime

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QMainWindow

from .convenios_page import CENT, money, read_balance, save_closing_atomic
from .legado.convenios import database, services
from .quick_hub import QuickSurface, icon_source, presentation_theme


ENTITIES = ('ENTIDADE A', 'ENTIDADE B')


class ConveniosModel(QObject):
    changed = Signal()
    rows_changed = Signal()
    clients_changed = Signal()
    focus_search = Signal()
    action = Signal(str)
    notice = Signal(str, str)

    def __init__(self, path, settings, parent):
        super().__init__(parent)
        self.path, self.settings = path, settings
        self.colors = {}
        self.page = 'monthly'
        self.month = date.today().strftime('%Y-%m')
        self.search, self.client_search = '', ''
        self.compact_view = settings.value('table/monthly_compact', False, bool)
        self.entries = {}
        self.clients = []
        self.totals = {}
        self.refresh()

    @Property('QVariantMap', notify=changed)
    def theme(self):
        return self.colors

    @Property('QVariantList', constant=True)
    def entities(self):
        return list(ENTITIES)

    @Property('QVariantList', notify=changed)
    def navigation(self):
        return [dict(key=key, title=title, tooltip=tip, active=key == self.page, bottom=key == 'balance',
                     icon=icon_source(icon, self.colors['nav_active_text' if key == self.page else 'nav_text']))
                for key, title, icon, tip in (
                    ('monthly', 'Competência', 'calendar', 'Conferir parcelas por competência'),
                    ('customers', 'Funcionários', 'people', 'Consultar e cadastrar funcionários'),
                    ('balance', 'Saldo', 'chart', 'Consultar extrato do saldo'))]

    @Property(str, notify=changed)
    def currentPage(self):
        return self.page

    @Property(str, notify=changed)
    def monthText(self):
        return self.month[5:] + '/' + self.month[:4]

    @Property(str, notify=changed)
    def query(self):
        return self.search if self.page == 'monthly' else self.client_search

    @Property(bool, notify=changed)
    def compact(self):
        return self.compact_view

    @Property('QVariantMap', notify=rows_changed)
    def installments(self):
        result = {}
        for entity, entries in self.entries.items():
            rows = []
            for item in entries:
                last = item['numero_parcela'] == item['total_parcelas']
                values = ['', item['cliente_nome']]
                if not self.compact_view:
                    values.append(money(item['valor_total']))
                values += [money(item['valor']), f"{item['numero_parcela']}/{item['total_parcelas']}"]
                rows.append(dict(id=item['id'], sale=item['venda_id'], checked=bool(item['conferido']),
                                 values=values, rowBg=self.colors.get('last_bg') if last else None,
                                 rowInk=self.colors.get('last_text') if last else None))
            result[entity] = rows
        return result

    @Property('QVariantMap', notify=rows_changed)
    def summary(self):
        return self.totals

    @Property('QVariantList', notify=clients_changed)
    def customers(self):
        return [
            dict(id=c['id'], name=c['nome'], card=str(c['numero_cartao']), entity=c['empresa'], active=bool(c['ativo']),
                 values=[c['nome'], str(c['numero_cartao']), c['empresa'],
                         c.get('total_acumulado_formatado') or money(c.get('total_acumulado', 0)),
                         'Ativo' if c['ativo'] else 'Inativo'])
            for c in self.clients]

    @Property('QVariantList', notify=clients_changed)
    def saleCustomers(self):
        return [dict(id=c['id'], label=f"{c['nome']} · {c['numero_cartao']}", entity=c['empresa'])
                for c in services.listar_clientes(db_path=self.path)]

    @Slot(str, str, result=str)
    def icon(self, name, color):
        return icon_source(name, color)

    @Slot(str)
    def navigate(self, key):
        if key == 'balance':
            self.action.emit(key)
        elif key in ('monthly', 'customers'):
            self.page = key
            self.changed.emit()
            self.refresh()

    @Slot(str)
    def setQuery(self, text):
        if self.page == 'monthly':
            self.search = text
        else:
            self.client_search = text
        self.changed.emit()
        self.refresh()

    @Slot(str)
    def setMonth(self, text):
        if text == self.monthText:
            return
        try:
            parsed = datetime.strptime(text, '%m/%Y')
            self.month = parsed.strftime('%Y-%m')
        except ValueError:
            self.notice.emit('Competência inválida', 'Informe uma competência no formato MM/AAAA.')
        self.changed.emit()
        self.refresh()

    @Slot(int)
    def moveMonth(self, steps):
        year, month = map(int, self.month.split('-'))
        year, index = divmod(year * 12 + month - 1 + steps, 12)
        if 1 <= year <= 9999:
            self.setMonth(f'{index + 1:02d}/{year:04d}')

    @Slot()
    def toggleColumns(self):
        self.compact_view = not self.compact_view
        self.settings.setValue('table/monthly_compact', self.compact_view)
        self.changed.emit()
        self.rows_changed.emit()

    @Slot()
    def refresh(self):
        try:
            if self.page == 'monthly':
                self.entries = {
                    key: services.listar_parcelas_competencia(self.month, key, db_path=self.path, busca=self.search)
                    for key in ENTITIES}
                summary = services.obter_resumo_unificado_competencia(self.month, db_path=self.path)
                self.totals = dict(gross=money(summary['total_bruto_unificado']),
                                   net=money(summary['total_liquido_unificado']),
                                   rate=summary['taxa_percentual'])
                for key, rows in self.entries.items():
                    self.totals[key] = f'{key} · {sum(bool(row["conferido"]) for row in rows)}/{len(rows)} conferidas'
                self.rows_changed.emit()
            else:
                self.clients = services.listar_clientes(busca=self.client_search, apenas_ativos=False, db_path=self.path)
                self.clients_changed.emit()
        except Exception as error:
            self.notice.emit('Falha ao consultar Convênios', str(error))

    @Slot(int, bool)
    def check(self, record, checked):
        try:
            services.atualizar_auditoria_parcela(record, checked, db_path=self.path)
        except Exception as error:
            self.notice.emit('Conferência não salva', str(error))
        self.refresh()

    @Slot(int, str)
    def remove(self, record, kind):
        try:
            if kind == 'sale':
                services.excluir_venda(record, db_path=self.path)
            elif kind == 'customer':
                services.desativar_cliente(record, db_path=self.path)
        except Exception as error:
            self.notice.emit('Operação não concluída', str(error))
        self.refresh()

    @Slot(int, str, str, str, bool, result='QVariantMap')
    def saveCustomer(self, customer_id, name, card, entity, active):
        try:
            saved = services.salvar_cliente(customer_id or None, name, card, entity, int(active), db_path=self.path)
            self.clients_changed.emit()
            self.refresh()
            return dict(id=saved)
        except Exception as error:
            return dict(error=str(error))

    @Slot(str, int, str, result='QVariantMap')
    def previewSale(self, value, count, start):
        try:
            comp = datetime.strptime(start, '%m/%Y').strftime('%Y-%m')
            rows = services.calcular_previa_parcelas(value, count, comp)
            return dict(rows=[dict(values=[f"{row['numero_parcela']}/{row['total_parcelas']}",
                                           row['vencimento_br'], row['valor_formatado']]) for row in rows])
        except Exception as error:
            return dict(error=str(error), rows=[])

    @Slot(int, str, int, str, str, result=str)
    def saveSale(self, customer, value, count, start, notes):
        try:
            if not customer:
                raise ValueError('Selecione um funcionário cadastrado.')
            comp = datetime.strptime(start, '%m/%Y').strftime('%Y-%m')
            services.registrar_venda(customer, value, count, comp, notes, db_path=self.path)
            self.refresh()
            return ''
        except Exception as error:
            return str(error)

    @Slot(result='QVariantMap')
    def closing(self):
        saved = services.obter_fechamento_unificado(self.month, db_path=self.path) or {}
        summary = services.obter_resumo_unificado_competencia(self.month, db_path=self.path)
        return dict(gross=money(summary['total_bruto_unificado']), net=money(summary['total_liquido_unificado']),
                    rate=summary['taxa_percentual'].removesuffix('%'),
                    received=str(saved.get('valor_recebido', '')).replace('.', ','),
                    notes=saved.get('observacao', ''))

    @Slot(str, result=str)
    def expectedForRate(self, rate_text):
        try:
            from decimal import ROUND_HALF_UP
            factor = services.normalizar_taxa_liquida(rate_text)
            gross = services.obter_resumo_unificado_competencia(self.month, db_path=self.path)['total_bruto_unificado']
            return money((gross * factor).quantize(CENT, rounding=ROUND_HALF_UP))
        except Exception:
            return '—'

    @Slot(str, str, result=str)
    def reconcile(self, value, rate_text=''):
        try:
            from decimal import ROUND_HALF_UP
            summary = services.obter_resumo_unificado_competencia(self.month, db_path=self.path)
            factor = services.normalizar_taxa_liquida(rate_text) if str(rate_text).strip() else summary['taxa_liquida']
            expected = (summary['total_bruto_unificado'] * factor).quantize(CENT, rounding=ROUND_HALF_UP)
            difference, status = database.reconcile_closing(database.parse_currency_br(value), expected)
            return f'{money(difference)} · {status}'
        except (ValueError, ArithmeticError):
            return 'Informe o recebido'

    @Slot(str, str, str, result=str)
    def saveClosing(self, received, notes, rate_text=''):
        try:
            save_closing_atomic(self.path, self.month, received, notes, rate=rate_text if str(rate_text).strip() else None)
            self.refresh()
            return ''
        except Exception as error:
            return str(error)

    @Slot(result='QVariantMap')
    def balance(self):
        value, records = read_balance(self.path)
        return dict(total=money(value), rows=[dict(values=list(row)) for row in records])


class QuickConveniosWindow(QMainWindow):
    def __init__(self, path, settings):
        super().__init__()
        self.surface = QuickSurface()
        self.model = ConveniosModel(path, settings, self)
        self._platform_layout = self
        self.presentation_changed = self.model.changed
        self.setCentralWidget(self.surface)
        for keys, callback in (
            ('F3', lambda: self.model.action.emit('sale')),
            ('Ctrl+N', lambda: self.model.action.emit('customer')),
            ('F5', self.model.refresh), ('Ctrl+F', self.model.focus_search.emit),
        ):
            QShortcut(QKeySequence(keys), self, activated=callback)

    def apply_quick_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        if self.surface.source().isEmpty():
            self.surface.load_scene('Convenios.qml', convenios=self.model)
        self.model.changed.emit()
        self.model.rows_changed.emit()

    def refresh_icons(self, dark=None):
        pass

    def capture_presentation(self):
        return dict(version=1, navigation=self.model.page, filters={'month': self.model.month + '-01',
                    'search': self.model.search[:512], 'client_search': self.model.client_search[:512]},
                    tables={}, splitters={}, scrolls={})

    def restore_presentation(self, state):
        filters = state.get('filters')
        if isinstance(filters, dict):
            for key in ('search', 'client_search'):
                if isinstance(filters.get(key), str):
                    setattr(self.model, key, filters[key][:512])
            if isinstance(filters.get('month'), str):
                try:
                    self.model.month = date.fromisoformat(filters['month']).strftime('%Y-%m')
                except ValueError:
                    pass
        self.model.navigate(state.get('navigation', 'monthly'))
