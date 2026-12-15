"""Precificador em Qt Quick, com os repositórios e cálculos da plataforma."""

from dataclasses import replace
from datetime import date
from pathlib import Path
import re

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import QMainWindow

from .legado.precificador.app import br_money, br_percent, manual_pricing_input, manual_tax_summary
from .legado.precificador.excel_exporter import ExportRow, export_pricing_workbook
from .legado.precificador.history_exporter import HistoryExportError, export_history_report
from .legado.precificador.history_repository import PricingHistoryRepository, document_hash, document_key
from .legado.precificador.history_service import HistoryPricingService
from .legado.precificador.nfe_importer import is_medicine_ncm, parse_nfe_for_pricing
from .legado.precificador.pricing_engine import (
    JUDICIAL_MEDICINE_MARGINS, CompanySettings, NcmGroup, NcmRule, ProductPricingInput, TaxProfile,
    calculate_judicial_medicine_suggestions, calculate_price, decimal_value, global_variable_burden_pct,
    matching_rules, normalize_rule_pattern,
)
from .legado.precificador.repository import PricingRepository
from .legado.precificador.xlsxwriter.exceptions import FileCreateError
from .quick_hub import QuickSurface, icon_source, presentation_theme


DESTINATIONS = {
    'ncm_search': ('Pesquisa por NCM', 'search'),
    'judicial': ('Orçamento judicial', 'receipt'),
    'daily': ('Controle diário', 'calendar'),
    'ncm_rules': ('Regras e grupos NCM', 'list'),
    'fiscal_profiles': ('Perfis fiscais', 'people'),
    'settings': ('Parâmetros', 'settings'),
}
PARAMETERS = {
    'irpj_pct': 'IRPJ', 'default_margin_pct': 'Margem padrão',
    'irpj_additional_pct': 'Adicional de IRPJ (quando aplicável)', 'csll_pct': 'CSLL',
    'card_pct': 'Taxa de cartão', 'other_variable_pct': 'Outras despesas variáveis', 'delivery_pct': 'Entrega',
}
CONFIG_TYPES = {'group': NcmGroup, 'rule': NcmRule, 'profile': TaxProfile}


def row(record_id, *values, **extra):
    return dict(id=record_id, values=[str(value) for value in values], **extra)


def price(value, places=2):
    return '' if value is None else br_money(value, places)


def local_path(value):
    url = QUrl(value)
    return Path(url.toLocalFile() if url.isLocalFile() else value)


