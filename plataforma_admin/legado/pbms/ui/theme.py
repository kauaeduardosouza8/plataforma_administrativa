"""
PBMS Tracker — Theming Engine & Dynamic QSS Compiler
Supports light/dark palettes, customizable accent colors, font size scaling (8-20pt),
and smooth piecewise color interpolation for wait day badges.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple, Union

from PySide6.QtWidgets import QApplication


# ---------------------------------------------------------------------------
# Default Constants & Palettes
# ---------------------------------------------------------------------------

DEFAULT_THEME = "light"
DEFAULT_ACCENT = "#2563EB"
DEFAULT_FONT_SIZE = 10
MIN_FONT_SIZE = 8
MAX_FONT_SIZE = 20

PALETTES: Dict[str, Dict[str, str]] = {
    "light": {
        "BG_WINDOW": "#F4F6F9",
        "BG_PRIMARY": "#F4F6F9",
        "BG_SURFACE": "#FFFFFF",
        "BG_SECONDARY": "#FFFFFF",
        "BG_SURFACE_ALT": "#F8FAFC",
        "BG_HEADER": "#EDF2F7",
        "BG_INPUT": "#FFFFFF",
        "BG_HOVER": "#EDF2F7",
        "BG_SELECTED": "#E2E8F0",
        "TEXT_MAIN": "#1E293B",
        "TEXT_PRIMARY": "#1E293B",
        "TEXT_MUTED": "#64748B",
        "TEXT_SELECTED": "#0F172A",
        "BORDER_MAIN": "#CBD5E1",
        "BORDER_COLOR": "#CBD5E1",
        "BORDER_LIGHT": "#E2E8F0",
    },
    "dark": {
        "BG_WINDOW": "#111418",
        "BG_PRIMARY": "#111418",
        "BG_SURFACE": "#161a20",
        "BG_SECONDARY": "#161a20",
        "BG_SURFACE_ALT": "#12151b",
        "BG_HEADER": "#1a1f26",
        "BG_INPUT": "#101317",
        "BG_HOVER": "#1f242d",
        "BG_SELECTED": "#27374a",
        "TEXT_MAIN": "#f0f3f6",
        "TEXT_PRIMARY": "#f0f3f6",
        "TEXT_MUTED": "#8b949e",
        "TEXT_SELECTED": "#ffffff",
        "BORDER_MAIN": "#282e38",
        "BORDER_COLOR": "#2b323c",
        "BORDER_LIGHT": "#20252e",
    },
}

# Master QSS template covering all standard Qt widgets used in PBMS Tracker
MASTER_QSS_TEMPLATE = """
/* ==========================================================================
   PBMS Tracker Master Stylesheet
   Dynamically compiled for theme: {{THEME_NAME}}
   ========================================================================== */

QMainWindow, QWidget#centralWidget, QWidget#settingsContent, QDialog {
    background-color: {{BG_PRIMARY}};
    color: {{TEXT_PRIMARY}};
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Roboto", sans-serif;
    font-size: {{FONT_SIZE_BASE}};
}

QWidget {
    color: {{TEXT_PRIMARY}};
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Roboto", sans-serif;
    font-size: {{FONT_SIZE_BASE}};
}

/* --- Cards and Containers --- */
QFrame.card, QFrame.main_card, QGroupBox {
    background-color: {{BG_SECONDARY}};
    border: 1px solid {{BORDER_MAIN}};
    border-radius: 10px;
    padding: 14px;
}

QGroupBox {
    margin-top: {{GROUP_TITLE_SPACE}};
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 2px 8px;
    font-weight: 600;
    color: {{TEXT_PRIMARY}};
}

/* --- Push Buttons --- */
QPushButton {
    background-color: {{BG_HEADER}};
    color: {{TEXT_PRIMARY}};
    border: 1px solid {{BORDER_COLOR}};
    border-radius: 6px;
    padding: 6px 14px;
    font-size: {{FONT_SIZE_BASE}};
    font-weight: 500;
    min-height: 26px;
}

QPushButton:hover {
    background-color: {{BG_HOVER}};
    border-color: #384252;
}

QPushButton:pressed {
    background-color: {{BG_SELECTED}};
}

QPushButton:focus {
    border: 2px solid {{ACCENT_COLOR}};
}

