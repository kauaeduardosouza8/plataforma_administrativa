from __future__ import annotations

import re


DEFAULT_THEME = "dark"
DEFAULT_ACCENT = "#AFC0D8"
DEFAULT_FONT_SIZE = 13
MIN_FONT_SIZE = 11
MAX_FONT_SIZE = 18
DEFAULT_LIST_FONT_SIZE = 12
MIN_LIST_FONT_SIZE = 10
MAX_LIST_FONT_SIZE = 15
FONT_SIZE_PRESETS = (
    ("Compacto", 12),
    ("Padrão", 13),
    ("Ampliado", 15),
    ("Extra grande", 17),
)
LIST_FONT_SIZE_PRESETS = (
    ("Muito compacto", 10),
    ("Compacto", 11),
    ("Padrão", 12),
    ("Ampliado", 14),
)
ACCENT_PRESETS = (
    ("Azul suave", "#AFC0D8"),
    ("Azul", "#6EA8FE"),
    ("Verde", "#79C59A"),
    ("Roxo", "#A78BFA"),
    ("Laranja", "#F2A65A"),
    ("Vermelho", "#D9777D"),
)


PALETTES = {
    "dark": {
        "background": "#181A1D", "navigation": "#222427", "panel": "#24262A",
        "panel_alt": "#303238", "input": "#202226", "table": "#222428",
        "table_alt": "#26282D", "header": "#36383D", "text": "#F5F7FA",
        "muted": "#B8BDC7", "border": "#3B3E43", "border_strong": "#4A505A",
        "scroll": "#4A4D53",
    },
    "light": {
        "background": "#EEF1F5", "navigation": "#FFFFFF", "panel": "#FFFFFF",
        "panel_alt": "#E8EDF4", "input": "#F8FAFC", "table": "#FFFFFF",
        "table_alt": "#F5F7FA", "header": "#E3E8EF", "text": "#18202A",
        "muted": "#667085", "border": "#D4DAE3", "border_strong": "#B8C1CE",
        "scroll": "#AAB3C0",
    },
}


def normalize_accent(value: object) -> str:
    text = str(value).strip().upper()
    return text if re.fullmatch(r"#[0-9A-F]{6}", text) else DEFAULT_ACCENT


def normalize_font_size(value: object) -> int:
    try:
        size = int(str(value).strip())
    except (TypeError, ValueError):
        return DEFAULT_FONT_SIZE
    return max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, size))


def normalize_list_font_size(value: object) -> int:
    try:
        size = int(str(value).strip())
    except (TypeError, ValueError):
        return DEFAULT_LIST_FONT_SIZE
    return max(MIN_LIST_FONT_SIZE, min(MAX_LIST_FONT_SIZE, size))


def contrast_text_color(color: str) -> str:
    color = normalize_accent(color)
    red, green, blue = (int(color[index:index + 2], 16) for index in (1, 3, 5))
    luminance = (0.299 * red) + (0.587 * green) + (0.114 * blue)
    return "#111821" if luminance >= 155 else "#FFFFFF"