class PricingModel(QObject):
    changed = Signal()
    daily_changed = Signal()
    catalog_changed = Signal()
    calculation_changed = Signal()
    draft_changed = Signal()
    action = Signal(str)

    def __init__(self, paths, preferences, parent):
        super().__init__(parent)
        self.output = paths.documents / 'precificador' / 'Saidas'
        self.output.mkdir(parents=True, exist_ok=True)
        self.repo = PricingRepository(data_dir=paths.module_dir('precificador'))
        self.history = PricingHistoryRepository(database_path=paths.db('precificador'))
        self.preferences = preferences
        self.colors = {}
        self.page = 'ncm_search'
        self.day = date.today().isoformat()
        self.movement = None
        self.documents, self.items, self.prepared = [], [], []
        self.calendar_entries = {}
        self.manual_item = self.manual_result = None
        self.manual_row = []
        self.manual_invalid = False
        self.judicial_rows = []
        self.query = ''
        self.catalog_tab = 0
        self.density = preferences.value('density', 'compact', str)
        self.sidebar = not preferences.value('history/calendar_collapsed', False, bool)
        self.columns = preferences.value('quick/daily_columns', [index in (0, 4, 6) for index in range(8)])
        if not isinstance(self.columns, list) or len(self.columns) != 8:
            self.columns = [True] * 8
        self.columns = [str(value).lower() in ('true', '1') for value in self.columns]
        self.reload_catalog()
        self.draft = self.settings_form()
        self.refresh_daily()

    @Property('QVariantMap', notify=changed)
    def theme(self):
        return self.colors

    @Property('QVariantList', notify=changed)
    def navigation(self):
        return [
            dict(key=key, title=label, tooltip=label, active=key == self.page, bottom=key == 'settings',
                 icon=icon_source(icon, self.colors['nav_active_text' if key == self.page else 'nav_text']))
            for key, (label, icon) in DESTINATIONS.items()
        ]

    @Property(str, notify=changed)
    def currentPage(self):
        return self.page

    @Slot(str, str, result=str)
    def icon(self, name, color):
        return icon_source(name, color)

    @Property('QVariantMap', notify=daily_changed)
    def daily(self):
        return dict(date=self.day, markers=self.calendar_entries, sidebar=self.sidebar, columns=self.columns,
                    items=self.items, documents=self.documents,
                    finalized=bool(self.movement and self.movement.status == 'finalized'))

    @Property('QVariantMap', notify=calculation_changed)
    def calculations(self):
        return dict(manual=self.manual_row, judicial=self.judicial_rows,
                    byPrice=bool(self.manual_item and self.manual_item.sale_price is not None),
                    burden=br_percent(global_variable_burden_pct(self.settings)))

    @Property('QVariantMap', notify=catalog_changed)
    def catalog(self):
        groups = {item.id: item.name for item in self.groups}
        profiles = {item.id: item.name for item in self.profiles}
        data = {
            'group': [row(group.id, group.name, br_percent(group.target_margin_pct),
                          br_percent(group.reference_markup_pct), sum(rule.group_id == group.id for rule in self.rules),
                          group.description) for group in self.groups],
            'rule': [row(index, rule.pattern, rule.description, groups.get(rule.group_id, 'Sem categoria'),
                         profiles.get(rule.profile_id, ''), br_percent(rule.target_margin_pct),
                         ', '.join(rule.exclusions), rule.effective_from or '', rule.effective_to or '',
                         'Sim' if rule.review_required else 'Não', rule.source) for index, rule in enumerate(self.rules)],
            'profile': [row(profile.id, profile.name, profile.id, br_percent(profile.icms_pct),
                            br_percent(profile.pis_cofins_pct), br_percent(profile.ampara_pct),
                            profile.description, profile.color, badges={0: profile.color}) for profile in self.profiles],
        }
        query = self.query.casefold().strip()
        return dict(rows={key: [item for item in rows if any(query in cell.casefold() for cell in item['values'])]
                          for key, rows in data.items()},
                    groups=[dict(id='', name='Sem categoria')] + [dict(id=k, name=v) for k, v in groups.items()],
                    profiles=[dict(id=k, name=v) for k, v in profiles.items()], tab=self.catalog_tab, query=self.query)

    @Property('QVariantMap', notify=draft_changed)
    def parameters(self):
        return dict(values=self.draft, density=self.density)

    @Property('QVariantList', constant=True)
    def parameterFields(self):
        return [dict(key=key, name=label) for key, label in PARAMETERS.items()]

    def reload_catalog(self):
        self.settings = self.repo.load_settings()
        self.groups = self.repo.load_groups()
        self.rules = self.repo.load_rules()
        self.profiles = self.repo.load_profiles()
        self.catalog_changed.emit()

    def service(self):
        return HistoryPricingService(self.history, self.settings, self.profiles, self.rules)

    @Slot(str)
    def navigate(self, key):
        if key in DESTINATIONS and key != self.page:
            self.page = key
            self.setQuery('')
            self.changed.emit()

    @Slot(str)
    def selectDate(self, value):
        try:
            day = date.fromisoformat(value).isoformat()
        except ValueError:
            return
        self.day = day
        self.prepared = []
        self.refresh_daily()
        self.changed.emit()

    @Slot()
    def toggleSidebar(self):
        self.sidebar = not self.sidebar
        self.preferences.setValue('history/calendar_collapsed', not self.sidebar)
        self.daily_changed.emit()

    @Slot(int)
    def toggleColumn(self, index):
        if 0 <= index < len(self.columns) and (not self.columns[index] or sum(self.columns) > 1):
            self.columns[index] = not self.columns[index]
            self.preferences.setValue('quick/daily_columns', self.columns)
            self.daily_changed.emit()

    @Slot()
    def compactColumns(self):
        compact = [index in (0, 4, 6) for index in range(8)]
        self.columns = [True] * 8 if self.columns == compact else compact
        self.preferences.setValue('quick/daily_columns', self.columns)
        self.daily_changed.emit()

    def refresh_daily(self):
        self.movement = self.history.get_movement_by_date(self.day)
        self.calendar_entries = {
            entry['control_date']: 'alert' if entry['invalid_count'] or entry['conflict_count'] else 'saved'
            for entry in self.history.calendar_entries()
        }
        records = self.history.list_documents(self.movement.id) if self.movement else []
        documents = {record.id: record.source_name for record in records}
        self.documents = [row(record.id, record.source_name, record.imported_at.replace('T', ' '),
                              details=f'NF-e {record.invoice_number} · {record.emitter} · {record.issue_date}')
                          for record in records]
        records = self.history.list_items(self.movement.id) if self.movement else []
        self.items = []
        for item in records:
            issue = not item.calculation_valid or item.conflict_pending
            situation = ('Cálculo inválido' if not item.calculation_valid else
                         'Resolver conflito' if item.conflict_pending else 'Calculado')
            self.items.append(row(item.id, item.description, item.gtin or item.code, item.ncm,
                                  price(item.gross_unit_cost, 4), price(item.suggested_price),
                                  documents.get(item.document_id, ''), situation, item.warnings,
                                  badges={6: '#C94C4C' if issue else '#70AD47'}))
        self.daily_changed.emit()

    @Slot('QVariantList', result='QVariantMap')
    def previewXml(self, filenames):
        self.prepared = []
        if self.movement and self.movement.status == 'finalized':
            return dict(error='Esta data finalizada não pode receber novos XMLs.')
        preview, issues, seen = [], [], set()
        for filename in filenames:
            path = local_path(filename)
            try:
                digest = document_hash(path.read_bytes())
                invoice = parse_nfe_for_pricing(path)
                key = document_key(invoice.access_key, digest)
                duplicate = self.history.find_document(key)
                if key in seen or duplicate:
                    when = duplicate['control_date'] if duplicate else 'nesta seleção'
                    issues.append(f'{path.name} · XML já vinculado ou selecionado em {when}')
                    continue
                seen.add(key)
                self.prepared.append((path, invoice, digest, key))
                preview.append(f'{path.name} · emissão {invoice.issue_date or "não informada"} · {len(invoice.products)} produto(s)')
            except (OSError, ValueError) as error:
                issues.append(f'{path.name} · {error}')
        if not preview:
            return dict(error='\n'.join(issues) or 'Nenhum XML válido foi selecionado.')
        return dict(preview='\n'.join(preview + issues), count=len(preview))

    @Slot(result=str)
    def importXml(self):
        if not self.prepared:
            return ''
        prepared, self.prepared = self.prepared, []
        try:
            movement = self.history.get_movement_by_date(self.day) or self.history.save_movement(self.day)
        except ValueError as error:
            return str(error)
        linked, errors = 0, []
        for path, invoice, digest, key in prepared:
            try:
                self.history.add_document(
                    movement.id, document_key_value=key, access_key=invoice.access_key, file_hash=digest,
                    source_name=path.name, source_path=str(path), invoice_number=invoice.number, emitter=invoice.emitter,
                    emitter_tax_id=invoice.emitter_tax_id, issue_date=invoice.issue_date,
                    skipped_medicine_count=len(invoice.skipped_medicines), items=invoice.products,
                )
                linked += 1
            except ValueError as error:
                errors.append(f'{path.name} · {error}')
        if linked:
            try:
                result = self.service().recalculate_movement(movement.id)
                errors.insert(0, f'{result.valid_count} preço(s) calculado(s) · {result.conflict_count} conflito(s)')
            except ValueError as error:
                errors.append(str(error))
        self.refresh_daily()
        return '\n'.join([f'{linked} XML(s) vinculado(s) a esta data.', *errors])

    @Slot(str, int, str, result=str)
    def dailyAction(self, action, item_id, value):
        if self.movement is None:
            return 'Selecione uma data com listagem.'
        message = ''
        try:
            if action == 'remove':
                self.history.delete_document(item_id)
                message = 'Use “Atualizar cálculos” para recalcular os produtos restantes.'
            elif action == 'calculate':
                result = self.service().recalculate_movement(self.movement.id)
                message = (f'{result.valid_count} preço(s) calculado(s) · {result.conflict_count} conflito(s) · '
                           f'{result.invalid_count} cálculo(s) inválido(s)')
            elif action == 'resolve':
                self.service().resolve_conflict(item_id, value)
            elif action == 'export':
                path = local_path(value)
                if path.suffix.lower() != '.xlsx':
                    path = path.with_name(path.name + '.xlsx')
                export_history_report(path, self.movement, self.history.list_documents(self.movement.id),
                                      self.history.list_items(self.movement.id),
                                      {profile.id: profile.name for profile in self.profiles},
                                      self.history.events(self.movement.id))
                message = f'Relatório salvo em {path}'
        except (ValueError, OSError, HistoryExportError) as error:
            return str(error)
        self.refresh_daily()
        return message

    @Slot(result=str)
    def exportUrl(self):
        filename = 'precos_sugeridos.xlsx' if self.page == 'ncm_search' else f'listagem_precos_{self.day}.xlsx'
        return QUrl.fromLocalFile(str(self.output / filename)).toString()

    @Slot(str, result=str)
    def exportManual(self, filename):
        if not self.manual_result or self.manual_invalid:
            return 'Faça uma pesquisa antes de exportar.'
        try:
            path = local_path(filename)
            if path.suffix.lower() != '.xlsx':
                path = path.with_name(path.name + '.xlsx')
            export_pricing_workbook(path, [ExportRow(self.manual_item, self.manual_result)],
                                    self.settings, self.profiles, self.rules)
            return f'Planilha salva em {path}'
        except (OSError, FileCreateError) as error:
            return str(error)

    def profile_options(self, rules):
        profiles = {profile.id: profile.name for profile in self.profiles}
        return [dict(id=key, name=profiles.get(key, key)) for key in dict.fromkeys(rule.profile_id for rule in rules)]

    @staticmethod
    def top_rules(rules):
        return [rule for rule in rules if len(rule.pattern) == len(rules[0].pattern)] if rules else []

    def calculate_manual(self, item, rule):
        selected = item.profile_id or (rule.profile_id if rule else self.settings.default_profile_id)
        profile = next((profile for profile in self.profiles if profile.id == selected), self.profiles[0])
        result = calculate_price(item, profile, self.settings, rule)
        group = next((group.name for group in self.groups if rule and group.id == rule.group_id), 'Sem categoria')
        return result, group

    def display_manual(self, item, result, group):
        self.manual_item, self.manual_result = item, result
        self.manual_invalid = False
        self.manual_row = [row(item.ncm, item.ncm, price(result.gross_unit_cost, 4), br_percent(result.actual_margin_pct),
                               price(result.suggested_price), br_percent(result.markup_pct), group,
                               result.profile.name, br_percent(result.variable_burden_pct),
                               details='\n'.join(result.warnings))]
        self.calculation_changed.emit()

    def recalculate_manual(self):
        item = self.manual_item
        if item is None:
            return
        matches = self.top_rules(matching_rules(item.ncm, self.rules))
        profiles = self.profile_options(matches)
        try:
            if len(profiles) > 1 and not any(option['id'] == item.profile_id for option in profiles):
                raise ValueError('Resolva o conflito fiscal com uma nova pesquisa.')
            rule = next((rule for rule in matches if rule.profile_id == item.profile_id),
                        matches[0] if matches else None)
            candidate = item if rule and item.profile_id == rule.profile_id else replace(item, profile_id='')
            result, group = self.calculate_manual(candidate, rule)
        except (ValueError, ArithmeticError) as error:
            self.manual_invalid = True
            self.manual_row = [row(item.ncm, item.ncm, price(item.gross_unit_cost, 4), '', '', '', '', '',
                                   str(error), details=str(error))]
            self.calculation_changed.emit()
        else:
            self.display_manual(candidate, result, group)

    @Slot(int, result='QVariantMap')
    def details(self, item_id):
        item = self.history.get_item(item_id)
        if item is None:
            return {}
        matches = matching_rules(item.ncm, self.rules)
        rule = next((rule for rule in self.top_rules(matches) if rule.profile_id == item.profile_id),
                    matches[0] if matches else None)
        profile = next((profile.name for profile in self.profiles if profile.id == item.profile_id), '')
        return dict(title=item.description, code=item.gtin or item.code, ncm=item.ncm, cest=item.cest, cfop=item.cfop,
                    quantity=str(item.quantity), cost=price(item.gross_unit_cost, 4), credit=price(item.icms_credit_unit, 4),
                    suggested=price(item.suggested_price), profile=profile, warnings=item.warnings,
                    previousCost=price(item.previous_cost, 4), previousPrice=price(item.previous_price),
                    margin=br_percent(item.target_margin_pct) if item.target_margin_pct is not None else '',
                    rule=f'{rule.pattern} · {rule.description}' if rule else 'Sem correspondência',
                    conflicts=self.profile_options(self.top_rules(matches)) if item.conflict_pending else [])

    @Slot(str, str, result=str)
    def ncmTax(self, ncm, profile_id):
        return manual_tax_summary(ncm, self.rules, self.profiles, self.settings.default_profile_id, profile_id)

    @Slot(str, str, str, str, str, result='QVariantMap')
    def searchNcm(self, ncm, cost, margin, sale_price, profile_id):
        try:
            item = manual_pricing_input(ncm, cost, margin, sale_price)
            matches = self.top_rules(matching_rules(item.ncm, self.rules))
            options = self.profile_options(matches)
            if len(options) > 1 and not profile_id:
                return dict(conflicts=options)
            if profile_id and not any(option['id'] == profile_id for option in options):
                raise ValueError('Selecione um perfil aplicável ao conflito fiscal.')
            item.profile_id = profile_id
            rule = next((rule for rule in matches if rule.profile_id == profile_id),
                        matches[0] if matches else None)
            result, group = self.calculate_manual(item, rule)
            self.history.save_manual_search(
                description=item.description, ncm=item.ncm, gross_unit_cost=result.gross_unit_cost,
                icms_credit_unit=result.icms_credit_unit, group_name=group, profile_name=result.profile.name,
                target_margin_pct=result.target_margin_pct, custom_margin=item.target_margin_pct is not None,
                variable_burden_pct=result.variable_burden_pct, suggested_price=result.suggested_price,
                actual_margin_pct=result.actual_margin_pct, markup_pct=result.markup_pct,
                warnings=' | '.join(result.warnings),
            )
        except (ValueError, ArithmeticError) as error:
            return dict(error=str(error))
        self.display_manual(item, result, group)
        return {}

    @Slot()
    def clearSearch(self):
        self.manual_item = self.manual_result = None
        self.manual_row = []
        self.manual_invalid = False
        self.calculation_changed.emit()

    @Slot(str, result=str)
    def judicial(self, value):
        try:
            cost = decimal_value(value)
            if not cost.is_finite() or cost <= 0:
                raise ValueError('Informe um custo do medicamento com ST maior que zero.')
            suggestions = calculate_judicial_medicine_suggestions(cost, self.settings)
        except (ValueError, ArithmeticError) as error:
            return str(error)
        self.judicial_rows = [dict(margin=br_percent(item.margin_pct), price=price(item.suggested_price),
                                   profit=price(item.profit_amount), markup=br_percent(item.markup_pct))
                              for item in suggestions]
        self.calculation_changed.emit()
        return ''

    @Slot()
    def clearJudicial(self):
        self.judicial_rows = []
        self.calculation_changed.emit()

    @Slot(str)
    def setQuery(self, query):
        if self.query != query:
            self.query = query
            self.catalog_changed.emit()

    @Slot(int)
    def selectCatalog(self, index):
        self.catalog_tab = index
        self.catalog_changed.emit()
        self.changed.emit()

    def config_records(self, kind):
        return {'group': self.groups, 'rule': self.rules, 'profile': self.profiles}[kind]

    def config_index(self, kind, key):
        records = self.config_records(kind)
        if kind == 'rule':
            return int(key) if key and 0 <= int(key) < len(records) else None
        return next((index for index, record in enumerate(records) if record.id == key), None)

    @Slot(str, str, result='QVariantMap')
    def edit(self, kind, key):
        index = self.config_index(kind, key)
        data = self.config_records(kind)[index].to_dict() if index is not None else {}
        if kind == 'rule' and data:
            data['exclusions'] = ', '.join(data['exclusions'])
        return data

    @staticmethod
    def percentage(value, ceiling=100):
        number = decimal_value(value)
        if not number.is_finite() or not 0 <= number <= ceiling:
            raise ValueError(f'Informe um percentual entre 0 e {ceiling}.')
        return number

    def prepare_config(self, kind, data):
        if kind == 'rule':
            pattern = normalize_rule_pattern(data.get('pattern', ''))
            if not pattern or is_medicine_ncm(pattern):
                raise ValueError('Informe um NCM ou prefixo válido que não pertença a medicamentos.')
            if not data.get('description', '').strip():
                raise ValueError('Informe a descrição da regra.')
            start, end = [date.fromisoformat(data[key]) if data.get(key) else None
                          for key in ('effective_from', 'effective_to')]
            if start and end and end < start:
                raise ValueError('A vigência final não pode ser anterior à inicial.')
            if not any(profile.id == data.get('profile_id') for profile in self.profiles):
                raise ValueError('Selecione o perfil fiscal.')
            data.update(pattern=pattern, target_margin_pct=self.percentage(data.get('target_margin_pct')),
                        exclusions=[part.strip() for part in re.split('[;,]', data.get('exclusions', '')) if part.strip()],
                        source=data.get('source', '').strip() or 'Regra editada no aplicativo')
            return NcmRule.from_dict(data)
        identifier, name = data.get('id', '').strip(), data.get('name', '').strip()
        if kind == 'group':
            identifier = re.sub('[^a-z0-9_]+', '_', identifier.casefold()).strip('_')
        if not re.fullmatch('[a-z0-9_]+', identifier) or not name:
            raise ValueError('Informe nome e identificador com letras minúsculas, números ou sublinhado.')
        data.update(id=identifier, name=name)
        if kind == 'profile':
            color = QColor(data.get('color', ''))
            if not color.isValid():
                raise ValueError('Informe uma cor hexadecimal válida.')
            data['color'] = color.name().upper()
            for field in ('icms_pct', 'pis_cofins_pct', 'ampara_pct'):
                data[field] = self.percentage(data.get(field))
        else:
            data['target_margin_pct'] = self.percentage(data.get('target_margin_pct'))
            data['reference_markup_pct'] = self.percentage(data.get('reference_markup_pct'), 999)
        return CONFIG_TYPES[kind].from_dict(data)

    def save_catalog(self, kind, records):
        {'group': self.repo.save_groups, 'profile': self.repo.save_profiles, 'rule': self.repo.save_rules}[kind](records)
        self.reload_catalog()
        self.recalculate_manual()

    @Slot(str, str, 'QVariantMap', result=str)
    def saveConfig(self, kind, key, data):
        try:
            index = self.config_index(kind, key)
            if kind != 'rule' and index is not None:
                data['id'] = key
            candidate = self.prepare_config(kind, data)
            records = list(self.config_records(kind))
            if index is None:
                if kind != 'rule' and any(record.id == candidate.id for record in records):
                    raise ValueError('Esse identificador já existe.')
                records.append(candidate)
            else:
                records[index] = candidate
            self.save_catalog(kind, records)
            return ''
        except (ValueError, ArithmeticError, OSError) as error:
            return str(error)

    @Slot(str, str, result=str)
    def removeConfig(self, kind, key):
        try:
            records = list(self.config_records(kind))
            index = self.config_index(kind, key)
            if index is None:
                return 'Selecione um registro.'
            if kind == 'group' and any(rule.group_id == key for rule in self.rules):
                return 'Reclassifique os NCMs deste grupo antes de excluí-lo.'
            if kind == 'profile' and (self.settings.default_profile_id == key
                                      or any(rule.profile_id == key for rule in self.rules)
                                      or (self.manual_item and self.manual_item.profile_id == key)):
                return 'Troque primeiro as regras, o perfil padrão e os produtos que usam este perfil.'
            records.pop(index)
            self.save_catalog(kind, records)
            return ''
        except (ValueError, OSError) as error:
            return str(error)

    @Slot(str, result='QVariantList')
    def groupRules(self, key):
        profiles = {item.id: item.name for item in self.profiles}
        return [row(index, rule.pattern, rule.description, profiles.get(rule.profile_id, ''),
                    br_percent(rule.target_margin_pct), ', '.join(rule.exclusions))
                for index, rule in enumerate(self.rules) if rule.group_id == key]

    @Slot(result=str)
    def restoreRules(self):
        try:
            self.repo.reset_rules_from_spreadsheet_base()
            self.reload_catalog()
            self.recalculate_manual()
            return ''
        except OSError as error:
            return str(error)

    def settings_form(self):
        data = self.settings.to_dict()
        data['price_endings'] = '; '.join(str(value).replace('.', ',') for value in self.settings.price_endings)
        return data

    @Slot(str, 'QVariant')
    def setParameter(self, key, value):
        if key in self.draft and self.draft[key] != value:
            self.draft[key] = value
            self.draft_changed.emit()

    @Slot(str)
    def setDensity(self, value):
        if value in ('compact', 'comfortable'):
            self.density = value
            self.preferences.setValue('density', value)
            self.draft_changed.emit()

    @Slot(result=str)
    def saveParameters(self):
        try:
            values = dict(self.draft)
            values['price_endings'] = tuple(decimal_value(part) for part in
                                            re.split('[;/]', values['price_endings']) if part.strip())
            if not values['price_endings'] or any(not item.is_finite() or not 0 <= item < 1
                                                   for item in values['price_endings']):
                raise ValueError('Informe finais entre 0,00 e 0,99, separados por ponto e vírgula.')
            for key in PARAMETERS:
                values[key] = self.percentage(values[key])
            candidate = CompanySettings.from_dict(values)
            profiles = {profile.id: profile for profile in self.profiles}
            if candidate.default_profile_id not in profiles:
                raise ValueError('Selecione um perfil padrão.')
            global_burden = global_variable_burden_pct(candidate)
            checks = [('Orçamento judicial', global_burden + max(JUDICIAL_MEDICINE_MARGINS))]
            applied = [(candidate.default_profile_id, candidate.default_margin_pct, 'Perfil padrão')]
            applied.extend((rule.profile_id, rule.target_margin_pct, f'Regra {rule.pattern}') for rule in self.rules)
            for key, margin, label in applied:
                profile = profiles.get(key)
                if profile:
                    checks.append((label, global_burden + profile.icms_pct + profile.pis_cofins_pct +
                                   profile.ampara_pct + margin))
            impossible = [f'{label} · {br_percent(total)}' for label, total in checks if total >= 100]
            if impossible:
                raise ValueError('Os parâmetros produziriam cálculos impossíveis.\n' + '\n'.join(impossible[:8]))
            self.write_settings(candidate)
            return ''
        except (ValueError, ArithmeticError, OSError) as error:
            return str(error)

    def write_settings(self, settings):
        self.repo.save_settings(settings)
        self.settings = settings
        self.draft = self.settings_form()
        self.draft_changed.emit()
        self.recalculate_manual()
        self.calculation_changed.emit()

    @Slot(result=str)
    def resetParameters(self):
        try:
            self.write_settings(CompanySettings())
            return ''
        except OSError as error:
            return str(error)


