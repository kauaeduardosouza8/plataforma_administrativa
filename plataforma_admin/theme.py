import json
import re

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication, QWidget
from .appearance import DEFAULT_FONT_SCALE, colors, contrast, normalize_font_scale, readable, text_on
from .task_appearance import task_stylesheet
from .interface_qss import interface_stylesheet
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from pathlib import Path

ACCENT = '#5b8cff'
FONT_SIZE = re.compile(r'(\bfont-size\s*:\s*)(\d+(?:\.\d+)?)(pt|px)\b')


def scale_font_sizes(qss, scale):
    if scale == DEFAULT_FONT_SCALE:
        return qss
    return FONT_SIZE.sub(
        lambda match: f'{match[1]}{float(match[2]) * scale / 100:g}{match[3]}', qss
    )


def configure_fonts(app):
    # O plugin offscreen do Windows pode nao enumerar as fontes instaladas.
    for filename in ('segoeui.ttf', 'segoeuib.ttf', 'seguisym.ttf', 'seguiemj.ttf', 'georgia.ttf',
                     'bahnschrift.ttf', 'pala.ttf', 'consola.ttf', 'consolab.ttf'):
        path = Path('C:/Windows/Fonts') / filename
        if path.is_file():
            QFontDatabase.addApplicationFont(str(path))
    app.setFont(QFont('Segoe UI', 10))


def stylesheet(dark=True, background=None, accent=ACCENT, interface_style=None, font_scale=DEFAULT_FONT_SCALE):
    c = colors(dark, background, accent, interface_style)
    c['font_scale'] = normalize_font_scale(font_scale)
    bg, surface, field, text, muted, border = (c[k] for k in ('bg','surface','field','text','muted','border'))
    accent = c['accent']
    qss = f'''/* plataforma */
    /* colors:{json.dumps(c)} */
    QWidget {{ color:{text}; font-family:"Segoe UI"; font-size:10pt; }}
    QMainWindow, #shell, #hub {{ background:{bg}; }}
    QWidget#moduleWorkspace, QWidget#moduleContent {{ background:{bg}; }}
    QFrame#platformHeader {{ background:{surface}; border-bottom:1px solid {border}; }}
    QFrame#moduleHeader {{ background:{surface}; border-bottom:1px solid {border}; }}
    QFrame#moduleRail {{ background:{field}; border-right:1px solid {border}; }}
    QLabel#moduleTitle {{ font-size:12pt; font-weight:600; }}
    QLabel#moduleSection {{ color:{muted}; }}
    QLabel#pageTitle {{ font-size:15pt; font-weight:600; }}
    QLabel#pageSubtitle, QLabel#Subtitle, QLabel#sectionHint {{ color:{muted}; }}
    QPushButton#moduleNav {{ padding:5px; border:1px solid transparent;
        border-radius:6px; background:transparent; text-align:center; }}
    QPushButton#moduleNav:hover {{ border-color:{border}; background:{surface}; }}
    QPushButton#moduleNav:checked {{ background:{surface}; border-color:{accent}; }}
    QPushButton#moduleNav:focus {{ border-color:{accent}; }}
    QFrame#moduleCard, QFrame[card="true"], QFrame[summary_box="true"], QGroupBox {{
        background:{surface}; border:1px solid {border}; border-radius:9px; }}
    QLabel {{ background:transparent; }}
    QLabel#muted {{ color:{muted}; }}
    QLabel#hubTitle {{ font-size:21pt; font-weight:700; }}
    QLabel#cardTitle {{ font-size:13pt; font-weight:600; }}
    QLabel#cardArrow {{ font-size:20pt; color:{muted}; }}
    QPushButton#moduleCard {{ background:{surface}; border:1px solid {border};
        border-radius:9px; padding:0; text-align:left; }}
    QPushButton#moduleCard:hover, QPushButton#moduleCard:focus {{ border:2px solid {accent}; }}
    QPushButton#moduleCard:pressed {{ background:{field}; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QComboBox {{
        background:{field}; color:{text}; border:1px solid {border}; border-radius:5px; padding:6px; selection-background-color:{accent}; }}
    QPushButton, QToolButton {{ background:{surface}; color:{text}; border:1px solid {border}; border-radius:6px; padding:7px 11px; }}
    QPushButton:hover, QToolButton:hover {{ border-color:{accent}; }}
    QPushButton:disabled {{ color:{muted}; }}
    QPushButton[primary="true"], QPushButton#primary {{ background:{accent}; color:{c["accent_text"]}; border:0; }}
    QPushButton#cardActionBtn, QPushButton#cardDeleteBtn {{ padding:1px 3px; font-size:8pt; border-radius:4px; }}
    QToolButton#copyBarcodeButton {{ padding:1px; }}
    QFrame#cmedResult {{ background:{surface}; border:1px solid {border}; border-radius:9px; }}
    QFrame#cmedField {{ background:{field}; border:1px solid {border}; border-radius:6px; }}
    QFrame#cmedProductRow {{ background:transparent; border:0; }}
    QLabel#cmedCaption {{ color:{muted}; }}
    QLabel#cmedProduct {{ font-size:16pt; font-weight:700; }}
    QLabel#cmedPrice {{ font-size:20pt; font-weight:700; }}
    QToolButton#cmedCopyButton {{ padding:4px; background:transparent; }}
    QFrame#usageMetric {{ background:{surface}; border:1px solid {border}; border-radius:9px; }}
    QLabel#usageMetricValue {{ font-size:22pt; font-weight:700; }}
    QLabel#usageMetricCaption {{ color:{muted}; }}
    QCheckBox::indicator {{ width:14px; height:14px; border:1px solid {border}; border-radius:3px; background:{field}; }}
    QCheckBox::indicator:checked {{ background:{accent}; border-color:{accent}; }}
    QTableWidget, QTableView, QListWidget, QTreeWidget {{ background:{surface}; alternate-background-color:{field};
        color:{text}; border:1px solid {border}; gridline-color:{border}; selection-background-color:{c["selection"]}; selection-color:{c["selection_text"]}; }}
    QHeaderView::section {{ background:{field}; color:{muted}; border:0; border-bottom:1px solid {border}; padding:7px; font-weight:600; }}
    QTabWidget::pane {{ border:0; border-top:1px solid {border}; background:{bg}; }}
    QTabBar::tab {{ background:{surface}; color:{muted}; border:1px solid {border}; border-bottom:0; padding:10px 18px; margin-right:3px;
        border-top-left-radius:7px; border-top-right-radius:7px; }}
    QTabBar::tab:selected {{ color:{text}; background:{field}; border-top:2px solid {accent}; }}
    QScrollArea {{ border:0; background:transparent; }}
    QScrollBar:vertical {{ background:{field}; width:10px; }}
    QScrollBar::handle:vertical {{ background:{border}; border-radius:5px; min-height:24px; }}
    QMenu {{ background:{surface}; color:{text}; border:1px solid {border}; }}
    QMenu::item:selected {{ background:{c["selection"]}; color:{c["selection_text"]}; }}
    QStatusBar {{ background:{surface}; color:{muted}; border-top:1px solid {border}; }}
    QDialog {{ background:{bg}; }}
    QToolTip {{ background:{surface}; color:{text}; border:1px solid {border}; padding:5px; }}
    ''' + task_stylesheet(c) + interface_stylesheet(c)
    return scale_font_sizes(qss, c['font_scale'])