def build_stylesheet(
    theme: str,
    accent: str,
    font_size: int = DEFAULT_FONT_SIZE,
    list_font_size: int = DEFAULT_LIST_FONT_SIZE,
) -> str:
    theme = theme if theme in PALETTES else DEFAULT_THEME
    colors = PALETTES[theme]
    accent = normalize_accent(accent)
    font_size = normalize_font_size(font_size)
    list_font_size = normalize_list_font_size(list_font_size)
    accent_text = contrast_text_color(accent)
    small_size = max(10, font_size - 2)
    title_size = font_size + 8
    value_size = font_size + 6
    control_height = max(36, font_size + 23)
    tab_height = max(32, font_size + 17)
    icon_button_size = max(32, font_size + 17)
    badge_size = max(24, font_size + 11)
    table_padding = max(4, round(list_font_size * 0.45))
    header_padding = max(6, round(list_font_size * 0.55))
    return f"""
QWidget {{ color: {colors['text']}; font-family: "Segoe UI"; font-size: {font_size}px; }}
QMainWindow, QWidget#AppRoot {{ background: {colors['background']}; }}
QScrollArea#AppearanceScroll {{ background: transparent; border: none; }}
QScrollArea#AppearanceScroll > QWidget > QWidget {{ background: transparent; }}
QFrame#TopNavigation {{ background: {colors['navigation']}; border: 1px solid {colors['border']}; border-radius: 14px; }}
QFrame#VerticalDivider {{ background: {colors['border_strong']}; border: none; min-width: 1px; max-width: 1px; }}
QLabel#Eyebrow, QLabel#SectionLabel, QLabel#CardCaption {{ color: {accent}; font-size: {small_size}px; font-weight: 700; }}
QLabel#Title {{ color: {colors['text']}; font-size: {title_size}px; font-weight: 650; }}
QLabel#Subtitle, QLabel#MutedText, QLabel#SummaryText {{ color: {colors['muted']}; }}
QLabel#ListTitle {{ color: {colors['text']}; font-size: {font_size + 2}px; font-weight: 650; }}
QLabel#Badge {{ padding: 4px 10px; background: {colors['panel_alt']}; color: {colors['text']}; border: 1px solid {colors['border_strong']}; border-radius: 9px; font-weight: 650; }}
QPushButton#TopNavButton {{ min-height: {tab_height}px; padding: 0 14px; color: {colors['muted']}; background: transparent; border: none; border-radius: 9px; }}
QPushButton#TopNavButton:hover {{ color: {colors['text']}; background: {colors['panel_alt']}; }}
QPushButton#TopNavButton:checked {{ color: {accent_text}; background: {accent}; font-weight: 650; }}
QLabel#TopBadge {{ min-width: {badge_size}px; min-height: {badge_size}px; padding: 0 3px; background: {colors['panel_alt']}; color: {colors['text']}; border: 1px solid {colors['border_strong']}; border-radius: 8px; font-weight: 700; }}
QToolButton#IconNavButton {{ min-width: {icon_button_size}px; min-height: {icon_button_size}px; max-width: {icon_button_size}px; max-height: {icon_button_size}px; padding: 0; background: transparent; border: 1px solid transparent; border-radius: 8px; }}
QToolButton#IconNavButton:hover {{ background: {colors['panel_alt']}; border-color: {colors['border_strong']}; }}
QToolButton#IconNavButton:checked {{ background: {accent}; border-color: {accent}; }}
QFrame#Card {{ background: transparent; border: none; }}
QFrame#ContentCard {{ background: {colors['panel']}; border: 1px solid {colors['border']}; border-radius: 14px; }}
QLabel#CardValue {{ color: {colors['text']}; font-size: {value_size}px; font-weight: 650; }}
QPushButton {{ min-height: {control_height}px; padding: 0 16px; color: {colors['text']}; background: {colors['panel']}; border: 1px solid {colors['border_strong']}; border-radius: 9px; }}
QPushButton:hover {{ background: {colors['panel_alt']}; border-color: {accent}; }}
QPushButton:pressed {{ background: {colors['input']}; }}
QPushButton:checked {{ color: {accent_text}; background: {accent}; border-color: {accent}; font-weight: 650; }}
QPushButton#PrimaryButton {{ color: {accent_text}; background: {accent}; border-color: {accent}; font-weight: 650; }}
QPushButton#SuccessButton {{ color: #0B1B13; background: #79C59A; border-color: #79C59A; font-weight: 650; }}
QPushButton#DangerButton {{ color: #FFFFFF; background: #C9656B; border-color: #C9656B; font-weight: 650; }}
QLineEdit, QComboBox, QDateEdit, QTextEdit {{ color: {colors['text']}; background: {colors['input']}; border: 1px solid {colors['border_strong']}; border-radius: 8px; padding: 7px 10px; selection-background-color: {accent}; selection-color: {accent_text}; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus {{ border: 1px solid {accent}; }}
QLineEdit#SearchInput {{ min-height: {control_height - 2}px; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 28px; }}
QComboBox QAbstractItemView {{ background: {colors['panel']}; color: {colors['text']}; selection-background-color: {accent}; selection-color: {accent_text}; border: 1px solid {colors['border_strong']}; }}
QTableView, QTableWidget {{ background: {colors['table']}; alternate-background-color: {colors['table_alt']}; border: none; border-radius: 8px; gridline-color: transparent; selection-background-color: {accent}; selection-color: {accent_text}; font-size: {list_font_size}px; }}
QTableView::item, QTableWidget::item {{ padding: {table_padding}px; border-bottom: 1px solid {colors['border']}; }}
QHeaderView::section {{ color: {colors['text']}; background: {colors['header']}; border: none; border-right: 1px solid {colors['border']}; padding: {header_padding}px 6px; font-size: {list_font_size}px; font-weight: 600; }}
QScrollBar:vertical, QScrollBar:horizontal {{ background: {colors['input']}; width: 11px; height: 11px; margin: 0; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{ background: {colors['scroll']}; min-height: 28px; min-width: 28px; border-radius: 5px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QDialog {{ background: {colors['background']}; }}
QDialogButtonBox QPushButton {{ min-width: 104px; }}
QMessageBox {{ background: {colors['panel']}; }}
QStatusBar {{ color: {colors['muted']}; background: {colors['background']}; font-size: {small_size}px; }}
QToolTip {{ color: {colors['text']}; background: {colors['panel_alt']}; border: 1px solid {colors['border_strong']}; padding: 6px; }}
"""


DARK_STYLESHEET = build_stylesheet(DEFAULT_THEME, DEFAULT_ACCENT, DEFAULT_FONT_SIZE)
