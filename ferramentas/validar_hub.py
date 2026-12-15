"""Valida geometria e interação do HUB sem acessar bancos de dados.

Execute também com QT_SCALE_FACTOR=1.25, 1.5 e 2 para validar o DPI.
"""
from datetime import datetime
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QScrollArea
from plataforma_admin.shell import Shell
from plataforma_admin.hub import ModuleHub
from plataforma_admin.style_catalog import STYLES
from plataforma_admin.theme import PlatformApplication, configure_fonts

app = PlatformApplication([])
configure_fonts(app)
app.setStyle('Fusion')
trial = ROOT / 'ensaios' / ('hub_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
trial.mkdir(parents=True)
# O ensaio de interface precisa apenas de configurações próprias. Nenhum DB é aberto.
with patch.object(Shell, 'refresh_hub'):
    window = Shell(SimpleNamespace(config=trial), restore=False)
window.show()
QTest.qWait(40)
hub = window.hub
for card in hub.cards.values():
    card.counter.setText('123.456 pendências de reposição')


class HubTests(unittest.TestCase):
    def setUp(self):
        hub.search.clear()

    def test_all_modules_and_text_fit_without_scroll(self):
        for dark in (True, False):
            if window.dark != dark:
                window.toggle_theme()
            for width, height in ((980, 640), (1024, 768), (1120, 700),
                                  (1200, 640), (1366, 768), (1440, 900), (1920, 1080)):
                with self.subTest(theme=dark, size=(width, height)):
                    window.resize(width, height)
                    QTest.qWait(15)
                    self.assertEqual(window.width(), width)
                    self.assertEqual(window.height(), height)
                    self.assertFalse(hub.findChildren(QScrollArea))
                    self.assertEqual(sum(c.isVisible() for c in hub.cards.values()), len(hub.cards))
                    rectangles = []
                    for card in hub.cards.values():
                        self.assertTrue(hub.rect().contains(card.geometry()), card.spec.id)
                        self.assertFalse(card.icon.pixmap().isNull())
                        for label in card.findChildren(QLabel):
                            if label.isVisible():
                                self.assertTrue(card.rect().contains(label.geometry()),
                                                (card.spec.id, label.text(), label.geometry()))
                                if label.text():
                                    self.assertGreaterEqual(label.width(), label.minimumSizeHint().width())
                                    needed = label.heightForWidth(label.width()) if label.wordWrap() else label.sizeHint().height()
                                    self.assertGreaterEqual(label.height(), needed,
                                                            (card.spec.id, label.text(), needed))
                        self.assertFalse(any(card.geometry().intersects(r) for r in rectangles))
                        rectangles.append(card.geometry())
                    for label in (hub.findChild(QLabel, 'hubTitle'), hub.hint):
                        self.assertTrue(hub.rect().contains(label.geometry()), label.text())
                    if hub.welcome.isVisible():
                        self.assertTrue(hub.rect().contains(hub.welcome.geometry()))
                        for button in hub.welcome.buttons.values():
                            self.assertTrue(hub.welcome.rect().contains(button.geometry()))
                            self.assertLess(button.fontMetrics().horizontalAdvance(button.text()), button.width())
                    self.assertLess(max(r.bottom() for r in rectangles), hub.hint.y())
                    if (width, height) in ((980, 640), (1440, 900)):
                        artifacts = ROOT / 'artifacts'
                        artifacts.mkdir(exist_ok=True)
                        window.grab().save(str(artifacts / f'hub_{width}x{height}_{"dark" if dark else "light"}_{os.getenv("QT_SCALE_FACTOR", "1")}.png'))

    def test_filter_reflows_and_empty_search_recovers(self):
        window.resize(1440, 900)
        hub.search.setText('devolucoes')
        app.processEvents()
        visible = [key for key, card in hub.cards.items() if card.isVisible()]
        self.assertEqual(visible, ['devolucoes'])
        self.assertEqual(hub.grid.getItemPosition(0), (0, 0, 1, 1))
        hub.search.setText('não existe')
        app.processEvents()
        self.assertTrue(hub.empty.isVisible())
        self.assertEqual(sum(c.isVisible() for c in hub.cards.values()), 0)
        QTest.mouseClick(hub.empty.action, Qt.MouseButton.LeftButton)
        app.processEvents()
        self.assertFalse(hub.empty.isVisible())
        self.assertEqual(sum(c.isVisible() for c in hub.cards.values()), len(hub.cards))

    def test_click_label_enter_space_and_search_open_same_module(self):
        # Interceptar o sinal permite verificar a intenção sem carregar módulos/DBs.
        hub.module_requested.disconnect(window.open_module)
        requested = []
        hub.module_requested.connect(requested.append)
        try:
            card = hub.cards['tarefas']
            card.setFocus()
            QTest.mouseClick(card, Qt.MouseButton.LeftButton,
                            pos=card.icon.geometry().center())
            QTest.keyClick(card, Qt.Key.Key_Return)
            QTest.keyClick(card, Qt.Key.Key_Space)
            hub.search.setText('tarefas')
            QTest.keyClick(hub.search, Qt.Key.Key_Return)
            self.assertEqual(requested, ['tarefas'] * 4)
            hub.search.setText('sem correspondência')
            QTest.keyClick(hub.search, Qt.Key.Key_Return)
            self.assertEqual(len(requested), 4)
        finally:
            hub.module_requested.disconnect(requested.append)
            hub.module_requested.connect(window.open_module)

    def test_icons_are_distinct_monochrome_and_change_with_theme(self):
        from plataforma_admin.icons import icon_color
        from PySide6.QtGui import QColor
        for dark in (True, False):
            hub.set_dark(dark)
            color = QColor(icon_color(dark))
            rgb = color.red(), color.green(), color.blue()
            images = []
            for card in hub.cards.values():
                image = card.icon.pixmap().toImage()
                images.append(bytes(image.constBits()))
                opaque = [image.pixelColor(x, y) for x in range(image.width())
                          for y in range(image.height()) if image.pixelColor(x, y).alpha() == 255]
                self.assertTrue(opaque)
                # Sobreposição de traços antialiasados pode arredondar um canal em 1.
                self.assertTrue(all(all(abs(a - b) <= 1 for a, b in
                                       zip((c.red(), c.green(), c.blue()), rgb)) for c in opaque))
            self.assertEqual(len(set(images)), len(hub.cards))
        hub.set_dark(window.dark)

    def test_new_theme_hub_layouts_fit_and_reflow(self):
        try:
            for style, profile in STYLES.items():
                if 'hub' not in profile:
                    continue
                window.set_interface_style(style)
                for size in ((860, 540), (980, 640), (1060, 658), (1366, 680), (1440, 900)):
                    with self.subTest(style=style, size=size):
                        window.resize(*size)
                        QTest.qWait(25)
                        cards = [card.geometry() for card in hub.cards.values()]
                        self.assertTrue(all(hub.rect().contains(rect) for rect in cards))
                        self.assertLess(max(rect.bottom() for rect in cards), hub.hint.y())
                        for card in hub.cards.values():
                            for label in (card.name, card.description, card.counter):
                                if label.isVisible():
                                    self.assertTrue(card.rect().contains(label.geometry()))
                                    self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()),
                                                            (card.spec.id, label.text(), label.width()))
                        self.assertEqual(hub.title.text(), 'Módulos')
                        self.assertLess(hub.title.y(), 40)
                        if size == (1440, 900):
                            layout = profile['hub']
                            if layout == 'left':
                                self.assertLess(hub.welcome.geometry().right(), min(rect.left() for rect in cards))
                            elif layout == 'right':
                                self.assertGreater(hub.welcome.x(), max(rect.right() for rect in cards))
                            else:
                                self.assertLess(hub.welcome.geometry().bottom(), min(rect.top() for rect in cards))
        finally:
            window.set_interface_style('aurora')

    def test_dense_hub_on_short_scaled_displays(self):
        small = ModuleHub()
        small.set_dark(window.dark)
        small.show()
        for size in ((900, 330), (760, 330), (680, 300)):
            small.resize(*size)
            QTest.qWait(30)
            self.assertEqual((small.width(), small.height()), size)
            for card in small.cards.values():
                card.counter.setText('123.456 pendências de reposição')
            app.processEvents()
            for card in small.cards.values():
                self.assertTrue(small.rect().contains(card.geometry()), (size, card.spec.id))
                for label in card.findChildren(QLabel):
                    if label.isVisible() and label.text():
                        needed = label.heightForWidth(label.width()) if label.wordWrap() else label.sizeHint().height()
                        self.assertGreaterEqual(label.height(), needed, (size, card.spec.id, label.text()))
        small.hide()


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(HubTests))
    window.shutdown()
    window.hide()
    print('DPI:', os.getenv('QT_SCALE_FACTOR', '1'), 'Configurações isoladas:', trial)
    sys.exit(0 if result.wasSuccessful() else 1)
