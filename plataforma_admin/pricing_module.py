"""Precificador incorporado: armazenamento explícito e aparência do HUB."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import QApplication, QTableWidget, QWidget

from .context_details import ContextDetails
from .interface_feedback import ViewNotice
from .modules import EmbeddedMixin, scoped_settings
from .legado.precificador import app as pricing
from .legado.precificador.repository import PricingRepository
from .legado.precificador.history_repository import PricingHistoryRepository
from .responsive import FlowLayout
from .table_presentation import CompactColumns


class PricingWindow(EmbeddedMixin, pricing.MainWindow):
    draft_changed = Signal()
    _parameter_names = ('irpj', 'irpj_additional', 'csll', 'card', 'delivery',
                        'other_variable', 'default_margin')

    def _settings_form_state(self):
        return (
            *(getattr(self, name).value() for name in self._parameter_names),
            self.default_profile.currentData(), self.price_endings.text(), self.allow_credit.isChecked(),
        )

    def bind_settings_draft(self):
        for name in self._parameter_names:
            getattr(self, name).valueChanged.connect(self.draft_changed)
        self.default_profile.currentIndexChanged.connect(self.draft_changed)
        self.price_endings.textChanged.connect(self.draft_changed)
        self.allow_credit.toggled.connect(self.draft_changed)

    def has_settings_draft(self):
        return self._settings_form_state() != self._saved_settings_form

    def load_settings_form(self):
        super().load_settings_form()
        self._saved_settings_form = self._settings_form_state()
        self.draft_changed.emit()

    def save_settings(self):
        previous = self.settings_model
        super().save_settings()
        if self.settings_model is not previous:
            self._saved_settings_form = self._settings_form_state()
            self.draft_changed.emit()

    def refresh_history_tables(self):
        super().refresh_history_tables()
        if hasattr(self, 'daily_notice'):
            self.update_daily_notice()
            self.update_item_context()

    def update_item_context(self):
        ids = self._selected_history_item_ids()
        item = self.history_repository.get_item(ids[0]) if ids else None
        if item is None:
            self.item_context.show_values()
            return
        rule = self._rule_for_item(
            pricing.ProductPricingInput(ncm=item.ncm, profile_id=item.profile_id),
            pricing.matching_rules(item.ncm, self.rules),
        )
        rule_text = f'{rule.pattern} · {rule.description}' if rule else 'Sem correspondência'
        self.item_context.show_values((
            pricing.br_money(item.gross_unit_cost, 4),
            rule_text,
            pricing.br_money(item.suggested_price) if item.suggested_price is not None else 'A calcular',
        ))

    def update_daily_notice(self):
        has_items = self.history_items_table.rowCount() > 0
        has_documents = self.history_documents_table.rowCount() > 0
        self.history_items_table.setVisible(has_items)
        self.daily_notice.setVisible(not has_items)
        for button in (self.history_details_button, self.history_recalculate_button,
                       self.history_resolve_button, self.history_export_button):
            button.setVisible(has_items)
        self.history_status_label.setVisible(has_items)
        self.history_documents_title.setVisible(has_documents)
        self.history_documents_table.setVisible(has_documents)
        self.history_remove_document_button.setVisible(has_documents)
        self.daily_columns.button.setVisible(has_items)
        self.history_columns_button.setVisible(has_items and not self.daily_columns.compact)
        if not has_items:
            if self.history_movement is None:
                self.daily_notice.set_message('Nenhuma listagem nesta data',
                                              'Importe os XMLs para iniciar o controle diário.')
            else:
                self.daily_notice.set_message('Nenhum produto nesta listagem',
                                              'Consulte os XMLs importados ou selecione outra data.')
        self.daily_notice.action.setVisible(
            not has_items and (self.history_movement is None or self.history_movement.status != 'finalized')
        )
        self.history_link_button.setVisible(has_items)

    def apply_theme(self, theme, persist=True):
        # O código legado usa este campo também para cores de alertas das tabelas.
        self.theme_name = 'dark' if QApplication.instance().theme_colors['mode_dark'] else 'light'

    def apply_platform_theme(self, colors):
        self.theme_name = 'dark' if colors['mode_dark'] else 'light'
        # Trocar de aparência não deve reconstruir linhas nem perder editores,
        # seleção, posição da tabela ou alterações ainda não confirmadas.
        warning = QColor('#6B5318' if self.theme_name == 'dark' else '#FFF2CC')
        for table in self.findChildren(QTableWidget):
            blocked = table.blockSignals(True)
            try:
                for row in range(table.rowCount()):
                    for column in range(table.columnCount()):
                        item = table.item(row, column)
                        if item and item.background().style() != Qt.BrushStyle.NoBrush and item.background().color().name() in ('#6b5318', '#fff2cc'):
                            item.setBackground(warning)
                            item.setForeground(self._contrast_text(warning))
            finally:
                table.blockSignals(blocked)
            table.viewport().update()
        self.history_calendar.updateCells()

    def toggle_fullscreen(self):
        self._toggle_fullscreen()

    def leave_fullscreen(self):
        host = self.window()
        if host.isFullScreen():
            host.showNormal()


def create_pricing_window(paths):
    directory = paths.module_dir('precificador')
    output = paths.documents / 'precificador'
    (output / 'Saidas').mkdir(parents=True, exist_ok=True)
    # APP_DIR só é usado em execução para sugerir destinos de exportação.
    # O ícone foi resolvido no import e permanece dentro do pacote integrado.
    pricing.APP_DIR = output
    repository = PricingRepository(data_dir=directory)
    history = PricingHistoryRepository(database_path=paths.db('precificador'))
    window = PricingWindow(repository, scoped_settings(paths, 'precificador')(), history)
    window.bind_settings_draft()
    table = window.history_items_table
    window.daily_columns = CompactColumns(table, window.app_settings, 'history/compact',
                                          (0, 4, 6), (0,), (window.history_columns_button,))
    window.history_actions_layout.addWidget(window.daily_columns.button)
    window.daily_notice = ViewNotice(action_label='Importar XMLs', action=window.history_link_button.click)
    details_layout = window.history_actions_layout.parent()
    details_layout.insertWidget(details_layout.indexOf(table), window.daily_notice, 1, Qt.AlignTop)
    window.item_context = ContextDetails(
        details_layout, table, 'Produto selecionado',
        ('Custo bruto unitário', 'Regra NCM atual', 'Preço sugerido'),
    )
    table.itemSelectionChanged.connect(window.update_item_context)
    window.update_daily_notice()
    window.update_item_context()
    card = window.judicial_medicine_cost.parentWidget()
    old = card.layout()
    holder = QWidget(window)
    holder.hide()
    holder.setLayout(old)
    row = FlowLayout(card)
    row.setContentsMargins(14, 14, 14, 14)
    while old.count():
        item = old.takeAt(0)
        if item.widget():
            row.addWidget(item.widget())
    holder.deleteLater()
    for action in window.findChildren(QAction):
        if action.text() == 'Alternar tema':
            action.setShortcut('')
            action.setEnabled(False)
    return window
