"""
ui/theme.py - Organic Theme Engine & Stylesheets (Claro / Escuro + 5 Accents)
Sistema de Controle de Compras Convênios Corporativos
"""

from typing import Dict, Any

ACCENT_PALETTES: Dict[str, Dict[str, str]] = {
    "azul": {
        "name": "Azul",
        "primary": "#3B82F6",
        "primary_hover": "#2563EB",
        "primary_pressed": "#1D4ED8",
        "light_bg": "#EFF6FF",
        "dark_pill_bg": "#1E293B",
        "badge_border": "#60A5FA",
        "text_on_primary": "#FFFFFF",
    },
    "verde": {
        "name": "Verde",
        "primary": "#10B981",
        "primary_hover": "#059669",
        "primary_pressed": "#047857",
        "light_bg": "#ECFDF5",
        "dark_pill_bg": "#132A22",
        "badge_border": "#34D399",
        "text_on_primary": "#FFFFFF",
    },
    "roxo": {
        "name": "Roxo",
        "primary": "#8B5CF6",
        "primary_hover": "#7C3AED",
        "primary_pressed": "#6D28D9",
        "light_bg": "#F5F3FF",
        "dark_pill_bg": "#241B35",
        "badge_border": "#A78BFA",
        "text_on_primary": "#FFFFFF",
    },
    "laranja": {
        "name": "Laranja",
        "primary": "#F97316",
        "primary_hover": "#EA580C",
        "primary_pressed": "#C2410C",
        "light_bg": "#FFF7ED",
        "dark_pill_bg": "#2C1D14",
        "badge_border": "#FB923C",
        "text_on_primary": "#FFFFFF",
    },
    "cinza": {
        "name": "Cinza",
        "primary": "#64748B",
        "primary_hover": "#475569",
        "primary_pressed": "#334155",
        "light_bg": "#F3F4F6",
        "dark_pill_bg": "#1E2530",
        "badge_border": "#94A3B8",
        "text_on_primary": "#FFFFFF",
    },
}

THEME_BASES: Dict[str, Dict[str, str]] = {
    "claro": {
        "bg_main": "#F1F5F9",
        "bg_rail": "#FFFFFF",
        "bg_card": "#FFFFFF",
        "bg_surface": "#F8FAFC",
        "bg_input": "#F8FAFC",
        "border": "#E2E8F0",
        "border_strong": "#CBD5E1",
        "text_main": "#0F172A",
        "text_muted": "#64748B",
        "table_bg": "#FFFFFF",
        "table_header_bg": "#F1F5F9",
        "table_header_text": "#334155",
        "table_grid": "#E2E8F0",
        "table_select_bg": "#DBEAFE",
        "table_select_text": "#0F172A",
        "row_normal_bg": "#FFFFFF",
        "row_normal_fg": "#0F172A",
        "row_last_bg": "#FFE4E6",
        "row_last_fg": "#881337",
        "summary_label_bg": "#F1F5F9",
        "summary_value_bg": "#FFFFFF",
        "diff_neg_bg": "#FFE4E6",
        "diff_neg_fg": "#BE123C",
        "diff_pos_bg": "#DCFCE7",
        "diff_pos_fg": "#15803D",
        "rail_active_bg": "#0F172A",
        "rail_active_fg": "#FFFFFF",
        "rail_idle_fg": "#64748B",
        "pill_action_bg": "#0F172A",
        "pill_action_fg": "#FFFFFF",
        "pill_action_hover": "#1E293B",
        "scrollbar_bg": "#F1F5F9",
        "scrollbar_thumb": "#CBD5E1",
    },
    "escuro": {
        "bg_main": "#0D1117",
        "bg_rail": "#11161F",
        "bg_card": "#141B24",
        "bg_surface": "#19222E",
        "bg_input": "#0D1117",
        "border": "#222D3D",
        "border_strong": "#2E3C50",
        "text_main": "#E6EDF3",
        "text_muted": "#8B949E",
        "table_bg": "#11161F",
        "table_header_bg": "#18202C",
        "table_header_text": "#C9D1D9",
        "table_grid": "#212B3A",
        "table_select_bg": "#23344B",
        "table_select_text": "#FFFFFF",
        "row_normal_bg": "#11161F",
        "row_normal_fg": "#E6EDF3",
        "row_last_bg": "#2D1A23",
        "row_last_fg": "#FDA4AF",
        "summary_label_bg": "#18202C",
        "summary_value_bg": "#11161F",
        "diff_neg_bg": "#361923",
        "diff_neg_fg": "#FB7185",
        "diff_pos_bg": "#132D21",
        "diff_pos_fg": "#4ADE80",
        "rail_active_bg": "#DCE6F2",
        "rail_active_fg": "#0D1117",
        "rail_idle_fg": "#8B949E",
        "pill_action_bg": "#DCE6F2",
        "pill_action_fg": "#0D1117",
        "pill_action_hover": "#FFFFFF",
        "scrollbar_bg": "#11161F",
        "scrollbar_thumb": "#303E52",
    },
}