QPushButton:disabled {
    opacity: 0.5;
    color: {{TEXT_MUTED}};
    background-color: {{BG_PRIMARY}};
    border-color: {{BORDER_LIGHT}};
}

/* Primary Action Buttons (Pill buttons em tom neutro suave com texto escuro) */
QPushButton.btn-primary,
QPushButton#primaryButton,
QPushButton[primary="true"] {
    background-color: {{ACCENT_COLOR}};
    color: {{ACCENT_TEXT}};
    border: 1px solid {{ACCENT_COLOR}};
    border-radius: 8px;
    font-weight: 600;
    padding: 6px 16px;
}

QPushButton.btn-primary:hover,
QPushButton#primaryButton:hover,
QPushButton[primary="true"]:hover {
    background-color: {{ACCENT_HOVER}};
    border-color: {{ACCENT_HOVER}};
}

QPushButton.btn-primary:pressed,
QPushButton#primaryButton:pressed,
QPushButton[primary="true"]:pressed {
    background-color: {{ACCENT_PRESSED}};
    border-color: {{ACCENT_PRESSED}};
}

QPushButton[primary="true"]:disabled, QPushButton[danger="true"]:disabled {
    background-color: {{BG_HEADER}};
    color: {{TEXT_MUTED}};
    border-color: {{BORDER_LIGHT}};
}

/* Danger Buttons */
QPushButton.btn-danger,
QPushButton[danger="true"] {
    background-color: transparent;
    color: #F87171;
    border: 1px solid #7F1D1D;
    border-radius: 6px;
    font-weight: 500;
}

QPushButton.btn-danger:hover,
QPushButton[danger="true"]:hover {
    background-color: rgba(239, 68, 68, 0.15);
    border-color: #EF4444;
}

/* --- Input Fields --- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {
    background-color: {{BG_INPUT}};
    color: {{TEXT_PRIMARY}};
    border: 1px solid {{BORDER_COLOR}};
    border-radius: 6px;
    padding: 6px 12px;
    font-size: {{FONT_SIZE_BASE}};
    min-height: 24px;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {
    border: 2px solid {{ACCENT_COLOR}};
    background-color: {{BG_INPUT}};
}

QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {
    background-color: {{BG_HOVER}};
    color: {{TEXT_MUTED}};
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid {{BORDER_LIGHT}};
}

/* --- Table Views & Headers --- */
QTableWidget, QTableView {
    background-color: {{BG_SECONDARY}};
    alternate-background-color: {{BG_SURFACE_ALT}};
    color: {{TEXT_PRIMARY}};
    border: 1px solid {{BORDER_MAIN}};
    border-radius: 6px;
    gridline-color: {{BORDER_LIGHT}};
    selection-background-color: {{BG_SELECTED}};
    selection-color: {{TEXT_SELECTED}};
    font-size: {{FONT_SIZE_BASE}};
}

QTableWidget:focus, QTableView:focus {
    border: 2px solid {{ACCENT_COLOR}};
}

QTableWidget::item, QTableView::item {
    padding: 3px 6px;
    border-bottom: 1px solid {{BORDER_LIGHT}};
}

QTableWidget::item:selected, QTableView::item:selected {
    background-color: {{BG_SELECTED}};
    color: {{TEXT_SELECTED}};
}

QHeaderView {
    background-color: {{BG_HEADER}};
    color: {{TEXT_PRIMARY}};
}

QHeaderView::section {
    background-color: {{BG_HEADER}};
    color: {{TEXT_PRIMARY}};
    font-weight: bold;
    font-size: {{FONT_SIZE_BASE}};
    border: none;
    border-bottom: 2px solid {{BORDER_MAIN}};
    border-right: 1px solid {{BORDER_LIGHT}};
    padding: 5px 8px;
}

QHeaderView::section:checked {
    color: {{TEXT_PRIMARY}};
}

/* --- Tab Widget --- */
QTabWidget::pane {
    border: 1px solid {{BORDER_MAIN}};
    background-color: {{BG_SECONDARY}};
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background-color: {{BG_HEADER}};
    color: {{TEXT_MUTED}};
    padding: 8px 18px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 500;
    margin-right: 4px;
    font-size: {{FONT_SIZE_BASE}};
}

QTabBar::tab:hover {
    background-color: {{BG_HOVER}};
    color: {{TEXT_PRIMARY}};
}

