"""
PBMS Tracker — Main Application Window
Modern, minimalist desktop interface with left sidebar navigation using
square buttons with rounded corners, stacked content pages, and settings persistence.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
from typing import Optional

from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPolygonF, QShortcut, QKeySequence
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QMainWindow, QMenu, QPushButton, QStackedWidget, QStatusBar, QSystemTrayIcon, QVBoxLayout, QWidget

from plataforma_admin.legado.pbms.app.models import AppSettings
from plataforma_admin.legado.pbms.app.repositories import SettingsRepository
from plataforma_admin.legado.pbms.ui.pages.dashboard_page import DashboardPage
from plataforma_admin.legado.pbms.ui.pages.catalog_page import CatalogPage
from plataforma_admin.legado.pbms.ui.pages.settings_page import SettingsPage


# ---------------------------------------------------------------------------
# Minimalist Monochrome Icon Painter
# ---------------------------------------------------------------------------

def _draw_icon(name: str, size: int = 22, color: Optional[QColor] = None) -> QPixmap:
    """
    Draws a minimalist monochrome line-art icon onto a transparent QPixmap.
    Supported names: 'home', 'list', 'settings'.
    """
    if color is None:
        color = QColor("#8B949E")

    px = QPixmap(size, size)
    px.fill(Qt.GlobalColor.transparent)

    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    sw = max(1.5, size * 0.075)
    pen = QPen(color, sw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    m = s * 0.10

    if name == "home":
        # Roof: triangle
        roof_h = s * 0.40
        roof_top = QPointF(s / 2, m)
        roof_l = QPointF(m, m + roof_h)
        roof_r = QPointF(s - m, m + roof_h)
        roof = QPolygonF([roof_top, roof_r, roof_l, roof_top])
        p.drawPolyline(roof)

        # Body: rectangle
        body_x = s * 0.22
        body_y = m + roof_h - sw / 2
        body_w = s - body_x * 2
        body_h = s - body_y - m
        p.drawRect(QRectF(body_x, body_y, body_w, body_h))

        # Door: centered rectangle at bottom
        door_w = body_w * 0.36
        door_h = body_h * 0.46
        door_x = s / 2 - door_w / 2
        door_y = body_y + body_h - door_h
        p.drawRect(QRectF(door_x, door_y, door_w, door_h))

    elif name == "list":
        # Three horizontal lines with small bullets/tags
        lx = m + s * 0.05
        rx = s - m - s * 0.05
        gap = (s - m * 2) / 3.2
        for i in range(3):
            y = m + gap * (i + 0.6)
            p.drawLine(QPointF(lx, y), QPointF(rx, y))

    elif name == "settings":
        # Gear: inner circle + teeth
        cx, cy = s / 2, s / 2
        r_inner = s * 0.20
        r_outer = s * 0.42 - sw
        p.drawEllipse(QRectF(cx - r_inner, cy - r_inner, r_inner * 2, r_inner * 2))

        import math
        n_teeth = 8
        for i in range(n_teeth):
            angle = math.radians(360 / n_teeth * i)
            x1 = cx + math.cos(angle) * (r_inner + sw)
            y1 = cy + math.sin(angle) * (r_inner + sw)
            x2 = cx + math.cos(angle) * r_outer
            y2 = cy + math.sin(angle) * r_outer
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        p.drawEllipse(QRectF(cx - r_outer, cy - r_outer, r_outer * 2, r_outer * 2))

    p.end()
    return px


# ---------------------------------------------------------------------------
# Square Nav Button with Rounded Corners
# ---------------------------------------------------------------------------

class SquareNavButton(QPushButton):
    """
    Square navigation button with rounded corners and centered icon.
    No text label — clean, high-contrast, minimalist.
    """

    _BTN_SIZE = 44
    _ICON_SIZE = 22
    _RADIUS = 10

    def __init__(self, icon_name: str, tooltip: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._icon_name = icon_name
        self._accent = QColor("#D1DFEA")

        self.setCheckable(True)
        self.setFixedSize(self._BTN_SIZE, self._BTN_SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tooltip)
        self.setFlat(True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAccessibleName(tooltip)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._icon_lbl = QLabel(self)
        self._icon_lbl.setFixedSize(self._ICON_SIZE + 2, self._ICON_SIZE + 2)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self._icon_lbl, 0, Qt.AlignmentFlag.AlignCenter)

        self._apply_style()
        self._refresh_icon()

    def _apply_style(self) -> None:
        r = self._RADIUS
        self.setStyleSheet(f"""
            SquareNavButton {{
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: {r}px;
            }}
            SquareNavButton:hover:!checked {{
                background-color: #1F252E;
                border: 1px solid #2B323C;
                border-radius: {r}px;
            }}
            SquareNavButton:checked {{
                background-color: #D1DFEA;
                border: 1px solid #D1DFEA;
                border-radius: {r}px;
            }}
            SquareNavButton:focus {{
                border: 2px solid #7DB7F0;
            }}
        """)

    def _refresh_icon(self) -> None:
        if self.isChecked():
            color = QColor("#0D131A")  # Dark icon on light active pill
        else:
            color = QColor("#8B949E")  # Muted grey icon on transparent
        px = _draw_icon(self._icon_name, self._ICON_SIZE, color)
        self._icon_lbl.setPixmap(px)

    def set_active_color(self, accent: QColor) -> None:
        self._accent = accent
        self._apply_style()
        self._refresh_icon()

    def nextCheckState(self) -> None:
        super().nextCheckState()
        self._refresh_icon()


# ---------------------------------------------------------------------------
# Sidebar Widget
# ---------------------------------------------------------------------------

class Sidebar(QWidget):
    """
    Compact vertical sidebar with square rounded-corner buttons.
    """

    page_requested = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedWidth(64)
        self.setStyleSheet("""
            Sidebar {
                background-color: #111418;
                border-right: 1px solid #20252E;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(0)

        # 1. Top Logo (Custom PBMS App Icon)
        logo_lbl = QLabel(self)
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_lbl.setFixedSize(44, 40)
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "tray_icon.png"
        if icon_path.exists():
            pix = QPixmap(str(icon_path)).scaled(
                32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            logo_lbl.setPixmap(pix)
        else:
            logo_lbl.setPixmap(self._draw_logo(24))
        layout.addWidget(logo_lbl, 0, Qt.AlignmentFlag.AlignHCenter)

        layout.addSpacing(12)

        # 2. Nav Buttons (Separated by clean spacing)
        self._buttons: list[SquareNavButton] = []
        nav_items = [
            ("home",     "Aguardando Recebimento (Painel)", 0),
            ("list",     "Catálogo de Produtos e Fornecedores", 1),
            ("settings", "Configurações de Interface", 2),
        ]

        for icon_name, tooltip, idx in nav_items:
            btn = SquareNavButton(icon_name, tooltip, self)
            btn.clicked.connect(lambda checked, i=idx: self._on_nav(i))
            self._buttons.append(btn)
            layout.addWidget(btn, 0, Qt.AlignmentFlag.AlignHCenter)
            layout.addSpacing(10)

        layout.addStretch(1)

        # 3. Bottom Version Tag
        ver = QLabel("v1", self)
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        vf = QFont()
        vf.setPointSize(7)
        ver.setFont(vf)
        ver.setStyleSheet("color: #5A6578;")
        layout.addWidget(ver, 0, Qt.AlignmentFlag.AlignHCenter)

        self._set_active(0)

    @staticmethod
    def _draw_logo(size: int) -> QPixmap:
        px = QPixmap(size, size)
        px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#D1DFEA")
        arm = size * 0.28
        thick = size * 0.26
        cx, cy = size / 2.0, size / 2.0
        p.fillRect(QRectF(cx - arm - thick / 2, cy - thick / 2, arm * 2 + thick, thick), color)
        p.fillRect(QRectF(cx - thick / 2, cy - arm - thick / 2, thick, arm * 2 + thick), color)
        p.end()
        return px

    def _on_nav(self, index: int) -> None:
        self._set_active(index)
        self.page_requested.emit(index)

    def _set_active(self, index: int) -> None:
        for i, btn in enumerate(self._buttons):
            btn.setChecked(i == index)
            btn._refresh_icon()

    def navigate_to(self, index: int) -> None:
        self._set_active(index)
        self.page_requested.emit(index)

    def update_accent(self, accent_hex: str) -> None:
        acc = QColor(accent_hex)
        for btn in self._buttons:
            btn.set_active_color(acc)


# ---------------------------------------------------------------------------
# Main Window
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    """
    PBMS Tracker main application window.
    Features left sidebar with square rounded buttons and maximized listing area.
    """

    def __init__(
        self,
        conn: sqlite3.Connection,
        settings: AppSettings,
        settings_repo: SettingsRepository,
    ):
        super().__init__()
        self._conn = conn
        self._settings = settings
        self._settings_repo = settings_repo

        self.setWindowTitle("PBMS Tracker — Controle de Entradas e Reposições PBM")
        self.setMinimumSize(960, 600)

        # Set Application & Window Icon
        icon_ico = Path(__file__).resolve().parent.parent / "assets" / "icons" / "app_icon.ico"
        icon_png = Path(__file__).resolve().parent.parent / "assets" / "icons" / "app_icon.png"
        target_icon = icon_ico if icon_ico.exists() else icon_png
        if target_icon.exists():
            self._app_icon = QIcon(str(target_icon))
            self.setWindowIcon(self._app_icon)
        else:
            self._app_icon = QIcon()

        # Adaptive window sizing (~80% of available monitor geometry)
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            target_w = int(geo.width() * 0.80)
            target_h = int(geo.height() * 0.80)
            saved = self._settings_repo.get("window_geometry_saved", "0") == "1"
            w = min(settings.window_width if saved else target_w, geo.width())
            h = min(settings.window_height if saved else target_h, geo.height())
            self.resize(w, h)
            self.move(geo.x() + (geo.width() - w) // 2, geo.y() + (geo.height() - h) // 2)
            if settings.window_maximized:
                self.showMaximized()

        self._build_ui()
        self._setup_system_tray()
        self._connect_signals()
        self._setup_shortcuts()
        self._dashboard.filter_edit.setFocus()
        self._sidebar.update_accent(settings.accent_color)

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Left Sidebar Navigation
        self._sidebar = Sidebar(central)
        root_layout.addWidget(self._sidebar)

        # 2. Content Stack (Maximizing screen space)
        self._stack = QStackedWidget(central)
        root_layout.addWidget(self._stack, 1)

        # --- Pages ---
        self._dashboard = DashboardPage(parent=self._stack, conn=self._conn)
        self._catalog = CatalogPage(parent=self._stack, conn=self._conn)
        self._settings_page = SettingsPage(parent=self._stack, conn=self._conn)

        self._stack.addWidget(self._dashboard)      # index 0: Aguardando recebimento
        self._stack.addWidget(self._catalog)        # index 1: Cadastros
        self._stack.addWidget(self._settings_page)  # index 2: Ajustes

        # 3. Status Bar
        self._status_bar = QStatusBar(self)
        self._status_bar.setSizeGripEnabled(True)
        self.setStatusBar(self._status_bar)
        shortcut_hint = QLabel("Ctrl+1/2/3 páginas  ·  Ctrl+F busca  ·  Ctrl+N novo  ·  F5 atualizar", self)
        shortcut_hint.setProperty("class", "text-muted")
        self._status_bar.addPermanentWidget(shortcut_hint)
        self._status_bar.showMessage("Pronto.", 3000)

    def _connect_signals(self) -> None:
        # Sidebar page switching
        self._sidebar.page_requested.connect(self._show_page)

        # Dashboard notifications
        self._dashboard.item_added.connect(self._on_item_added)
        self._dashboard.item_received.connect(self._on_item_received)

        # Settings page: live theme updates
        self._settings_page.settings_applied.connect(self._on_settings_applied)

    def _setup_shortcuts(self) -> None:
        shortcuts = {
            "Ctrl+1": lambda: self._sidebar.navigate_to(0),
            "Ctrl+2": lambda: self._sidebar.navigate_to(1),
            "Ctrl+3": lambda: self._sidebar.navigate_to(2),
            "Ctrl+F": self._focus_search,
            "Ctrl+N": self._new_entry,
            "F5": self._refresh_current_page,
            "Alt+1": lambda: self._select_catalog_tab(0),
            "Alt+2": lambda: self._select_catalog_tab(1),
        }
        self._shortcuts = []
        for sequence, callback in shortcuts.items():
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(callback)
            self._shortcuts.append(shortcut)

        for index, sequence in enumerate(("Ctrl+1", "Ctrl+2", "Ctrl+3")):
            button = self._sidebar._buttons[index]
            button.setToolTip(f"{button.toolTip()} ({sequence})")

    def _show_page(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        if index == 0:
            self._dashboard.filter_edit.setFocus()
        elif index == 1:
            self._catalog.refresh_current_tab()
            self._catalog.current_search_edit().setFocus()
        else:
            self._settings_page.dark_radio.setFocus()

    def _focus_search(self) -> None:
        if self._stack.currentIndex() == 0:
            self._dashboard.filter_edit.setFocus()
            self._dashboard.filter_edit.selectAll()
        elif self._stack.currentIndex() == 1:
            edit = self._catalog.current_search_edit()
            edit.setFocus()
            edit.selectAll()

    def _new_entry(self) -> None:
        if self._stack.currentIndex() == 0:
            self._dashboard.open_search_dialog()
        elif self._stack.currentIndex() == 1:
            self._catalog.open_new_entry()

    def _refresh_current_page(self) -> None:
        if self._stack.currentIndex() == 0:
            self._dashboard.refresh_pending_items()
        elif self._stack.currentIndex() == 1:
            self._catalog.refresh_current_tab()

    def _select_catalog_tab(self, index: int) -> None:
        if self._stack.currentIndex() == 1:
            self._catalog.tabs.setCurrentIndex(index)
            self._catalog.current_search_edit().setFocus()

    def _setup_system_tray(self) -> None:
        """Configures the system tray icon with context menu and notifications."""
        self._tray_icon = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        icon_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "tray_icon.png"
        icon_ico = Path(__file__).resolve().parent.parent / "assets" / "icons" / "app_icon.ico"

        if icon_path.exists():
            tray_qicon = QIcon(str(icon_path))
        elif icon_ico.exists():
            tray_qicon = QIcon(str(icon_ico))
        else:
            tray_qicon = self.windowIcon()

        self._tray_icon = QSystemTrayIcon(tray_qicon, self)
        self._tray_icon.setToolTip("PBMS Tracker — Controle de Entradas e Reposições PBM")

        # Context menu
        tray_menu = QMenu(self)

        open_action = QAction("Abrir PBMS Tracker", self)
        open_action.triggered.connect(self._restore_and_activate)
        tray_menu.addAction(open_action)

        tray_menu.addSeparator()

        dash_action = QAction("Aguardando Recebimento (Painel)", self)
        dash_action.triggered.connect(lambda: self._navigate_from_tray(0))
        tray_menu.addAction(dash_action)

        catalog_action = QAction("Catálogo de Produtos e Fornecedores", self)
        catalog_action.triggered.connect(lambda: self._navigate_from_tray(1))
        tray_menu.addAction(catalog_action)

        settings_action = QAction("Configurações", self)
        settings_action.triggered.connect(lambda: self._navigate_from_tray(2))
        tray_menu.addAction(settings_action)

        tray_menu.addSeparator()

        quit_action = QAction("Sair", self)
        quit_action.triggered.connect(self._quit_application)
        tray_menu.addAction(quit_action)

        self._tray_icon.setContextMenu(tray_menu)
        self._tray_icon.activated.connect(self._on_tray_activated)

        self._tray_icon.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """Handles user interaction with the system tray icon."""
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.isMinimized() or not self.isVisible():
                self._restore_and_activate()
            else:
                self.activateWindow()

    def _restore_and_activate(self) -> None:
        """Restores window from minimized or background state and brings to front."""
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def _navigate_from_tray(self, page_index: int) -> None:
        """Switches to the requested page and restores the window."""
        self._sidebar.navigate_to(page_index)
        self._restore_and_activate()

    def _quit_application(self) -> None:
        """Gracefully closes window and exits application."""
        if hasattr(self, "_tray_icon") and self._tray_icon:
            self._tray_icon.hide()
        self.close()

    def show_tray_message(self, title: str, message: str, msecs: int = 4000) -> None:
        """Displays a native system tray notification balloon if available."""
        if hasattr(self, "_tray_icon") and self._tray_icon and self._tray_icon.isVisible():
            self._tray_icon.showMessage(
                title,
                message,
                QSystemTrayIcon.MessageIcon.Information,
                msecs,
            )

    def _on_item_added(self, item: object) -> None:
        name = getattr(getattr(item, "product", None), "description", "Produto")
        self._status_bar.showMessage(f"✔ «{name}» adicionado à fila de reposição.", 4000)
        self.show_tray_message("Fila de Reposição PBM", f"«{name}» adicionado à fila.")

    def _on_item_received(self, history: object) -> None:
        self._catalog.history_page.refresh()
        product = getattr(history, "product", None)
        name = getattr(product, "description", "Produto") if product else "Produto"
        wait = getattr(history, "wait_days", 0)
        self._status_bar.showMessage(
            f"✔ Recebimento de «{name}» confirmado após {wait} dia(s).", 5000
        )
        self.show_tray_message("Recebimento Confirmado", f"«{name}» recebido após {wait} dia(s).")

    def _on_settings_applied(self, theme: str, accent: str, font_size: int) -> None:
        """Called by SettingsPage when theme settings change."""
        self._sidebar.update_accent(accent)

        self._settings.theme = theme
        self._settings.accent_color = accent
        self._settings.font_size = font_size

        self._status_bar.showMessage("Configurações aplicadas e salvas.", 3000)

    def closeEvent(self, event) -> None:
        """Save window geometry upon closing and hide tray icon."""
        if hasattr(self, "_tray_icon") and self._tray_icon:
            self._tray_icon.hide()

        if not self.isMaximized():
            self._settings.window_width = self.width()
            self._settings.window_height = self.height()
            self._settings.window_maximized = False
        else:
            self._settings.window_maximized = True

        try:
            self._settings_repo.save_app_settings(self._settings)
            self._settings_repo.set("window_geometry_saved", "1")
        except Exception:
            pass

        super().closeEvent(event)

    def navigate_to_catalog(self) -> None:
        """Programmatically switch to the Catalog page."""
        self._sidebar.navigate_to(1)

    def show_status(self, message: str, timeout_ms: int = 4000) -> None:
        self._status_bar.showMessage(message, timeout_ms)
