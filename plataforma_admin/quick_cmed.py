"""Apresentação Qt Quick da consulta e do histórico da CMED."""

from decimal import Decimal
import logging

from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow

from .quick_hub import QuickSurface, icon_source, presentation_theme


LOG = logging.getLogger(__name__)


class CmedModel(QObject):
    theme_changed = Signal()
    query_changed = Signal()
    state_changed = Signal()
    history_changed = Signal()
    focus_query = Signal()
    focus_results = Signal()

    def __init__(self, service, window):
        super().__init__(window)
        self.service = service
        self.window = window
        self.colors = {}
        self.query = ''
        self.message = service.SEARCH_PROMPT
        self.matches = []
        self.match_rows = []
        self.history_rows = service.recent_searches()
        self.details = {}
        self.last = None

    @Property('QVariantMap', notify=theme_changed)
    def theme(self):
        return self.colors

    @Property(str, notify=query_changed)
    def queryText(self):
        return self.query

    @Property(str, notify=state_changed)
    def statusText(self):
        return self.message

    @Property('QVariantList', notify=state_changed)
    def results(self):
        return self.match_rows

    @Property('QVariantList', notify=history_changed)
    def history(self):
        return [{'values': list(values)} for _, values in self.history_rows]

    @Property('QVariantMap', notify=state_changed)
    def product(self):
        return self.details

    @Property('QVariantList', notify=theme_changed)
    def actions(self):
        return [dict(key=key, title=title, hint=hint, icon=icon_source(icon, self.colors['nav_text']))
                for key, title, hint, icon in (
                    ('tables', 'Gerenciar tabelas', 'Gerenciar tabelas PMC e PMVG', 'database'),
                    ('storage', 'Armazenamento e limpeza', 'Armazenamento e limpeza da CMED', 'box'),
                    ('settings', 'Configurações', 'Configurar UF e ICMS da consulta', 'settings'))]

    @Slot(str, str, result=str)
    def icon(self, name, color):
        return icon_source(name, color)

    @Slot(str)
    def setQuery(self, text):
        if self.query != text:
            self.query = text
            self.query_changed.emit()

    @Slot()
    def search(self):
        term = self.query.strip()
        self.message = self.service.SEARCH_PROMPT
        self.matches = []
        self.match_rows = []
        self.details = {}
        try:
            if term.isdigit():
                code, pmc, pmvg, self.message = self.service.lookup_code(term)
                if not self.message:
                    self.show_product(pmc, pmvg, code)
            elif term:
                self.matches = self.service.search_products_by_name(term)
                for match in self.matches:
                    row = match['PMC'] or match['PMVG']
                    self.match_rows.append({'values': [
                        row[name] or '—' for name in ('product_name', 'substance', 'presentation',
                                                      'laboratory', 'ms_registration')]})
                if self.matches:
                    suffix = ' (primeiros 50)' if len(self.matches) == 50 else ''
                    self.message = f'{len(self.matches)} produto(s) encontrado(s){suffix}. Selecione e pressione Enter.'
                else:
                    self.message = f'Nenhum produto localizado com "{term}".'
        except Exception as error:
            LOG.exception('Falha na consulta CMED')
            self.message = str(error)
        self.state_changed.emit()
        if self.match_rows:
            self.focus_results.emit()

    @Slot(int)
    def chooseResult(self, index):
        if not 0 <= index < len(self.matches):
            return
        match = self.matches[index]
        pmc, pmvg = match['PMC'], match['PMVG']
        self.match_rows = []
        try:
            self.show_product(pmc, pmvg, self.service.match_barcode(pmc, pmvg))
        except Exception as error:
            LOG.exception('Falha ao abrir resultado CMED')
            self.message = str(error)
        self.state_changed.emit()

    def show_product(self, pmc, pmvg, code):
        settings = self.service.QSettings()
        uf = settings.value('uf', 'SP')
        rate = Decimal(str(settings.value('icms', 18)))
        row, first, second = self.service.product_details(pmc, pmvg, rate)
        self.details = dict(name=row['product_name'] or 'Produto', presentation=row['presentation'] or '—',
                            lab=row['laboratory'] or '—', registration=row['ms_registration'] or '—',
                            pmc=self.service.display_money(first[0], 'Não disponível'),
                            pmvg=self.service.display_money(second[0], 'Não disponível'),
                            pmcInfo=f'{uf} · {first[1]}', pmvgInfo=f'{uf} · {second[1]}')
        self.last = (row, first, second)
        self.message = 'Correspondência completa' if pmc and pmvg else 'Produto encontrado em apenas uma tabela'
        if code:
            self.service.record_search(code, row, first, second)
            self.history_rows = self.service.recent_searches()
            self.history_changed.emit()
        self.focus_query.emit()

    @Slot(int)
    def repeatSearch(self, index):
        if 0 <= index < len(self.history_rows):
            code = self.history_rows[index][0]
            if code:
                self.setQuery(code)
                self.search()

    @Slot(str, str)
    def copyField(self, caption, value):
        QApplication.clipboard().setText(value)
        self.message = f'{caption} copiado.'
        self.state_changed.emit()

    @Slot()
    def copySummary(self):
        if self.last:
            QApplication.clipboard().setText(self.service.summary_text(*self.last))
            self.message = 'Resumo copiado.'
            self.state_changed.emit()

    @Slot(str)
    def openTool(self, key):
        from .quick_cmed_tools import QuickCmedTool
        tool = QuickCmedTool(self.window, self.service, self.colors, key)
        try:
            tool.exec()
        finally:
            tool.deleteLater()

    def clear(self):
        self.setQuery('')
        self.message = self.service.SEARCH_PROMPT
        self.matches = []
        self.match_rows = []
        self.details = {}
        self.last = None
        self.state_changed.emit()


class QuickCmedWindow(QMainWindow):
    def __init__(self, service):
        super().__init__()
        self.surface = QuickSurface()
        self.model = CmedModel(service, self)
        self.presentation_changed = self.model.query_changed
        self._platform_layout = self
        self.setCentralWidget(self.surface)
        QShortcut(QKeySequence('Ctrl+L'), self, activated=self.model.focus_query.emit)
        QShortcut(QKeySequence('Ctrl+,'), self, activated=lambda: self.model.openTool('settings'))

    def apply_quick_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        if self.surface.source().isEmpty():
            self.surface.load_scene('Cmed.qml', cmed=self.model)
        self.model.theme_changed.emit()

    def refresh_icons(self, dark=None):
        # As imagens da cena seguem as cores publicadas em apply_quick_theme.
        pass

    def clear_search(self):
        self.model.clear()

    def capture_presentation(self):
        return dict(version=1, navigation='search', filters={'input': self.model.query[:512]},
                    tables={}, splitters={}, scrolls={})

    def restore_presentation(self, state):
        filters = state.get('filters')
        if isinstance(filters, dict) and isinstance(filters.get('input'), str):
            self.model.setQuery(filters['input'][:512])
