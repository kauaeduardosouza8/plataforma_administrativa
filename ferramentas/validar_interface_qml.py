"""Verifica os fluxos Qt Quick em cópias de trabalho."""

import os
import gc
from decimal import Decimal
from pathlib import Path
from shutil import copy2
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from contextlib import closing
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ['QML_DISABLE_DISK_CACHE'] = '1'

from PySide6.QtCore import QDate, QLocale, QPoint, QPointF, QTimer, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication
from plataforma_admin.paths import Paths
from plataforma_admin.quick_appearance import QuickAppearance
from plataforma_admin.quick_cmed_tools import QuickCmedTool
from plataforma_admin.quick_hub import QuickModuleHub
from plataforma_admin.quick_workspace import workspace_message
from plataforma_admin.shell import Shell
from plataforma_admin.style_catalog import STYLES
from plataforma_admin.theme import PlatformApplication, configure_fonts
from validar_hub_qml import find_item


class QuickInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = PlatformApplication([])
        configure_fonts(cls.app)
        cls.app.setStyle('Fusion')

    def setUp(self):
        test_root = ROOT / 'piloto_qml' / 'execucao'
        test_root.mkdir(exist_ok=True)
        directory = TemporaryDirectory(prefix='t', dir=test_root)
        self.addCleanup(directory.cleanup)
        self.paths = Paths(directory.name)
        for key in ('convenios', 'cmed', 'devolucoes', 'faturas', 'pbms', 'precificador', 'tarefas', 'uso_interno'):
            destination = self.paths.data / key
            destination.mkdir()
            source = ROOT / 'dados' / key / 'principal.db'
            with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as original:
                with closing(sqlite3.connect(destination / 'principal.db')) as snapshot:
                    original.backup(snapshot)
        for source in (ROOT / 'dados' / 'precificador').glob('*.json'):
            copy2(source, self.paths.data / 'precificador')
        for scope in (patch.object(Shell, 'feedback', side_effect=self.feedback), patch.object(Shell, 'refresh_hub')):
            scope.start()
            self.addCleanup(scope.stop)
        self.window = Shell(self.paths, restore=False, hub_factory=QuickModuleHub, quick_workspace=True)
        self.addCleanup(gc.collect)
        self.addCleanup(self.window.close)
        self.window.resize(1280, 660)
        self.window.show()
        QTest.qWait(100)

    @staticmethod
    def feedback(kind, title, message):
        if kind == 'critical':
            raise AssertionError(f'{title} · {message}')
        return True

    @staticmethod
    def point(surface, name):
        item = find_item(surface.rootObject(), name)
        return item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()

    def test_tab_order_and_close_reopen(self):
        window = self.window
        window.open_module('cmed')
        pbms = window.open_module('pbms').window
        QTest.qWait(60)
        QTest.mouseClick(pbms.surface, Qt.MouseButton.LeftButton,
                         pos=self.point(pbms.surface, 'quickDestination_catalog'))
        self.assertEqual(pbms.model.currentPage, 'catalog')
        chrome = window.quick_workspace
        QTest.qWait(80)
        self.assertEqual([tab['title'] for tab in chrome.model.tabs],
                         ['Início', 'Consulta CMED', 'PBMS'])
        chrome.model.moveTab(2, 1)
        QTest.qWait(50)
        self.assertEqual(window.read_json('modules', []), ['pbms', 'cmed'])
        QTest.mouseClick(chrome, Qt.MouseButton.LeftButton, pos=self.point(chrome, 'quickClose_1'))
        self.assertNotIn('pbms', window.visible_modules)
        window.reopen_tab()
        self.assertEqual(window.active_id, 'pbms')
        brand = find_item(chrome.rootObject(), 'quickBrandIcon')
        brand_source = brand.property('source')
        self.assertEqual(Path(brand_source.toLocalFile()), ROOT / 'plataforma_admin' / 'assets' / 'app_icon.svg')
        self.assertGreater(brand.property('implicitWidth'), 0)
        icon = window.windowIcon()
        self.assertFalse(icon.isNull())
        for key, profile in STYLES.items():
            chrome.model.chooseStyle(key)
            self.assertEqual(window.style_badge.text(), profile['name'])
            self.assertEqual(chrome.model.theme['style'], key)
            self.assertEqual(brand.property('source'), brand_source)
            self.assertEqual(window.windowIcon().cacheKey(), icon.cacheKey())
        self.assertFalse((self.paths.config / 'icones').exists())

    def test_cmed_search_result_history_and_reopen(self):
        handle = self.window.open_module('cmed')
        page, surface = handle.window.model, handle.window.surface
        with closing(sqlite3.connect(self.paths.db('cmed'))) as connection:
            code = connection.execute('SELECT ean1 FROM pmc_products WHERE length(ean1) = 13 LIMIT 1').fetchone()[0]
            before = connection.execute('SELECT MAX(id) FROM search_history').fetchone()[0] or 0
        QTest.qWait(50)
        page.setQuery(code)
        QTest.mouseClick(surface, Qt.MouseButton.LeftButton, pos=self.point(surface, 'cmedSubmit'))
        self.assertTrue(page.product['name'])
        self.assertTrue(page.product['pmc'].startswith('R$'))
        with patch.object(QApplication, 'clipboard') as clipboard:
            page.copySummary()
            self.assertIn(page.product['name'], clipboard.return_value.setText.call_args.args[0])
        with closing(sqlite3.connect(self.paths.db('cmed'))) as connection:
            after, recorded = connection.execute('SELECT id, barcode FROM search_history ORDER BY id DESC LIMIT 1').fetchone()
        self.assertGreater(after, before)
        self.assertEqual(recorded, code)
        page.setQuery('paracetamol')
        page.search()
        self.assertTrue(page.results)
        page.chooseResult(0)
        self.assertTrue(page.product['name'])
        self.window.close_tab(self.window.tabs.currentIndex())
        self.window.reopen_tab()
        self.assertIs(self.window.handles['cmed'], handle)
        self.assertEqual(page.queryText, '')
        self.assertFalse(page.product)
        self.assertTrue(page.history)

    def test_appearance_edits_are_validated_and_saved(self):
        dialog = QuickAppearance(self.window)
        dialog.show()
        QTest.qWait(40)
        model = dialog.model
        self.assertEqual([style['key'] for style in model.styles], list(STYLES))
        model.selectStyle('atelie')
        model.setScale(120)
        model.setColor('accent', '#12')
        model.save()
        self.assertTrue(dialog.isVisible())
        self.assertEqual(self.window.interface_style, 'aurora')
        self.assertIn('#RRGGBB', model.message)
        model.setColor('accent', '#865432')
        QTest.qWait(25)
        QTest.mouseClick(dialog.surface, Qt.MouseButton.LeftButton,
                         pos=self.point(dialog.surface, 'appearanceSave'))
        self.assertFalse(dialog.isVisible())
        self.assertEqual(self.window.interface_style, 'atelie')
        self.assertEqual(self.window.appearance['accent'], '#865432')
        self.assertEqual(self.window.settings.value('font_scale', type=int), 120)

    def test_workspace_status_and_confirmation(self):
        self.window.statusBar().showMessage('Status em ensaio')
        self.assertFalse(self.window.statusBar().isVisible())
        self.assertTrue(self.window.quick_status.isVisible())
        self.assertEqual(self.window.quick_status.model.message, 'Status em ensaio')
        def click(name):
            surface = QApplication.activeModalWidget().findChild(QQuickWidget)
            QTest.mouseClick(surface, Qt.MouseButton.LeftButton, pos=self.point(surface, name))
        QTimer.singleShot(50, lambda: click('workspaceMessageAccept'))
        self.assertTrue(workspace_message(self.window, 'Teste', 'Mensagem de ensaio', True))
        QTimer.singleShot(50, lambda: click('workspaceMessageCancel'))
        self.assertFalse(workspace_message(self.window, 'Teste', 'Mensagem de ensaio', True))

    def test_tables_keep_a_compact_header_and_align_the_rows(self):
        def items(root):
            yield root
            for child in root.childItems():
                yield from items(child)

        self.window.resize(860, 540)
        self.window.font_scale = 125
        self.window.apply_appearance()
        for key in ('convenios', 'devolucoes', 'faturas', 'pbms', 'precificador', 'uso_interno'):
            with self.subTest(module=key):
                module = self.window.open_module(key).window
                if key == 'faturas':
                    module.model.navigate('companies')
                if key == 'pbms':
                    module.model.navigate('catalog')
                if key == 'precificador':
                    module.model.navigate('ncm_rules')
                    module.model.selectCatalog(1)
                QTest.qWait(50)
                tables = [item for item in items(module.surface.rootObject())
                          if item.isVisible() and item.metaObject().className().startswith('CmedList')]
                self.assertTrue(tables)
                for table in tables:
                    header = find_item(table, 'tableHeader')
                    rows = find_item(table, 'tableRows')
                    self.assertLessEqual(header.height(), 36)
                    self.assertGreaterEqual(rows.height(), table.property('rowHeight') * 2)
                    heading = find_item(header, 'tableHeading_0')
                    cell = find_item(rows, 'tableCell_0')
                    if cell is not None:
                        self.assertEqual((heading.x(), heading.width()), (cell.x(), cell.width()))

    def test_cmed_tools_keep_settings_and_maintenance(self):
        window = self.window.open_module('cmed').window
        service, colors = window.model.service, window.model.colors
        settings = QuickCmedTool(window, service, colors, 'settings')
        settings.show()
        QTest.qWait(40)
        self.assertEqual(len(settings.model.data['states']), 27)
        settings.model.save('PR', 173)
        self.assertEqual(service.QSettings().value('uf'), 'PR')
        self.assertEqual(float(service.QSettings().value('icms')), 17.3)
        self.assertFalse(settings.isVisible())

        tables = QuickCmedTool(window, service, colors, 'tables')
        self.assertEqual(set(tables.model.data), {'PMC', 'PMVG'})
        tables.close()

        storage = QuickCmedTool(window, service, colors, 'storage')
        self.assertEqual(len(storage.model.data['categories']), 6)
        events = []
        storage.model.notify.connect(lambda title, message: events.append((title, message)))
        storage.model.maintain('cleanup')
        self.assertIn('arquivos', events[0][1])
        storage.close()

    def test_pbms_product_lookup_lists_and_filters_registered_products(self):
        window = self.window.open_module('pbms').window
        model = window.model
        first_code = model.conn.execute('SELECT COALESCE(MAX(code), 0) + 1 FROM products').fetchone()[0]
        description = 'Produto exclusivo do ensaio de busca QML'
        barcode = '8765432101234'
        with model.conn:
            model.conn.executemany('INSERT INTO products (code, description) VALUES (?, ?)',
                                   ((first_code + index, description) for index in range(105)))
            model.conn.execute('UPDATE products SET ean = ? WHERE code = ?', (barcode, first_code + 104))

        model.request_dialog.emit('new')
        QTest.qWait(100)
        root = window.surface.rootObject()
        lookup = root.findChild(QQuickItem, 'pbmsProductLookup')
        matches = root.findChild(QQuickItem, 'pbmsProductMatches')
        rows = find_item(matches, 'tableRows')
        popup = lookup.window()
        self.assertEqual(rows.property('count'), 100)
        self.assertEqual(find_item(matches, 'tableHeading_0').property('text'), 'Descrição')
        self.assertIsNone(find_item(matches, 'tableHeading_1'))

        more = root.findChild(QQuickItem, 'pbmsMoreProducts')
        self.assertTrue(more.isVisible())
        QTest.mouseClick(popup, Qt.MouseButton.LeftButton, pos=more.mapToScene(more.boundingRect().center()).toPoint())
        self.assertEqual(rows.property('count'), min(model.products.count(), 200))

        lookup.forceActiveFocus()
        for character in 'EXCLUSIVO DO ENSAIO DE BUSCA QML':
            QTest.keyClick(popup, Qt.Key(ord(character)))
        QTest.qWait(350)
        self.assertEqual(rows.property('count'), 100)
        QTest.mouseClick(popup, Qt.MouseButton.LeftButton, pos=more.mapToScene(more.boundingRect().center()).toPoint())
        self.assertEqual(rows.property('count'), 105)

        lookup.forceActiveFocus()
        QTest.keyClick(popup, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        for digit in barcode:
            QTest.keyClick(popup, Qt.Key(ord(digit)))
        QTest.keyClick(popup, Qt.Key.Key_Down)
        QTest.qWait(30)
        self.assertEqual(rows.property('count'), 1)
        self.assertEqual(matches.property('selectedRow'), 0)
        self.assertEqual(find_item(matches, 'tableCell_0').property('text'), description)
        self.assertFalse(more.isVisible())

        QTest.keyClick(popup, Qt.Key.Key_Return)
        QTest.keyClick(popup, Qt.Key.Key_2)
        QTest.keyClick(popup, Qt.Key.Key_Return)
        QTest.keyClick(popup, Qt.Key.Key_Return)
        item = model.conn.execute('SELECT quantity FROM pending_items WHERE product_code = ?',
                                  (first_code + 104,)).fetchone()
        self.assertEqual(item[0], 2)

    def test_pbms_queue_and_receipt_use_current_services(self):
        window = self.window.open_module('pbms').window
        model = window.model
        product = model.addProduct(dict(code='', ean='', description='Produto de ensaio QML',
                                        active='', manufacturer='', purchase=10, sale=20, registration=''))
        self.assertNotIn('error', product)
        self.assertTrue(model.addPending(product['code'], '2', '31/02/2026', ''))
        self.assertEqual(model.addPending(product['code'], '2', model.today(), ''), '')
        item = next(row for row in model.queueRows if row['description'] == 'Produto de ensaio QML')
        supplier = model.addSupplier('Fornecedor de ensaio QML', '', '')
        self.assertNotIn('error', supplier)
        self.assertEqual(model.receive(item['id'], supplier['id'], 'Conferido'), '')
        self.assertTrue(model.receive(item['id'], supplier['id'], 'Duplicado'))
        with closing(sqlite3.connect(self.paths.db('pbms'))) as connection:
            quantity, note = connection.execute(
                'SELECT quantity, notes FROM received_history WHERE pending_item_id=?', (item['id'],)).fetchone()
        self.assertEqual((quantity, note), (2, 'Conferido'))
        model.navigate('catalog')
        model.setCatalogTab(2)
        model.setQuery('Produto de ensaio QML')
        model.refresh()
        self.assertEqual(len(model.catalogRows), 1)

    def test_faturas_generate_docx_and_record_history(self):
        window = self.window.open_module('faturas').window
        model = window.model
        raw = dict(sacado='Convênio de ensaio QML', codigo_erp='908172', cnpj='', endereco='',
                   cidade_estado='', cep='', telefone='', ie='', periodo_dia_inicio=1,
                   periodo_dia_fim=31, vencimento_dia=10)
        output = self.paths.documents / 'faturas'
        self.assertEqual(model.saveCompany(0, raw), '')
        self.assertTrue(model.saveCompany(0, raw))
        self.assertEqual(list(output.iterdir()), [])
        company_id = next(row['id'] for row in model.companies if 'ENSAIO QML' in row['name'].upper())
        model.selectCompany(company_id)
        model.setIssue('15/11/2026')
        model.setField('value', '135,20')
        self.assertTrue(self.window.tabs.tabText(self.window.tabs.currentIndex()).startswith('• '))
        with patch.object(window, 'open_path') as open_path:
            self.assertEqual(model.generate(), '')
            open_path.assert_called_once_with(output / '2026-11')
        self.assertEqual(model.draft['value'], '')
        model.navigate('history')
        model.setQuery('ensaio qml')
        self.assertEqual(len(model.rows), 1)
        document = Path(model.rows[0]['file'])
        self.assertTrue(document.is_file())
        self.assertEqual(document.parent, output / '2026-11')

    def test_uso_interno_links_product_and_preserves_closed_list(self):
        window = self.window.open_module('uso_interno').window
        model = window.model
        original = model.summary['number']
        category = model.saveCategory(0, 'Categoria de ensaio QML', '', '#658A6F')
        product = model.saveProduct(0, '000078451', 'Produto de ensaio QML', category['id'])
        model.setDraft('barcode', product['barcode'])
        self.assertEqual(model.lookup()['description'], 'PRODUTO DE ENSAIO QML')
        model.setDraft('quantity', '0,5')
        self.assertEqual(model.addItem(), {})
        self.assertEqual(next(row for row in model.rows if row['values'][0] == product['barcode'])['values'][3], '0,5')
        model.confirm(model.summary['id'], 'close')
        self.assertEqual(model.summary['number'], original + 1)
        model.navigate('history')
        model.selectHistory(model.rows[0]['id'])
        self.assertTrue(any(row['values'][0] == product['barcode'] for row in model.details))

    def test_convenios_sale_audit_and_closing(self):
        window = self.window.open_module('convenios').window
        model = window.model
        customer = model.saveCustomer(0, 'Funcionário de ensaio QML', '9817532', 'ENTIDADE A', True)
        self.assertIn('id', customer)
        model.setMonth('11/2026')
        preview = model.previewSale('100,00', 2, model.monthText)
        self.assertEqual(len(preview['rows']), 2)
        self.assertEqual(model.saveSale(customer['id'], '100,00', 2, model.monthText, ''), '')
        row = next(r for r in model.installments['ENTIDADE A'] if 'ENSAIO QML' in r['values'][1].upper())
        model.check(row['id'], True)
        self.assertTrue(next(r for r in model.installments['ENTIDADE A'] if r['id'] == row['id'])['checked'])
        self.assertEqual(model.saveClosing('47,50', 'Fechamento em ensaio'), '')
        self.assertEqual(model.closing()['notes'], 'Fechamento em ensaio')
        self.assertTrue(model.balance()['rows'])

    def test_devolucoes_partial_credit_and_reversal(self):
        from plataforma_admin.legado.devolucoes.constants import STATUS_AGUARDANDO_CREDITO

        window = self.window.open_module('devolucoes').window
        model = window.model
        for destination in ('suppliers', 'reasons', 'credit_methods'):
            model.navigate(destination)
            self.assertTrue(model.rows)
        model.navigate('data_control')
        model.setControl(1, 'suppliers')
        self.assertTrue(model.control['headers'])
        model.setControl(2, 'suppliers')
        self.assertIn('backups', model.control)
        data = model.edit(0)
        data.update(origin_invoice='890001', return_invoice='890002', amount='100,00',
                    items=[model.prepareItem('Produto de ensaio QML', '2', 'UN', '100,00')])
        self.assertEqual(model.saveReturn(0, data), '')
        record = next(row['id'] for row in model.rows if 'Produto de ensaio QML' in row['values'][1])
        self.assertEqual(model.advance(record, model.today(), '', 0, '', ''), '')
        window.open_credit_queue()
        self.assertEqual(model.currentPage, STATUS_AGUARDANDO_CREDITO)
        method = model.options['credit_methods'][0]['id']
        self.assertEqual(model.advance(record, model.today(), '', method, '40,00', 'Crédito em ensaio'), '')
        details = model.details(record)
        self.assertEqual(details['remaining'], '60,00')
        self.assertEqual(model.reverseCredit(details['receipts'][0]['id'], 'Correção em ensaio'), '')
        self.assertEqual(model.details(record)['remaining'], '100,00')

    def test_tarefas_recurring_creation_completion_and_postponement(self):
        from datetime import date, timedelta

        window = self.window.open_module('tarefas').window
        model = window.model
        today = date.today()
        model.selectDate(today.isoformat())
        self.assertEqual(model.save(0, dict(title='Tarefa de ensaio QML', recurrence='daily',
                                            recurrence_count=3)), '')
        first = next(row for row in model.cards if row['title'] == 'Tarefa de ensaio QML')
        model.complete(first['id'], True)
        model.selectView(1)
        self.assertTrue(any(row['id'] == first['id'] for row in model.cards))
        tomorrow = today + timedelta(days=1)
        model.selectDate(tomorrow.isoformat())
        model.selectView(0)
        child = next(row for row in model.cards if row['title'] == 'Tarefa de ensaio QML')
        sunday = today + timedelta(days=(6 - today.weekday()) % 7 + 7)
        self.assertIn('DD/MM/AAAA', model.postpone(child['id'], '31/11/2026', ''))
        self.assertEqual(model.db.get_task_by_id(child['id']).task_date, child['task_date'])
        self.assertEqual(model.postpone(child['id'], sunday.strftime('%d/%m/%Y'), 'Ensaio'), '')
        self.assertEqual(model.db.get_task_by_id(child['id']).task_date,
                         (sunday + timedelta(days=1)).isoformat())
        model.toggleCalendar()
        QTest.qWait(30)
        QTest.mouseClick(window.surface, Qt.MouseButton.LeftButton,
                         pos=self.point(window.surface, 'taskWeekDay_0'))
        self.assertEqual(model.state['day'], model.currentWeek[0]['day'])

    def test_tarefas_navigation_keeps_calendar_markers_and_uses_day_cache(self):
        from datetime import date, timedelta

        window = self.window.open_module('tarefas').window
        model = window.model
        today = date.today()
        tomorrow = (today + timedelta(days=1)).isoformat()
        notifications = QSignalSpy(model.calendar_changed)
        with patch.object(model.db, 'get_all_task_dates', wraps=model.db.get_all_task_dates) as all_dates:
            with patch.object(model.db, 'get_tasks_by_date', wraps=model.db.get_tasks_by_date) as daily:
                model.selectDate(tomorrow)
                model.selectView(1)
                model.selectView(2)
                model.setFilter('reminder', 'pending')
                model.selectView(0)
                model.setFilter('search', 'ensaio')
                model.toggleCalendar()
                daily.assert_called_once_with(tomorrow)
            all_dates.assert_not_called()
        self.assertEqual(notifications.count(), 0)
        self.assertEqual(model.capture('Ensaio de marcadores'), '')
        self.assertGreater(model.calendarMarkers[tomorrow], 0)
        self.assertEqual(notifications.count(), 1)

    def test_tarefas_displays_dates_in_the_system_locale(self):
        previous = QLocale()
        QLocale.setDefault(QLocale('en_US'))
        self.addCleanup(QLocale.setDefault, previous)
        window = self.window.open_module('tarefas').window
        model = window.model
        locale = QLocale.system()
        model.selectDate('2026-11-16')
        caption = find_item(window.surface.rootObject(), 'tasksDateCaption')
        self.assertEqual(caption.property('text'), locale.toString(QDate(2026, 11, 16), 'dddd, dd/MM/yyyy'))
        model.toggleCalendar()
        monday = find_item(window.surface.rootObject(), 'taskWeekDay_0')
        self.assertEqual(monday.property('text').split('\n')[0],
                         locale.standaloneDayName(1, QLocale.FormatType.ShortFormat))

    def test_tarefas_drag_starts_only_on_handle_and_saves_on_drop(self):
        window = self.window.open_module('tarefas').window
        model, surface = window.model, window.surface
        day = '2099-01-05'
        model.selectDate(day)

        def add(title, description=''):
            return model.db.add_task(title, description, day, None, None)

        first = add('Visível curta')
        hidden = add('Fora do filtro')
        tall = add('Visível longa', '\n'.join(['Descrição de ensaio'] * 6))
        last = add('Visível final')
        done = add('Visível concluída')
        model.db.toggle_complete(done, True)
        model.db.update_task_order([first, hidden, tall, done, last])
        model.refresh()
        model.setFilter('search', 'Visível')
        QTest.qWait(50)

        def position(task_id, fraction):
            card = find_item(surface.rootObject(), f'taskCard_{task_id}')
            return card.mapToScene(QPointF(card.width() / 2, card.height() * fraction)).toPoint()

        def handle_position(task_id):
            card = find_item(surface.rootObject(), f'taskCard_{task_id}')
            handle = find_item(card, 'taskDragHandle')
            self.assertTrue(handle.isVisible())
            self.assertLess(handle.x() + handle.width(), card.width() / 2)
            return handle.mapToScene(QPointF(handle.width() / 2, handle.height() / 2)).toPoint()

        def order():
            return [task.id for task in model.db.get_tasks_by_date(day)]

        task_list = find_item(surface.rootObject(), 'taskList')
        destination = position(tall, 0.75)
        body = position(first, 0.5)
        origin = handle_position(first)
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=body)
        QTest.mouseMove(surface, origin)
        QTest.mouseMove(surface, destination)
        self.assertEqual(task_list.property('dragIndex'), -1)
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=destination)
        self.assertEqual(order(), [first, hidden, tall, done, last])

        QTest.mouseClick(surface, Qt.MouseButton.LeftButton, pos=origin)
        self.assertEqual(order(), [first, hidden, tall, done, last])
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=origin)
        QTest.mouseMove(surface, origin + QPoint(0, 18))
        QTest.mouseMove(surface, destination)
        self.assertEqual(task_list.property('insertionIndex'), 2)
        self.assertEqual(order(), [first, hidden, tall, done, last])
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=destination)
        QTest.qWait(50)
        self.assertEqual([card['id'] for card in model.cards], [tall, first, last])
        self.assertEqual(order(), [tall, hidden, first, done, last])

        origin = handle_position(last)
        destination = position(tall, 0.25)
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=origin)
        QTest.mouseMove(surface, origin - QPoint(0, 18))
        QTest.mouseMove(surface, destination)
        self.assertEqual(task_list.property('insertionIndex'), 0,
                         (origin, destination, task_list.height(), task_list.property('dragIndex')))
        outside = QPoint(0, destination.y())
        QTest.mouseMove(surface, outside)
        self.assertEqual(task_list.property('insertionIndex'), -1)
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=outside)
        self.assertEqual(order(), [tall, hidden, first, done, last])

        origin = handle_position(last)
        gap = position(first, 0) - QPoint(0, 3)
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=origin)
        QTest.mouseMove(surface, origin - QPoint(0, 18))
        QTest.mouseMove(surface, gap)
        self.assertEqual(task_list.property('insertionIndex'), 1)
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=gap)
        self.assertEqual(order(), [tall, hidden, last, done, first])

        initial_order = order()
        tail = [add(f'Visível {index}') for index in range(12)]
        model.db.update_task_order(initial_order + tail)
        model.refresh()
        QTest.qWait(50)
        origin = handle_position(tall)
        bottom = task_list.mapToScene(QPointF(task_list.width() / 2, task_list.height() - 3)).toPoint()
        QTest.mousePress(surface, Qt.MouseButton.LeftButton, pos=origin)
        QTest.mouseMove(surface, origin + QPoint(0, 18))
        QTest.mouseMove(surface, bottom)
        for _ in range(30):
            QTest.qWait(60)
            if task_list.property('insertionIndex') == len(model.cards):
                break
        self.assertEqual(task_list.property('insertionIndex'), len(model.cards))
        QTest.mouseRelease(surface, Qt.MouseButton.LeftButton, pos=bottom)
        QTest.qWait(50)
        self.assertEqual(model.cards[-1]['id'], tall)
        self.assertEqual(order()[-1], tall)
        self.assertLess(position(tall, 0.95).y(), bottom.y() + 3)

    def test_precificador_search_xml_and_export(self):
        window = self.window.open_module('precificador').window
        model, surface = window.model, window.surface
        self.assertIsNotNone(surface.rootObject(), [error.toString() for error in surface.errors()])
        QTest.qWait(50)
        self.assertEqual(model.currentPage, 'ncm_search')
        self.assertEqual([item['key'] for item in model.navigation[:3]], ['ncm_search', 'judicial', 'daily'])
        QTest.mouseClick(surface, Qt.MouseButton.LeftButton,
                         pos=self.point(surface, 'quickDestination_ncm_search'))
        self.assertEqual(model.currentPage, 'ncm_search')
        count = len(model.history.list_manual_searches(limit=10000))
        for margin_text, sale_price_text in (('', ''), ('15', '20,00')):
            result = model.searchNcm('33049990', '14,20', margin_text, sale_price_text, '')
            self.assertIn('Preencha somente', result['error'])
        result = model.searchNcm('33049990', '14,20', '15', '', '')
        if result.get('conflicts'):
            result = model.searchNcm('33049990', '14,20', '15', '', result['conflicts'][0]['id'])
        self.assertEqual(result, {})
        self.assertEqual(len(model.history.list_manual_searches(limit=10000)), count + 1)
        root = surface.rootObject()
        ncm = find_item(root, 'pricingNcm')
        preview = find_item(root, 'pricingTaxPreview')
        ncm.setProperty('text', '0000.00')
        self.assertFalse(preview.property('text'))
        ncm.setProperty('text', '0000.00.00')
        self.assertIn('ICMS', preview.property('text'))
        self.assertIn('PIS/Cofins', preview.property('text'))
        find_item(root, 'pricingCost').setProperty('text', '10,00')
        margin = find_item(root, 'pricingMargin')
        sale_price = find_item(root, 'pricingSalePrice')
        self.assertTrue(margin.isVisible())
        self.assertTrue(sale_price.isVisible())
        margin.setProperty('text', '0')
        QTest.qWait(40)
        QTest.mouseClick(surface, Qt.MouseButton.LeftButton, pos=self.point(surface, 'pricingSearch'))
        self.assertFalse(model.calculations['byPrice'])
        self.assertEqual(model.manual_result.target_margin_pct, Decimal('0'))
        margin.setProperty('text', '')
        sale_price.setProperty('text', '15,87')
        QTest.qWait(40)
        QTest.mouseClick(surface, Qt.MouseButton.LeftButton, pos=self.point(surface, 'pricingSearch'))
        self.assertTrue(model.calculations['byPrice'])
        self.assertEqual(model.manual_result.suggested_price, Decimal('15.87'))
        simulation = model.history.list_manual_searches(limit=1)[0]
        self.assertIsNone(simulation.target_margin_pct)
        self.assertEqual(simulation.actual_margin_pct, model.manual_result.actual_margin_pct)
        destination = self.paths.documents / 'margem_qml.xlsx'
        self.assertIn('Planilha salva', model.exportManual(destination.as_uri()))
        from openpyxl import load_workbook
        book = load_workbook(destination, read_only=True, data_only=True)
        sheet = book['Precificação']
        self.assertEqual(sheet['M5'].value, 'Preço de venda')
        self.assertIsNone(sheet['L6'].value)
        self.assertEqual(sheet['M6'].value, 15.87)
        self.assertAlmostEqual(sheet['N6'].value, float(simulation.actual_margin_pct / 100))
        book.close()
        QTest.mouseClick(surface, Qt.MouseButton.LeftButton, pos=self.point(surface, 'pricingNewSearch'))
        self.assertFalse(margin.property('text'))
        self.assertFalse(sale_price.property('text'))
        self.assertFalse(model.calculations['manual'])
        model.navigate('judicial')
        self.assertEqual(model.judicial('100,00'), '')
        self.assertEqual(len(model.calculations['judicial']), 3)
        model.navigate('ncm_rules')
        self.assertEqual(model.saveConfig('group', '', dict(id='ensaio_qml', name='Grupo de ensaio',
                         target_margin_pct='20', reference_markup_pct='35')), '')
        self.assertEqual(model.edit('group', 'ensaio_qml')['target_margin_pct'], 20.0)
        self.assertEqual(model.removeConfig('group', 'ensaio_qml'), '')
        model.navigate('fiscal_profiles')
        self.assertEqual(model.saveConfig('profile', '', dict(id='ensaio_qml', name='Perfil de ensaio',
                         color='#658A6F', icms_pct='11', pis_cofins_pct='0', ampara_pct='0')), '')
        self.assertEqual(model.edit('profile', 'ensaio_qml')['icms_pct'], 11.0)
        self.assertEqual(model.removeConfig('profile', 'ensaio_qml'), '')
        model.navigate('settings')
        model.setParameter('default_margin_pct', '99')
        self.assertIn('impossíveis', model.saveParameters())
        model.setParameter('default_margin_pct', '15')
        self.assertEqual(model.saveParameters(), '')
        model.navigate('daily')
        model.selectDate('2099-01-05')
        fixture = ROOT / 'ferramentas' / 'testes_precificador' / 'fixtures' / 'nfe_teste.xml'
        self.assertEqual(model.previewXml([fixture.as_uri()])['count'], 1)
        self.assertIn('1 XML(s)', model.importXml())
        self.assertEqual(len(model.daily['documents']), 1)
        self.assertTrue(model.daily['items'])
        self.assertIn('XML já vinculado', model.previewXml([fixture.as_uri()])['error'])
        destination = self.paths.documents / 'listagem_qml.xlsx'
        self.assertIn('Relatório salvo', model.dailyAction('export', 0, destination.as_uri()))
        self.assertTrue(destination.is_file())

if __name__ == '__main__':
    unittest.main(verbosity=2)
