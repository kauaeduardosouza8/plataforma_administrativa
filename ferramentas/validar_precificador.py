"""Fluxos integrados e regras do Precificador em uma cópia isolada."""
from contextlib import closing
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
TRIAL = ROOT / 'ensaios' / ('precificador_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
shutil.copytree(ROOT / 'dados', TRIAL / 'dados')
(TRIAL / 'temporarios').mkdir()
os.environ['TEMP'] = os.environ['TMP'] = str(TRIAL / 'temporarios')
tempfile.tempdir = str(TRIAL / 'temporarios')

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QAction
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QMessageBox
from plataforma_admin.paths import Paths, MODULE_IDS
from plataforma_admin.safety import install_guard
from plataforma_admin.storage import create_backup, inspect_database
from plataforma_admin.theme import PlatformApplication, configure_fonts
from plataforma_admin.shell import Shell
from plataforma_admin.view_state import capture_module, restore_module
from plataforma_admin.legado.precificador import app as pricing


def hashes():
    folders = [p for p in (ROOT / 'dados', ROOT / 'preservado') if p.is_dir()]
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in folders for p in folder.rglob('*')
            if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts
            and p.suffix in ('.db', '.sqlite3', '.json', '.py')}


before = hashes()
install_guard(ROOT)
app = PlatformApplication([])
configure_fonts(app)
app.setStyle('Fusion')
errors = []
QMessageBox.critical = lambda p, title, message, *a, **k: errors.append((title, message))
QMessageBox.warning = lambda *a, **k: QMessageBox.StandardButton.Ok
QMessageBox.information = lambda *a, **k: QMessageBox.StandardButton.Ok
QMessageBox.question = lambda *a, **k: QMessageBox.StandardButton.Yes
paths = Paths(TRIAL)
window = Shell(paths, restore=False)
window.show()
handle = window.open_module('precificador')
assert handle, errors
page = handle.window


