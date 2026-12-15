"""Valida o resultado CMED sem abrir bancos ou dados operacionais."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QScrollArea

from plataforma_admin.cmed_result import CmedResult
from plataforma_admin.appearance import contrast
from plataforma_admin.theme import PlatformApplication, configure_fonts, stylesheet

app = PlatformApplication([])
configure_fonts(app)
app.setStyle('Fusion')


class ResultLayoutTests(unittest.TestCase):
    def setUp(self):
        app.setStyleSheet(stylesheet())
        self.calls = []
        self.result = CmedResult(lambda f, v: self.calls.append((f, v)),
                                 lambda: self.calls.append('resumo'))
        self.result.name.setText('PARACETAMOL')
        self.result.presentation.setText('750 MG COM CT BL AL PLAS LAR X 20')
        self.result.lab.setText('BRAINFARMA INDÚSTRIA QUÍMICA E FARMACÊUTICA S.A.')
        self.result.reg.setText('1558401580023')
        self.result.pmc.setText('R$ 27,27')
        self.result.pmvg.setText('R$ 15,95')
        self.result.pmc_info.setText('SP · PMC_18')
        self.result.pmvg_info.setText('SP · PMVG_18')
        self.viewport = QScrollArea()
        self.viewport.setWidgetResizable(True)
        self.viewport.setWidget(self.result)
        self.viewport.show()

    def tearDown(self):
        self.viewport.close()
        self.viewport.deleteLater()
        app.processEvents()

    def settle(self, width):
        self.viewport.resize(width, 800)
        QTest.qWait(60)

    def assert_readable_layout(self):
        self.assertEqual(self.viewport.horizontalScrollBar().maximum(), 0)
        for label, field in ((self.result.name, 'Produto'), (self.result.presentation, 'Apresentação'),
                             (self.result.lab, 'Fabricante'), (self.result.reg, 'Registro MS'),
                             (self.result.pmc, 'PMC'), (self.result.pmvg, 'PMVG')):
            with self.subTest(field=field):
                button = self.result.copy_field_buttons[field]
                origin = label.mapTo(self.result, QPoint())
                action = button.mapTo(self.result, QPoint())
                self.assertLessEqual(origin.x() + label.width(), action.x())
                self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
                self.assertGreaterEqual(origin.x(), 0)
                self.assertLessEqual(action.x() + button.width(), self.result.width())
                self.assertTrue(button.isVisible())
                self.assertFalse(button.icon().isNull())
                self.assertGreaterEqual(button.iconSize().width(), 16)
        for index, panel in enumerate(self.result.fields):
            for other in self.result.fields[index + 1:]:
                self.assertFalse(panel.geometry().intersects(other.geometry()))

    def test_01_reference_content_at_multiple_widths(self):
        for width in (360, 600, 680, 980, 1440):
            with self.subTest(width=width):
                self.settle(width)
                self.assert_readable_layout()
        (ROOT / 'artifacts').mkdir(exist_ok=True)
        self.settle(980)
        self.result.grab().save(str(ROOT / 'artifacts/cmed_resultado_escuro.png'))

    def test_02_long_values_wrap_without_overlapping_actions(self):
        self.result.name.setText('MEDICAMENTO COM DESCRIÇÃO EXTENSA ' * 4)
        self.result.presentation.setText('500 MG COM REV CT BL AL PLAS TRANS X 100 COMPRIMIDOS ' * 5)
        self.result.lab.setText('INDÚSTRIA QUÍMICA E FARMACÊUTICA COM FABRICANTE EXTENSO ' * 4)
        self.result.reg.setText('123456789012345678901234567890123456789012345678901234567890')
        self.result.pmvg.setText('Não disponível')
        for width in (360, 680, 980):
            with self.subTest(width=width):
                self.settle(width)
                self.assert_readable_layout()
        self.settle(360)
        self.viewport.grab().save(str(ROOT / 'artifacts/cmed_resultado_estreito.png'))

    def test_03_each_action_uses_its_complete_value(self):
        labels = (self.result.name, self.result.presentation, self.result.lab,
                  self.result.reg, self.result.pmc, self.result.pmvg)
        for (field, button), value in zip(self.result.copy_field_buttons.items(), labels):
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
            self.assertEqual(self.calls[-1], (field, value.text()))
            self.assertEqual(button.accessibleName(), f'Copiar {field}')
        self.result.copy_summary_button.click()
        self.assertEqual(self.calls[-1], 'resumo')

    def test_04_theme_changes_keep_text_and_icons_readable(self):
        self.settle(980)
        for dark, background in ((True, None), (False, None), (True, '#416753'), (False, '#eee0cc')):
            with self.subTest(dark=dark, background=background):
                app.setStyleSheet(stylesheet(dark, background))
                QTest.qWait(40)
                self.assert_readable_layout()
                for label in (self.result.name, self.result.pmc, self.result.pmc_info):
                    fg = label.palette().color(QPalette.ColorRole.WindowText).name()
                    for surface in ('surface', 'field'):
                        self.assertGreaterEqual(contrast(fg, app.theme_colors[surface]), 4.5)
                if not dark and background is None:
                    self.result.grab().save(str(ROOT / 'artifacts/cmed_resultado_claro.png'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