def get_theme_colors(theme: str = "escuro") -> Dict[str, str]:
    """Returns the semantic color dictionary for 'claro' or 'escuro'."""
    key = str(theme).strip().lower()
    if key not in THEME_BASES:
        key = "escuro"
    return THEME_BASES[key]


def create_mono_icon(name: str, color_hex: str = "#E6EDF3", size: int = 20):
    """
    Generates a pure, detail-free monochrome geometric QIcon using QPainter strokes.
    Supported names:
      'brand', 'home', 'list', 'settings', 'plus', 'user_plus',
      'chevron_left', 'chevron_right', 'arrow_right', 'backup'
    """
    from PySide6.QtGui import QPixmap, QPainter, QPen, QColor, QIcon, QPainterPath
    from PySide6.QtCore import QPointF, QRectF, Qt

    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pen = QPen(QColor(color_hex))
    pen.setWidthF(1.75)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)

    if name == "brand":
        # Minimalist rounded square outline with subtle horizontal division
        rect = QRectF(s * 0.18, s * 0.22, s * 0.64, s * 0.56)
        painter.drawRoundedRect(rect, 3.0, 3.0)
        painter.drawLine(QPointF(s * 0.18, s * 0.42), QPointF(s * 0.82, s * 0.42))

    elif name == "home":
        # Minimalist house outline (roof + walls, zero interior clutter)
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.48)
        path.lineTo(s * 0.50, s * 0.18)
        path.lineTo(s * 0.84, s * 0.48)
        painter.drawPath(path)

        walls = QPainterPath()
        walls.moveTo(s * 0.26, s * 0.44)
        walls.lineTo(s * 0.26, s * 0.80)
        walls.lineTo(s * 0.74, s * 0.80)
        walls.lineTo(s * 0.74, s * 0.44)
        painter.drawPath(walls)

    elif name == "list":
        # Three minimalist horizontal lines (identical to PBMS Tracker list icon)
        painter.drawLine(QPointF(s * 0.22, s * 0.30), QPointF(s * 0.78, s * 0.30))
        painter.drawLine(QPointF(s * 0.22, s * 0.50), QPointF(s * 0.78, s * 0.50))
        painter.drawLine(QPointF(s * 0.22, s * 0.70), QPointF(s * 0.78, s * 0.70))

    elif name == "settings":
        # Minimalist monochrome circle + inner dot/ring (clean geometric gear)
        outer = QRectF(s * 0.20, s * 0.20, s * 0.60, s * 0.60)
        inner = QRectF(s * 0.38, s * 0.38, s * 0.24, s * 0.24)
        painter.drawEllipse(outer)
        painter.drawEllipse(inner)

    elif name == "plus":
        painter.drawLine(QPointF(s * 0.50, s * 0.24), QPointF(s * 0.50, s * 0.76))
        painter.drawLine(QPointF(s * 0.24, s * 0.50), QPointF(s * 0.76, s * 0.50))

    elif name == "user_plus":
        # Minimalist head circle + shoulder arc + small plus
        painter.drawEllipse(QRectF(s * 0.22, s * 0.22, s * 0.28, s * 0.28))
        arc = QPainterPath()
        arc.moveTo(s * 0.14, s * 0.78)
        arc.quadTo(s * 0.36, s * 0.56, s * 0.58, s * 0.78)
        painter.drawPath(arc)
        painter.drawLine(QPointF(s * 0.76, s * 0.34), QPointF(s * 0.76, s * 0.58))
        painter.drawLine(QPointF(s * 0.64, s * 0.46), QPointF(s * 0.88, s * 0.46))

    elif name == "chevron_left":
        path = QPainterPath()
        path.moveTo(s * 0.62, s * 0.24)
        path.lineTo(s * 0.36, s * 0.50)
        path.lineTo(s * 0.62, s * 0.76)
        painter.drawPath(path)

    elif name == "chevron_right":
        path = QPainterPath()
        path.moveTo(s * 0.38, s * 0.24)
        path.lineTo(s * 0.64, s * 0.50)
        path.lineTo(s * 0.38, s * 0.76)
        painter.drawPath(path)

    elif name == "arrow_right":
        painter.drawLine(QPointF(s * 0.20, s * 0.50), QPointF(s * 0.78, s * 0.50))
        head = QPainterPath()
        head.moveTo(s * 0.58, s * 0.30)
        head.lineTo(s * 0.78, s * 0.50)
        head.lineTo(s * 0.58, s * 0.70)
        painter.drawPath(head)

    elif name == "backup":
        # Minimalist tray + down arrow
        painter.drawLine(QPointF(s * 0.50, s * 0.20), QPointF(s * 0.50, s * 0.62))
        arr = QPainterPath()
        arr.moveTo(s * 0.34, s * 0.48)
        arr.lineTo(s * 0.50, s * 0.64)
        arr.lineTo(s * 0.66, s * 0.48)
        painter.drawPath(arr)
        tray = QPainterPath()
        tray.moveTo(s * 0.20, s * 0.64)
        tray.lineTo(s * 0.20, s * 0.78)
        tray.lineTo(s * 0.80, s * 0.78)
        tray.lineTo(s * 0.80, s * 0.64)
        painter.drawPath(tray)

    elif name == "trash":
        # Minimalist trash bin outline
        painter.drawLine(QPointF(s * 0.22, s * 0.28), QPointF(s * 0.78, s * 0.28))
        painter.drawLine(QPointF(s * 0.38, s * 0.20), QPointF(s * 0.62, s * 0.20))
        bin_rect = QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.52)
        painter.drawRoundedRect(bin_rect, 2.0, 2.0)
        painter.drawLine(QPointF(s * 0.43, s * 0.42), QPointF(s * 0.43, s * 0.68))
        painter.drawLine(QPointF(s * 0.57, s * 0.42), QPointF(s * 0.57, s * 0.68))

    elif name in ("wallet", "saldo"):
        # Minimalist wallet / balance outline with clasp
        body_rect = QRectF(s * 0.14, s * 0.24, s * 0.72, s * 0.54)
        painter.drawRoundedRect(body_rect, 3.0, 3.0)
        clasp_rect = QRectF(s * 0.56, s * 0.41, s * 0.30, s * 0.20)
        painter.drawRoundedRect(clasp_rect, 2.0, 2.0)
        painter.drawEllipse(QRectF(s * 0.63, s * 0.48, s * 0.06, s * 0.06))

    painter.end()
    return QIcon(pix)