class PlatformApplication(QApplication):
    """A paleta e o contraste pertencem à plataforma inteira."""
    def __init__(self, argv):
        super().__init__(argv)
        self.setWindowIcon(QIcon(str(Path(__file__).with_name('assets') / 'app_icon.ico')))
        self.theme_colors = colors()
        self.installEventFilter(self)

    def adapt_inline_style(self, widget):
        qss = widget.styleSheet()
        if not qss:
            return
        last = widget.property('_platform_inline_adjusted')
        original = widget.property('_platform_inline_original') if qss == last else qss
        if not isinstance(original, str):
            original = qss
        bg_match = re.search(r'(?:background-color|background)\s*:\s*(#[0-9a-fA-F]{3,6}|white|black)\b', original)
        bg = bg_match.group(1) if bg_match else self.theme_colors['bg']
        def replace(match):
            value = match.group(1)
            return 'color:' + readable(value, bg)
        adjusted = re.sub(r'(?<![\w-])color\s*:\s*(#[0-9a-fA-F]{3,6}|white|black)\b', replace, original)
        adjusted = scale_font_sizes(adjusted, self.theme_colors.get('font_scale', DEFAULT_FONT_SCALE))
        widget.setProperty('_platform_inline_original', original)
        widget.setProperty('_platform_inline_adjusted', adjusted)
        if adjusted != qss:
            widget.setStyleSheet(adjusted)

    def eventFilter(self, watched, event):
        if isinstance(watched, QWidget):
            if event.type() in (QEvent.Type.Polish, QEvent.Type.Show):
                self.adapt_inline_style(watched)
            elif event.type() == QEvent.Type.StyleChange:
                qss = watched.styleSheet()
                if qss != watched.property('_platform_inline_adjusted') and FONT_SIZE.search(qss):
                    QTimer.singleShot(0, watched, lambda: self.adapt_inline_style(watched))
        return super().eventFilter(watched, event)

    def setStyleSheet(self, qss):
        if not qss.startswith('/* plataforma */'):
            return
        if qss == self.styleSheet():
            return
        try:
            c = json.loads(qss.split('/* colors:', 1)[1].split(' */', 1)[0])
        except (IndexError, ValueError):
            c = colors()
        scale = c.get('font_scale', DEFAULT_FONT_SCALE)
        if scale != self.theme_colors.get('font_scale', DEFAULT_FONT_SCALE):
            font = QFont('Segoe UI')
            font.setPointSizeF(10 * scale / 100)
            self.setFont(font)
        self.theme_colors = c
        palette = QPalette()
        roles = {
            'Window': 'bg', 'Base': 'surface', 'AlternateBase': 'field', 'Button': 'surface',
            'WindowText': 'text', 'Text': 'text', 'ButtonText': 'text', 'Highlight': 'selection',
            'HighlightedText': 'selection_text', 'ToolTipBase': 'surface', 'ToolTipText': 'text',
            'PlaceholderText': 'muted',
        }
        for role, key in roles.items():
            palette.setColor(getattr(QPalette.ColorRole, role), QColor(c[key]))
        self.setPalette(palette)
        super().setStyleSheet(qss)
        for widget in self.allWidgets():
            self.adapt_inline_style(widget)
