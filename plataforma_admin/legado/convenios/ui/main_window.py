"""
ui/main_window.py - Organic Main Application Shell with Resolution Adaptation & Window State Memory
Sistema de Controle de Compras Convênios Corporativos
"""

from typing import Optional, Union, List
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QStatusBar,
    QFrame,
    QDialog,
)
from PySide6.QtCore import Qt, QSize, QSettings, QByteArray
from PySide6.QtGui import QShortcut, QKeySequence, QCloseEvent, QResizeEvent

import plataforma_admin.legado.convenios.services as services
from plataforma_admin.legado.convenios.ui.theme import get_theme_colors, create_mono_icon, build_stylesheet, compute_ui_scale
from plataforma_admin.legado.convenios.ui.app_icon import load_app_icon
from plataforma_admin.legado.convenios.ui.competencia_view import CompetenciaView
from plataforma_admin.legado.convenios.ui.clientes_view import ClientesView, ClienteDialog
from plataforma_admin.legado.convenios.ui.config_view import ConfigView
from plataforma_admin.legado.convenios.ui.nova_venda_dialog import NovaVendaDialog


class MainWindow(QMainWindow):
    """
    Primary application shell featuring:
    - Left vertical navigation rail with pure monochrome detail-free icons (without registration buttons)
    - Automatic adaptation to any monitor resolution without distorting text or geometric shapes
    - Full window state memory (geometry, maximized state, position, active tab, and active competency)
    - Keyboard shortcuts for registering clients and switching listings/competencies
    - Side-by-side Convênios Corporativos spreadsheet workspace
    """

    def __init__(self, db_path: Optional[Union[str, Path]] = None):
        super().__init__()
        self.db_path = db_path
        self.nav_buttons: List[QPushButton] = []
        self._shortcuts: List[QShortcut] = []
        self._ui_scale: float = 1.0
        self._restoring_state: bool = True

        self.setWindowTitle("Controle Convênios Corporativos — Gestão de Compras e Conciliação")
        self.setWindowIcon(load_app_icon())

        # Adjust initial minimum size and default dimensions based on monitor resolution
        self._configurar_resolucao_monitor()

        # Root container (Horizontal: Left Icon Rail | Main Content Area)
        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # =====================================================================
        # 1. Left Vertical Icon Rail (Navigation Tabs Only — Registration Buttons Removed)
        # =====================================================================
        self.nav_rail = QFrame(self)
        self.nav_rail.setProperty("nav_rail", "true")
        rail_w = max(52, int(round(58 * self._ui_scale)))
        btn_s = max(38, int(round(42 * self._ui_scale)))
        ico_s = max(18, int(round(20 * self._ui_scale)))
        self.nav_rail.setFixedWidth(rail_w)

        rail_layout = QVBoxLayout(self.nav_rail)
        rail_layout.setContentsMargins(8, 12, 8, 12)
        rail_layout.setSpacing(10)

        # App Brand Badge at top of rail (monochrome geometric outline)
        self.logo_btn = QPushButton("", self.nav_rail)
        self.logo_btn.setFixedSize(btn_s, btn_s)
        self.logo_btn.setIconSize(QSize(btn_s - 2, btn_s - 2))
        self.logo_btn.setEnabled(False)
        self.logo_btn.setStyleSheet("background: transparent; border: none; padding: 0;")
        rail_layout.addWidget(self.logo_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        rail_layout.addSpacing(8)

        # Nav Button 0: Competência Mensal (Minimalist House Outline)
        self.btn_nav_home = QPushButton("", self.nav_rail)
        self.btn_nav_home.setProperty("nav_btn", "true")
        self.btn_nav_home.setProperty("active", "true")
        self.btn_nav_home.setFixedSize(btn_s, btn_s)
        self.btn_nav_home.setIconSize(QSize(ico_s, ico_s))
        self.btn_nav_home.setToolTip(
            "Listagem Mensal & Auditoria (Alt+1 | Ctrl+L para alternar listagem)"
        )
        self.btn_nav_home.clicked.connect(lambda: self._selecionar_aba(0))
        rail_layout.addWidget(self.btn_nav_home, 0, Qt.AlignmentFlag.AlignHCenter)
        self.nav_buttons.append(self.btn_nav_home)

        # Nav Button 1: Cadastro de Funcionários (Minimalist 3-Lines List Outline)
        self.btn_nav_clientes = QPushButton("", self.nav_rail)
        self.btn_nav_clientes.setProperty("nav_btn", "true")
        self.btn_nav_clientes.setProperty("active", "false")
        self.btn_nav_clientes.setFixedSize(btn_s, btn_s)
        self.btn_nav_clientes.setIconSize(QSize(ico_s, ico_s))
        self.btn_nav_clientes.setToolTip(
            "Listagem de Funcionários (Alt+2 | Ctrl+N para cadastrar cliente)"
        )
        self.btn_nav_clientes.clicked.connect(lambda: self._selecionar_aba(1))
        rail_layout.addWidget(self.btn_nav_clientes, 0, Qt.AlignmentFlag.AlignHCenter)
        self.nav_buttons.append(self.btn_nav_clientes)

        # Nav Button 2: Configurações & Backup (Minimalist Circle Outline)
        self.btn_nav_config = QPushButton("", self.nav_rail)
        self.btn_nav_config.setProperty("nav_btn", "true")
        self.btn_nav_config.setProperty("active", "false")
        self.btn_nav_config.setFixedSize(btn_s, btn_s)
        self.btn_nav_config.setIconSize(QSize(ico_s, ico_s))
        self.btn_nav_config.setToolTip("Configurações & Backup (Alt+3)")
        self.btn_nav_config.clicked.connect(lambda: self._selecionar_aba(2))
        rail_layout.addWidget(self.btn_nav_config, 0, Qt.AlignmentFlag.AlignHCenter)
        self.nav_buttons.append(self.btn_nav_config)

        rail_layout.addStretch()

        # Version label at bottom of rail (Registration buttons removed from left sidebar as requested)
        lbl_ver = QLabel("v1", self.nav_rail)
        lbl_ver.setProperty("subtitle", "true")
        lbl_ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rail_layout.addWidget(lbl_ver)

        root_layout.addWidget(self.nav_rail)

        # =====================================================================
        # 2. Main Workspace Stack (Synchronized QTabWidget with hidden tab bar)
        # =====================================================================
        content_wrapper = QWidget(self)
        content_layout = QVBoxLayout(content_wrapper)
        content_layout.setContentsMargins(6, 6, 6, 4)
        content_layout.setSpacing(0)

        self.tabs = QTabWidget(self)
        self.tabs.tabBar().setVisible(False)

        self.competencia_view = CompetenciaView(self, db_path=self.db_path)
        self.tabs.addTab(self.competencia_view, "Competência Mensal")

        self.clientes_view = ClientesView(self, db_path=self.db_path)
        self.tabs.addTab(self.clientes_view, "Cadastro de Funcionários")

        self.config_view = ConfigView(self, db_path=self.db_path)
        self.tabs.addTab(self.config_view, "Configurações & Backup")

        self.tabs.currentChanged.connect(self._on_tab_changed)
        content_layout.addWidget(self.tabs, 1)

        self.btn_saldo_header = self.competencia_view.btn_saldo_header

        root_layout.addWidget(content_wrapper, 1)

        # =====================================================================
        # 3. Bottom Status Bar with Keyboard Shortcut Hints
        # =====================================================================
        self.status_bar = QStatusBar(self)
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage(
            "Atalhos:  [Ctrl+N / F2] Cadastrar Cliente   •   "
            "[Alt+← / Alt+→] Alterar Mês   •   "
            "[Delete] Excluir Lançamento   •   "
            "[F6] Alternar Tabela Convênios/ENTIDADE_B   •   "
            "[Ctrl+L / F4] Alternar Tela   •   "
            "[F3] Nova Venda"
        )

        # Initialize monochrome icons, register keyboard shortcuts, and restore window state memory
        self._atualizar_icones_monocromaticos()
        self._registrar_atalhos_teclado()
        self._restaurar_estado_janela()
        self._restoring_state = False

    def _configurar_resolucao_monitor(self) -> None:
        """
        Detects the active monitor resolution and adjusts window dimensions and scale factor
        proportionally without distorting text or geometric shapes.
        """
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            avail_w, avail_h = avail.width(), avail.height()
            self._ui_scale = compute_ui_scale(avail_w, avail_h)

            min_w = min(900, max(760, int(avail_w * 0.62)))
            min_h = min(560, max(480, int(avail_h * 0.62)))
            self.setMinimumSize(min_w, min_h)

            target_w = min(avail_w - 24, max(min_w, int(avail_w * 0.88)))
            target_h = min(avail_h - 24, max(min_h, int(avail_h * 0.86)))
            self.resize(target_w, target_h)
        else:
            self._ui_scale = 1.0
            self.setMinimumSize(860, 520)
            self.resize(1320, 800)

        self._aplicar_escala_proporcional()

    def _aplicar_escala_proporcional(self) -> None:
        """Re-applies proportional stylesheet scaling for the current monitor/window resolution."""
        app = QApplication.instance()
        if not app:
            return
        try:
            tema = services.obter_configuracao("tema", default="escuro", db_path=self.db_path).lower()
            accent = services.obter_configuracao("cor_destaque", default="azul", db_path=self.db_path).lower()
        except Exception:
            tema = "escuro"
            accent = "azul"

        app.setStyleSheet(build_stylesheet(theme=tema, accent=accent, scale=self._ui_scale))

    def _restaurar_estado_janela(self) -> None:
        """
        Restores window state memory (size, position, maximized state, active tab, and competency)
        from both QSettings and SQLite configuracoes table, validating bounds against current monitor.
        """
        settings = QSettings("ENTIDADE A", "ControleConvênios")
        screen = self.screen() or QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None

        try:
            # 1. Restore active competency if saved
            saved_comp = (
                services.obter_configuracao("window_ultima_competencia", default="", db_path=self.db_path)
                or str(settings.value("window/ultima_competencia", "") or "")
            )
            if saved_comp and len(saved_comp) == 7 and "-" in saved_comp:
                self.competencia_view.carregar_competencia(saved_comp)

            # 2. Restore active tab
            saved_tab_str = (
                services.obter_configuracao("window_aba_ativa", default="", db_path=self.db_path)
                or str(settings.value("window/aba_ativa", "0") or "0")
            )
            if saved_tab_str.isdigit():
                tab_idx = int(saved_tab_str)
                if 0 <= tab_idx < self.tabs.count():
                    self._selecionar_aba(tab_idx)

            # 3. Restore geometry / dimensions / position
            geom_hex = services.obter_configuracao("window_geometry_hex", default="", db_path=self.db_path)
            restored_from_hex = False
            if geom_hex:
                ba = QByteArray.fromHex(geom_hex.encode("ascii"))
                if not ba.isEmpty():
                    restored_from_hex = self.restoreGeometry(ba)
            elif settings.contains("window/geometry"):
                geom_val = settings.value("window/geometry")
                if isinstance(geom_val, QByteArray) and not geom_val.isEmpty():
                    restored_from_hex = self.restoreGeometry(geom_val)

            if not restored_from_hex:
                w_str = services.obter_configuracao("window_width", default="", db_path=self.db_path)
                h_str = services.obter_configuracao("window_height", default="", db_path=self.db_path)
                x_str = services.obter_configuracao("window_x", default="", db_path=self.db_path)
                y_str = services.obter_configuracao("window_y", default="", db_path=self.db_path)
                if w_str.isdigit() and h_str.isdigit():
                    w, h = int(w_str), int(h_str)
                    if avail:
                        w = min(avail.width(), max(self.minimumWidth(), w))
                        h = min(avail.height(), max(self.minimumHeight(), h))
                    self.resize(w, h)
                if x_str.lstrip("-").isdigit() and y_str.lstrip("-").isdigit() and avail:
                    x, y = int(x_str), int(y_str)
                    if avail.left() <= x <= avail.right() - 120 and avail.top() <= y <= avail.bottom() - 120:
                        self.move(x, y)

            # Ensure window fits inside current monitor's available geometry
            if avail:
                cur_w = min(self.width(), avail.width())
                cur_h = min(self.height(), avail.height())
                if cur_w != self.width() or cur_h != self.height():
                    self.resize(cur_w, cur_h)
                if (
                    self.x() < avail.left() - 20
                    or self.y() < avail.top() - 20
                    or self.x() > avail.right() - 100
                    or self.y() > avail.bottom() - 100
                ):
                    # Center cleanly on current monitor
                    cx = avail.left() + (avail.width() - self.width()) // 2
                    cy = avail.top() + (avail.height() - self.height()) // 2
                    self.move(max(avail.left(), cx), max(avail.top(), cy))

            # 4. Restore maximized state
            is_max = (
                services.obter_configuracao("window_maximized", default="", db_path=self.db_path) == "1"
                or str(settings.value("window/maximized", "0")) == "1"
            )
            if is_max:
                self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)
        except Exception:
            pass

    def salvar_estado_janela(self) -> None:
        """
        Persists current window geometry, position, maximized state, active tab, and competency
        into both QSettings and SQLite configuracoes table.
        """
        if self._restoring_state:
            return
        try:
            settings = QSettings("ENTIDADE A", "ControleConvênios")
            geom_bytes = self.saveGeometry()
            state_bytes = self.saveState()
            geom_hex = bytes(geom_bytes.toHex()).decode("ascii")
            state_hex = bytes(state_bytes.toHex()).decode("ascii")
            is_max = "1" if self.isMaximized() else "0"
            normal_rect = self.normalGeometry() if self.isMaximized() else self.geometry()
            aba_str = str(self.tabs.currentIndex())
            comp_str = str(self.competencia_view.competencia_atual)

            settings.setValue("window/geometry", geom_bytes)
            settings.setValue("window/state", state_bytes)
            settings.setValue("window/maximized", is_max)
            settings.setValue("window/width", normal_rect.width())
            settings.setValue("window/height", normal_rect.height())
            settings.setValue("window/x", normal_rect.x())
            settings.setValue("window/y", normal_rect.y())
            settings.setValue("window/aba_ativa", aba_str)
            settings.setValue("window/ultima_competencia", comp_str)
            settings.sync()

            services.salvar_configuracao("window_geometry_hex", geom_hex, db_path=self.db_path)
            services.salvar_configuracao("window_state_hex", state_hex, db_path=self.db_path)
            services.salvar_configuracao("window_maximized", is_max, db_path=self.db_path)
            services.salvar_configuracao("window_width", str(normal_rect.width()), db_path=self.db_path)
            services.salvar_configuracao("window_height", str(normal_rect.height()), db_path=self.db_path)
            services.salvar_configuracao("window_x", str(normal_rect.x()), db_path=self.db_path)
            services.salvar_configuracao("window_y", str(normal_rect.y()), db_path=self.db_path)
            services.salvar_configuracao("window_aba_ativa", aba_str, db_path=self.db_path)
            services.salvar_configuracao("window_ultima_competencia", comp_str, db_path=self.db_path)
        except Exception:
            pass

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # Recompute proportional UI scale when window size or screen changes
        new_scale = compute_ui_scale(self.width(), self.height())
        if abs(new_scale - self._ui_scale) >= 0.02:
            self._ui_scale = new_scale
            rail_w = max(48, int(round(56 * self._ui_scale)))
            btn_s = max(36, int(round(40 * self._ui_scale)))
            self.nav_rail.setFixedWidth(rail_w)
            self.logo_btn.setFixedSize(btn_s, btn_s)
            self.logo_btn.setIconSize(QSize(btn_s - 2, btn_s - 2))
            for btn in self.nav_buttons:
                btn.setFixedSize(btn_s, btn_s)
            self._aplicar_escala_proporcional()
            if hasattr(self, "competencia_view"):
                self.competencia_view._ajustar_textos_resolucao()
                self.competencia_view._ajustar_largura_colunas_valor()
            if hasattr(self, "clientes_view"):
                self.clientes_view._ajustar_largura_colunas_clientes()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.salvar_estado_janela()
        super().closeEvent(event)

    def _obter_tema_ativo(self) -> str:
        try:
            return services.obter_configuracao("tema", default="escuro", db_path=self.db_path).lower()
        except Exception:
            return "escuro"

    def _atualizar_icones_monocromaticos(self) -> None:
        """Re-renders all monochrome vector icons to match the active theme and button state."""
        palette = get_theme_colors(self._obter_tema_ativo())
        idle_fg = palette["rail_idle_fg"]
        active_fg = palette["rail_active_fg"]
        self.logo_btn.setIcon(self.windowIcon())

        icon_names = ["home", "list", "settings"]
        for idx, btn in enumerate(self.nav_buttons):
            is_active = (self.tabs.currentIndex() == idx)
            color = active_fg if is_active else idle_fg
            btn.setIcon(create_mono_icon(icon_names[idx], color, 20))

    def _registrar_atalhos_teclado(self) -> None:
        """
        Configures global keyboard shortcuts for:
        1. Cadastrar clientes: Ctrl+N, F2
        2. Alterar de listagem (competência anterior / próxima): Alt+Left, Alt+Right, Ctrl+Left, Ctrl+Right, PageUp, PageDown
        3. Alternar entre tabelas Convênios Corporativos: F6, Ctrl+Tab
        4. Alternar entre tela de Listagem Mensal e Listagem de Clientes: Ctrl+L, F4, Alt+1, Alt+2, Alt+3
        5. Nova Venda: F3, Ctrl+Shift+N
        6. Buscar na listagem: Ctrl+F, F5
        """
        bindings = [
            # Cadastrar cliente
            ("Ctrl+N", self.abrir_novo_cliente),
            ("F2", self.abrir_novo_cliente),
            # Nova venda
            ("F3", self.abrir_nova_venda),
            ("Ctrl+Shift+N", self.abrir_nova_venda),
            # Alterar competência (mês anterior / próximo mês)
            ("Alt+Left", self._atalho_mes_anterior),
            ("Ctrl+Left", self._atalho_mes_anterior),
            ("PgUp", self._atalho_mes_anterior),
            ("Alt+Right", self._atalho_mes_proximo),
            ("Ctrl+Right", self._atalho_mes_proximo),
            ("PgDown", self._atalho_mes_proximo),
            # Alternar entre tabela Convênios e ENTIDADE_B
            ("F6", self._atalho_alternar_tabela_empresa),
            ("Ctrl+Tab", self._atalho_alternar_tabela_empresa),
            # Alternar entre Listagem Mensal e Listagem de Clientes
            ("Ctrl+L", self._atalho_alternar_aba_listagem),
            ("F4", self._atalho_alternar_aba_listagem),
            ("Alt+1", lambda: self._selecionar_aba(0)),
            ("Alt+2", lambda: self._selecionar_aba(1)),
            ("Alt+3", lambda: self._selecionar_aba(2)),
            # Focar busca
            ("Ctrl+F", self._atalho_focar_busca),
            ("F5", self._atalho_focar_busca),
        ]

        for seq, callback in bindings:
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(callback)
            self._shortcuts.append(sc)

    def _atalho_mes_anterior(self) -> None:
        if self.tabs.currentIndex() != 0:
            self._selecionar_aba(0)
        self.competencia_view._mes_anterior()
        self.salvar_estado_janela()
        self.status_bar.showMessage(
            f"Listagem alterada para: {self.competencia_view.comp_label.text()}", 3500
        )

    def _atalho_mes_proximo(self) -> None:
        if self.tabs.currentIndex() != 0:
            self._selecionar_aba(0)
        self.competencia_view._mes_proximo()
        self.salvar_estado_janela()
        self.status_bar.showMessage(
            f"Listagem alterada para: {self.competencia_view.comp_label.text()}", 3500
        )

    def _atalho_alternar_tabela_empresa(self) -> None:
        if self.tabs.currentIndex() != 0:
            self._selecionar_aba(0)
        self.competencia_view.alternar_foco_tabelas()

    def _atalho_alternar_aba_listagem(self) -> None:
        novo_idx = 1 if self.tabs.currentIndex() == 0 else 0
        self._selecionar_aba(novo_idx)
        nome_aba = "Listagem de Funcionários (Clientes)" if novo_idx == 1 else "Listagem de Competência Mensal"
        self.status_bar.showMessage(f"Visão alterada para: {nome_aba}", 3500)

    def _atalho_focar_busca(self) -> None:
        if self.tabs.currentIndex() == 0:
            self.competencia_view.busca_input.setFocus()
            self.competencia_view.busca_input.selectAll()
        elif self.tabs.currentIndex() == 1:
            self.clientes_view.busca_input.setFocus()
            self.clientes_view.busca_input.selectAll()

    def _selecionar_aba(self, index: int) -> None:
        self.tabs.setCurrentIndex(index)
        for idx, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", "true" if idx == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._atualizar_icones_monocromaticos()
        self.salvar_estado_janela()

    def _on_tab_changed(self, index: int) -> None:
        for idx, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", "true" if idx == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._atualizar_icones_monocromaticos()

        if index == 0:
            self.competencia_view.carregar_competencia(self.competencia_view.competencia_atual)
        elif index == 1:
            self.clientes_view.carregar_clientes()

        self.salvar_estado_janela()

    def atualizar_tema_global(self) -> None:
        """Refreshes monochrome icons, table brushes, and dynamic properties when theme changes."""
        self._aplicar_escala_proporcional()
        self._atualizar_icones_monocromaticos()
        self.competencia_view.atualizar_tema()
        for btn in self.nav_buttons:
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def abrir_novo_cliente(self) -> None:
        """Global action (Ctrl+N / F2) to register a new employee from any view."""
        dlg = ClienteDialog(self, db_path=self.db_path)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.clientes_view.carregar_clientes()
            self.competencia_view.carregar_competencia(self.competencia_view.competencia_atual)
            self.status_bar.showMessage("Novo funcionário cadastrado com sucesso! (Ctrl+N)", 5000)

    def abrir_nova_venda(self) -> None:
        dlg = NovaVendaDialog(self, db_path=self.db_path)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.competencia_view._carregar_lista_competencias()
            self.competencia_view.carregar_competencia(self.competencia_view.competencia_atual)
            self.clientes_view.carregar_clientes()
            self.status_bar.showMessage("Venda registrada com sucesso! (F3)", 5000)
