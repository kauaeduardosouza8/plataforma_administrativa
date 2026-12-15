"""Estilos globais: contratos de paleta e diálogo, sem abrir bancos."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QDialog
from plataforma_admin.appearance import AppearanceDialog, colors, contrast
from plataforma_admin.style_catalog import STYLES, normalize_style, style_defaults
from plataforma_admin.theme import PlatformApplication, configure_fonts, stylesheet


class StyleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = PlatformApplication.instance() or PlatformApplication([])
        configure_fonts(cls.app)
        cls.app.setStyle('Fusion')

    def test_profiles_are_independent_and_invalid_style_recovers(self):
        first = style_defaults('atelie')
        first['appearance']['accent'] = '#000000'
        self.assertEqual(style_defaults('atelie')['appearance']['accent'], '#9d543e')
        self.assertEqual(normalize_style('inexistente'), 'aurora')
        self.assertEqual(normalize_style(['atelie']), 'aurora')

    def test_contrast_in_all_styles_modes_and_custom_backgrounds(self):
        for style in STYLES:
            defaults = style_defaults(style)['appearance']
            for dark in (True, False):
                for bg in (defaults['dark_background' if dark else 'light_background'],
                           '#ffffff', '#000000', '#0080c0', '#e2eef0', '#191521'):
                    c = colors(dark, bg, defaults['accent'], style)
                    for fg in ('text', 'muted', 'danger', 'accent_ink'):
                        for surface in ('bg', 'surface', 'field', 'deep'):
                            self.assertGreaterEqual(contrast(c[fg], c[surface]), 4.5, (style, bg, fg, surface))
                    for fg, surface in (('nav_text', 'nav_bg'), ('nav_muted', 'nav_bg'),
                                        ('nav_active_text', 'nav_active'), ('hero_text', 'hero_bg'),
                                        ('hero_muted', 'hero_bg'), ('accent_text', 'accent'),
                                        ('selection_text', 'selection')):
                        self.assertGreaterEqual(contrast(c[fg], c[surface]), 4.5)
                    if 'chrome' in STYLES[style]:
                        self.assertGreaterEqual(contrast(c['chrome_accent'], c['nav_bg']), 4.5, style)

    def test_dialog_switch_restore_cancel_and_save(self):
        initial = style_defaults('aurora')
        dialog = AppearanceDialog(True, initial['appearance'], interface_style='aurora')
        self.addCleanup(dialog.deleteLater)
        dialog.fields['accent'].setText('#123456')
        dialog.style_combo.setCurrentIndex(dialog.style_combo.findData('atelie'))
        self.assertEqual(dialog.mode.currentIndex(), 1)
        self.assertEqual(dialog.fields['accent'].text(), '#9d543e')
        dialog.style_combo.setCurrentIndex(dialog.style_combo.findData('aurora'))
        self.assertEqual(dialog.fields['accent'].text(), '#123456')
        dialog.restore_style_button.click()
        self.assertEqual(dialog.fields['accent'].text(), '#a8b4ff')
        dialog.fields['accent'].setText('inválido')
        dialog.accept()
        self.assertNotEqual(dialog.result(), QDialog.DialogCode.Accepted)
        dialog.restore_style_button.click()
        dialog.accept()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.preferences, initial['appearance'])
        self.assertEqual(initial, style_defaults('aurora'))

    def test_stylesheet_sets_global_palette_and_style(self):
        for style in STYLES:
            profile = style_defaults(style)
            prefs = profile['appearance']
            bg = prefs['dark_background' if profile['dark'] else 'light_background']
            self.app.setStyleSheet(stylesheet(profile['dark'], bg, prefs['accent'], style))
            self.assertEqual(self.app.theme_colors['interface_style'], style)
            self.assertEqual(self.app.theme_colors['bg'], bg)


if __name__ == '__main__':
    unittest.main(verbosity=2)