QTabBar::tab:selected {
    background-color: {{BG_SECONDARY}};
    color: {{TEXT_PRIMARY}};
    border-bottom: 2px solid {{ACCENT_COLOR}};
    font-weight: 600;
}

QTabBar::tab:focus, QRadioButton:focus, QSlider:focus {
    border: 2px solid {{ACCENT_COLOR}};
}

/* --- Labels & Status Bar --- */
QLabel {
    color: {{TEXT_PRIMARY}};
    font-size: {{FONT_SIZE_BASE}};
}

QLabel.text-muted {
    color: {{TEXT_MUTED}};
    font-size: {{FONT_SIZE_SM}};
}

QStatusBar {
    background-color: {{BG_SECONDARY}};
    color: {{TEXT_MUTED}};
    border-top: 1px solid {{BORDER_LIGHT}};
    font-size: {{FONT_SIZE_SM}};
}

/* --- Scroll Bars --- */
QScrollBar:vertical {
    background: {{BG_PRIMARY}};
    width: 10px;
    margin: 0px;
}

QScrollBar::handle:vertical {
    background: {{BORDER_COLOR}};
    min-height: 24px;
    border-radius: 5px;
}

QScrollBar::handle:vertical:hover {
    background: {{ACCENT_COLOR}};
}

QScrollBar:horizontal {
    background: {{BG_PRIMARY}};
    height: 10px;
    margin: 0px;
}

QScrollBar::handle:horizontal {
    background: {{BORDER_COLOR}};
    min-width: 24px;
    border-radius: 5px;
}

QScrollBar::handle:horizontal:hover {
    background: {{ACCENT_COLOR}};
}

