"""Validacao integrada em copias descartaveis, nunca nos dados de trabalho."""
from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import traceback
import unittest
import gc
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
USE_QML = '--hub-qml' in sys.argv
if USE_QML:
    os.environ['QT_QUICK_BACKEND'] = 'software'
    os.environ['QML_DISABLE_DISK_CACHE'] = '1'

from PySide6.QtCore import QDate, QSettings, Qt, QThread
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox
from plataforma_admin.paths import MODULE_IDS, Paths
from plataforma_admin.safety import install_guard
from plataforma_admin.storage import create_backup, inspect_database
from plataforma_admin.theme import PlatformApplication, configure_fonts

TRIAL = ROOT / 'ensaios' / ('validacao_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
TRIAL.mkdir(parents=True)
shutil.copytree(ROOT / 'dados', TRIAL / 'dados')
paths = Paths(TRIAL)
install_guard(ROOT)
app = PlatformApplication([])
configure_fonts(app)
app.setStyle('Fusion')
app.setOrganizationName('PlataformaAdmin')
app.setApplicationName('TestePlataforma')
errors = []
def critical(parent, title, text, *args, **kwargs):
    errors.append({'title':title, 'text':text})
    print('ERRO UI:', title, text, flush=True)
    return QMessageBox.StandardButton.Ok
QMessageBox.critical = critical
QMessageBox.information = lambda *a, **k: QMessageBox.StandardButton.Ok
QMessageBox.warning = lambda *a, **k: QMessageBox.StandardButton.Ok
QMessageBox.question = lambda *a, **k: QMessageBox.StandardButton.Yes

from plataforma_admin.shell import Shell
if USE_QML:
    from plataforma_admin.quick_hub import QuickModuleHub
    window = Shell(paths, restore=False, hub_factory=QuickModuleHub)
else:
    window = Shell(paths, restore=False)
window.show()
QTest.qWait(150)


class ValidationWorker(QThread):
    def run(self):
        self.msleep(350)


class IntegratedTests(unittest.TestCase):
    def test_01_all_modules_open_and_use_independent_copies(self):
        order = tuple(reversed(MODULE_IDS)) if '--ordem-inversa' in sys.argv else MODULE_IDS
        for key in order:
            with self.subTest(module=key):
                print('Abrindo:',key,flush=True)
                handle = window.open_module(key)
                QTest.qWait(120)
                gc.collect()
                self.assertIsNotNone(handle, errors)
                self.assertIs(handle.window.parentWidget(), window.tabs.widget(window.tabs.indexOf(handle.window)).parentWidget())
                self.assertFalse(handle.window.isWindow())
                self.assertEqual(inspect_database(paths.db(key))['integrity'], 'ok')
        self.assertEqual(window.tabs.count(), len(MODULE_IDS) + 1)
        self.assertFalse(errors, errors)

    def test_02_cmed_clears_search_only_when_tab_closes(self):
        handle = window.open_module('cmed')
        page = handle.window
        initial_message = page.message.text()
        page.input.setText('pesquisa em andamento')
        product = dict(product_name='Produto de teste', substance='Substância', presentation='Caixa',
                       laboratory='Fabricante', ms_registration='123')
        with patch('plataforma_admin.legado.cmed.main.search_products_by_name',
                   return_value=[{'PMC': product, 'PMVG': None}]):
            page.do_search()
        window.tabs.setCurrentWidget(window.hub)
        window.tabs.setCurrentWidget(page)
        self.assertEqual(page.input.text(), 'pesquisa em andamento')
        self.assertTrue(page.name_results.isVisible())

        window.tabs.tabCloseRequested.emit(window.tabs.indexOf(page))
        self.assertEqual(window.read_json('views', {})['cmed']['filters']['input'], '')
        window.reopen_tab()
        self.assertIs(window.handles['cmed'], handle)
        self.assertEqual(page.input.text(), '')
        self.assertEqual(page.message.text(), initial_message)
        self.assertTrue(page.name_results.isHidden())
        self.assertEqual(page.name_results.rowCount(), 0)
        self.assertFalse(page.name_matches)
        window.open_module('cmed')
        self.assertEqual(window.tabs.count(), len(MODULE_IDS) + 1)

    def test_03_shortcuts_and_timers_follow_active_module(self):
        from PySide6.QtGui import QShortcut
        window.open_module('tarefas')
        tasks = window.handles['tarefas'].window
        self.assertTrue(tasks.clock_timer.isActive())
        self.assertTrue(tasks.external_sync_timer.isActive())
        window.open_module('cmed')
        self.assertFalse(tasks.clock_timer.isActive())
        self.assertFalse(tasks.external_sync_timer.isActive())
        self.assertTrue(all(not s.isEnabled() for s in tasks.findChildren(QShortcut)))
        window.open_module('tarefas')
        self.assertTrue(tasks.clock_timer.isActive())
        self.assertTrue(tasks.external_sync_timer.isActive())

    def test_04_cmed_real_query_records_only_local_history(self):
        from plataforma_admin.legado.cmed import main as cmed
        with closing(sqlite3.connect(paths.db('cmed'))) as conn:
            candidates = [r[0] for r in conn.execute("SELECT barcode FROM product_barcodes WHERE barcode NOT IN (SELECT barcode FROM search_history) GROUP BY barcode LIMIT 100")]
            before = conn.execute('SELECT count(*) FROM search_history').fetchone()[0]
        code = next(value for value in candidates if value.isdigit() and all(len(rows)<=1 for rows in cmed.search_product(value)[1].values()))
        handle = window.open_module('cmed')
        handle.window.input.setText(code)
        handle.window.do_search()
        with closing(sqlite3.connect(paths.db('cmed'))) as conn:
            after = conn.execute('SELECT count(*) FROM search_history').fetchone()[0]
        self.assertGreaterEqual(after, before)
        self.assertTrue(handle.window.result.isVisible())
        self.assertEqual(cmed.database_path(), paths.db('cmed'))
        page = handle.window
        for field, label in (('Produto', page.name), ('Apresentação', page.presentation),
                             ('Fabricante', page.lab), ('Registro MS', page.reg),
                             ('PMC', page.pmc), ('PMVG', page.pmvg)):
            page.copy_field_buttons[field].click()
            self.assertEqual(app.clipboard().text(), label.text())
        page.result.copy_summary_button.click()
        self.assertIn(f'Produto: {page.name.text()}', app.clipboard().text())
        self.assertIn(f'Apresentação: {page.presentation.text()}', app.clipboard().text())
        viewport = page._platform_layout.content.currentWidget()
        previous_size = window.size()
        for width, height in ((860, 540), (980, 640), (1280, 720), (1440, 900)):
            window.resize(width, height)
            QTest.qWait(60)
            self.assertEqual(viewport.horizontalScrollBar().maximum(), 0)
            for label in (page.name, page.presentation, page.lab, page.reg, page.pmc, page.pmvg):
                self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
        window.resize(previous_size)
        self.assertEqual(page.recent.item(0, 0).data(Qt.ItemDataRole.UserRole), code)
        window.activateWindow()
        page.input.setFocus()
        QTest.qWait(20)
        QTest.keyClick(page.input, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(window.tabs.indexOf(page), -1)
        window.open_module('cmed')
        self.assertEqual(page.input.text(), '')
        self.assertTrue(page.result.isHidden())
        self.assertIsNone(page.last)
        self.assertEqual(page.recent.item(0, 0).data(Qt.ItemDataRole.UserRole), code)

    def test_05_convenios_calculation_and_sale_on_trial(self):
        from plataforma_admin.legado.convenios import database, services
        values = database.split_installments(Decimal('100.00'), 3)
        self.assertEqual(sum(values), Decimal('100.00'))
        self.assertEqual(values[-1], Decimal('33.34'))
        schedule = database.calculate_installments_schedule('2026-12', 2)
        self.assertEqual(schedule[1][1], '2027-01-10')
        with closing(sqlite3.connect(paths.db('convenios'))) as conn:
            client = conn.execute('SELECT id FROM clientes WHERE ativo=1 LIMIT 1').fetchone()[0]
        result = services.registrar_venda(cliente_id=client, valor_total=Decimal('100.00'), num_parcelas=3, competencia_inicial='2026-12', db_path=paths.db('convenios'))
        self.assertIsNotNone(result)

    def test_06_original_database_and_file_writes_are_blocked(self):
        source = ROOT.parent / 'banco_externo_bloqueado.db'
        with self.assertRaises(PermissionError):
            sqlite3.connect(source)
        with self.assertRaises(PermissionError):
            source.open('ab')
        with self.assertRaises(PermissionError):
            sqlite3.connect(ROOT / 'preservado/bancos/convenios.db')
        # Encaminhar URI nao pode contornar a barreira.
        with self.assertRaises(PermissionError):
            sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)
        with closing(sqlite3.connect(':memory:')) as conn:
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute('ATTACH DATABASE ? AS origem', (str(source),))

    def test_07_faturas_template_generates_document_in_trial(self):
        from plataforma_admin.legado.faturas.document_service import InvoiceRequest, generate_invoice
        with closing(sqlite3.connect(paths.db('faturas'))) as conn:
            conn.row_factory = sqlite3.Row
            company = dict(conn.execute('SELECT * FROM empresas LIMIT 1').fetchone())
        request = InvoiceRequest(company=company, invoice_number='TESTE-V01', value=Decimal('123.45'), issue_date=date(2026,10,16), due_date=date(2026,11,10), period_start=date(2026,10,1), period_end=date(2026,10,15))
        invoice = window.open_module('faturas').window
        document = generate_invoice(invoice.paths.template, invoice.paths.output_dir, request)
        self.assertTrue(document.path.is_file())
        self.assertEqual(document.path.parent, TRIAL / 'documentos' / 'faturas' / '2026-10')
        invoice.show_page(1)
        invoice.invoice_value.setText('inválido')
        invoice.generate_button.click()
        self.assertTrue(invoice.invoice_value_error.isVisible())
        invoice.invoice_value.setText('123,45')
        self.assertFalse(invoice.invoice_value_error.isVisible())
        due = invoice.due_date.date()
        invoice.due_date.setDate(invoice.issue_date.date().addDays(-1))
        invoice.generate_button.click()
        self.assertTrue(invoice.invoice_due_error.isVisible())
        invoice.due_date.setDate(due)
        self.assertFalse(invoice.invoice_due_error.isVisible())
        self.assertEqual(invoice._platform_invoice.amount.text(), '123,45')
        with patch.object(invoice, 'open_path'):
            invoice.generate_button.click()
        self.assertIn('Fatura gerada e registrada', invoice.invoice_status.text())
        self.assertTrue(invoice.current_invoice_paths[-1].is_relative_to(TRIAL))

    def test_08_backup_validates_all_databases(self):
        folder = create_backup(paths, 'validacao')
        report = json.loads((folder / 'manifesto.json').read_text(encoding='utf-8'))
        self.assertEqual(set(report['databases']), set(MODULE_IDS))
        self.assertTrue(all(v['integrity']=='ok' and v['foreign_key_errors']==0 for v in report['databases'].values()))

    def test_09_session_and_global_theme_are_isolated(self):
        before = app.styleSheet()
        window.open_module('convenios')
        self.assertEqual(app.styleSheet(), before)
        window.toggle_theme()
        self.assertNotEqual(app.styleSheet(), before)
        window.toggle_theme()
        window.save_session()
        self.assertTrue((paths.config / 'plataforma.ini').is_file())

    def test_10_tasks_create_complete_and_preserve_reminders(self):
        db = window.handles['tarefas'].window.db
        with closing(sqlite3.connect(paths.db('tarefas'))) as conn:
            reminders = conn.execute('SELECT count(*) FROM external_events').fetchone()[0]
        task_id = db.add_task('TESTE INTEGRADO', 'Somente ensaio', '2026-10-16', None, None)
        db.toggle_complete(task_id, True)
        self.assertTrue(db.get_task_by_id(task_id).completed)
        with closing(sqlite3.connect(paths.db('tarefas'))) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM external_events').fetchone()[0], reminders)

    def test_11_uso_interno_add_item_and_close_list(self):
        db = window.handles['uso_interno'].window.db
        list_id = db.active_list()[0]
        before = len(db.items(list_id))
        db.add_item(list_id, '', 'ITEM DE ENSAIO DA PLATAFORMA', 2)
        self.assertEqual(len(db.items(list_id)), before + 1)
        db.close_active_list(list_id)
        self.assertNotEqual(db.active_list()[0], list_id)
        self.assertEqual(len(db.items(list_id)), before + 1)
        page = window.handles['uso_interno'].window
        page.refresh_active()
        self.assertEqual(page.active_badge.text(), str(db.active_list()[1]))
        self.assertEqual(page.stat_launches.value_label.text(), str(db.stats()[0]))
        self.assertEqual(page.stat_closed.value_label.text(), str(db.stats()[2]))
        self.assertIs(page.active_badge.parentWidget(), page._platform_overview.cards[0])

    def test_12_pbms_receive_keeps_quantity_and_rejects_duplicate(self):
        from plataforma_admin.legado.pbms.app.services import QueueService, ReceptionService
        pbms = window.open_module('pbms').window
        conn = pbms._conn
        code = conn.execute('SELECT code FROM products LIMIT 1').fetchone()[0]
        item = QueueService(conn).add_to_queue(code, quantity=3, sale_date='2026-10-01')
        page = pbms._dashboard
        page.refresh_pending_items()
        row = next(index for index, pending in enumerate(page._filtered_items) if pending.id == item.id)
        page.table.selectRow(row)
        self.assertTrue(page.btn_receive_selected.property('primary'))
        self.assertFalse(page.add_button.property('primary'))
        columns = page.table.compact_columns
        self.assertTrue(page.table.isColumnHidden(5))
        columns.button.click()
        self.assertFalse(page.table.isColumnHidden(5))
        self.assertEqual(page._get_selected_pending_item().id, item.id)
        columns.button.click()
        receiver = ReceptionService(conn)
        history = receiver.receive_item(item.id, received_at='2026-10-16T10:00:00')
        self.assertEqual(history.quantity, 3)
        with self.assertRaises(ValueError):
            receiver.receive_item(item.id)
        page.refresh_pending_items()
        self.assertFalse(page.btn_receive_selected.isEnabled())
        self.assertTrue(page.add_button.property('primary'))

    def test_13_devolucoes_partial_credit_and_reversal(self):
        from plataforma_admin.legado.devolucoes.constants import STATUS_AGUARDANDO_CREDITO
        from plataforma_admin.legado.devolucoes.database import ReturnFilters, ReturnInput, ReturnItemInput
        from plataforma_admin.legado.devolucoes.dialogs import DetailsDialog
        returns = window.open_module('devolucoes').window
        db = returns.database
        with db.connect() as conn:
            supplier = conn.execute('SELECT id,legal_name FROM suppliers LIMIT 1').fetchone()
            reason = conn.execute('SELECT id,name FROM return_reasons LIMIT 1').fetchone()
            method = conn.execute('SELECT id FROM credit_methods LIMIT 1').fetchone()[0]
        data = ReturnInput(product_description='ITEM DE ENSAIO', quantity='1', amount_cents=10000,
            amount_original='100,00', reason=reason['name'], supplier=supplier['legal_name'],
            supplier_id=supplier['id'], reason_id=reason['id'], registered_on='2026-10-16',
            items=(ReturnItemInput('ITEM DE ENSAIO', '1', 10000, '100,00'),))
        return_id = db.create_return(data)

        def assert_details_balance(open_details, expected):
            balances = []

            def inspect_dialog(dialog):
                self.assertEqual(dialog.return_id, return_id)
                grid = dialog.layout().itemAt(2).layout()
                for index in range(grid.count()):
                    label = grid.itemAt(index).widget()
                    if isinstance(label, QLabel) and label.text() == 'Saldo pendente':
                        row, column, _, _ = grid.getItemPosition(index)
                        balances.append(grid.itemAtPosition(row, column + 1).widget().text())
                return DetailsDialog.DialogCode.Accepted

            with patch.object(DetailsDialog, 'exec', new=inspect_dialog):
                open_details()
            self.assertEqual(balances, [expected])

        db.advance_status(return_id, event_date='2026-10-16')
        db.add_credit_receipt(return_id, received_on='2026-10-16', credit_method_id=method, amount_cents=4000)
        returns.return_filters = ReturnFilters(supplier_id=supplier['id'], registered_from='2026-10-16')
        returns._save_return_filters()
        returns._update_filter_button()
        returns.switch_status(STATUS_AGUARDANDO_CREDITO)
        row = next(index for index in range(returns.model.rowCount())
                   if returns.model.item(index, 0).data(Qt.ItemDataRole.UserRole) == return_id)
        returns.table.selectRow(row)
        self.assertTrue(returns.advance_button.text().startswith('Registrar recebimento'))
        self.assertTrue(returns.more_actions.isEnabled())
        self.assertTrue(returns.details_button.isEnabled())
        assert_details_balance(returns.details_button.click, 'R$ 60,00')
        chip = next(returns.filter_chip_layout.itemAt(index).widget()
                    for index in range(returns.filter_chip_layout.count())
                    if 'Fornecedor' in returns.filter_chip_layout.itemAt(index).widget().accessibleName())
        chip.click()
        self.assertIsNone(returns._read_return_filters().supplier_id)
        self.assertEqual(returns._read_return_filters().registered_from, '2026-10-16')
        self.assertEqual(returns.selected_return_id(), return_id)
        receipts = db.list_credit_receipts(return_id)
        self.assertEqual(len(receipts), 1)
        db.reverse_credit_receipt(receipts[0]['id'], 'Estorno de ensaio')
        self.assertEqual(db.list_credit_receipts(return_id, include_reversed=False), [])
        returns.refresh_table()
        selected = returns.table.selectionModel().selectedRows()[0]
        assert_details_balance(lambda: returns.table.doubleClicked.emit(selected), 'R$ 100,00')
        returns.clear_filters()
        returns.refresh_table()

    def test_14_all_local_databases_still_valid(self):
        for key in MODULE_IDS:
            with self.subTest(module=key):
                report = inspect_database(paths.db(key))
                self.assertEqual(report['integrity'], 'ok')
                self.assertEqual(report['foreign_key_errors'], 0)

    def test_15_unparented_import_worker_blocks_closing(self):
        worker = ValidationWorker()
        window.handles['cmed'].window._validation_worker = worker
        worker.start()
        QTest.qWait(20)
        self.assertTrue(window.busy())
        old_count = window.tabs.count()
        window.open_module('cmed')
        window.close_tab(window.tabs.currentIndex())
        self.assertEqual(window.tabs.count(), old_count)
        worker.wait()
        del window.handles['cmed'].window._validation_worker
        self.assertFalse(window.busy())

    def test_16_tab_lifecycle_stress_preserves_single_instances(self):
        original = {key:id(handle.window) for key,handle in window.handles.items()}
        for index in range(35):
            key = MODULE_IDS[index % len(MODULE_IDS)]
            window.open_module(key)
            window.close_tab(window.tabs.currentIndex())
            window.reopen_tab()
            QTest.qWait(5)
            gc.collect()
        self.assertEqual(len(window.handles), len(MODULE_IDS))
        self.assertEqual({key:id(handle.window) for key,handle in window.handles.items()}, original)

    def test_17_sqlite_maintenance_is_allowed_on_local_copy(self):
        path = paths.root / 'manutencao_teste.db'
        with closing(sqlite3.connect(path)) as conn:
            conn.execute('CREATE TABLE teste (id INTEGER PRIMARY KEY, valor TEXT)')
            conn.execute('INSERT INTO teste(valor) VALUES (?)', ('validacao',))
            conn.commit()
            conn.execute('VACUUM')
            self.assertEqual(conn.execute('SELECT valor FROM teste').fetchone()[0], 'validacao')

    def test_18_convenios_closing_rolls_back_all_representations(self):
        from plataforma_admin.convenios_page import save_closing_atomic
        target=paths.db('convenios')
        with closing(sqlite3.connect(target)) as conn:
            conn.execute("CREATE TRIGGER abort_validation BEFORE INSERT ON fechamentos WHEN NEW.competencia='2028-12' AND NEW.empresa='ENTIDADE B' BEGIN SELECT RAISE(ABORT,'failure injection'); END")
            conn.commit()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                save_closing_atomic(target,'2028-12','10,00')
            with closing(sqlite3.connect(target)) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM fechamentos WHERE competencia='2028-12'").fetchone()[0],0)
                self.assertEqual(conn.execute("SELECT count(*) FROM configuracoes WHERE chave='fechamento_unificado_2028-12'").fetchone()[0],0)
        finally:
            with closing(sqlite3.connect(target)) as conn:
                conn.execute('DROP TRIGGER abort_validation')
                conn.commit()

    def test_19_convenios_balance_query_has_no_writes(self):
        from plataforma_admin.convenios_page import read_balance
        with closing(sqlite3.connect(paths.db('convenios'))) as conn:
            before=list(conn.execute('SELECT * FROM configuracoes ORDER BY chave'))
        read_balance(paths.db('convenios'))
        with closing(sqlite3.connect(paths.db('convenios'))) as conn:
            self.assertEqual(list(conn.execute('SELECT * FROM configuracoes ORDER BY chave')),before)

    def test_20_convenios_new_interface_and_real_dialogs(self):
        from plataforma_admin.convenios_page import ConveniosWindow,SaleDialog,CustomerDialog,ClosingDialog
        handle=window.open_module('convenios')
        self.assertIsInstance(handle.window,ConveniosWindow)
        self.assertEqual(set(handle.window.tables),{'ENTIDADE A','ENTIDADE B'})
        first, second = handle.window.tables.values()
        self.assertTrue(first.isColumnHidden(2) and second.isColumnHidden(2))
        first.compact_columns.button.click()
        self.assertFalse(first.isColumnHidden(2) or second.isColumnHidden(2))
        first.compact_columns.button.click()
        self.assertTrue(first.isColumnHidden(2) and second.isColumnHidden(2))
        sale=SaleDialog(paths.db('convenios'),window)
        sale.amount.setText('100,00')
        sale.count.setValue(3)
        sale.refresh_preview()
        self.assertEqual(sale.preview.rowCount(),3)
        self.assertIn('33,34',sale.preview.item(2,2).text())
        sale.close()
        customer=CustomerDialog(paths.db('convenios'),parent=window)
        self.assertEqual(customer.entity.count(),2)
        customer.name.setText('FUNCIONARIO DE ENSAIO')
        customer.card.setText('000099990001')
        customer.entity.setCurrentText('ENTIDADE B')
        customer.save()
        self.assertIsNotNone(customer.saved_id)
        sale.reload_customers(customer.saved_id)
        sale.save()
        self.assertEqual(sale.result(),1)
        customer.close()
        closing=ClosingDialog(paths.db('convenios'),'2026-10',window)
        closing.close()

    def test_21_convenios_closing_commits_consistent_company_totals(self):
        from plataforma_admin.convenios_page import save_closing_atomic
        payload=save_closing_atomic(paths.db('convenios'),'2026-10','500,00','Ensaio integrado')
        with closing(sqlite3.connect(paths.db('convenios'))) as conn:
            rows=conn.execute("SELECT valor_esperado,valor_recebido FROM fechamentos WHERE competencia='2026-10'").fetchall()
            saved=json.loads(conn.execute("SELECT valor FROM configuracoes WHERE chave='fechamento_unificado_2026-10'").fetchone()[0])
        self.assertEqual(sum(Decimal(r[1]) for r in rows),Decimal('500.00'))
        self.assertEqual(sum(Decimal(r[0]) for r in rows),Decimal(payload['valor_esperado']))
        self.assertEqual(saved,payload)

    def test_22_hub_shortcuts_and_draft_badge(self):
        from plataforma_admin.legado.devolucoes.constants import STATUS_AGUARDANDO_CREDITO

        window.resize(980, 640)
        window.set_interface_style('atelie')
        for key in ('tarefas', 'devolucoes', 'pbms'):
            window.tabs.setCurrentWidget(window.hub)
            QTest.qWait(30)
            if USE_QML:
                from validar_hub_qml import find_item
                from PySide6.QtCore import QPointF
                shortcut = find_item(window.hub.rootObject(), 'hubQueue_' + key)
                self.assertTrue(shortcut.isVisible())
                point = shortcut.mapToScene(QPointF(shortcut.width() / 2, shortcut.height() / 2))
                QTest.mouseClick(window.hub, Qt.MouseButton.LeftButton, pos=point.toPoint())
            else:
                shortcut = window.hub.welcome.buttons[key]
                self.assertTrue(shortcut.isVisible())
                QTest.keyClick(shortcut, Qt.Key.Key_Space)
            self.assertEqual(window.active_id, key)
        tasks = window.handles['tarefas'].window
        self.assertEqual(tasks.calendar.selectedDate(), QDate.currentDate())
        self.assertEqual(tasks._platform_layout.current, 'pending')
        returns = window.handles['devolucoes'].window
        self.assertEqual(returns.current_status, STATUS_AGUARDANDO_CREDITO)
        self.assertEqual(returns._platform_layout.section.text(), 'Aguardando crédito')
        credit_button = returns._platform_layout.buttons[STATUS_AGUARDANDO_CREDITO]
        self.assertEqual(credit_button.text(), '')
        self.assertEqual(credit_button.toolTip(), 'Aguardando crédito')
        self.assertEqual(window.handles['pbms'].window._platform_layout.current, 'dashboard')

        window.open_module('tarefas')
        tasks.quick_add_input.setText('Rascunho de ensaio')
        self.assertTrue(window.tabs.tabText(window.tabs.currentIndex()).startswith('• '))
        window.close_tab(window.tabs.currentIndex())
        window.reopen_tab()
        self.assertIn('Nova tarefa em edição', window.tabs.tabToolTip(window.tabs.currentIndex()))
        tasks.quick_add_input.clear()
        self.assertEqual(window.tabs.tabText(window.tabs.currentIndex()), 'Tarefas')

    def test_23_billing_reminders_sync_and_preserve_local_state(self):
        from plataforma_admin.modules import load_module

        source = TRIAL / 'Auxiliar de Cobranças # ensaio.db'
        today = date.today()
        monday = today + timedelta(days=7 - today.weekday())
        next_sunday = monday + timedelta(days=6)
        with closing(sqlite3.connect(source)) as conn, conn:
            conn.executescript("""
                CREATE TABLE clientes (id INTEGER PRIMARY KEY, codigo_erp TEXT, nome TEXT);
                CREATE TABLE listagem_clientes (id INTEGER PRIMARY KEY, status TEXT,
                                               pagamento_detectado_em TEXT);
                CREATE TABLE promessas_pagamento (id INTEGER PRIMARY KEY, vinculo_id INTEGER,
                    cliente_id INTEGER, data_prometida TEXT, status TEXT, observacao TEXT,
                    origem TEXT, criado_em TEXT);
                CREATE TABLE negociacoes (id INTEGER PRIMARY KEY, vinculo_id INTEGER,
                    cliente_id INTEGER, quantidade_parcelas INTEGER, status TEXT);
                CREATE TABLE negociacao_parcelas (id INTEGER PRIMARY KEY, negociacao_id INTEGER,
                    numero INTEGER, valor REAL, vencimento TEXT, status TEXT,
                    pagamento_detectado_em TEXT, agendado_para TEXT, agendamento_observacao TEXT);
                INSERT INTO clientes VALUES (1, 'TESTE', 'Cliente de ensaio');
                INSERT INTO listagem_clientes VALUES (1, 'em_aberto', NULL);
                INSERT INTO negociacoes VALUES (1, 1, 1, 1, 'ativa');
            """)
            conn.execute("""INSERT INTO promessas_pagamento
                VALUES (1, 1, 1, ?, 'aguardando', '', 'manual', ?)""",
                (monday.isoformat(), today.isoformat()))
            conn.execute("""INSERT INTO negociacao_parcelas
                VALUES (1, 1, 1, 100, ?, 'aberta', NULL, ?, '')""",
                (monday.isoformat(), monday.isoformat()))
        original = source.read_bytes()
        task_trial = Paths(TRIAL / 'integracao_cobrancas')
        target = task_trial.data / 'tarefas' / 'principal.db'
        target.parent.mkdir()
        with closing(sqlite3.connect(target)):
            pass

        with patch.dict(os.environ, {'AUXILIAR_COBRANCAS_DB': str(source)}):
            handle = load_module('tarefas', task_trial)
            self.addCleanup(handle.shutdown)
            tasks = handle.window
            self.assertEqual(tasks._last_external_sync_result['status'], 'success')
            self.assertTrue(tasks.sync_cobrancas_btn.isEnabled())
            selected = QDate(monday.year, monday.month, monday.day)
            tasks.calendar.setSelectedDate(selected)
            tasks.calendar.clicked.emit(selected)
            tasks.task_view_tabs.setCurrentIndex(2)
            self.assertEqual(len(tasks.external_event_cards), 2)
            promise, installment = tasks.db.get_external_events_by_date(monday.isoformat())
            self.assertEqual((promise.source_type, installment.source_type), ('promise', 'installment'))
            self.assertTrue(tasks.db.set_external_event_sent(promise.id, True))
            self.assertTrue(tasks.db.set_external_event_sent(installment.id, True))

            tasks.sync_cobrancas_btn.click()
            self.assertEqual([event.id for event in tasks.db.get_external_events_by_date(
                monday.isoformat()) if event.sent], [promise.id, installment.id])
            self.assertEqual(source.read_bytes(), original)

            with closing(sqlite3.connect(source)) as conn, conn:
                conn.execute('UPDATE negociacao_parcelas SET agendado_para=?',
                             (next_sunday.isoformat(),))
            rescheduled_source = source.read_bytes()
            tasks.external_sync_timer.timeout.emit()
            moved, = tasks.db.get_external_events_by_date((next_sunday + timedelta(days=1)).isoformat())
            self.assertEqual(moved.id, installment.id)
            self.assertFalse(moved.sent)
            remaining, = tasks.db.get_external_events_by_date(monday.isoformat())
            self.assertEqual(remaining.id, promise.id)
            self.assertTrue(remaining.sent)
            self.assertEqual(source.read_bytes(), rescheduled_source)

            with patch.dict(os.environ, {'AUXILIAR_COBRANCAS_DB': str(source.with_suffix('.missing'))}):
                tasks.sync_cobrancas_btn.click()
            self.assertEqual(tasks._last_external_sync_result['status'], 'error')
            self.assertEqual(tasks.db.get_external_events_by_date(monday.isoformat()), [remaining])


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(IntegratedTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    window.tabs.setCurrentWidget(window.hub)
    window.refresh_hub()
    QTest.qWait(150)
    (ROOT / 'artifacts').mkdir(exist_ok=True)
    window.grab().save(str(ROOT / 'artifacts/hub_v01.png'))
    for key in ('convenios', 'cmed', 'tarefas'):
        if key in window.handles:
            window.tabs.setCurrentWidget(window.handles[key].window)
            QTest.qWait(80)
            window.grab().save(str(ROOT / ('artifacts/modulo_' + key + '_v01.png')))
    report = {'tests_run':result.testsRun, 'failures':len(result.failures), 'errors':len(result.errors), 'ui_errors':errors,
              'trial':str(TRIAL), 'databases':{key:inspect_database(paths.db(key)) for key in MODULE_IDS}}
    (ROOT / 'documentacao/validacao_local_v01.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    window.shutdown()
    window.close()
    app.processEvents()
    raise SystemExit(0 if result.wasSuccessful() and not errors else 1)