class IntegrationTests(unittest.TestCase):
    def test_01_hub_storage_navigation_and_theme(self):
        self.assertIn('precificador', window.cards)
        self.assertIn('XMLs', window.counters['precificador'].text())
        self.assertEqual(page.repository.base_dir, paths.module_dir('precificador'))
        self.assertEqual(page.history_repository.database_path, paths.db('precificador'))
        self.assertTrue(page.tabs.tabBar().isHidden())
        self.assertEqual(list(page._platform_layout.destinations)[:3], ['ncm_search', 'judicial', 'daily'])
        for key, entry in page._platform_layout.destinations.items():
            page._platform_layout.navigate(key)
            self.assertEqual(page.tabs.currentWidget().property('pageKey'), key)
            self.assertEqual(page._platform_layout.section.text(), entry.title)
        page._platform_layout.navigate('settings')
        self.assertFalse(page.theme_combo.isVisible())
        self.assertFalse(page.font_size_spin.isVisible())
        self.assertFalse(any(label.isVisible() and label.text() == 'Cor de destaque'
                             for label in page.settings_page.findChildren(QLabel)))
        for dark in (True, False):
            window.dark = dark
            window.apply_appearance()
            self.assertEqual(page.theme_name, 'dark' if dark else 'light')
            self.assertTrue(app.styleSheet().startswith('/* plataforma */'))

    def test_02_manual_search_persists_only_in_copy(self):
        page._platform_layout.navigate('ncm_search')
        with closing(sqlite3.connect(paths.db('precificador'))) as conn:
            previous = conn.execute('SELECT count(*) FROM manual_pricing_searches').fetchone()[0]
        page.manual_ncm.setText('00000000')
        self.assertIn('ICMS', page.manual_tax.text())
        page.manual_cost.setValue(100)
        page.run_manual_search()
        self.assertFalse(page.results)
        self.assertTrue(page.manual_margin.isVisible())
        self.assertTrue(page.manual_sale_price.isVisible())
        page.manual_margin.setText('15')
        page.run_manual_search()
        self.assertEqual(len(page.results), 1)
        self.assertEqual(page.results[0].target_margin_pct, Decimal('15'))
        self.assertGreater(page.results[0].suggested_price, Decimal('100'))
        with closing(sqlite3.connect(paths.db('precificador'))) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM manual_pricing_searches').fetchone()[0], previous + 1)
        window.close_tab(window.tabs.currentIndex())
        window.reopen_tab()
        self.assertIs(window.handles['precificador'], handle)
        self.assertEqual(page.manual_cost.value(), 100)
        page.manual_sale_price.setText('99,87')
        page.run_manual_search()
        self.assertEqual(page.results[0].target_margin_pct, Decimal('15'))
        page.manual_margin.clear()
        page.run_manual_search()
        simulation = page.history_repository.list_manual_searches(limit=1)[0]
        self.assertIsNone(simulation.target_margin_pct)
        self.assertEqual(simulation.suggested_price, Decimal('99.87'))
        self.assertLess(simulation.actual_margin_pct, 0)
        self.assertEqual(page.pricing_table.horizontalHeaderItem(3).text(), 'Preço de venda')
        page.clear_manual_search()
        self.assertEqual(page.manual_margin.text(), '')
        self.assertEqual(page.manual_sale_price.text(), '')

    def test_03_judicial_and_xml_import_export(self):
        page._platform_layout.navigate('judicial')
        page.judicial_medicine_cost.setValue(100)
        page.calculate_judicial_medicine()
        self.assertEqual(page.judicial_price_labels[Decimal('10')].text(), 'R$ 123,46')
        page._platform_layout.navigate('daily')
        page.history_calendar.setSelectedDate(QDate(2035, 2, 20))
        fixture = ROOT / 'ferramentas/testes_precificador/fixtures/nfe_teste.xml'
        self.assertTrue(page.daily_notice.isVisible())
        with patch.object(pricing.QFileDialog, 'getOpenFileNames', return_value=([str(fixture)], '')):
            QTest.mouseClick(page.daily_notice.action, Qt.MouseButton.LeftButton)
        movement = page.history_movement
        self.assertIsNotNone(movement)
        self.assertEqual(movement.control_date, '2035-02-20')
        documents = page.history_repository.list_documents(movement.id)
        self.assertEqual(len(documents), 1)
        self.assertGreater(documents[0].skipped_medicine_count, 0)
        count = len(page.history_repository.list_items(movement.id))
        self.assertFalse(page.daily_notice.isVisible())
        table = page.history_items_table
        self.assertEqual([i for i in range(table.columnCount()) if not table.isColumnHidden(i)], [0, 4, 6])
        table.selectRow(0)
        selected = page._selected_history_item_ids()
        self.assertTrue(selected)
        self.assertTrue(page.history_details_button.isEnabled())
        product = page.history_repository.get_item(selected[0])
        self.assertTrue(page.item_context.isVisible())
        self.assertEqual(page.item_context.fields[0][1].text(), pricing.br_money(product.gross_unit_cost, 4))
        if product.suggested_price is not None:
            self.assertEqual(page.item_context.fields[2][1].text(), pricing.br_money(product.suggested_price))
        page.daily_columns.button.click()
        self.assertTrue(page.history_columns_button.isVisible())
        self.assertFalse(table.isColumnHidden(2))
        page.daily_columns.button.click()
        self.assertEqual(page._selected_history_item_ids(), selected)
        table.clearSelection()
        self.assertFalse(page.item_context.isVisible())
        with patch.object(pricing.QFileDialog, 'getOpenFileNames', return_value=([str(fixture)], '')):
            page.link_history_xmls()
        self.assertEqual(len(page.history_repository.list_items(movement.id)), count)
        # Exportação real por XlsxWriter empacotado, sob a barreira de escrita.
        destination = paths.documents / 'precificador/teste.xlsx'
        with patch.object(pricing.QFileDialog, 'getSaveFileName', return_value=(str(destination), '')):
            page.export_history_movement()
        self.assertTrue(destination.is_file())
        from openpyxl import load_workbook
        book = load_workbook(destination, read_only=True)
        self.assertTrue(book.sheetnames)
        book.close()

    def test_04_layout_shortcuts_and_view_state(self):
        for size in ((860, 540), (980, 640), (1440, 900)):
            window.resize(*size)
            for key in page._platform_layout.destinations:
                page._platform_layout.navigate(key)
                QTest.qWait(20)
                viewport = page._platform_layout.content.currentWidget()
                self.assertEqual(viewport.horizontalScrollBar().maximum(), 0, (size, key))
                self.assertEqual((window.width(), window.height()), size)
            page._platform_layout.navigate('daily')
            (ROOT / 'artifacts').mkdir(exist_ok=True)
            window.grab().save(str(ROOT / f'artifacts/precificador_{size[0]}.png'))
        page.history_calendar.setSelectedDate(QDate(2035, 2, 20))
        page._platform_layout.navigate('ncm_rules')
        page.ncm_management_tabs.setCurrentIndex(1)
        page.rules_search.setText('2106')
        state = capture_module('precificador', page)
        page.history_calendar.setSelectedDate(QDate(2035, 2, 21))
        page.rules_search.clear()
        page.ncm_management_tabs.setCurrentIndex(0)
        restore_module('precificador', page, state)
        self.assertEqual(page.history_calendar.selectedDate(), QDate(2035, 2, 20))
        self.assertEqual(page.rules_search.text(), '2106')
        self.assertEqual(page.ncm_management_tabs.currentIndex(), 1)
        self.assertEqual(page._platform_layout.current, 'ncm_rules')
        actions = [a for a in page.findChildren(QAction) if not a.shortcut().isEmpty()]
        window.tabs.setCurrentWidget(window.hub)
        self.assertTrue(all(not a.isEnabled() for a in actions))
        window.open_module('precificador')
        self.assertTrue(all(a.isEnabled() for a in actions))

    def test_05_backup_rules_integrity_and_preservation(self):
        backup = create_backup(paths, 'teste_precificador')
        manifest = json.loads((backup / 'manifesto.json').read_text(encoding='utf-8'))
        self.assertEqual(set(manifest['databases']), set(MODULE_IDS))
        self.assertEqual(len(manifest['files']), 5)
        for name in manifest['files']:
            self.assertEqual((backup / name).read_bytes(), (paths.data / name).read_bytes())
        self.assertEqual(inspect_database(paths.db('precificador'))['integrity'], 'ok')
        self.assertEqual(hashes(), before)
        self.assertFalse(errors, errors)


if __name__ == '__main__':
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(IntegrationTests),
        unittest.defaultTestLoader.discover(str(ROOT / 'ferramentas/testes_precificador'))])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    window.shutdown()
    window.hide()
    report = {'tests': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'ui_errors': errors, 'trial': str(TRIAL), 'originals_unchanged': hashes() == before}
    (TRIAL / 'resultado.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Ensaio:', TRIAL)
    raise SystemExit(0 if result.wasSuccessful() and not errors else 1)
