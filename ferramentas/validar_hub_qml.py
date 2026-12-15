"""Validação do HUB Qt Quick sem abrir bancos de trabalho."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ['QML_DISABLE_DISK_CACHE'] = '1'

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from plataforma_admin.appearance import MAX_FONT_SCALE
from plataforma_admin.modules import MODULES
from plataforma_admin.quick_hub import QuickModuleHub
from plataforma_admin.shell import Shell
from plataforma_admin.style_catalog import STYLES
from plataforma_admin.theme import PlatformApplication, configure_fonts


def find_item(parent, name):
    if parent.objectName() == name:
        return parent
    for child in parent.childItems():
        result = find_item(child, name)
        if result is not None:
            return result
    return None


class QuickHubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = PlatformApplication([])
        configure_fonts(cls.app)
        cls.app.setStyle('Fusion')

    def setUp(self):
        trials = ROOT / 'ensaios'
        trials.mkdir(exist_ok=True)
        temp = TemporaryDirectory(prefix='hub_qml_', dir=trials)
        self.addCleanup(temp.cleanup)
        with patch.object(Shell, 'refresh_hub'):
            self.window = Shell(SimpleNamespace(config=Path(temp.name)), restore=False, hub_factory=QuickModuleHub)
        self.addCleanup(self.window.close)
        self.window.show()
        QTest.qWait(50)
        self.hub = self.window.hub

    def item(self, name):
        return find_item(self.hub.rootObject(), name)

    def click(self, item):
        position = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(self.hub, Qt.MouseButton.LeftButton, pos=position)

    def test_cards_fit_at_current_sizes_and_styles(self):
        for style, profile in STYLES.items():
            self.window.set_interface_style(style)
            self.assertTrue(self.window.style_actions[style].isChecked())
            self.assertEqual(self.window.style_badge.text(), profile['name'])
            self.assertEqual(self.hub.rootObject().property('color'), QColor(self.app.theme_colors['bg']))
            for width, height in ((860, 540), (980, 640), (1060, 658), (1366, 680), (1440, 900)):
                with self.subTest(style=style, size=(width, height)):
                    self.window.resize(width, height)
                    QTest.qWait(25)
                    hint = self.item('hubHint')
                    bottom = hint.mapToScene(QPointF()).y() if hint.isVisible() else self.hub.height()
                    for spec in MODULES:
                        card = self.item('hubCard_' + spec.id)
                        self.assertTrue(card.isVisible())
                        point = card.mapToScene(QPointF())
                        self.assertGreaterEqual(point.x(), 0)
                        self.assertGreaterEqual(point.y(), 0)
                        self.assertLessEqual(point.x() + card.width(), self.hub.width())
                        self.assertLessEqual(point.y() + card.height(), bottom, spec.id)
            welcome = self.item('hubWelcome')
            first_card = self.item('hubCard_cmed')
            last_in_row = self.item('hubCard_convenios')
            welcome_x = welcome.mapToScene(QPointF()).x()
            if profile.get('hub') == 'left':
                self.assertLess(welcome_x + welcome.width(), first_card.mapToScene(QPointF()).x())
            elif profile.get('hub') == 'right':
                self.assertGreater(welcome_x, last_in_row.mapToScene(QPointF()).x() + last_in_row.width())
            else:
                self.assertLess(welcome.mapToScene(QPointF()).y() + welcome.height(),
                                first_card.mapToScene(QPointF()).y())
            self.window.toggle_theme()
            self.assertEqual(self.hub.rootObject().property('color'), QColor(self.app.theme_colors['bg']))
            self.window.toggle_theme()

    def test_filter_activation_and_queues_use_shell_signals(self):
        self.window.resize(980, 640)
        QTest.qWait(25)
        self.hub.module_requested.disconnect(self.window.open_module)
        self.hub.shortcut_requested.disconnect(self.window.open_hub_shortcut)
        opened, queues = [], []
        self.hub.module_requested.connect(opened.append)
        self.hub.shortcut_requested.connect(queues.append)

        self.hub.set_summary('tarefas', '3 tarefas pendentes')
        self.hub.set_queue_count('tarefas', 2)
        QTest.qWait(25)
        self.assertEqual(self.item('hubCard_tarefas').property('summary')['text'], '3 tarefas pendentes')
        self.assertIn('2', self.item('hubQueue_tarefas').property('text'))
        self.assertTrue(self.item('hubQueue_tarefas').isVisible())
        self.click(self.item('hubQueue_tarefas'))
        self.click(self.item('hubCard_tarefas'))
        self.assertEqual(queues, ['tarefas'])
        self.assertEqual(opened, ['tarefas'])
        self.item('hubCard_tarefas').forceActiveFocus()
        QTest.keyClick(self.hub, Qt.Key.Key_Return)
        QTest.keyClick(self.hub, Qt.Key.Key_Space)
        self.assertEqual(opened, ['tarefas'] * 3)

        self.window.filter_cards('devolucoes')
        QTest.qWait(20)
        self.assertTrue(self.item('hubCard_devolucoes').isVisible())
        self.assertIsNone(self.item('hubCard_tarefas'))
        search = self.item('hubSearch')
        search.forceActiveFocus()
        QTest.keyClick(self.hub, Qt.Key.Key_Return)
        self.assertEqual(opened[-1], 'devolucoes')
        self.window.filter_cards('sem correspondência')
        QTest.qWait(20)
        self.assertTrue(self.item('hubEmpty').isVisible())
        self.click(self.item('hubClear'))
        QTest.qWait(20)
        self.assertEqual(self.window.module_search.text(), '')
        self.assertFalse(self.item('hubEmpty').isVisible())
        self.assertTrue(self.item('hubCard_tarefas').isVisible())

    def test_largest_font_scale_fits_compact_hub(self):
        self.window.resize(860, 540)
        self.window.font_scale = MAX_FONT_SCALE
        for style in STYLES:
            with self.subTest(style=style):
                self.window.set_interface_style(style)
                self.window.apply_appearance()
                QTest.qWait(25)
                hint = self.item('hubHint')
                limit = hint.mapToScene(QPointF()).y() if hint.isVisible() else self.hub.height()
                for spec in MODULES:
                    card = self.item('hubCard_' + spec.id)
                    self.assertLessEqual(card.mapToScene(QPointF()).y() + card.height(), limit)


if __name__ == '__main__':
    unittest.main(verbosity=2)