QScrollBar::add-line, QScrollBar::sub-line {
    width: 0px;
    height: 0px;
}
"""


# ---------------------------------------------------------------------------
# Badge Color Linear Interpolation
# ---------------------------------------------------------------------------

def get_badge_color(wait_days: Union[int, float, None, str]) -> Tuple[str, str]:
    """
    Computes background and contrast text colors for wait day badges.
    Uses 2-segment piecewise linear interpolation in RGB space:
    - 0 days:   #A8D5A2 (soft pastel green: 168, 213, 162)
    - 5 days:   #EBC34B (warm amber yellow: 235, 195, 75)
    - 10+ days: #D9534F (danger alert red: 217, 83, 79)
    - Beyond 10 days: clamped to #D9534F.
    - Negative days: clamped to 0 days (#A8D5A2).

    Text color uses relative perceived luminance (WCAG compliance):
    - lum = 0.299 * R + 0.587 * G + 0.114 * B
    - lum > 140 -> #1E293B (dark slate)
    - lum <= 140 -> #FFFFFF (pure white)

    Returns:
        (background_hex, text_color_hex)
    """
    if wait_days is None:
        d = 0.0
    else:
        try:
            d = float(wait_days)
        except (ValueError, TypeError):
            d = 0.0

    if d <= 0.0:
        r, g, b = 168, 213, 162
    elif d <= 5.0:
        t = d / 5.0
        r = round(168 + 67.0 * t)
        g = round(213 - 18.0 * t)
        b = round(162 - 87.0 * t)
    elif d < 10.0:
        t = (d - 5.0) / 5.0
        r = round(235 - 18.0 * t)
        g = round(195 - 112.0 * t)
        b = round(75 + 4.0 * t)
    else:
        r, g, b = 217, 83, 79

    # Clamp bounds strictly between 0 and 255
    r = max(0, min(255, r))
    g = max(0, min(255, g))
    b = max(0, min(255, b))

    bg_color = f"#{r:02X}{g:02X}{b:02X}"
    text_color = contrasting_text(bg_color, "#1E293B")
    return bg_color, text_color


# Alias for plural naming compatibility
get_badge_colors = get_badge_color


# ---------------------------------------------------------------------------
# Accent Color Processing & Token Replacement
# ---------------------------------------------------------------------------

_HEX_COLOR_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def normalize_hex_color(hex_str: Any, fallback: str = DEFAULT_ACCENT) -> str:
    """
    Validates and normalizes hex color code (e.g. '#FFF' -> '#FFFFFF').
    Falls back to `fallback` if invalid or empty.
    """
    if not hex_str or not isinstance(hex_str, str):
        return fallback

    cleaned = hex_str.strip()
    if not _HEX_COLOR_RE.match(cleaned):
        return fallback

    if len(cleaned) == 4:  # #RGB format
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}".upper()
    return cleaned.upper()


def derive_accent_shades(accent_hex: str) -> Dict[str, str]:
    """
    Derives hover, pressed, and text colors from the primary accent hex.
    """
    norm = normalize_hex_color(accent_hex, DEFAULT_ACCENT)
    r = int(norm[1:3], 16)
    g = int(norm[3:5], 16)
    b = int(norm[5:7], 16)

    # Hover shade: 15% lighter
    r_h = min(255, int(r + (255 - r) * 0.15))
    g_h = min(255, int(g + (255 - g) * 0.15))
    b_h = min(255, int(b + (255 - b) * 0.15))
    hover_hex = f"#{r_h:02X}{g_h:02X}{b_h:02X}"

    # Pressed shade: 18% darker
    r_p = max(0, int(r * 0.82))
    g_p = max(0, int(g * 0.82))
    b_p = max(0, int(b * 0.82))
    pressed_hex = f"#{r_p:02X}{g_p:02X}{b_p:02X}"

    # Text contrast on accent button
    accent_text = contrasting_text(norm, "#0F172A")

    return {
        "ACCENT_COLOR": norm,
        "ACCENT_MAIN": norm,
        "ACCENT_HOVER": hover_hex,
        "ACCENT_PRESSED": pressed_hex,
        "ACCENT_TEXT": accent_text,
    }


def relative_luminance(hex_code: str) -> float:
    channels = [int(hex_code[i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def contrasting_text(background: str, preferred: str) -> str:
    """Prefer slate when readable; otherwise select the highest contrast color."""
    bg = relative_luminance(background)
    def contrast(color):
        fg = relative_luminance(color)
        return (max(bg, fg) + 0.05) / (min(bg, fg) + 0.05)
    if contrast(preferred) >= 4.5:
        return preferred
    return max(("#0F172A", "#FFFFFF", "#000000"), key=contrast)


# ---------------------------------------------------------------------------
# ThemeManager Class
# ---------------------------------------------------------------------------

class ThemeManager:
    """
    Central manager for PBMS Tracker visual styling.
    Provides palette lookup, QSS template compilation, font size clamping,
    and real-time application to QApplication without application restarts.
    """

    DEFAULT_THEME: str = DEFAULT_THEME
    DEFAULT_ACCENT: str = DEFAULT_ACCENT
    DEFAULT_FONT_SIZE: int = DEFAULT_FONT_SIZE
    MIN_FONT_SIZE: int = MIN_FONT_SIZE
    MAX_FONT_SIZE: int = MAX_FONT_SIZE
    PALETTES: Dict[str, Dict[str, str]] = PALETTES

    _current_theme: str = DEFAULT_THEME
    _current_accent: str = DEFAULT_ACCENT
    _current_font_size: int = DEFAULT_FONT_SIZE

    @staticmethod
    def get_badge_color(wait_days: Union[int, float, None, str]) -> Tuple[str, str]:
        """Returns (background_hex, text_color_hex) using piecewise interpolation."""
        return get_badge_color(wait_days)

    @staticmethod
    def get_badge_colors(wait_days: Union[int, float, None, str]) -> Tuple[str, str]:
        """Alias for get_badge_color."""
        return get_badge_color(wait_days)

    @classmethod
    def clamp_font_size(cls, font_size_pt: Union[int, float, str, None]) -> int:
        """Clamps font size strictly to [8, 20] pt range."""
        if font_size_pt is None:
            return cls.DEFAULT_FONT_SIZE
        try:
            val = int(font_size_pt)
        except (ValueError, TypeError):
            val = cls.DEFAULT_FONT_SIZE
        return max(cls.MIN_FONT_SIZE, min(cls.MAX_FONT_SIZE, val))

    @classmethod
    def compile_stylesheet(
        cls,
        theme_name: str = DEFAULT_THEME,
        accent_hex: str = DEFAULT_ACCENT,
        font_size_pt: int = DEFAULT_FONT_SIZE,
        template: Optional[str] = None,
    ) -> str:
        """
        Dynamically compiles a complete QSS stylesheet from master template.
        Replaces all palette tokens, derived accent states, and scaled font sizes.
        """
        theme_key = theme_name.lower().strip() if isinstance(theme_name, str) else DEFAULT_THEME
        if theme_key not in cls.PALETTES:
            theme_key = DEFAULT_THEME

        palette = cls.PALETTES[theme_key].copy()
        accent_tokens = derive_accent_shades(accent_hex)
        palette.update(accent_tokens)
        palette["THEME_NAME"] = theme_key
        palette["BORDER_FOCUS"] = accent_tokens["ACCENT_COLOR"]

        clamped_size = cls.clamp_font_size(font_size_pt)
        palette["GROUP_TITLE_SPACE"] = f"{clamped_size * 2}px"
        size_str = f"{clamped_size}pt"
        sm_size_str = f"{max(7, clamped_size - 2)}pt"
        lg_size_str = f"{min(22, clamped_size + 2)}pt"
        xl_size_str = f"{min(26, clamped_size + 5)}pt"

        qss = template if template is not None else MASTER_QSS_TEMPLATE

        # Replace font size tokens first (including {{FONT_SIZE}}pt combinations)
        qss = qss.replace("{{FONT_SIZE}}pt", size_str)
        qss = qss.replace("{{FONT_SIZE_PT}}", size_str)
        qss = qss.replace("{{FONT_SIZE_BASE}}", size_str)
        qss = qss.replace("{{FONT_SIZE_SM}}", sm_size_str)
        qss = qss.replace("{{FONT_SIZE_LG}}", lg_size_str)
        qss = qss.replace("{{FONT_SIZE_XL}}", xl_size_str)
        qss = qss.replace("{{FONT_SIZE}}", size_str)

        # Replace palette and accent tokens
        for token, val in palette.items():
            qss = qss.replace(f"{{{{{token}}}}}", val)

        return qss

    @classmethod
    def apply_theme(
        cls,
        theme_name: str = DEFAULT_THEME,
        accent_hex: str = DEFAULT_ACCENT,
        font_size_pt: int = DEFAULT_FONT_SIZE,
    ) -> str:
        """
        Compiles and applies stylesheet directly to QApplication.instance() in real-time.
        Updates application default font size and triggers widget polish.
        """
        qss = cls.compile_stylesheet(theme_name, accent_hex, font_size_pt)
        clamped_size = cls.clamp_font_size(font_size_pt)
        norm_accent = normalize_hex_color(accent_hex, cls.DEFAULT_ACCENT)
        theme_key = theme_name.lower().strip() if isinstance(theme_name, str) else cls.DEFAULT_THEME
        if theme_key not in cls.PALETTES:
            theme_key = cls.DEFAULT_THEME

        cls._current_theme = theme_key
        cls._current_accent = norm_accent
        cls._current_font_size = clamped_size

        if QApplication is not None:
            app = QApplication.instance()
            if app is not None:
                app.setStyleSheet(qss)
                try:
                    font = app.font()
                    font.setPointSize(clamped_size)
                    app.setFont(font)
                    from PySide6.QtGui import QFontMetrics
                    from PySide6.QtWidgets import QTableWidget
                    for table in app.allWidgets():
                        if isinstance(table, QTableWidget):
                            table.verticalHeader().setDefaultSectionSize(max(28, QFontMetrics(font).height() + 10))
                except Exception:
                    pass

                # Polish top level widgets to reapply dynamic properties
                try:
                    for top in app.topLevelWidgets():
                        if top.style() is not None:
                            top.style().unpolish(top)
                            top.style().polish(top)
                        top.update()
                except Exception:
                    pass

        return qss

    @classmethod
    def get_current_theme(cls) -> str:
        return cls._current_theme

    @classmethod
    def get_current_accent(cls) -> str:
        return cls._current_accent

    @classmethod
    def get_current_font_size(cls) -> int:
        return cls._current_font_size

    # Instance-level method delegates
    def compile(self, theme_name: str = DEFAULT_THEME, accent_hex: str = DEFAULT_ACCENT, font_size_pt: int = DEFAULT_FONT_SIZE) -> str:
        return self.compile_stylesheet(theme_name, accent_hex, font_size_pt)

    def apply(self, theme_name: str = DEFAULT_THEME, accent_hex: str = DEFAULT_ACCENT, font_size_pt: int = DEFAULT_FONT_SIZE) -> str:
        return self.apply_theme(theme_name, accent_hex, font_size_pt)
