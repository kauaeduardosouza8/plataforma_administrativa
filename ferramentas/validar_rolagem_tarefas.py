"""Regressão da pintura durante a rolagem, sem abrir bancos operacionais."""
from datetime import date, datetime
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QDate, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QToolButton, QVBoxLayout, QWidget
from plataforma_admin.theme import PlatformApplication, configure_fonts, stylesheet
from plataforma_admin.style_catalog import STYLES, style_defaults
from plataforma_admin.legado.tarefas.main import MainWindow, TaskCalendarWidget
from plataforma_admin.legado.tarefas.database import ExternalEvent, Task
from plataforma_admin.legado.tarefas.widgets import ElideLabel, ExternalEventCardWidget, TaskCardWidget


class TaskScrollTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = PlatformApplication.instance() or PlatformApplication([])
        cls.app.setStyle('Fusion')
        configure_fonts(cls.app)

    def make_column(self, kind, count):
        host = QWidget()
        host.setObjectName('module_tarefas')
        self.addCleanup(host.deleteLater)
        self.addCleanup(host.close)
        column = MainWindow._create_task_column(
            SimpleNamespace(_on_task_order_changed=lambda ids: None), 'Sem tarefas')
        layout = QVBoxLayout(host)
        layout.addWidget(column['panel'])
        today = date.today().isoformat()
        for index in range(count):
            title = f'Tarefa {index + 1}: texto extenso para conferir o recorte durante a rolagem'
            if kind == 'reminders':
                event = ExternalEvent(index + 1, 'promise', index + 1, today, title,
                                      'Descrição de ensaio', 'Cliente de ensaio', '123', 1, True,
                                      sent=index % 2 == 0)
                card = ExternalEventCardWidget(event)
            else:
                task = Task(index + 1, title, 'Descrição de ensaio', today,
                            datetime.now().isoformat(), completed=kind == 'completed')
                card = TaskCardWidget(task)
            column['layout'].insertWidget(column['layout'].count() - 1, card)
        return host, column

    def assert_visible_titles_have_text_pixels(self, host, column):
        # No Windows captura os pixels já exibidos, sem forçar um novo render
        # com QWidget.grab(), que poderia esconder defeitos da composição.
        if self.app.platformName() == 'windows':
            screenshot = host.screen().grabWindow(host.winId()).toImage()
        else:
            screenshot = host.grab().toImage()
        self.assertFalse(screenshot.isNull())
        viewport = column['scroll'].viewport()
        checked = 0
        for index in range(column['layout'].count() - 1):
            card = column['layout'].itemAt(index).widget()
            label = card.title_label
            visible_rect = QRect(label.mapTo(viewport, QPoint()), label.size())
            if not viewport.rect().contains(visible_rect):
                continue
            ratio = screenshot.devicePixelRatio()
            origin = label.mapTo(host, QPoint())
            rect = QRect(round(origin.x() * ratio), round(origin.y() * ratio),
                         round(label.width() * ratio), round(label.height() * ratio))
            crop = screenshot.copy(rect)
            text = label.palette().color(label.foregroundRole())
            pixels = sum(
                max(abs(color.red() - text.red()), abs(color.green() - text.green()),
                    abs(color.blue() - text.blue())) < 35
                for y in range(crop.height()) for x in range(crop.width())
                for color in (crop.pixelColor(x, y),))
            self.assertGreater(pixels, 10, (index, 'título sem texto visível'))
            checked += 1
        self.assertGreater(checked, 0)

    def test_titles_remain_visible_after_scrolling_in_both_directions(self):
        for dark in (True, False):
            self.app.setStyleSheet(stylesheet(dark))
            for kind in ('pending', 'completed', 'reminders'):
                for count in (5, 40):
                    with self.subTest(dark=dark, column=kind, count=count):
                        host, column = self.make_column(kind, count)
                        host.resize(600, 360)
                        host.show()
                        QTest.qWait(80)
                        bar = column['scroll'].verticalScrollBar()
                        self.assertGreater(bar.maximum(), 0)
                        for position in (0, 33, 67, bar.maximum(), 17, 0):
                            bar.setValue(position)
                            QTest.qWait(40)
                            self.assert_visible_titles_have_text_pixels(host, column)
                        host.close()

    def test_elision_does_not_change_label_text_while_painting(self):
        full_text = 'Título completo de uma tarefa com texto muito longo ' * 8
        label = ElideLabel(full_text)
        self.addCleanup(label.deleteLater)
        self.addCleanup(label.close)
        label.resize(160, 30)
        label.show()
        QTest.qWait(30)
        self.assertEqual(label.text(), full_text)
        original_set_text = QLabel.setText
        changes = []

        def record_set_text(widget, text):
            if widget is label:
                changes.append(text)
            return original_set_text(widget, text)

        with patch.object(QLabel, 'setText', record_set_text):
            self.assertFalse(label.grab().isNull())
        self.assertEqual(changes, [], 'a pintura alterou o texto/layout do título')
        self.assertEqual(label.text(), full_text)

    def test_titles_remain_visible_in_both_interface_styles(self):
        for style in STYLES:
            prefs = style_defaults(style)['appearance']
            for dark in (True, False):
                self.app.setStyleSheet(stylesheet(dark,
                    prefs['dark_background' if dark else 'light_background'], prefs['accent'], style))
                for kind in ('pending', 'completed', 'reminders'):
                    with self.subTest(style=style, dark=dark, column=kind):
                        host, column = self.make_column(kind, 5)
                        host.resize(600, 360)
                        host.show()
                        QTest.qWait(50)
                        bar = column['scroll'].verticalScrollBar()
                        for position in (0, 33, bar.maximum(), 17, 0):
                            bar.setValue(position)
                            QTest.qWait(30)
                            self.assert_visible_titles_have_text_pixels(host, column)
                        host.close()

    def test_calendar_ignores_wheel_but_keeps_navigation_buttons(self):
        calendar = TaskCalendarWidget(SimpleNamespace(
            get_all_task_dates=lambda: set(), get_pending_count_by_date=lambda: {}))
        self.addCleanup(calendar.deleteLater)
        self.addCleanup(calendar.close)
        calendar.setSelectedDate(QDate(2026, 10, 21))
        calendar.resize(400, 400)
        calendar.show()
        QTest.qWait(40)
        pages = []
        calendar.currentPageChanged.connect(lambda y, m: pages.append((y, m)))
        for target in [calendar, *calendar.findChildren(QWidget)]:
            for delta in (120, -120, 1200, -1200):
                pos = QPointF(target.rect().center())
                event = QWheelEvent(pos, QPointF(target.mapToGlobal(pos.toPoint())),
                    QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton,
                    Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
                QApplication.sendEvent(target, event)
                self.assertEqual((calendar.yearShown(), calendar.monthShown()), (2026, 10))
                self.assertEqual(calendar.selectedDate(), QDate(2026, 10, 21))
        self.assertEqual(pages, [])
        calendar.findChild(QToolButton, 'qt_calendar_nextmonth').click()
        self.assertEqual((calendar.yearShown(), calendar.monthShown()), (2026, 11))
        calendar.findChild(QToolButton, 'qt_calendar_prevmonth').click()
        self.assertEqual((calendar.yearShown(), calendar.monthShown()), (2026, 10))

    def test_cards_fit_and_last_card_is_reachable(self):
        for dark in (True, False):
            self.app.setStyleSheet(stylesheet(dark))
            for count in (0, 1, 40):
                host, column = self.make_column('pending', count)
                for size in ((860, 540), (980, 640), (1366, 680), (1920, 1080)):
                    with self.subTest(dark=dark, count=count, size=size):
                        host.resize(*size)
                        host.show()
                        QTest.qWait(30)
                        scroll = column['scroll']
                        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                        bar = scroll.verticalScrollBar()
                        bar.setValue(bar.maximum())
                        QTest.qWait(20)
                        if count:
                            card = column['layout'].itemAt(count - 1).widget()
                            rect = QRect(card.mapTo(scroll.viewport(), QPoint()), card.size())
                            self.assertTrue(scroll.viewport().rect().contains(rect))
                            self.assertEqual(card.height(), TaskCardWidget.COMPACT_HEIGHT)
                host.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
