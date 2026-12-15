"""Valida os temas em cópias dos bancos, incluindo rascunhos e reinício."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QDate
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QTableWidgetItem, QWidget
from plataforma_admin.appearance import AppearanceDialog
from plataforma_admin.paths import Paths, MODULE_IDS
from plataforma_admin.safety import install_guard
from plataforma_admin.shell import Shell
from plataforma_admin.style_catalog import STYLES
from plataforma_admin.theme import PlatformApplication, configure_fonts


def hashes():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in ('dados', 'preservado/bancos') if (ROOT / folder).is_dir() for p in (ROOT / folder).rglob('*.db')}


class PersonalizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = hashes()
        cls.trial = ROOT / 'ensaios' / ('personalizacao_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        shutil.copytree(ROOT / 'dados', cls.trial / 'dados')
        install_guard(ROOT)
        cls.app = PlatformApplication.instance() or PlatformApplication([])
        configure_fonts(cls.app)
        cls.app.setStyle('Fusion')
        cls.errors = []
        QMessageBox.critical = lambda parent, title, text, *a, **k: cls.errors.append((title, text))
        QMessageBox.question = lambda *a, **k: QMessageBox.StandardButton.Yes
        QMessageBox.information = lambda *a, **k: QMessageBox.StandardButton.Ok
        cls.window = Shell(Paths(cls.trial), restore=False)
        cls.window.show()
        for key in MODULE_IDS:
            assert cls.window.open_module(key), (key, cls.errors)
        QTest.qWait(100)

    @classmethod
    def tearDownClass(cls):
        cls.window.shutdown()
        cls.window.hide()
        assert hashes() == cls.before, 'Banco operacional alterado'
        print('Ensaio:', cls.trial, flush=True)

    def test_01_menu_applies_and_remembers_each_style(self):
        window = self.window
        window.style_actions['atelie'].trigger()
        self.assertEqual(window.interface_style, 'atelie')
        self.assertFalse(window.dark)
        self.assertTrue(window.style_actions['atelie'].isChecked())
        window.appearance['accent'] = '#865432'
        window.dark = True
        window.apply_appearance()
        window.style_actions['aurora'].trigger()
        self.assertTrue(window.dark)
        self.assertEqual(window.appearance['accent'], '#a8b4ff')
        window.style_actions['atelie'].trigger()
        self.assertEqual(window.appearance['accent'], '#865432')
        self.assertTrue(window.dark)
        self.assertEqual(window.settings.value('interface_style'), 'atelie')
        self.assertEqual(window.read_json('appearance_profiles', {})['atelie']['appearance']['accent'], '#865432')

    def test_02_switch_keeps_widgets_filters_drafts_and_table_items(self):
        window = self.window
        widgets = {key: handle.window for key, handle in window.handles.items()}
        cmed = widgets['cmed']
        cmed.input.setText('consulta não confirmada')
        tasks = widgets['tarefas']
        tasks.quick_add_input.setText('Título de tarefa ainda não incluída')
        invoice = widgets['faturas']
        invoice.invoice_number.setText('RASCUNHO-42')
        invoice.invoice_value.setText('1.234,56')
        pricing = widgets['precificador']
        pricing.price_endings.setText('0,37; 0,91')
        grid = pricing.rules_table
        if not grid.rowCount():
            grid.setRowCount(1)
        cell = grid.item(0, 0)
        if cell is None:
            cell = QTableWidgetItem('rascunho da tabela')
            grid.setItem(0, 0, cell)
        grid.setCurrentCell(0, 0)
        window.tabs.setCurrentWidget(pricing)
        before = (cell, cell.text(), grid.currentRow(), window.tabs.currentWidget())
        with patch.object(pricing, 'refresh_pricing_table') as refresh, \
             patch.object(pricing, 'refresh_history_tables') as history, \
             patch.object(pricing, 'refresh_rules_table') as rules:
            for style in (*STYLES, 'aurora'):
                window.style_actions[style].trigger()
                QTest.qWait(40)
                self.assertEqual(window.interface_style, style)
                self.assertTrue(window.style_actions[style].isChecked())
                self.assertEqual({key: handle.window for key, handle in window.handles.items()}, widgets)
                self.assertEqual(cmed.input.text(), 'consulta não confirmada')
                self.assertEqual(tasks.quick_add_input.text(), 'Título de tarefa ainda não incluída')
                self.assertEqual(invoice.invoice_number.text(), 'RASCUNHO-42')
                self.assertEqual(invoice.invoice_value.text(), '1.234,56')
                self.assertEqual(invoice._platform_invoice.amount.text(), '1.234,56')
                self.assertEqual(invoice._platform_invoice.number.text(), 'RASCUNHO-42')
                self.assertEqual(pricing.price_endings.text(), '0,37; 0,91')
                self.assertIs(grid.item(0, 0), before[0])
                self.assertEqual(grid.item(0, 0).text(), before[1])
                self.assertEqual(grid.currentRow(), before[2])
                self.assertIs(window.tabs.currentWidget(), before[3])
            refresh.assert_not_called()
            history.assert_not_called()
            rules.assert_not_called()

    def test_03_restart_and_corrupt_style_preferences(self):
        window = self.window
        window.set_interface_style('riviera_1930')
        window.save_session()
        restarted = Shell(Paths(self.trial), restore=False)
        try:
            self.assertEqual(restarted.interface_style, 'riviera_1930')
            self.assertEqual(restarted.appearance, window.appearance)
            self.assertEqual(restarted.dark, window.dark)
        finally:
            restarted.shutdown()
            restarted.hide()
        window.settings.setValue('interface_style', 'inexistente')
        window.settings.setValue('appearance_profiles', '[incompleto')
        restarted = Shell(Paths(self.trial), restore=False)
        try:
            self.assertEqual(restarted.interface_style, 'aurora')
        finally:
            restarted.shutdown()
            restarted.hide()
        window.apply_appearance()
        window.save_session()

    def test_04_all_modules_fit_and_capture_real_interfaces(self):
        window = self.window
        primary = dict(cmed='search', convenios='monthly', devolucoes=None, tarefas='pending',
                       faturas='invoice', uso_interno='active', pbms='dashboard', precificador='daily')
        output = ROOT / 'artifacts' / 'interfaces_implementadas'
        for style in STYLES:
            window.set_interface_style(style)
            # Conferir também o modo oposto sem substituir as cores personalizadas.
            default_dark = STYLES[style]['dark']
            for dark in (default_dark, not default_dark):
                window.dark = dark
                window.apply_appearance()
                for size in ((860, 540), (980, 640), (1366, 680), (1920, 1080)):
                    window.resize(*size)
                    window.tabs.setCurrentWidget(window.hub)
                    QTest.qWait(30)
                    rectangles = []
                    for card in window.hub.cards.values():
                        self.assertTrue(window.hub.rect().contains(card.geometry()), (style, size, card.spec.id))
                        self.assertFalse(any(card.geometry().intersects(r) for r in rectangles), (style, size))
                        rectangles.append(card.geometry())
                    if size == (1366, 680) and dark == default_dark:
                        folder = output / style
                        folder.mkdir(parents=True, exist_ok=True)
                        window.grab().save(str(folder / 'hub.png'))
                    for key in MODULE_IDS:
                        with self.subTest(style=style, dark=dark, size=size, module=key):
                            page = window.open_module(key).window
                            frame = page._platform_layout
                            if primary[key]:
                                frame.navigate(primary[key])
                            QTest.qWait(20)
                            self.assertEqual(window.size().toTuple(), size)
                            if key == 'tarefas':
                                self.assertTrue(page.rect().contains(page.right_panel.geometry()))
                                self.assertTrue(page.rect().contains(page.left_panel.geometry()))
                                if style == 'atelie':
                                    self.assertGreater(page.left_panel.x(), page.right_panel.x())
                            else:
                                self.assertEqual(frame.content.currentWidget().horizontalScrollBar().maximum(), 0)
                                if style == 'atelie' or 'chrome' in STYLES[style]:
                                    navigation = frame.findChild(QWidget, 'moduleNavigation')
                                    self.assertIsNotNone(navigation)
                                    self.assertEqual(navigation.palette().color(QPalette.ColorRole.Window).name(),
                                                     self.app.theme_colors['nav_bg'])
                            if size == (1366, 680) and dark == default_dark:
                                window.grab().save(str(output / style / f'{key}.png'))
        self.assertFalse(self.errors, self.errors)

    def test_05_global_font_scale_saves_and_preserves_compact_task_header(self):
        window = self.window
        tasks = window.open_module('tarefas').window
        pbms = window.handles['pbms'].window._dashboard
        widgets = (window.personalization_button, tasks.day_header_label, pbms.footer_count_label,
                   window.handles['faturas'].window.invoice_value)
        baseline = [widget.font().pointSizeF() for widget in widgets]
        self.assertLess(tasks.day_hero.height(), 76)
        date_text = tasks.day_header_label.text()

        def select_scale(value, save=True):
            def edit(dialog):
                dialog.font_scale.setValue(value)
                dialog.accept() if save else dialog.reject()
                return dialog.result()
            with patch.object(AppearanceDialog, 'exec', edit):
                window.show_appearance()
            QTest.qWait(50)

        try:
            for scale in (80, 125, 100, 125):
                select_scale(scale)
                self.assertEqual(window.settings.value('font_scale', type=int), scale)
                for widget, size in zip(widgets, baseline):
                    self.assertAlmostEqual(widget.font().pointSizeF(), size * scale / 100, delta=0.55)
                self.assertLess(tasks.day_hero.height(), 76)
                self.assertEqual(tasks.day_header_label.text(), date_text)

            window.resize(860, 540)
            QTest.qWait(50)
            self.assertGreaterEqual(tasks.day_header_label.height(),
                                    tasks.day_header_label.heightForWidth(tasks.day_header_label.width()))
            self.assertTrue(tasks.right_panel.rect().contains(tasks.day_hero.geometry()))
            clock = tasks.header_clock_label
            self.assertGreaterEqual(clock.contentsRect().width(),
                                    clock.fontMetrics().horizontalAdvance(clock.text()))
            legend = tasks.calendar_legend
            self.assertGreaterEqual(legend.height(), legend.heightForWidth(legend.width()))
            for key in MODULE_IDS:
                page = window.open_module(key).window
                if key == 'tarefas':
                    continue
                QTest.qWait(20)
                self.assertEqual(page._platform_layout.content.currentWidget().horizontalScrollBar().maximum(),
                                 0, key)
            window.set_interface_style('distrito_neon')
            self.assertEqual(window.font_scale, 125)
            window.open_module('tarefas')
            QTest.qWait(20)
            self.assertGreaterEqual(clock.contentsRect().width(),
                                    clock.fontMetrics().horizontalAdvance(clock.text()))
            select_scale(80, save=False)
            self.assertEqual(window.font_scale, 125)
            restarted = Shell(Paths(self.trial), restore=False)
            try:
                self.assertEqual(restarted.font_scale, 125)
            finally:
                restarted.shutdown()
                restarted.hide()
        finally:
            select_scale(100)

    def test_99_operational_databases_unchanged(self):
        self.assertEqual(hashes(), self.before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