class QuickPricingWindow(QMainWindow):
    def __init__(self, paths, preferences):
        super().__init__()
        self.surface = QuickSurface()
        self.model = PricingModel(paths, preferences, self)
        self._platform_layout = self
        self.presentation_changed = self.model.changed
        self.draft_changed = self.model.draft_changed
        self.setCentralWidget(self.surface)
        for keys, action in (('Ctrl+O', 'import'), ('Ctrl+E', 'export'), ('Delete', 'remove'),
                             ('Ctrl+F', 'search'), ('Ctrl+Shift+C', 'sidebar')):
            QShortcut(QKeySequence(keys), self, activated=lambda name=action: self.model.action.emit(name))
        QShortcut(QKeySequence('F11'), self, activated=self.toggle_fullscreen)

    def toggle_fullscreen(self):
        host = self.window()
        if host.isFullScreen():
            host.showNormal()
        else:
            host.showFullScreen()

    def apply_quick_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        if self.surface.source().isEmpty():
            self.surface.load_scene('Precificador.qml', pricing=self.model)
        self.model.changed.emit()

    def refresh_icons(self, dark=None):
        pass

    def draft_name(self):
        return 'Parâmetros do Precificador' if self.model.draft != self.model.settings_form() else ''

    def capture_presentation(self):
        return dict(version=1, navigation=self.model.page, filters={'history_date': self.model.day,
                    'ncm_management_tab': self.model.catalog_tab}, tables={}, splitters={}, scrolls={})

    def restore_presentation(self, state):
        filters = state.get('filters', {})
        if isinstance(filters.get('history_date'), str):
            self.model.selectDate(filters['history_date'])
        if filters.get('ncm_management_tab') in (0, 1):
            self.model.selectCatalog(filters['ncm_management_tab'])
        self.model.navigate(state.get('navigation', 'ncm_search'))