def compute_ui_scale(width: int = 1920, height: int = 1080) -> float:
    """
    Calculates a proportional, aspect-preserving UI scale factor for any monitor resolution.
    Prevents distortion or clipping of text and geometric shapes on compact (e.g. 1280x720, 1366x768)
    and high-resolution (e.g. 1920x1080, 2560x1440, 3840x2160) displays.
    """
    if width <= 0 or height <= 0:
        return 1.0
    # Base reference resolution is 1480x840; scale proportionally by the limiting dimension
    ratio_w = width / 1480.0
    ratio_h = height / 840.0
    raw_scale = min(ratio_w, ratio_h)
    return max(0.85, min(1.28, round(raw_scale, 3)))


def build_stylesheet(theme: str = "escuro", accent: str = "azul", scale: float = 1.0) -> str:
    """
    Constructs a complete organic QSS stylesheet dynamically according to theme, accent,
    and resolution scale factor (without distorting text or shapes).
    """
    theme_key = str(theme).strip().lower()
    if theme_key not in THEME_BASES:
        theme_key = "escuro"

    accent_key = str(accent).strip().lower()
    if accent_key not in ACCENT_PALETTES:
        accent_key = "azul"

    sc = max(0.82, min(1.35, float(scale or 1.0)))

    def px(val: float) -> int:
        return max(1, int(round(val * sc)))

    t = THEME_BASES[theme_key]
    a = ACCENT_PALETTES[accent_key]

    convenios_badge_bg = "#172554" if theme_key == "escuro" else "#DBEAFE"
    convenios_badge_fg = "#93C5FD" if theme_key == "escuro" else "#1E40AF"
    convenios_badge_bd = "#1E40AF" if theme_key == "escuro" else "#93C5FD"

    fap_badge_bg = "#143323" if theme_key == "escuro" else "#DCFCE7"
    fap_badge_fg = "#6EE7B7" if theme_key == "escuro" else "#166534"
    fap_badge_bd = "#065F46" if theme_key == "escuro" else "#86EFAC"

    return f"""
    /* Global Window & Base Typography */
    QMainWindow, QDialog {{
        background-color: {t["bg_main"]};
        color: {t["text_main"]};
        font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif;
        font-size: {px(13)}px;
    }}

    QWidget {{
        color: {t["text_main"]};
    }}

    /* Left Vertical Navigation Rail (PBMS Tracker Organic Style) */
    QFrame[nav_rail="true"] {{
        background-color: {t["bg_rail"]};
        border-right: 1px solid {t["border"]};
        border-radius: 0px;
    }}

    QPushButton[nav_btn="true"] {{
        background-color: transparent;
        color: {t["rail_idle_fg"]};
        border: none;
        border-radius: {px(12)}px;
        font-size: {px(18)}px;
        padding: 0px;
    }}

    QPushButton[nav_btn="true"]:hover {{
        background-color: {t["bg_surface"]};
        color: {t["text_main"]};
    }}

    QPushButton[nav_btn="true"][active="true"] {{
        background-color: {t["rail_active_bg"]};
        color: {t["rail_active_fg"]};
        font-weight: 700;
    }}

    /* Organic Rounded Cards & Panels */
    QFrame[card="true"], QGroupBox {{
        background-color: {t["bg_card"]};
        border: 1px solid {t["border"]};
        border-radius: {px(12)}px;
        padding: {px(8)}px;
    }}

    QFrame[table_panel="true"] {{
        background-color: {t["bg_card"]};
        border: 1px solid {t["border"]};
        border-radius: {px(12)}px;
    }}

    /* Headings & Text Roles */
    QLabel {{
        color: {t["text_main"]};
        background: transparent;
    }}

    QLabel[heading="true"] {{
        font-size: {px(16)}px;
        font-weight: 700;
        color: {t["text_main"]};
    }}

    QLabel[subtitle="true"] {{
        color: {t["text_muted"]};
        font-size: {px(12)}px;
    }}

    QLabel[comp_pill="true"] {{
        background-color: {t["bg_surface"]};
        color: {t["text_main"]};
        border: 1px solid {t["border_strong"]};
        border-radius: {px(8)}px;
        padding: {px(4)}px {px(10)}px;
        font-size: {px(11)}px;
        font-weight: 700;
        letter-spacing: 0.3px;
    }}

    QLabel[count_pill="true"] {{
        background-color: {t["bg_surface"]};
        color: {t["text_muted"]};
        border: 1px solid {t["border"]};
        border-radius: {px(9)}px;
        padding: {px(3)}px {px(8)}px;
        font-size: {px(11)}px;
        font-weight: 600;
    }}

    /* Buttons */
    QPushButton {{
        background-color: {t["bg_surface"]};
        color: {t["text_main"]};
        border: 1px solid {t["border_strong"]};
        border-radius: {px(9)}px;
        padding: {px(5)}px {px(10)}px;
        font-weight: 600;
        font-size: {px(11)}px;
    }}

    QPushButton:hover {{
        background-color: {t["border"]};
        border-color: {a["primary"]};
    }}

    QPushButton:pressed {{
        background-color: {t["border_strong"]};
    }}

    QPushButton[primary="true"] {{
        background-color: {a["primary"]};
        color: {a["text_on_primary"]};
        border: 1px solid {a["primary"]};
        border-radius: {px(9)}px;
        font-weight: 700;
        padding: {px(5)}px {px(12)}px;
    }}

    QPushButton[primary="true"]:hover {{
        background-color: {a["primary_hover"]};
        border-color: {a["primary_hover"]};
    }}

    QPushButton[primary="true"]:pressed {{
        background-color: {a["primary_pressed"]};
    }}

    QPushButton[soft_pill="true"] {{
        background-color: {t["pill_action_bg"]};
        color: {t["pill_action_fg"]};
        border: none;
        border-radius: {px(9)}px;
        font-weight: 700;
        padding: {px(5)}px {px(12)}px;
    }}

    QPushButton[soft_pill="true"]:hover {{
        background-color: {t["pill_action_hover"]};
    }}

    QPushButton[danger="true"] {{
        background-color: transparent;
        color: #F87171;
        border: 1px solid #7F1D1D;
        border-radius: {px(9)}px;
        padding: {px(5)}px {px(10)}px;
        font-weight: 700;
    }}

    QPushButton[danger="true"]:hover {{
        background-color: #7F1D1D;
        color: #FFFFFF;
    }}

    /* Header Balance Pill (Saldo Acumulado) */
    QPushButton[saldo_pill="true"] {{
        background-color: {t["bg_surface"]};
        color: {t["text_main"]};
        border: 1px solid {t["border_strong"]};
        border-radius: {px(9)}px;
        padding: {px(5)}px {px(10)}px;
        font-weight: 700;
        font-size: {px(11)}px;
    }}

    QPushButton[saldo_pill="true"][saldo_state="positive"] {{
        background-color: {t["diff_pos_bg"]};
        color: {t["diff_pos_fg"]};
        border: 1px solid {t["diff_pos_fg"]};
    }}

    QPushButton[saldo_pill="true"][saldo_state="negative"] {{
        background-color: {t["diff_neg_bg"]};
        color: {t["diff_neg_fg"]};
        border: 1px solid {t["diff_neg_fg"]};
    }}

    /* Organic Inputs & Selects */
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit {{
        background-color: {t["bg_input"]};
        color: {t["text_main"]};
        border: 1px solid {t["border_strong"]};
        border-radius: {px(9)}px;
        padding: {px(6)}px {px(12)}px;
        min-height: {px(22)}px;
    }}

    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus {{
        border: 1px solid {a["primary"]};
    }}

    QLineEdit:read-only, QLineEdit:disabled, QComboBox:disabled {{
        background-color: {t["bg_surface"]};
        color: {t["text_muted"]};
    }}

    QComboBox::drop-down {{
        border: none;
        width: {px(24)}px;
    }}

    QCheckBox {{
        spacing: {px(6)}px;
        color: {t["text_muted"]};
        font-weight: 500;
    }}

    /* Organic Tables */
    QTableWidget, QTableView {{
        background-color: {t["table_bg"]};
        color: {t["text_main"]};
        border: 1px solid {t["border"]};
        border-radius: {px(10)}px;
        gridline-color: {t["table_grid"]};
        selection-background-color: {t["table_select_bg"]};
        selection-color: {t["table_select_text"]};
        alternate-background-color: {t["bg_card"]};
        outline: none;
    }}

    QTableWidget::item {{
        padding: {px(4)}px {px(6)}px;
        border: none;
        border-bottom: 1px solid {t["table_grid"]};
    }}

    QTableWidget::item:selected {{
        background-color: {t["table_select_bg"]};
        color: {t["table_select_text"]};
        border: none;
        border-bottom: 1px solid {a["primary"]};
    }}

    QTableWidget::item:focus {{
        outline: none;
        border: none;
        border-bottom: 1px solid {a["primary"]};
    }}

    QHeaderView::section {{
        background-color: {t["table_header_bg"]};
        color: {t["table_header_text"]};
        border: none;
        border-bottom: 1px solid {t["border_strong"]};
        border-right: 1px solid {t["table_grid"]};
        padding: {px(8)}px {px(8)}px;
        font-weight: 700;
        font-size: {px(11)}px;
        letter-spacing: 0.3px;
    }}

    /* Footer Summary Boxes (TOTAL BR. / TOTAL LIQ. / Central TOTAL) */
    QFrame[summary_box="true"] {{
        background-color: {t["bg_card"]};
        border: 1px solid {t["border_strong"]};
        border-radius: {px(10)}px;
    }}

    QLabel[summary_label="true"] {{
        background-color: {t["summary_label_bg"]};
        color: {t["text_muted"]};
        font-weight: 700;
        font-size: {px(11)}px;
        border-right: 1px solid {t["border"]};
        padding: {px(4)}px {px(8)}px;
    }}

    QLabel[summary_header_center="true"] {{
        background-color: {t["summary_label_bg"]};
        color: {t["text_main"]};
        font-weight: 800;
        font-size: {px(11)}px;
        border-bottom: 1px solid {t["border"]};
        border-top-left-radius: {px(9)}px;
        border-top-right-radius: {px(9)}px;
    }}

    QLabel[summary_value="true"] {{
        background-color: {t["summary_value_bg"]};
        color: {t["text_main"]};
        font-weight: 700;
        font-size: {px(12)}px;
        padding: {px(4)}px {px(10)}px;
    }}

    QLineEdit[summary_input="true"] {{
        background-color: {t["summary_label_bg"]};
        color: {t["text_main"]};
        border: none;
        border-top: 1px solid {t["border"]};
        border-bottom: 1px solid {t["border"]};
        border-radius: 0px;
        font-weight: 700;
        font-size: {px(11)}px;
        padding: {px(2)}px {px(6)}px;
        min-height: {px(20)}px;
    }}

    QLabel[diff_state="negative"] {{
        background-color: {t["diff_neg_bg"]};
        color: {t["diff_neg_fg"]};
        font-weight: 800;
        font-size: {px(12)}px;
        border-bottom-left-radius: {px(9)}px;
        border-bottom-right-radius: {px(9)}px;
    }}

    QLabel[diff_state="positive"] {{
        background-color: {t["diff_pos_bg"]};
        color: {t["diff_pos_fg"]};
        font-weight: 800;
        font-size: {px(12)}px;
        border-bottom-left-radius: {px(9)}px;
        border-bottom-right-radius: {px(9)}px;
    }}

    /* Tabs (Hidden tab bar when using sidebar rail, clean pane) */
    QTabWidget::pane {{
        border: none;
        background-color: transparent;
        padding: 0px;
    }}

    QTabBar::tab {{
        background-color: {t["bg_card"]};
        color: {t["text_muted"]};
        border: 1px solid {t["border"]};
        border-radius: {px(8)}px;
        padding: {px(6)}px {px(14)}px;
        margin-right: {px(6)}px;
        font-weight: 600;
    }}

    QTabBar::tab:selected {{
        background-color: {a["primary"]};
        color: #FFFFFF;
        border-color: {a["primary"]};
    }}

    /* Company Badges */
    QLabel[badge="convenios"] {{
        background-color: {convenios_badge_bg};
        color: {convenios_badge_fg};
        border: 1px solid {convenios_badge_bd};
        border-radius: {px(6)}px;
        padding: {px(2)}px {px(10)}px;
        font-weight: 700;
        font-size: {px(11)}px;
    }}

    QLabel[badge="entidade_b"] {{
        background-color: {fap_badge_bg};
        color: {fap_badge_fg};
        border: 1px solid {fap_badge_bd};
        border-radius: {px(6)}px;
        padding: {px(2)}px {px(10)}px;
        font-weight: 700;
        font-size: {px(11)}px;
    }}

    /* Scrollbars */
    QScrollBar:vertical {{
        background-color: {t["scrollbar_bg"]};
        width: {px(8)}px;
        margin: 2px;
        border-radius: 4px;
    }}

    QScrollBar::handle:vertical {{
        background-color: {t["scrollbar_thumb"]};
        min-height: {px(24)}px;
        border-radius: 4px;
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}

    /* Status Bar */
    QStatusBar {{
        background-color: {t["bg_rail"]};
        color: {t["text_muted"]};
        border-top: 1px solid {t["border"]};
        font-size: {px(11)}px;
    }}
    """
