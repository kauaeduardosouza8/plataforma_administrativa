"""Organização, resoluções, atalhos e reinício em cópias isoladas dos sete bancos."""
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from PySide6.QtCore import QDate, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QPalette, QShortcut, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QMessageBox, QPushButton, QTableView
from plataforma_admin.modules import SPECS
from plataforma_admin.paths import Paths, MODULE_IDS
from plataforma_admin.safety import install_guard
from plataforma_admin.shell import Shell
from plataforma_admin.theme import PlatformApplication, configure_fonts
from plataforma_admin.view_state import capture_module, restore_module, stable_path
from plataforma_admin.window_placement import fit_rect
from plataforma_admin.appearance import AppearanceDialog, DEFAULT_DARK_BACKGROUND, colors, contrast

def working_hashes():
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for folder in ('dados', 'preservado/bancos') if (ROOT / folder).is_dir() for path in (ROOT / folder).rglob('*.db')}

original_hashes = working_hashes()
trial = ROOT / 'ensaios' / ('organizacao_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + f'_{os.getpid()}')
shutil.copytree(ROOT / 'dados', trial / 'dados')
paths = Paths(trial)
install_guard(ROOT)
app = PlatformApplication([])
configure_fonts(app)
app.setStyle('Fusion')
errors = []
QMessageBox.critical = lambda p, title, text, *a, **k: errors.append((title, text))
QMessageBox.question = lambda *a, **k: QMessageBox.StandardButton.Yes
QMessageBox.information = lambda *a, **k: QMessageBox.StandardButton.Ok
window = Shell(paths, restore=False)
window.show()
for key in MODULE_IDS:
    assert window.open_module(key), (key, errors)
QTest.qWait(80)


class OrganizationTests(unittest.TestCase):
    def test_01_all_modules_share_navigation_and_header(self):
        window.resize(1440, 900)
        for key in MODULE_IDS:
            page = window.open_module(key).window
            frame = page._platform_layout
            QTest.qWait(10)
            self.assertIs(page.centralWidget(), frame)
            self.assertEqual(frame.rail.width(), 64)
            self.assertGreater(frame.body.width(), frame.width() * .8)
            if key == 'tarefas':
                self.assertTrue(frame.header.isHidden())
                self.assertTrue(page.left_panel.isVisible())
                self.assertTrue(page.right_panel.isVisible())
                self.assertTrue(page.task_view_tabs.isVisible())
            else:
                self.assertTrue(frame.header.isVisible())
            self.assertFalse(window.tabs.tabIcon(window.tabs.indexOf(page)).isNull())
            self.assertFalse(window.windowIcon().isNull())
            self.assertIn(SPECS[key].title, window.windowTitle())

    def test_02_every_page_is_accessible_from_sidebar(self):
        for key in MODULE_IDS:
            frame = window.open_module(key).window._platform_layout
            for name, entry in frame.destinations.items():
                if entry.action:
                    continue
                frame.navigate(name)
                QTest.qWait(20)
                self.assertEqual(frame.current, name, (key, name))
                self.assertTrue(frame.buttons[name].isChecked())
                self.assertTrue(frame.content.currentWidget().isVisible())
            self.assertFalse(errors, errors)

    def test_03_primary_views_fit_monitors_and_controls(self):
        primary = {'cmed': 'search', 'convenios': 'monthly', 'devolucoes': None,
                   'tarefas': 'pending', 'faturas': 'invoice', 'uso_interno': 'active', 'pbms': 'dashboard',
                   'precificador': 'daily'}
        for size in ((860, 540), (980, 640), (1280, 720), (1440, 900), (1080, 1920)):
            window.resize(*size)
            for key in MODULE_IDS:
                frame = window.open_module(key).window._platform_layout
                frame.navigate(primary[key] or next(iter(frame.destinations)))
                QTest.qWait(30)
                self.assertEqual((window.width(), window.height()), size)
                if key != 'tarefas':
                    self.assertTrue(frame.rect().contains(frame.header.geometry()), (key, size))
                    self.assertTrue(frame.rect().contains(frame.rail.geometry()), (key, size))
                viewport = frame.content.currentWidget()
                if key == 'tarefas':
                    self.assertEqual(viewport.geometry(), frame.content.contentsRect())
                else:
                    self.assertEqual(viewport.horizontalScrollBar().maximum(), 0, (key, size, 'rolagem horizontal'))
                    if key == 'faturas':
                        conference = frame.window._platform_invoice
                        self.assertTrue(conference.summary.isVisible())
                        if size[0] == 860:
                            self.assertFalse(conference.wide)
                        if size[0] == 1440:
                            self.assertTrue(conference.wide)
                    if key == 'devolucoes':
                        returns = frame.window
                        table = returns.table
                        initial_stage = frame.current
                        for stage in returns.nav_buttons:
                            with self.subTest(stage=stage, size=size):
                                frame.navigate(stage)
                                QTest.qWait(10)
                                self.assertTrue(returns.details_button.isVisible())
                                if table.isVisible():
                                    self.assertEqual(table.width(), table.parentWidget().layout().contentsRect().width())
                                    self.assertTrue(returns.details_button.isEnabled())
                                    geometry = table.geometry()
                                    row = table.selectionModel().selectedRows()[0].row()
                                    table.clearSelection()
                                    QTest.qWait(10)
                                    self.assertFalse(returns.details_button.isEnabled())
                                    self.assertEqual(table.geometry(), geometry)
                                    table.selectRow(row)
                                else:
                                    self.assertFalse(returns.details_button.isEnabled())
                        frame.navigate(initial_stage)
                if key != 'tarefas':
                    for button in frame.buttons.values():
                        self.assertTrue(frame.rail.rect().contains(QRect(button.mapTo(frame.rail, QPoint()), button.size())), (key, size, button.toolTip()))
                if size in ((860, 540), (1440, 900)):
                    (ROOT / 'artifacts').mkdir(exist_ok=True)
                    window.grab().save(str(ROOT / 'artifacts' / f'organizacao_{key}_{size[0]}_{os.getenv("QT_SCALE_FACTOR", "1")}.png'))

    def test_04_sidebar_tracks_original_shortcuts(self):
        page = window.open_module('pbms').window
        window.activateWindow()
        page._dashboard.filter_edit.setFocus()
        QTest.qWait(40)
        QTest.keyClick(page._dashboard.filter_edit, Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(page._platform_layout.current, 'catalog')
        page._catalog.tabs.setCurrentIndex(1)
        page._sidebar.navigate_to(0)
        self.assertEqual(page._platform_layout.current, 'dashboard')
        tasks = window.open_module('tarefas').window
        tasks._platform_layout.navigate('calendar')
        tasks.calendar.clicked.emit(QDate(2026, 10, 13))
        self.assertEqual(tasks._platform_layout.current, 'pending')
        window.resize(1440, 900)
        usage = window.open_module('uso_interno').window
        usage.barcode_entry.setFocus()
        self.assertFalse(any(action.shortcut().toString() == 'Ctrl+B' for action in usage.actions()))
        QTest.keyClick(usage.barcode_entry, Qt.Key.Key_B, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(usage._platform_layout.rail.width(), 64)
        QTest.keyClick(usage.barcode_entry, Qt.Key.Key_F11)
        self.assertTrue(window.isFullScreen())
        self.assertGreater(window.tabs.indexOf(usage), 0)
        QTest.keyClick(usage.barcode_entry, Qt.Key.Key_F11)
        self.assertFalse(window.isFullScreen())

    def test_05_state_never_restores_operations_or_financial_drafts(self):
        page = window.open_module('cmed').window
        frame = page._platform_layout
        action = next(entry for entry in frame.destinations.values() if entry.action)
        old = action.callback
        action.callback = Mock()
        try:
            restore_module('cmed', page, {'version': 1, 'navigation': action.key, 'expanded': True})
            action.callback.assert_not_called()
            self.assertEqual(frame.rail.width(), 64)
            self.assertNotIn('expanded', capture_module('cmed', page))
        finally:
            action.callback = old
        invoice = window.open_module('faturas').window
        invoice.invoice_value.setText('123,45')
        captured = json.dumps(capture_module('faturas', invoice))
        self.assertNotIn('123,45', captured)
        self.assertNotIn('invoice_value', captured)

    def test_06_geometry_clamps_after_monitor_disconnection(self):
        for available in (QRect(0, 0, 1366, 728), QRect(-1280, 0, 1280, 984), QRect(0, 0, 768, 500)):
            fitted = fit_rect(QRect(5000, -400, 1920, 1080), available)
            self.assertTrue(available.contains(fitted))

    def test_07_restart_restores_order_active_page_filters_and_columns(self):
        global window
        window.resize(1440, 900)
        cmed = window.open_module('cmed').window
        cmed.input.setText('consulta persistente')
        convenios = window.open_module('convenios').window
        convenios.search.setText('funcionário persistente')
        convenios.month.setDate(QDate(2026, 9, 1))
        next(iter(convenios.tables.values())).compact_columns.button.click()
        convenios._platform_layout.navigate('customers')
        pbms = window.open_module('pbms').window
        pbms._dashboard.table.compact_columns.set_compact(False)
        pbms._platform_layout.navigate('catalog')
        pbms._catalog.tabs.setCurrentIndex(1)
        pbms._catalog.sup_search_edit.setText('fornecedor persistente')
        tasks = window.open_module('tarefas').window
        tasks._on_calendar_date_clicked(QDate(2026, 10, 13))
        tasks._platform_layout.navigate('completed')
        tasks._set_task_tools_visible(True, animate=False)
        tasks.search_filter_input.setText('agenda persistente')
        tasks.priority_filter.setCurrentIndex(tasks.priority_filter.findData('high'))
        # Um campo de cadastro em edição não deve aparecer na sessão restaurada.
        invoice = window.open_module('faturas').window
        invoice.invoice_value.setText('123,45')
        self.assertTrue(window.tabs.tabText(window.tabs.indexOf(invoice)).startswith('• '))
        returns = window.handles['devolucoes'].window
        returns.table.compact_columns.set_compact(False)
        returns.table.setColumnWidth(6, 137)
        returns.table.compact_columns.set_compact(True)
        window.open_module('cmed')
        index = window.tabs.indexOf(cmed)
        window.tabs.tabBar().moveTab(index, 2)
        expected_order = [window.tabs.tabText(i).removeprefix('• ') for i in range(window.tabs.count())]
        table = cmed.recent
        table.setColumnWidth(0, 123)
        window.save_session()
        window.shutdown()
        window.hide()
        window = Shell(paths, restore=True)
        window.show()
        for _ in range(160):
            QTest.qWait(50)
            if not window._restoring_session:
                break
        self.assertFalse(window._restoring_session)
        self.assertFalse(errors, errors)
        self.assertEqual([window.tabs.tabText(i) for i in range(window.tabs.count())], expected_order)
        self.assertEqual(window.active_id, 'cmed')
        self.assertEqual(window.handles['cmed'].window.input.text(), 'consulta persistente')
        self.assertEqual(window.handles['cmed'].window.recent.columnWidth(0), 123)
        self.assertEqual(window.handles['convenios'].window.search.text(), 'funcionário persistente')
        self.assertEqual(window.handles['convenios'].window._platform_layout.current, 'customers')
        self.assertEqual(window.handles['convenios'].window.month.date().month(), 9)
        convenios = window.handles['convenios'].window
        self.assertTrue(all(not grid.isColumnHidden(2) for grid in convenios.tables.values()))
        next(iter(convenios.tables.values())).compact_columns.button.click()
        self.assertEqual(window.handles['pbms'].window._catalog.tabs.currentIndex(), 1)
        self.assertEqual(window.handles['pbms'].window._catalog.sup_search_edit.text(), 'fornecedor persistente')
        pbms_columns = window.handles['pbms'].window._dashboard.table.compact_columns
        self.assertFalse(pbms_columns.table.isColumnHidden(5))
        pbms_columns.set_compact(True)
        self.assertEqual(window.handles['tarefas'].window._platform_layout.current, 'completed')
        self.assertEqual(window.handles['tarefas'].window.selected_date.isoformat(), '2026-10-13')
        self.assertEqual(window.handles['tarefas'].window.search_filter_input.text(), 'agenda persistente')
        self.assertEqual(window.handles['tarefas'].window.priority_filter.currentData(), 'high')
        self.assertFalse(window.handles['tarefas'].window.task_tools_frame.isHidden())
        self.assertGreater(window.handles['tarefas'].window.task_tools_frame.maximumHeight(), 0)
        self.assertNotEqual(window.handles['faturas'].window.invoice_value.text(), '123,45')
        returns = window.handles['devolucoes'].window
        self.assertTrue(returns.table.compact_columns.compact)
        returns.table.compact_columns.set_compact(False)
        self.assertEqual(returns.table.columnWidth(6), 137)
        returns.table.compact_columns.set_compact(True)
        window.resize(1440, 900)
        usage = window.open_module('uso_interno').window
        usage._platform_layout.navigate('active')
        QTest.qWait(80)
        self.assertGreaterEqual(usage.active_table.horizontalHeader().length(), usage.active_table.viewport().width() - 2)

    def test_08_autosave_theme_and_corrupt_preferences(self):
        page = window.open_module('cmed').window
        page.input.setText('salvo automaticamente')
        QTest.qWait(650)
        self.assertEqual(window.read_json('views', {})['cmed']['filters']['input'], 'salvo automaticamente')
        if window.dark:
            window.toggle_theme()
        self.assertEqual(app.palette().color(QPalette.ColorRole.Window).name(), window.appearance['light_background'])
        window.toggle_theme()
        self.assertEqual(app.palette().color(QPalette.ColorRole.Window).name(), window.appearance['dark_background'])
        window.settings.setValue('invalid_test', '[JSON incompleto')
        self.assertEqual(window.read_json('invalid_test', []), [])
        window.settings.remove('invalid_test')

    def test_09_working_and_preserved_databases_untouched(self):
        self.assertEqual(working_hashes(), original_hashes)

    def test_10_custom_backgrounds_keep_readable_text(self):
        self.assertEqual(colors(True)['bg'], '#22242d')
        for r in range(0, 256, 32):
            for g in range(0, 256, 32):
                for b in range(0, 256, 32):
                    value = f'#{r:02x}{g:02x}{b:02x}'
                    c = colors(True, value)
                    for fg in ('text', 'muted', 'danger'):
                        for bg in ('bg', 'surface', 'field', 'deep'):
                            self.assertGreaterEqual(contrast(c[fg], c[bg]), 4.5, (value, fg, bg))
                    self.assertGreaterEqual(contrast(c['accent_text'], c['accent']), 4.5)

    def test_11_appearance_dialog_validation_cancel_and_persistence(self):
        dialog = AppearanceDialog(window.dark, window.appearance, window)
        dialog.fields['dark_background'].setText('inválido')
        dialog.accept()
        self.assertNotEqual(dialog.result(), dialog.DialogCode.Accepted)
        before = window.appearance.copy()
        dialog.fields['dark_background'].setText('#ffffff')
        dialog.reject()
        self.assertEqual(window.appearance, before)
        for dark, color in ((True, '#e2eef0'), (False, '#191521')):
            prefs = before.copy()
            prefs['dark_background' if dark else 'light_background'] = color
            window.appearance = prefs
            window.dark = dark
            window.apply_appearance()
            window.save_session()
            self.assertEqual(app.palette().color(QPalette.ColorRole.Window).name(), color)
            self.assertEqual(window.read_json('appearance', {}), prefs)
            self.assertGreaterEqual(contrast(app.palette().color(QPalette.ColorRole.WindowText).name(), color), 4.5)
            restarted = Shell(paths, restore=False)
            self.assertEqual(restarted.appearance, prefs)
            self.assertEqual(restarted.dark, dark)
            self.assertEqual(app.palette().color(QPalette.ColorRole.Window).name(), color)
            restarted.shutdown()
            restarted.hide()
        window.appearance = before
        window.dark = True
        window.apply_appearance()
        window.save_session()

    def test_12_last_installment_highlight_is_visual_only(self):
        from plataforma_admin.convenios_page import LAST_INSTALLMENT_ROLE
        from plataforma_admin.legado.convenios import services
        page = window.open_module('convenios').window
        page.month.setDate(QDate(2026, 10, 1))
        page.search.clear()
        page.refresh()
        found = 0
        with patch.object(services, 'atualizar_auditoria_parcela') as audit:
            for background in ('#22242d', '#ffffff', '#0080c0'):
                c = colors(True, background)
                page.apply_platform_theme(c)
                for grid in page.tables.values():
                    for row in range(grid.rowCount()):
                        n, total = map(int, grid.item(row, 4).text().split('/'))
                        last = n == total
                        self.assertEqual(bool(grid.item(row, 0).data(LAST_INSTALLMENT_ROLE)), last)
                        for column in range(grid.columnCount()):
                            item = grid.item(row, column)
                            if last:
                                self.assertEqual(item.background().color().name(), c['last_bg'])
                                self.assertGreaterEqual(contrast(item.foreground().color().name(), item.background().color().name()), 4.5)
                                found += 1
                            else:
                                self.assertEqual(item.background().style(), Qt.BrushStyle.NoBrush)
            audit.assert_not_called()
        self.assertGreater(found, 0)
        window.apply_appearance()

    def test_13_individual_theme_controls_are_not_exposed(self):
        usage = window.open_module('uso_interno').window
        usage.show_page('settings')
        self.assertEqual(usage.current_page, 'active')
        self.assertFalse(usage.dark_button.isVisible())
        self.assertFalse(usage.light_button.isVisible())
        self.assertNotIn('settings', usage._platform_layout.destinations)
        self.assertFalse(any(s.key().toString() == 'Ctrl+5' for s in usage.findChildren(QShortcut)))
        invoice = window.open_module('faturas').window
        invoice.show_page(3)
        self.assertFalse(invoice.theme_combo.isVisible())
        pbms = window.open_module('pbms').window
        pbms._sidebar.navigate_to(2)
        self.assertEqual(pbms._stack.currentIndex(), 0)
        self.assertNotIn('settings', pbms._platform_layout.destinations)
        self.assertFalse(any(s.key().toString() == 'Ctrl+3' for s in pbms.findChildren(QShortcut)))
        self.assertFalse(pbms._settings_page.dark_radio.isVisible())
        self.assertFalse(pbms._settings_page.light_radio.isVisible())
        returns = window.open_module('devolucoes').window
        returns.show_section('appearance')
        self.assertIsNot(returns.pages.currentWidget(), returns.appearance_page)
        self.assertNotIn('appearance', returns._platform_layout.destinations)
        for key in MODULE_IDS:
            page = window.open_module(key).window
            for entry in page._platform_layout.destinations.values():
                if not entry.action:
                    page._platform_layout.navigate(entry.key)
                    self.assertFalse(any('aparência' in b.text().lower() or 'aparência' in b.toolTip().lower()
                                         for b in page._platform_layout.findChildren(QPushButton) if b.isVisible()), key)
        tasks = window.open_module('tarefas').window
        with patch.object(tasks, '_open_category_manager') as categories:
            tasks.settings_btn.click()
            categories.assert_called_once()
        launcher = window.personalization_button
        self.assertTrue(launcher.isVisible())
        with patch.object(AppearanceDialog, 'exec', return_value=AppearanceDialog.DialogCode.Rejected) as opened:
            launcher.menu().actions()[-1].trigger()
            opened.assert_called_once()
        from plataforma_admin.legado.cmed.main import SettingsDialog
        tax = SettingsDialog(window)
        self.assertFalse(hasattr(tax, 'theme'))
        self.assertTrue(hasattr(tax, 'uf'))
        self.assertTrue(hasattr(tax, 'rate'))
        tax.reject()

    def test_14_fixed_rails_have_centered_icons_and_unique_tooltips(self):
        window.resize(1440, 900)
        previous_style = window.interface_style
        window.set_interface_style('atelie')
        try:
            tooltips = set()
            for key in MODULE_IDS:
                if key == 'tarefas':
                    continue
                frame = window.open_module(key).window._platform_layout
                QTest.qWait(20)
                self.assertEqual(frame.rail.width(), 64, key)
                self.assertCountEqual(frame.rail.findChildren(QPushButton), frame.buttons.values())
                for name, button in frame.buttons.items():
                    destination = frame.destinations[name]
                    center = button.mapTo(frame.rail, button.rect().center())
                    self.assertLessEqual(abs(center.x() - frame.rail.rect().center().x()), 1, (key, center.x()))
                    self.assertEqual(button.text(), '')
                    self.assertFalse(button.icon().isNull())
                    self.assertEqual(button.accessibleName(), destination.title)
                    self.assertEqual(button.toolTip(), destination.tooltip or destination.title)
                    self.assertTrue(button.toolTip())
                    self.assertNotIn(button.toolTip(), tooltips)
                    tooltips.add(button.toolTip())
        finally:
            window.set_interface_style(previous_style)

    def test_15_page_insets_match_header_with_fixed_sidebar(self):
        for width in (980, 1440):
            window.resize(width, 900)
            for key in MODULE_IDS:
                page = window.open_module(key).window
                frame = page._platform_layout
                if key == 'tarefas':
                    self.assertEqual(page.root_layout.contentsMargins().left(), 16)
                    continue
                for name, entry in frame.destinations.items():
                    if entry.action:
                        continue
                    frame.navigate(name)
                    QTest.qWait(15)
                    viewport = frame.content.currentWidget()
                    body = viewport.widget()
                    if hasattr(body, 'currentWidget'):
                        body = body.currentWidget()
                    if key == 'faturas':
                        body = body.findChild(type(page.stack.widget(0)), 'pageBody')
                    start = body.mapTo(frame.body, body.layout().contentsRect().topLeft()).x()
                    logo = frame.logo.mapTo(frame.body, QPoint()).x()
                    self.assertEqual(start, logo, (key, name, width, start, logo))

    def test_16_usage_summary_cards_keep_values_and_fit_the_page(self):
        page = window.open_module('uso_interno').window
        frame = page._platform_layout
        overview = page._platform_overview
        page.refresh_active()
        count, quantity, closed = page.db.stats()
        from plataforma_admin.legado.uso_interno.main import display_quantity
        self.assertEqual(page.stat_launches.value_label.text(), str(count))
        self.assertEqual(page.stat_quantity.value_label.text(), display_quantity(quantity))
        self.assertEqual(page.stat_closed.value_label.text(), str(closed))
        self.assertEqual(page.active_badge.text(), str(page.db.active_list()[1]))
        frame.navigate('overview')
        values = [card.findChild(QLabel, 'usageMetricValue').text() for card in overview.cards]
        old_dark = window.dark
        for dark in (True, False):
            window.dark = dark
            window.apply_appearance()
            for size in ((860, 540), (980, 640), (1440, 900)):
                window.resize(*size)
                QTest.qWait(50)
                viewport = frame.content.currentWidget()
                self.assertEqual(viewport.horizontalScrollBar().maximum(), 0)
                self.assertEqual([card.findChild(QLabel, 'usageMetricValue').text() for card in overview.cards], values)
                for index, card in enumerate(overview.cards):
                    self.assertTrue(card.isVisible())
                    for other in overview.cards[index + 1:]:
                        self.assertFalse(card.geometry().intersects(other.geometry()))
                    for label in card.findChildren(QLabel):
                        self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
                        self.assertTrue(card.rect().contains(label.geometry()))
                if size[0] in (860, 1440):
                    window.grab().save(str(ROOT / 'artifacts' / f'uso_resumo_{size[0]}_{"escuro" if dark else "claro"}.png'))
        window.dark = old_dark
        window.apply_appearance()
        state = capture_module('uso_interno', page)
        frame.navigate('active')
        restore_module('uso_interno', page, state)
        self.assertEqual(frame.current, 'overview')
        self.assertIs(frame.content.currentWidget().widget(), overview)
        page.show_page('active')
        self.assertEqual(frame.content.currentIndex(), 0)
        self.assertEqual(frame.current, 'active')

    def test_17_tasks_scroll_without_resizing_or_moving_the_calendar(self):
        from plataforma_admin.legado.tarefas.database import ExternalEvent, Task
        page = window.open_module('tarefas').window
        saved_state = capture_module('tarefas', page)
        old_dark = window.dark
        today = date.today()
        page._on_calendar_date_clicked(QDate(today.year, today.month, today.day))
        page._reset_task_filters()
        page.filter_debounce_timer.stop()
        page._set_task_tools_visible(False, animate=False)
        page.task_view_tabs.setCurrentIndex(0)
        page._platform_layout.content.setCurrentIndex(0)

        def geometry(widget):
            return QRect(widget.mapTo(page, QPoint()), widget.size())

        def fixed_geometry():
            return [geometry(widget) for widget in (page.left_panel, page.calendar,
                    page.calendar_legend, page.day_hero, page.task_view_tabs)]

        try:
            with patch.object(page.db, 'get_tasks_by_date') as tasks, \
                    patch.object(page.db, 'get_external_events_by_date') as reminders:
                for dark in (True, False):
                    window.dark = dark
                    window.apply_appearance()
                    for size in ((860, 540), (980, 640), (1366, 680), (1920, 1080)):
                        window.resize(*size)
                        baseline = None
                        for count in (0, 1, 40):
                            with self.subTest(dark=dark, size=size, count=count):
                                tasks.return_value = [Task(i + 1, f'Tarefa de ensaio {i + 1}', '',
                                    today.isoformat(), datetime.now().isoformat(), completed=completed)
                                    for completed in (False, True) for i in range(count)]
                                reminders.return_value = [ExternalEvent(i + 1, 'promise', i + 1,
                                    today.isoformat(), f'Lembrete de ensaio {i + 1}', '',
                                    'Cliente de ensaio', '123', i + 1, True) for i in range(count)]
                                page.task_view_tabs.setCurrentIndex(0)
                                page._load_tasks_for_selected_date()
                                QTest.qWait(80)
                                if baseline is None:
                                    baseline = fixed_geometry()
                                self.assertEqual(fixed_geometry(), baseline)
                                self.assertEqual(window.size().toTuple(), size)
                                for widget in (page.calendar, page.calendar_legend, page.day_hero,
                                               page.new_task_btn, page.task_view_tabs):
                                    self.assertTrue(page.rect().contains(geometry(widget)))
                                if count == 40:
                                    for index, column in enumerate((page.pending_column,
                                            page.completed_column, page.reminders_column)):
                                        page.task_view_tabs.setCurrentIndex(index)
                                        QTest.qWait(80)
                                        scroll = column['scroll']
                                        bar = scroll.verticalScrollBar()
                                        self.assertGreater(bar.maximum(), 0)
                                        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                                        before = geometry(page.calendar)
                                        viewport = scroll.viewport()
                                        pos = QPointF(viewport.rect().center())
                                        wheel = QWheelEvent(pos, QPointF(viewport.mapToGlobal(pos.toPoint())),
                                            QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                                            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
                                        bar.setValue(0)
                                        QApplication.sendEvent(viewport, wheel)
                                        self.assertGreater(bar.value(), 0)
                                        bar.setValue(bar.maximum())
                                        QTest.qWait(20)
                                        cards = column['layout']
                                        last = cards.itemAt(cards.count() - 2).widget()
                                        self.assertTrue(viewport.rect().contains(
                                            QRect(last.mapTo(viewport, QPoint()), last.size())))
                                        self.assertEqual(geometry(page.calendar), before)
                                        self.assertTrue(page.rect().contains(geometry(scroll)))
                                    page.task_view_tabs.setCurrentIndex(0)
                                    QTest.qWait(80)
                                    if size == (1366, 680):
                                        window.grab().save(str(ROOT / 'artifacts' /
                                            f'tarefas_rolagem_{"escuro" if dark else "claro"}.png'))
        finally:
            window.dark = old_dark
            window.apply_appearance()
            restore_module('tarefas', page, saved_state)

    def test_18_final_data_preservation(self):
        self.assertEqual(working_hashes(), original_hashes)


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(OrganizationTests))
    window.shutdown()
    window.hide()
    report = {'tests': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
              'ui_errors': errors, 'trial': str(trial), 'dpi': os.getenv('QT_SCALE_FACTOR', '1')}
    (trial / 'resultado.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Ensaio:', trial)
    sys.exit(0 if result.wasSuccessful() and not errors else 1)
