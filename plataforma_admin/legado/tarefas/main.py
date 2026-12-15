"""
main.py
-------
Ponto de entrada da aplicação. Contém a janela principal (MainWindow)
que orquestra:

  - CalendarWidget customizado (Painel Esquerdo)
  - Lista diária de tarefas (Painel Direito)
  - Integração com DatabaseManager (persistência)
  - Alternância de tema (Claro/Escuro)
  - Timer periódico para atualizar visualmente as barras de prazo
    (a urgência muda com o tempo, mesmo sem nenhuma ação do usuário)

Esta classe é a única camada que conhece tanto a UI (widgets.py) quanto
o banco de dados (database.py), fazendo a "ponte" entre eles —
mantendo os outros módulos desacoplados.
"""

import sys
import os
import ctypes
from dataclasses import replace
from datetime import date, datetime, timedelta

from PySide6.QtCore import (
    Qt, QDate, QTimer, Signal, QSize, QPoint, QEvent,
    QPropertyAnimation, QEasingCurve, QParallelAnimationGroup,
)
from PySide6.QtGui import QColor, QPainter, QPen, QIcon, QPixmap, QPolygon, QImage
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QCalendarWidget, QLabel, QPushButton, QLineEdit, QScrollArea,
    QFrame, QMessageBox, QMenu, QColorDialog, QSystemTrayIcon, QTabBar,
    QSpacerItem, QSizePolicy, QDateEdit, QDialog, QComboBox, QInputDialog,
    QCheckBox, QTextEdit, QGridLayout, QGraphicsOpacityEffect, QStackedWidget,
)

from plataforma_admin.legado.tarefas.database import DatabaseManager, Task
from plataforma_admin.legado.tarefas.widgets import TaskCardWidget, ExternalEventCardWidget, NewTaskDialog, CategoryManagerDialog, WeekStripWidget, MetricsDashboardDialog, DeadlineBar
import plataforma_admin.legado.tarefas.styles as styles


# Formato de data usado em toda a aplicação para chave no banco de dados
DATE_FORMAT = "%Y-%m-%d"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
APP_ICON_PATH = os.path.join(APP_DIR, "assets", "app_icon.ico")
# Identidade própria da versão atualizada. Além de evitar agrupamento com a
# cópia antiga, força o Windows a associar e atualizar o ícone correto na
# barra de tarefas.
APP_USER_MODEL_ID = "plataforma_admin.controle_tarefas.update.desktop"


def advance_countdown(remaining: int) -> tuple[int, bool]:
    """Avança um segundo e informa se a contagem terminou neste passo."""
    next_remaining = max(0, int(remaining) - 1)
    return next_remaining, next_remaining == 0


def task_is_overdue(task: Task, now: datetime | None = None) -> bool:
    """Considera a data completa e janelas que terminam no dia seguinte."""
    return task.has_scheduled_time and task.end_datetime() < (now or datetime.now())


def configure_windows_app_identity():
    """Ajuda o Windows a usar o ícone do app em vez do ícone do Python."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            APP_USER_MODEL_ID
        )
    except Exception:
        pass


class TaskListContainer(QWidget):
    """Área da lista diária que permite reordenar cards por arrastar e soltar."""

    order_changed = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-task-id"):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not event.mimeData().hasFormat("application/x-task-id"):
            event.ignore()
            return
        task_id = int(bytes(event.mimeData().data("application/x-task-id")).decode("utf-8"))
        self._move_card_to_position(task_id, event.position().toPoint().y())
        event.acceptProposedAction()

    def dropEvent(self, event):
        if not event.mimeData().hasFormat("application/x-task-id"):
            event.ignore()
            return
        task_id = int(bytes(event.mimeData().data("application/x-task-id")).decode("utf-8"))
        self._move_card_to_position(task_id, event.position().toPoint().y())
        task_ids = [card.task.id for card in self._cards_in_layout()]
        self.order_changed.emit(task_ids)
        event.acceptProposedAction()

    def _cards_in_layout(self) -> list[TaskCardWidget]:
        layout = self.layout()
        if layout is None:
            return []
        cards = []
        for index in range(layout.count()):
            widget = layout.itemAt(index).widget()
            if isinstance(widget, TaskCardWidget):
                cards.append(widget)
        return cards

    def _move_card_to_position(self, task_id: int, y_pos: int):
        layout = self.layout()
        if layout is None:
            return

        cards = self._cards_in_layout()
        dragged = next((card for card in cards if card.task.id == task_id), None)
        if dragged is None:
            return

        # Os lembretes externos compartilham o layout, mas permanecem fixos.
        # Portanto, tanto a posição calculada quanto a comparação com a posição
        # atual precisam usar somente os cartões de tarefas. O índice final é
        # convertido para o índice real do layout apenas no momento da inserção.
        remaining_cards = [card for card in cards if card is not dragged]
        target_index = len(remaining_cards)
        for index, card in enumerate(remaining_cards):
            if y_pos < card.geometry().center().y():
                target_index = index
                break

        current_index = cards.index(dragged)
        if target_index == current_index:
            return

        layout.removeWidget(dragged)
        if target_index < len(remaining_cards):
            # Insere antes da tarefa-alvo usando sua posição no layout completo,
            # preservando todos os lembretes que aparecem antes das tarefas.
            layout_index = layout.indexOf(remaining_cards[target_index])
        elif remaining_cards:
            # Última posição: imediatamente após a última tarefa, antes do
            # espaçador elástico que encerra a coluna.
            layout_index = layout.indexOf(remaining_cards[-1]) + 1
        else:
            # Coluna com uma única tarefa: mantém eventuais lembretes no topo e
            # insere a tarefa antes do espaçador final.
            layout_index = max(0, layout.count() - 1)
        layout.insertWidget(layout_index, dragged)


class TaskCalendarWidget(QCalendarWidget):
    """
    Calendário customizado que sobrescreve a pintura das células de
    cada dia (paintCell) para desenhar:

      1. Um indicador visual (ponto) nos dias que possuem tarefas
         cadastradas — colorido se há pendências, cinza se já concluído.
      2. Um contorno sutil (não preenchido) em volta do número do dia
         de hoje, para que o usuário sempre identifique "onde estamos"
         no calendário, mesmo quando outro dia está selecionado.
    """

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self.theme = "light"
        self.setGridVisible(False)
        self.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.setHorizontalHeaderFormat(QCalendarWidget.SingleLetterDayNames)
        self.setNavigationBarVisible(True)
        self.refresh_task_dates()
        # A grade e o editor do ano recebem o scroll antes do calendário.
        for child in self.findChildren(QWidget):
            child.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Wheel:
            event.accept()
            return True
        return super().eventFilter(watched, event)

    def wheelEvent(self, event):
        event.accept()

    def set_theme(self, theme: str):
        """Atualiza qual paleta usar para o contorno do dia de hoje e repinta."""
        self.theme = theme
        self.updateCells()

    def refresh_task_dates(self):
        """
        Recarrega do banco quais datas possuem tarefas (e quantas estão
        pendentes), e força o widget a repintar todas as células.
        Deve ser chamado sempre que uma tarefa for criada/excluída/concluída.
        """
        self.task_dates = self.db.get_all_task_dates()
        self.pending_by_date = self.db.get_pending_count_by_date()
        self.updateCells()

    def paintCell(self, painter, rect, qdate: QDate):
        # Desenha a célula padrão (número do dia, seleção, etc.)
        super().paintCell(painter, rect, qdate)

        # --- Destaque sutil do dia de hoje: um contorno arredondado fino,
        # desenhado SEMPRE (independente de ter tarefas ou não), para que
        # o usuário consiga localizar "hoje" rapidamente no mês inteiro.
        # Usamos apenas o contorno (sem preenchimento) para não competir
        # visualmente com o destaque mais forte do dia selecionado.
        if qdate == QDate.currentDate():
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            outline_color = QColor(styles.TODAY_HIGHLIGHT_COLOR.get(self.theme, "#5C6BC0"))
            pen = QPen(outline_color)
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            margin = 3
            painter.drawRoundedRect(
                rect.adjusted(margin, margin, -margin, -margin), 6, 6
            )
            painter.restore()

        date_str = qdate.toString("yyyy-MM-dd")
        if date_str not in self.task_dates:
            return

        # Decide a cor do indicador: laranja/destaque se há pendências,
        # cinza claro se o dia está 100% concluído.
        has_pending = self.pending_by_date.get(date_str, 0) > 0
        from plataforma_admin.appearance import readable
        palette = QApplication.instance().theme_colors
        dot_color = QColor(readable(palette['accent'], palette['deep']) if has_pending else palette['muted'])

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(dot_color)
        painter.setPen(Qt.NoPen)

        dot_radius = 3
        center_x = rect.center().x()
        # Posiciona o ponto um pouco abaixo do número do dia
        center_y = rect.bottom() - 8
        painter.drawEllipse(
            center_x - dot_radius, center_y - dot_radius,
            dot_radius * 2, dot_radius * 2,
        )
        painter.restore()


class TaskViewTabBar(QTabBar):
    """Mantém as três áreas de clique com a mesma largura."""

    def tabSizeHint(self, index):
        hint = super().tabSizeHint(index)
        hint.setWidth(max(1, self.width() // max(1, self.count())))
        return hint

    def minimumTabSizeHint(self, index):
        hint = super().minimumTabSizeHint(index)
        hint.setWidth(80)
        return hint


class MainWindow(QMainWindow):
    """Janela principal da aplicação: organiza o layout em dois painéis."""

    def __init__(self, db=None):
        super().__init__()
        self.db = db if db is not None else DatabaseManager()
        self.current_theme = self.db.get_setting("theme", default="light")
        # Cor de destaque persistida — usada em todos os elementos accent do QSS.
        self.current_accent = self.db.get_setting("accent_color", default=styles.DEFAULT_ACCENT)
        self.wallpaper_accent_enabled = (
            self.db.get_setting("wallpaper_accent_enabled", default="0") == "1"
        )
        self._last_wallpaper_signature = None
        self.selected_date = date.today()
        self.task_cards: list[TaskCardWidget] = []
        self.external_event_cards: list[ExternalEventCardWidget] = []
        self.task_view_mode = "pending"
        self.filter_category_id = "all"
        self.filter_priority = "all"
        self.filter_search = ""
        self.task_tools_visible = False
        self.reminder_tools_visible = True
        self._calendar_animating = False
        self._calendar_animation = None
        self._tools_animation = None
        self._screen_signal_connected = False
        # Conjunto de IDs de tarefas para as quais já enviamos notificação de
        # "danger" nesta sessão — evita repetir o mesmo alerta a cada 60s.
        self._notified_danger_ids: set[int] = set()
        self._notified_external_event_ids: set[int] = set()

        self.setWindowTitle("Gerenciador de Tarefas Pessoal")
        self.setWindowIcon(QIcon(APP_ICON_PATH))
        self.resize(1100, 680)
        self.setMinimumSize(900, 560)
        self._restore_window_placement()

        # Evita consultar o banco e reconstruir a lista inteira a cada tecla
        # digitada no campo de busca. O pequeno debounce deixa a filtragem
        # perceptivelmente mais fluida sem atrasar a resposta da interface.
        self.filter_debounce_timer = QTimer(self)
        self.filter_debounce_timer.setSingleShot(True)
        self.filter_debounce_timer.setInterval(180)
        self.filter_debounce_timer.timeout.connect(self._on_filters_changed)

        self._build_ui()
        self._reset_task_filters()
        self._set_task_tools_visible(False, animate=False)
        self._setup_tray()
        # Atualiza globals de estilo (PRIORITY_COLORS, TODAY_HIGHLIGHT_COLOR)
        # para que widgets como PriorityBadge usem a accent salva.
        styles.update_accent_globals(self.current_accent, self.current_theme)
        self._apply_theme(self.current_theme)
        self._sync_auxiliary_events(silent=True, refresh=False)
        self._refresh_all_calendars()
        self._load_tasks_for_selected_date()
        self._update_header_clock()

        # Timer periódico: atualiza barras de prazo e verifica notificações.
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._refresh_deadline_visuals)
        self.refresh_timer.start(60_000)  # a cada 60 segundos

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_header_clock)
        self.clock_timer.start(1000)

        self.wallpaper_timer = QTimer(self)
        self.wallpaper_timer.timeout.connect(self._refresh_wallpaper_accent)
        self._configure_wallpaper_accent_timer()

        self.external_sync_timer = QTimer(self)
        self.external_sync_timer.timeout.connect(
            lambda: self._sync_auxiliary_events(silent=True)
        )
        self.external_sync_timer.start(300_000)

    # ------------------------------------------------------------------
    # Construção da interface
    # ------------------------------------------------------------------
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        self.root_layout = QHBoxLayout(central)
        self.root_layout.setContentsMargins(12, 12, 12, 12)
        self.root_layout.setSpacing(12)

        self.left_panel = self._build_left_panel()
        self.right_panel = self._build_right_panel()

        self.root_layout.addWidget(self.left_panel, stretch=1)
        self.root_layout.addWidget(self.right_panel, stretch=1)
        self._update_layout_proportions()

    def _build_left_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("leftPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        # --- Cabeçalho com relógio, botão minimizar e configurações ---
        header_row = QHBoxLayout()
        header_row.setSpacing(4)
        self.header_row = header_row
        self.header_clock_label = QLabel()
        self.header_clock_label.setObjectName("headerClockLabel")
        self.header_clock_label.setToolTip("Horário atual")
        self.header_clock_label.setAlignment(Qt.AlignCenter)
        self.header_clock_label.setMinimumHeight(34)
        header_row.addWidget(self.header_clock_label)
        self.header_spacer = QSpacerItem(
            0, 0, QSizePolicy.Expanding, QSizePolicy.Minimum
        )
        header_row.addItem(self.header_spacer)

        self.toggle_calendar_btn = self._create_header_icon_button(
            "collapse", "Recolher calendário"
        )
        self.toggle_calendar_btn.clicked.connect(self._toggle_calendar)
        header_row.addWidget(self.toggle_calendar_btn)

        self.month_analysis_btn = self._create_header_icon_button(
            "calendar", "Análise mensal"
        )
        self.month_analysis_btn.clicked.connect(self._open_month_analysis)
        header_row.addWidget(self.month_analysis_btn)

        self.metrics_btn = self._create_header_icon_button("metrics", "Métricas")
        self.metrics_btn.clicked.connect(self._open_metrics)
        header_row.addWidget(self.metrics_btn)

        self.sync_cobrancas_btn = self._create_header_icon_button(
            "sync", "Sincronizar lembretes do Auxiliar de Cobranças"
        )
        self.sync_cobrancas_btn.clicked.connect(
            lambda: self._sync_auxiliary_events(silent=False)
        )
        header_row.addWidget(self.sync_cobrancas_btn)

        self.settings_btn = self._create_header_icon_button("settings", "Configurações")
        self.settings_btn.clicked.connect(self._open_settings_menu)
        header_row.addWidget(self.settings_btn)

        layout.addLayout(header_row)

        # --- Calendário mensal (ocultável) ---
        self.calendar = TaskCalendarWidget(self.db)
        self._calendar_opacity_effect = QGraphicsOpacityEffect(self.calendar)
        self._calendar_opacity_effect.setOpacity(1.0)
        self.calendar.setGraphicsEffect(self._calendar_opacity_effect)
        self.calendar.setSelectedDate(QDate.currentDate())
        self.calendar.clicked.connect(self._on_calendar_date_clicked)
        layout.addWidget(self.calendar, stretch=1)

        self.calendar_legend = QLabel("🔵 Dia com tarefas pendentes    ⚪ Dia concluído")
        self.calendar_legend.setObjectName("subtitleLabel")
        self.calendar_legend.setWordWrap(True)
        layout.addWidget(self.calendar_legend)

        # --- Mini calendário semanal (visível só quando o mensal está recolhido) ---
        self.week_strip = WeekStripWidget()
        self._week_opacity_effect = QGraphicsOpacityEffect(self.week_strip)
        self._week_opacity_effect.setOpacity(1.0)
        self.week_strip.setGraphicsEffect(self._week_opacity_effect)
        self.week_strip.date_clicked.connect(self._on_calendar_date_clicked)
        self.week_strip.setVisible(False)
        layout.addWidget(self.week_strip, stretch=1)

        self._calendar_visible = True
        return panel

    def _create_header_icon_button(self, icon_name: str, tooltip: str) -> QPushButton:
        button = QPushButton()
        button.setObjectName("secondaryButton")
        button.setFixedSize(38, 34)
        button.setToolTip(tooltip)
        button.setIconSize(QSize(18, 18))
        self._set_header_button_icon(button, icon_name)
        return button

    def _set_header_button_icon(self, button: QPushButton, icon_name: str):
        button.setProperty("header_icon_name", icon_name)
        button.setText("")
        button.setIcon(self._draw_header_icon(icon_name))

    def _refresh_header_icons(self):
        for button in (
            self.toggle_calendar_btn,
            self.month_analysis_btn,
            self.metrics_btn,
            self.sync_cobrancas_btn,
            self.settings_btn,
        ):
            icon_name = button.property("header_icon_name")
            if icon_name:
                self._set_header_button_icon(button, icon_name)

    def _draw_header_icon(self, icon_name: str) -> QIcon:
        pixmap = QPixmap(18, 18)
        pixmap.fill(Qt.transparent)

        color = QColor("#E7E8EC" if self.current_theme != "light" else "#2B2D33")
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(color)

        if icon_name == "collapse":
            painter.drawPolygon(QPolygon([QPoint(6, 9), QPoint(12, 5), QPoint(12, 13)]))
        elif icon_name == "expand":
            painter.drawPolygon(QPolygon([QPoint(12, 9), QPoint(6, 5), QPoint(6, 13)]))
        elif icon_name == "metrics":
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(4, 10, 3, 5, 1, 1)
            painter.drawRoundedRect(8, 6, 3, 9, 1, 1)
            painter.drawRoundedRect(12, 3, 3, 12, 1, 1)
        elif icon_name == "calendar":
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(3, 4, 12, 11, 2, 2)
            painter.drawLine(3, 8, 15, 8)
            painter.drawLine(6, 2, 6, 6)
            painter.drawLine(12, 2, 12, 6)
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(6, 10, 2, 2)
            painter.drawEllipse(10, 10, 2, 2)
        elif icon_name == "settings":
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(6, 6, 6, 6)
            painter.drawPoint(9, 9)
            for start, end in (
                ((9, 2), (9, 4)),
                ((9, 14), (9, 16)),
                ((2, 9), (4, 9)),
                ((14, 9), (16, 9)),
                ((4, 4), (5, 5)),
                ((13, 13), (14, 14)),
                ((14, 4), (13, 5)),
                ((5, 13), (4, 14)),
            ):
                painter.drawLine(QPoint(*start), QPoint(*end))
        elif icon_name == "sync":
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(3, 3, 12, 12, 35 * 16, 145 * 16)
            painter.drawArc(3, 3, 12, 12, 215 * 16, 145 * 16)
            painter.setBrush(color)
            painter.drawPolygon(QPolygon([QPoint(13, 3), QPoint(16, 5), QPoint(12, 7)]))
            painter.drawPolygon(QPolygon([QPoint(5, 15), QPoint(2, 13), QPoint(6, 11)]))

        painter.end()
        return QIcon(pixmap)

    def _update_header_clock(self):
        if hasattr(self, "header_clock_label"):
            self.header_clock_label.setText(datetime.now().strftime("%H:%M:%S"))

    def _build_right_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("rightPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        # Reserva duas linhas para a data, sem variar com o conteúdo das abas.
        self.day_hero = QFrame()
        self.day_hero.setObjectName("dayHero")
        self.day_hero.setFixedHeight(76)
        hero_layout = QHBoxLayout(self.day_hero)
        hero_layout.setContentsMargins(13, 4, 12, 4)
        hero_layout.setSpacing(12)

        self.day_header_label = QLabel()
        self.day_header_label.setObjectName("dayHeaderLabel")
        self.day_header_label.setWordWrap(True)
        self.day_header_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hero_layout.addWidget(self.day_header_label, stretch=1)

        self.toggle_task_tools_btn = QPushButton("Filtros e ações")
        self.toggle_task_tools_btn.setObjectName("secondaryButton")
        self.toggle_task_tools_btn.setMinimumWidth(112)
        self.toggle_task_tools_btn.setToolTip("Mostrar ou esconder ferramentas e filtros")
        self.toggle_task_tools_btn.clicked.connect(self._toggle_task_tools)
        hero_layout.addWidget(self.toggle_task_tools_btn, alignment=Qt.AlignVCenter)
        layout.addWidget(self.day_hero)

        # --- Linha de inclusão rápida ---
        self.day_controls_stack = QStackedWidget()
        self.day_controls_stack.setObjectName("dayControlsStack")
        self.day_controls_stack.setStyleSheet(
            "QStackedWidget#dayControlsStack, QWidget#dayControlsPage "
            "{ background: transparent; border: none; }"
        )
        self.day_controls_stack.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        quick_add_page = QWidget()
        quick_add_page.setObjectName("dayControlsPage")
        quick_add_row = QHBoxLayout(quick_add_page)
        quick_add_row.setContentsMargins(0, 0, 0, 0)
        quick_add_row.setSpacing(8)

        self.quick_add_input = QLineEdit()
        self.quick_add_input.setObjectName("quickAddInput")
        self.quick_add_input.setPlaceholderText("Digite o título de uma nova tarefa...")
        self.quick_add_input.setToolTip("Agendamentos em domingos passam automaticamente para a segunda-feira seguinte.")
        self.quick_add_input.returnPressed.connect(self._open_new_task_modal_from_quick_add)
        quick_add_row.addWidget(self.quick_add_input, stretch=1)

        self.new_task_btn = QPushButton("+ Nova Tarefa")
        self.new_task_btn.setObjectName("primaryAction")
        self.new_task_btn.setMinimumWidth(118)
        self.new_task_btn.clicked.connect(self._open_new_task_modal_from_quick_add)
        quick_add_row.addWidget(self.new_task_btn)

        self.capture_btn = QPushButton("Capturar")
        self.capture_btn.setObjectName("secondaryButton")
        self.capture_btn.setMinimumWidth(92)
        self.capture_btn.clicked.connect(self._capture_quick_task)
        quick_add_row.addWidget(self.capture_btn)

        for widget in (self.quick_add_input, self.new_task_btn, self.capture_btn):
            policy = widget.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            widget.setSizePolicy(policy)

        self.day_controls_stack.addWidget(quick_add_page)
        layout.addWidget(self.day_controls_stack)

        self.task_tools_frame = QFrame()
        self.task_tools_frame.setObjectName("taskToolsFrame")
        tools_policy = self.task_tools_frame.sizePolicy()
        tools_policy.setRetainSizeWhenHidden(True)
        self.task_tools_frame.setSizePolicy(tools_policy)
        self._tools_opacity_effect = QGraphicsOpacityEffect(self.task_tools_frame)
        self._tools_opacity_effect.setOpacity(1.0)
        self.task_tools_frame.setGraphicsEffect(self._tools_opacity_effect)
        tools_layout = QVBoxLayout(self.task_tools_frame)
        tools_layout.setContentsMargins(10, 8, 10, 8)
        tools_layout.setSpacing(8)

        action_grid = QGridLayout()
        action_grid.setHorizontalSpacing(8)
        action_grid.setVerticalSpacing(6)

        self.plan_day_btn = QPushButton("Planejar")
        self.plan_day_btn.setObjectName("secondaryButton")
        self.plan_day_btn.setMinimumWidth(92)
        self.plan_day_btn.clicked.connect(self._auto_plan_selected_day)
        action_grid.addWidget(self.plan_day_btn, 0, 0)

        self.focus_btn = QPushButton("Foco")
        self.focus_btn.setObjectName("secondaryButton")
        self.focus_btn.setMinimumWidth(92)
        self.focus_btn.clicked.connect(self._open_focus_mode)
        action_grid.addWidget(self.focus_btn, 0, 1)

        self.review_day_btn = QPushButton("Revisão")
        self.review_day_btn.setObjectName("secondaryButton")
        self.review_day_btn.setMinimumWidth(92)
        self.review_day_btn.clicked.connect(self._open_daily_review)
        action_grid.addWidget(self.review_day_btn, 0, 2)

        action_grid.setColumnStretch(0, 1)
        action_grid.setColumnStretch(1, 1)
        action_grid.setColumnStretch(2, 1)
        tools_layout.addLayout(action_grid)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        self.search_filter_input = QLineEdit()
        self.search_filter_input.setPlaceholderText("Filtrar tarefas...")
        self.search_filter_input.setMinimumWidth(160)
        self.search_filter_input.textChanged.connect(self._schedule_filter_refresh)
        filter_row.addWidget(self.search_filter_input, stretch=2)

        self.category_filter = QComboBox()
        self.category_filter.setMinimumWidth(130)
        self.category_filter.currentIndexChanged.connect(self._on_filters_changed)
        filter_row.addWidget(self.category_filter, stretch=1)

        self.priority_filter = QComboBox()
        self.priority_filter.setMinimumWidth(110)
        self.priority_filter.addItem("Prioridade", "all")
        self.priority_filter.addItem("Baixa", "low")
        self.priority_filter.addItem("Normal", "normal")
        self.priority_filter.addItem("Alta", "high")
        self.priority_filter.currentIndexChanged.connect(self._on_filters_changed)
        filter_row.addWidget(self.priority_filter, stretch=1)

        tools_layout.addLayout(filter_row)
        layout.addWidget(self.task_tools_frame)
        self._reload_category_filter()

        # --- Abas de visualização da lista diária ---
        self.task_view_tabs = TaskViewTabBar()
        self.task_view_tabs.setExpanding(True)
        self.task_view_tabs.setUsesScrollButtons(False)
        self.task_view_tabs.setElideMode(Qt.ElideRight)
        self.task_view_tabs.setObjectName("taskViewTabs")
        self.task_view_tabs.addTab("Pendentes")
        self.task_view_tabs.addTab("Concluídas")
        self.task_view_tabs.addTab("Lembretes de cobrança")
        self.task_view_tabs.setTabToolTip(2, "Cobranças da data selecionada no calendário")
        self.task_view_tabs.currentChanged.connect(self._on_task_view_changed)
        layout.addWidget(self.task_view_tabs)

        self.reminder_status_filter = QComboBox()
        self.reminder_status_filter.addItem("Todos os lembretes", "all")
        self.reminder_status_filter.addItem("Pendentes de envio", "pending")
        self.reminder_status_filter.addItem("Enviados", "sent")
        self.reminder_status_filter.setToolTip("Filtrar cobranças da data selecionada por situação de envio")
        self.reminder_status_filter.currentIndexChanged.connect(self._load_tasks_for_selected_date)
        reminder_page = QWidget()
        reminder_page.setObjectName("dayControlsPage")
        reminder_row = QHBoxLayout(reminder_page)
        reminder_row.setContentsMargins(0, 0, 0, 0)
        reminder_row.addWidget(self.reminder_status_filter)
        reminder_policy = self.reminder_status_filter.sizePolicy()
        reminder_policy.setRetainSizeWhenHidden(True)
        self.reminder_status_filter.setSizePolicy(reminder_policy)
        self.day_controls_stack.addWidget(reminder_page)

        self.task_columns_frame = QFrame()
        self.task_columns_frame.setObjectName("taskColumnsFrame")
        self.task_columns_layout = QHBoxLayout(self.task_columns_frame)
        self.task_columns_layout.setContentsMargins(0, 0, 0, 0)
        self.task_columns_layout.setSpacing(12)

        self.pending_column = self._create_task_column(
            "Nenhuma tarefa pendente para este dia."
        )
        self.completed_column = self._create_task_column(
            "Nenhuma tarefa concluída para este dia."
        )
        self.reminders_column = self._create_task_column(
            "Nenhum lembrete de cobrança para este dia."
        )
        self.reminders_column["container"].setAcceptDrops(False)
        self.task_columns_layout.addWidget(self.pending_column["panel"], stretch=1)
        self.task_columns_layout.addWidget(self.completed_column["panel"], stretch=1)
        self.task_columns_layout.addWidget(self.reminders_column["panel"], stretch=1)
        layout.addWidget(self.task_columns_frame, stretch=1)

        return panel

    def _create_task_column(self, empty_text: str) -> dict:
        panel = QFrame()
        panel.setObjectName("taskColumn")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        scroll_area = QScrollArea()
        scroll_area.setObjectName("taskScrollArea")
        scroll_area.viewport().setObjectName("taskScrollViewport")
        scroll_area.setWidgetResizable(True)

        container = TaskListContainer()
        container.setObjectName("taskListContainer")
        container.order_changed.connect(self._on_task_order_changed)
        list_layout = QVBoxLayout(container)
        list_layout.setContentsMargins(0, 2, 4, 2)
        list_layout.setSpacing(6)
        list_layout.addStretch()

        scroll_area.setWidget(container)
        layout.addWidget(scroll_area, stretch=1)

        empty_label = QLabel(empty_text)
        empty_label.setObjectName("subtitleLabel")
        empty_label.setAlignment(Qt.AlignCenter)
        empty_label.setVisible(False)
        layout.addWidget(empty_label, stretch=1)

        return {
            "panel": panel,
            "scroll": scroll_area,
            "container": container,
            "layout": list_layout,
            "empty": empty_label,
        }

    # ------------------------------------------------------------------
    # Configurações / Tema
    # ------------------------------------------------------------------
    def _open_settings_menu(self):
        self._open_category_manager()

    def _open_category_manager(self):
        dialog = CategoryManagerDialog(self.db, self)
        dialog.exec()
        # Categorias podem ter sido renomeadas/recoloridas/excluídas:
        # recarrega a lista do dia para refletir qualquer mudança nas
        # faixas laterais coloridas dos cards.
        self._reload_category_filter()
        self._load_tasks_for_selected_date()

    def _toggle_calendar(self):
        """Alterna suavemente entre o calendário mensal e o resumo semanal."""
        if self._calendar_animation is not None:
            self._calendar_animation.stop()

        current_width = max(96, self.left_panel.width())
        self._calendar_visible = not self._calendar_visible
        self.calendar.setVisible(self._calendar_visible)
        self.calendar_legend.setVisible(self._calendar_visible)
        self.week_strip.setVisible(not self._calendar_visible)
        target_opacity_effect = (
            self._calendar_opacity_effect if self._calendar_visible
            else self._week_opacity_effect
        )
        target_opacity_effect.setOpacity(0.0)

        if self._calendar_visible:
            self.left_panel.layout().setContentsMargins(18, 18, 18, 18)
            self.header_clock_label.setVisible(True)
            self.month_analysis_btn.setVisible(True)
            self.metrics_btn.setVisible(True)
            self.settings_btn.setVisible(True)
            self.header_spacer.changeSize(0, 0, QSizePolicy.Expanding, QSizePolicy.Minimum)
            self.header_row.setAlignment(self.toggle_calendar_btn, Qt.AlignVCenter)
            self.toggle_calendar_btn.setFixedSize(38, 34)
            self.toggle_calendar_btn.setToolTip("Recolher calendário")
            self._set_header_button_icon(self.toggle_calendar_btn, "collapse")

            sel = self.selected_date
            self.calendar.setSelectedDate(QDate(sel.year, sel.month, sel.day))
            target_width = self._calendar_target_width()
            self.root_layout.setStretchFactor(self.left_panel, 2)
            self.root_layout.setStretchFactor(self.right_panel, 3)
        else:
            self.left_panel.layout().setContentsMargins(8, 8, 8, 8)
            self.header_clock_label.setVisible(False)
            self.month_analysis_btn.setVisible(False)
            self.metrics_btn.setVisible(False)
            self.settings_btn.setVisible(False)
            self.header_spacer.changeSize(0, 0, QSizePolicy.Fixed, QSizePolicy.Fixed)
            self.header_row.setAlignment(self.toggle_calendar_btn, Qt.AlignHCenter)
            self.header_row.invalidate()
            self.left_panel.layout().invalidate()
            self.toggle_calendar_btn.setFixedSize(38, 34)
            self.toggle_calendar_btn.setToolTip("Expandir calendário")
            self._set_header_button_icon(self.toggle_calendar_btn, "expand")

            sel = self.selected_date
            self.week_strip.set_selected_date(QDate(sel.year, sel.month, sel.day))
            self.week_strip.refresh_task_dates(
                self.db.get_all_task_dates(),
                self.db.get_pending_count_by_date(),
            )
            target_width = 96
            self.root_layout.setStretchFactor(self.left_panel, 0)
            self.root_layout.setStretchFactor(self.right_panel, 1)

        self._calendar_animating = True
        self.left_panel.setMinimumWidth(current_width if not self._calendar_visible else 96)
        self.left_panel.setMaximumWidth(current_width)

        animation = QParallelAnimationGroup(self)
        maximum_animation = QPropertyAnimation(self.left_panel, b"maximumWidth", animation)
        maximum_animation.setDuration(260)
        maximum_animation.setStartValue(current_width)
        maximum_animation.setEndValue(target_width)
        maximum_animation.setEasingCurve(QEasingCurve.InOutCubic)
        animation.addAnimation(maximum_animation)

        minimum_animation = QPropertyAnimation(self.left_panel, b"minimumWidth", animation)
        minimum_animation.setDuration(260)
        minimum_animation.setStartValue(current_width if not self._calendar_visible else 96)
        minimum_animation.setEndValue(96 if not self._calendar_visible else 0)
        minimum_animation.setEasingCurve(QEasingCurve.InOutCubic)
        animation.addAnimation(minimum_animation)

        content_animation = QPropertyAnimation(target_opacity_effect, b"opacity", animation)
        content_animation.setDuration(210)
        content_animation.setStartValue(0.0)
        content_animation.setEndValue(1.0)
        content_animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.addAnimation(content_animation)
        self._calendar_animation = animation

        def finish_calendar_animation():
            self._calendar_animating = False
            if self._calendar_visible:
                self.left_panel.setMinimumWidth(0)
                self.left_panel.setMaximumWidth(self._calendar_target_width())
            else:
                self.left_panel.setFixedWidth(96)

        animation.finished.connect(finish_calendar_animation)
        animation.start()

    def _calendar_target_width(self) -> int:
        window_handle = self.windowHandle()
        screen = window_handle.screen() if window_handle else self.screen()
        screen_width = screen.availableGeometry().width() if screen else self.width()
        reference_width = min(self.width(), screen_width)
        return max(340, int(reference_width * 0.42))

    def _update_layout_proportions(self):
        if (
            not hasattr(self, "left_panel")
            or not hasattr(self, "right_panel")
            or not hasattr(self, "_calendar_visible")
        ):
            return

        if not self._calendar_visible:
            self.root_layout.setStretchFactor(self.left_panel, 0)
            self.root_layout.setStretchFactor(self.right_panel, 1)
            return

        self.root_layout.setStretchFactor(self.left_panel, 2)
        self.root_layout.setStretchFactor(self.right_panel, 3)
        self._update_calendar_width_limit()

    def _update_calendar_width_limit(self):
        if not self._calendar_visible or self._calendar_animating:
            return
        max_width = self._calendar_target_width()
        if self.left_panel.maximumWidth() != max_width:
            self.left_panel.setMaximumWidth(max_width)

    # ------------------------------------------------------------------
    # Persistência da janela em ambientes com múltiplos monitores
    # ------------------------------------------------------------------
    def _restore_window_placement(self):
        """Restaura tamanho e posição relativos à tela usada anteriormente."""
        self._saved_window_maximized = (
            self.db.get_setting("window_maximized", "0") == "1"
        )
        self._saved_window_fullscreen = (
            self.db.get_setting("window_fullscreen", "0") == "1"
        )

        placement = self.db.get_setting("window_placement", "") or ""
        screen_name = self.db.get_setting("window_screen", "") or ""
        try:
            offset_x, offset_y, width, height = map(int, placement.split(","))
        except (TypeError, ValueError):
            return

        screens = QApplication.screens()
        target_screen = next(
            (screen for screen in screens if screen.name() == screen_name),
            QApplication.primaryScreen(),
        )
        if target_screen is None:
            return

        available = target_screen.availableGeometry()
        width = min(max(width, self.minimumWidth()), available.width())
        height = min(max(height, self.minimumHeight()), available.height())

        # A posição é armazenada em relação à origem da tela, não ao desktop
        # virtual. Assim ela continua correta mesmo se os monitores trocarem
        # de lado ou passarem a usar coordenadas negativas.
        x = available.x() + offset_x
        y = available.y() + offset_y
        x = max(available.left(), min(x, available.right() - width + 1))
        y = max(available.top(), min(y, available.bottom() - height + 1))
        self.setGeometry(x, y, width, height)

    def show_with_saved_placement(self):
        """Exibe diretamente no modo salvo, sem piscar no estado normal."""
        if self._saved_window_fullscreen:
            self.showFullScreen()
        elif self._saved_window_maximized:
            self.showMaximized()
        else:
            self.show()

    def _save_window_placement(self):
        """Salva a geometria normal e a tela que contém a janela ao fechar."""
        geometry = self.normalGeometry() if (self.isMaximized() or self.isFullScreen()) else self.geometry()
        screen = self.windowHandle().screen() if self.windowHandle() else None
        if screen is None:
            screen = QApplication.screenAt(geometry.center()) or QApplication.primaryScreen()
        if screen is None:
            return

        available = screen.availableGeometry()
        placement = ",".join(map(str, (
            geometry.x() - available.x(),
            geometry.y() - available.y(),
            geometry.width(),
            geometry.height(),
        )))
        self.db.set_setting("window_placement", placement)
        self.db.set_setting("window_screen", screen.name())
        self.db.set_setting("window_maximized", "1" if self.isMaximized() else "0")
        self.db.set_setting("window_fullscreen", "1" if self.isFullScreen() else "0")

    def showEvent(self, event):
        super().showEvent(event)
        if not self._screen_signal_connected and self.windowHandle() is not None:
            self.windowHandle().screenChanged.connect(
                lambda _screen: self._update_layout_proportions()
            )
            self._screen_signal_connected = True
        self._update_layout_proportions()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_layout_proportions()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._update_layout_proportions()

    def _apply_theme(self, theme: str):
        self.current_theme = theme
        styles.update_accent_globals(self.current_accent, self.current_theme)
        # Injeta tanto o tema quanto a cor de destaque na folha de estilo —
        # get_stylesheet() agora aceita os dois parâmetros.
        QApplication.instance().setStyleSheet(
            styles.get_stylesheet(theme, self.current_accent)
        )
        self.db.set_setting("theme", theme)
        self.calendar.set_theme(theme)
        if hasattr(self, "toggle_calendar_btn"):
            self._refresh_header_icons()
        for card in self.task_cards:
            card._apply_completed_state(animate=False)

    # ------------------------------------------------------------------
    # Cor de destaque (Accent Color)
    # ------------------------------------------------------------------
    def _pick_accent_color(self):
        """
        Abre o QColorDialog para o usuário escolher uma nova cor de destaque.
        Ao confirmar, aplica imediatamente o novo QSS e persiste no banco.
        """
        current = QColor(self.current_accent)
        chosen = QColorDialog.getColor(
            current, self, "Escolha a cor de destaque",
            QColorDialog.ShowAlphaChannel,
        )
        if not chosen.isValid():
            return  # usuário cancelou

        self.current_accent = chosen.name()   # ex.: "#7B1FA2"
        self.db.set_setting("accent_color", self.current_accent)
        self._apply_accent()

    def _apply_accent(self):
        # Atualiza os dicts globais para que widgets que lêem PRIORITY_COLORS
        # e TODAY_HIGHLIGHT_COLOR diretamente (PriorityBadge, TaskCalendarWidget)
        # usem a nova cor sem precisar recriar os widgets.
        styles.update_accent_globals(self.current_accent, self.current_theme)
        self.calendar.updateCells()  # repinta os contornos do dia-de-hoje

        # Reaplicar o stylesheet completo com a nova accent
        QApplication.instance().setStyleSheet(
            styles.get_stylesheet(self.current_theme, self.current_accent)
        )
        # Repolish dos cards para que os controles peguem as novas cores
        # geradas pelas funções _lighten/_darken.
        for card in self.task_cards:
            card._apply_completed_state(animate=False)

    def _set_wallpaper_accent_enabled(self, enabled: bool):
        self.wallpaper_accent_enabled = enabled
        self.db.set_setting("wallpaper_accent_enabled", "1" if enabled else "0")
        self._configure_wallpaper_accent_timer()
        if enabled:
            self._last_wallpaper_signature = None
            self._refresh_wallpaper_accent()

    def _configure_wallpaper_accent_timer(self):
        if self.wallpaper_accent_enabled:
            self.wallpaper_timer.start(15_000)
        else:
            self.wallpaper_timer.stop()

    def _refresh_wallpaper_accent(self):
        wallpaper_path = self._get_current_wallpaper_path()
        if not wallpaper_path or not os.path.exists(wallpaper_path):
            return

        try:
            signature = (
                wallpaper_path,
                os.path.getmtime(wallpaper_path),
                os.path.getsize(wallpaper_path),
            )
        except OSError:
            return

        if signature == self._last_wallpaper_signature:
            return

        accent = self._extract_accent_from_image(wallpaper_path)
        if not accent:
            return

        self._last_wallpaper_signature = signature
        self.current_accent = accent
        self.db.set_setting("accent_color", self.current_accent)
        self._apply_accent()

    def _get_current_wallpaper_path(self) -> str:
        if sys.platform != "win32":
            return ""

        buffer = ctypes.create_unicode_buffer(2048)
        ok = ctypes.windll.user32.SystemParametersInfoW(0x0073, len(buffer), buffer, 0)
        path = buffer.value if ok else ""
        if path and os.path.exists(path):
            return path

        fallback = os.path.join(
            os.environ.get("APPDATA", ""),
            "Microsoft",
            "Windows",
            "Themes",
            "TranscodedWallpaper",
        )
        return fallback if os.path.exists(fallback) else ""

    def _extract_accent_from_image(self, image_path: str) -> str:
        image = QImage(image_path)
        if image.isNull():
            return ""

        sample = image.scaled(
            64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation
        ).convertToFormat(QImage.Format_RGB32)

        buckets = {}
        for y in range(sample.height()):
            for x in range(sample.width()):
                color = QColor(sample.pixel(x, y))
                saturation = color.saturation()
                value = color.value()
                if saturation < 45 or value < 55 or value > 245:
                    continue

                hue_bucket = max(0, color.hue()) // 12
                sat_bucket = saturation // 32
                val_bucket = value // 32
                key = (hue_bucket, sat_bucket, val_bucket)
                weight = saturation + abs(value - 150)
                current = buckets.get(key, [0, 0, 0, 0])
                buckets[key] = [
                    current[0] + color.red() * weight,
                    current[1] + color.green() * weight,
                    current[2] + color.blue() * weight,
                    current[3] + weight,
                ]

        if not buckets:
            return styles.DEFAULT_ACCENT

        best = max(buckets.values(), key=lambda item: item[3])
        r = int(best[0] / best[3])
        g = int(best[1] / best[3])
        b = int(best[2] / best[3])
        return QColor(r, g, b).name().upper()

    # ------------------------------------------------------------------
    # Dashboard de Métricas
    # ------------------------------------------------------------------
    def _open_metrics(self):
        """
        Coleta as tarefas da semana corrente completa (segunda a domingo) e abre
        o MetricsDashboardDialog.
        A filtragem é feita aqui (MainWindow conhece o DB) para que o widget
        de métricas permaneça desacoplado do DatabaseManager.
        """
        today = date.today()
        week_start = today - timedelta(days=today.weekday())
        week_end = week_start + timedelta(days=6)
        tasks_week = self.db.get_tasks_between(
            week_start.strftime(DATE_FORMAT),
            week_end.strftime(DATE_FORMAT),
        )

        dialog = MetricsDashboardDialog(tasks_week, self, reference_date=today)
        dialog.exec()

    # ------------------------------------------------------------------
    # System Tray e Notificações
    # ------------------------------------------------------------------
    def _setup_tray(self):
        """
        Configura o QSystemTrayIcon usado exclusivamente para notificações
        de urgência de tarefas (showMessage quando DeadlineBar entra em
        estado danger). O app minimiza e fecha normalmente — o tray não
        intercepta nenhuma dessas ações.

        Usa o mesmo ícone visual da janela principal para manter a identidade
        do app consistente também nas notificações.
        """
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon = None
            return

        self.tray_icon = QSystemTrayIcon(QIcon(APP_ICON_PATH), self)
        self.tray_icon.setToolTip("Gerenciador de Tarefas Pessoal")
        self.tray_icon.show()

    def changeEvent(self, event):
        """
        Passagem direta para o comportamento padrão do Qt — a janela minimiza
        normalmente para a barra de tarefas ao clicar no botão de minimizar.
        O ícone do tray permanece disponível para notificações de urgência,
        mas não interfere mais na minimização da janela.
        """
        super().changeEvent(event)

    def _check_danger_notifications(self):
        """
        Percorre os cards visíveis e emite uma notificação via tray para
        qualquer tarefa que tenha entrado no estado 'danger' (barra vermelha)
        desde a última verificação.

        Chamado pelo refresh_timer a cada 60 s, logo após atualizar as barras
        visuais. O conjunto _notified_danger_ids garante que cada tarefa
        dispara no máximo uma notificação por sessão, evitando spam.
        """
        if self.tray_icon is None:
            return

        for card in self.task_cards:
            task = card.task
            if task.completed or task.id in self._notified_danger_ids:
                continue

            fraction, _ = DeadlineBar.calculate_urgency(task)
            if fraction >= DeadlineBar.THRESHOLD_DANGER:
                self._notified_danger_ids.add(task.id)
                time_info = (
                    f"{task.start_time}–{task.end_time}"
                    if task.has_scheduled_time
                    else "hoje"
                )
                self.tray_icon.showMessage(
                    "⚠ Tarefa urgente",
                    f'"{task.title}" está próxima do prazo ({time_info}).',
                    QSystemTrayIcon.Warning,
                    5000,
                )

    # ------------------------------------------------------------------
    # Seleção de data no calendário
    # ------------------------------------------------------------------
    def _on_calendar_date_clicked(self, qdate: QDate):
        target_date = date(qdate.year(), qdate.month(), qdate.day())
        if target_date == self.selected_date:
            return
        self.selected_date = target_date
        self.week_strip.set_selected_date(qdate)
        self._load_tasks_for_selected_date()

    def _selected_date_str(self) -> str:
        return self.selected_date.strftime(DATE_FORMAT)

    def _select_rescheduled_task_date(self, task_id: int):
        """Mostra o destino do ajuste para a tarefa não parecer ter desaparecido."""
        task = self.db.get_task_by_id(task_id)
        if task and task.recurrence_date and task.recurrence_date != task.task_date:
            self.selected_date = date.fromisoformat(task.task_date)
            qdate = QDate(self.selected_date.year, self.selected_date.month, self.selected_date.day)
            self.calendar.setSelectedDate(qdate)
            self.week_strip.set_selected_date(qdate)

    # ------------------------------------------------------------------
    # Carregamento e renderização da lista de tarefas do dia
    # ------------------------------------------------------------------
    def _load_tasks_for_selected_date(self):
        self._update_day_header()

        # Limpa os cards atualmente renderizados.
        for column in (self.pending_column, self.completed_column, self.reminders_column):
            self._clear_task_column(column)
        self.task_cards.clear()
        self.external_event_cards.clear()

        day_tasks = self.db.get_tasks_by_date(self._selected_date_str())
        external_events = self.db.get_external_events_by_date(self._selected_date_str())
        external_pending = sum(not event.sent for event in external_events)

        reminder_status = self.reminder_status_filter.currentData()
        self.task_view_tabs.setTabText(2, f"Lembretes de cobrança ({external_pending})")
        self.reminders_column["empty"].setText({
            "all": "Nenhum lembrete de cobrança para este dia.",
            "pending": "Nenhum lembrete pendente de envio para este dia.",
            "sent": "Nenhum lembrete enviado para este dia.",
        }[reminder_status])
        for event in external_events:
            if reminder_status == "pending" and event.sent:
                continue
            if reminder_status == "sent" and not event.sent:
                continue
            card = ExternalEventCardWidget(event)
            card.sent_changed.connect(self._on_external_event_sent)
            target_column = self.reminders_column
            insert_index = target_column["layout"].count() - 1
            target_column["layout"].insertWidget(insert_index, card)
            self.external_event_cards.append(card)

        tasks = [task for task in day_tasks if self._task_matches_filters(task)]
        completed_count = sum(task.completed for task in tasks)
        self.task_view_tabs.setTabText(0, f"Pendentes ({len(tasks) - completed_count})")
        self.task_view_tabs.setTabText(1, f"Concluídas ({completed_count})")
        for index in range(self.task_view_tabs.count()):
            self.task_view_tabs.setTabToolTip(index, self.task_view_tabs.tabText(index))
        for task in tasks:
            card = self._create_task_card(task)
            target_column = self.completed_column if task.completed else self.pending_column
            target_layout = target_column["layout"]
            insert_index = target_layout.count() - 1
            target_layout.insertWidget(insert_index, card)
            self.task_cards.append(card)
            card._apply_completed_state(animate=True)

        self._update_task_columns_visibility()

    def _clear_task_column(self, column: dict):
        layout = column["layout"]
        for index in range(layout.count() - 1, -1, -1):
            item = layout.itemAt(index)
            widget = item.widget() if item else None
            if widget is None:
                continue
            layout.removeWidget(widget)
            widget.setParent(None)
            widget.deleteLater()

    def _selected_month_range(self) -> tuple[date, date]:
        start_date = date(self.selected_date.year, self.selected_date.month, 1)
        if self.selected_date.month == 12:
            next_month = date(self.selected_date.year + 1, 1, 1)
        else:
            next_month = date(self.selected_date.year, self.selected_date.month + 1, 1)
        return start_date, next_month - timedelta(days=1)

    def _create_month_day_label(self, task_date: str) -> QLabel:
        day = date.fromisoformat(task_date)
        weekdays_pt = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
        label = QLabel(f"{weekdays_pt[day.weekday()]} {day.strftime('%d/%m')}")
        label.setObjectName("taskColumnTitle")
        return label

    def _create_task_card(self, task: Task) -> TaskCardWidget:
        card = TaskCardWidget(task)
        card.toggled.connect(self._on_task_toggled)
        card.edit_requested.connect(self._on_edit_task_requested)
        card.postpone_requested.connect(self._on_postpone_task_requested)
        card.delete_requested.connect(self._on_delete_task_requested)
        return card

    def _reload_category_filter(self):
        if not hasattr(self, "category_filter"):
            return
        current = self.category_filter.currentData() if self.category_filter.count() else "all"
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("Categorias", "all")
        self.category_filter.addItem("Sem categoria", None)
        for category in self.db.get_all_categories():
            self.category_filter.addItem(category.name, category.id)
        index = self.category_filter.findData(current)
        self.category_filter.setCurrentIndex(index if index >= 0 else 0)
        self.category_filter.blockSignals(False)

    def _reset_task_filters(self):
        if not hasattr(self, "search_filter_input"):
            return
        self.search_filter_input.blockSignals(True)
        self.category_filter.blockSignals(True)
        self.priority_filter.blockSignals(True)

        self.search_filter_input.clear()
        self.category_filter.setCurrentIndex(0)
        self.priority_filter.setCurrentIndex(0)
        self.filter_search = ""
        self.filter_category_id = "all"
        self.filter_priority = "all"

        self.search_filter_input.blockSignals(False)
        self.category_filter.blockSignals(False)
        self.priority_filter.blockSignals(False)

    def _toggle_task_tools(self):
        if self.task_view_mode == "reminders":
            self.reminder_tools_visible = not self.reminder_tools_visible
            self.reminder_status_filter.setVisible(self.reminder_tools_visible)
            self._update_task_tools_button()
            return
        self._set_task_tools_visible(not self.task_tools_visible)

    def _update_task_tools_button(self):
        visible = (
            self.reminder_tools_visible if self.task_view_mode == "reminders"
            else self.task_tools_visible
        )
        self.toggle_task_tools_btn.setText("Filtros e ações")
        self.toggle_task_tools_btn.setToolTip(
            "Esconder filtros e opções" if visible else "Mostrar filtros e opções"
        )

    def _set_task_tools_visible(self, visible: bool, animate: bool = True):
        if visible == self.task_tools_visible and animate:
            return
        self.task_tools_visible = visible
        self._update_task_tools_button()

        if self._tools_animation is not None:
            self._tools_animation.stop()

        if not animate:
            self.task_tools_frame.setVisible(visible)
            self.task_tools_frame.setMaximumHeight(16_777_215 if visible else 0)
            self._tools_opacity_effect.setOpacity(1.0 if visible else 0.0)
            return

        if visible:
            self.task_tools_frame.setVisible(True)
            start_height = self.task_tools_frame.height()
            end_height = self.task_tools_frame.sizeHint().height()
        else:
            start_height = self.task_tools_frame.height()
            end_height = 0

        animation = QParallelAnimationGroup(self)
        height_animation = QPropertyAnimation(self.task_tools_frame, b"maximumHeight", animation)
        height_animation.setDuration(240)
        height_animation.setStartValue(start_height)
        height_animation.setEndValue(end_height)
        height_animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.addAnimation(height_animation)

        opacity_animation = QPropertyAnimation(self._tools_opacity_effect, b"opacity", animation)
        opacity_animation.setDuration(180)
        opacity_animation.setStartValue(self._tools_opacity_effect.opacity())
        opacity_animation.setEndValue(1.0 if visible else 0.0)
        opacity_animation.setEasingCurve(QEasingCurve.OutCubic)
        animation.addAnimation(opacity_animation)
        self._tools_animation = animation

        def finish_tools_animation():
            if self.task_tools_visible:
                self.task_tools_frame.setMaximumHeight(16_777_215)
            else:
                self.task_tools_frame.setVisible(False)

        animation.finished.connect(finish_tools_animation)
        animation.start()

    def _schedule_filter_refresh(self, *_args):
        self.filter_debounce_timer.start()

    def _on_filters_changed(self, *_args):
        self.filter_debounce_timer.stop()
        self.filter_search = self.search_filter_input.text().strip().lower()
        self.filter_category_id = self.category_filter.currentData()
        self.filter_priority = self.priority_filter.currentData()
        self._load_tasks_for_selected_date()

    def _task_matches_filters(self, task: Task) -> bool:
        if self.filter_search:
            haystack = f"{task.title} {task.description} {task.category_name or ''}".lower()
            if self.filter_search not in haystack:
                return False
        if self.filter_category_id != "all" and task.category_id != self.filter_category_id:
            return False
        if self.filter_priority != "all" and task.priority != self.filter_priority:
            return False
        return True

    def _on_task_order_changed(self, task_ids: list[int]):
        if not task_ids or len(task_ids) != len(set(task_ids)):
            return

        # O sinal contém somente as tarefas visíveis na coluna atual. Mesclar a
        # nova ordem nas posições correspondentes do dia evita perder a posição
        # de tarefas ocultas por filtros ou pertencentes à outra aba.
        day_tasks = self.db.get_tasks_by_date(self._selected_date_str())
        day_task_ids = [task.id for task in day_tasks]
        visible_ids = set(task_ids)
        if not visible_ids.issubset(day_task_ids):
            return

        reordered_visible = iter(task_ids)
        merged_ids = [
            next(reordered_visible) if task_id in visible_ids else task_id
            for task_id in day_task_ids
        ]
        self.db.update_task_order(merged_ids)

    def _on_task_view_changed(self, index: int):
        target_mode = ("pending", "completed", "reminders")[index]
        if target_mode == self.task_view_mode:
            return
        self.task_view_mode = target_mode
        self._update_task_columns_visibility()
        self._update_layout_proportions()

        # As colunas já estão preenchidas. Atualiza o estado dos cartões sem
        # consultar o banco ou reconstruir widgets durante a troca da aba.
        visible_column = {
            "pending": self.pending_column,
            "completed": self.completed_column,
            "reminders": self.reminders_column,
        }[target_mode]
        for item_index in range(visible_column["layout"].count()):
            widget = visible_column["layout"].itemAt(item_index).widget()
            if isinstance(widget, TaskCardWidget):
                widget._apply_completed_state(animate=True)

    def _update_task_columns_visibility(self):
        show_pending = self.task_view_mode == "pending"
        show_completed = self.task_view_mode == "completed"
        self.pending_column["panel"].setVisible(show_pending)
        self.completed_column["panel"].setVisible(show_completed)
        show_reminders = self.task_view_mode == "reminders"
        self.reminders_column["panel"].setVisible(show_reminders)
        self.day_controls_stack.setCurrentIndex(1 if show_reminders else 0)
        self.reminder_status_filter.setVisible(show_reminders and self.reminder_tools_visible)
        self._update_task_tools_button()
        self.task_tools_frame.setVisible(not show_reminders and self.task_tools_visible)
        for widget in (self.quick_add_input, self.new_task_btn, self.capture_btn):
            widget.setVisible(not show_reminders)

        for column in (self.pending_column, self.completed_column, self.reminders_column):
            has_cards = any(
                isinstance(
                    column["layout"].itemAt(index).widget(),
                    (TaskCardWidget, ExternalEventCardWidget),
                )
                for index in range(column["layout"].count())
            )
            column["scroll"].setVisible(has_cards)
            column["empty"].setVisible(not has_cards)

    def _update_day_header(self):
        # Formata a data em português de forma simples (sem libs externas de locale)
        weekdays_pt = [
            "Segunda-feira", "Terça-feira", "Quarta-feira",
            "Quinta-feira", "Sexta-feira", "Sábado", "Domingo",
        ]
        months_pt = [
            "", "janeiro", "fevereiro", "março", "abril", "maio", "junho",
            "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
        ]
        weekday_name = weekdays_pt[self.selected_date.weekday()]
        month_name = months_pt[self.selected_date.month]

        self.day_header_label.setText(
            f"{weekday_name}, {self.selected_date.day} de {month_name} de {self.selected_date.year}"
        )
        self.day_header_label.setToolTip(self.selected_date.strftime('%d/%m/%Y'))

    # ------------------------------------------------------------------
    # Produtividade pessoal: captura, modelos, revisão e planejamento
    # ------------------------------------------------------------------
    def _capture_quick_task(self):
        title = self.quick_add_input.text().strip()
        if not title:
            title, ok = QInputDialog.getText(self, "Captura rápida", "Tarefa ou ideia:")
            if not ok or not title.strip():
                return
            title = title.strip()

        task_id = self.db.add_task(
            title=title,
            description="",
            task_date=self._selected_date_str(),
            start_time=None,
            end_time=None,
            priority="normal",
            category_id=None,
        )
        self._select_rescheduled_task_date(task_id)
        self.quick_add_input.clear()
        self._refresh_all_calendars()
        self._load_tasks_for_selected_date()

    def _open_month_analysis(self):
        start_date, end_date = self._selected_month_range()
        tasks = self.db.get_tasks_between(
            start_date.strftime(DATE_FORMAT),
            end_date.strftime(DATE_FORMAT),
        )
        tasks = [task for task in tasks if self._task_matches_filters(task)]

        months_pt = [
            "", "janeiro", "fevereiro", "março", "abril", "maio", "junho",
            "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
        ]
        month_title = f"{months_pt[self.selected_date.month]} de {self.selected_date.year}"
        completed = [task for task in tasks if task.completed]
        pending = [task for task in tasks if not task.completed]
        high_priority = sum(1 for task in tasks if task.priority == "high")
        postponed = sum(1 for task in tasks if task.postpone_reason)

        dialog = QDialog(self)
        dialog.setWindowTitle("Análise mensal")
        dialog.setMinimumSize(760, 560)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        title = QLabel(f"Análise mensal - {month_title}")
        title.setObjectName("modalTitle")
        layout.addWidget(title)

        summary = QLabel(
            f"Total: {len(tasks)} · Pendentes: {len(pending)} · Concluídas: {len(completed)} · "
            f"Alta prioridade: {high_priority} · Adiadas: {postponed}"
        )
        summary.setObjectName("subtitleLabel")
        summary.setWordWrap(True)
        layout.addWidget(summary)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        container = QWidget()
        list_layout = QVBoxLayout(container)
        list_layout.setContentsMargins(0, 4, 4, 4)
        list_layout.setSpacing(8)

        if not tasks:
            empty = QLabel("Nenhuma tarefa encontrada neste mês com os filtros atuais.")
            empty.setObjectName("subtitleLabel")
            empty.setAlignment(Qt.AlignCenter)
            list_layout.addWidget(empty)
        else:
            current_date = None
            for task in tasks:
                if task.task_date != current_date:
                    current_date = task.task_date
                    list_layout.addWidget(self._create_month_day_label(task.task_date))
                list_layout.addWidget(self._create_month_task_row(task))
        list_layout.addStretch()
        scroll_area.setWidget(container)
        layout.addWidget(scroll_area, stretch=1)

        close_btn = QPushButton("Fechar")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)
        dialog.exec()

    def _create_month_task_row(self, task: Task) -> QFrame:
        row = QFrame()
        row.setObjectName("taskCardCompleted" if task.completed else "taskCard")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        status = "✓" if task.completed else "•"
        time_text = f"{task.start_time}-{task.end_time}" if task.has_scheduled_time else "sem horário"
        priority_text = {"low": "baixa", "normal": "normal", "high": "alta"}.get(task.priority, "normal")
        title = QLabel(f"{status} {time_text} · {task.title}")
        title.setObjectName("taskTitleCompleted" if task.completed else "taskTitle")
        title.setWordWrap(True)
        layout.addWidget(title, stretch=1)

        meta = QLabel(f"{priority_text} · {task.category_name or 'sem categoria'}")
        meta.setObjectName("taskMeta")
        meta.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(meta)
        return row

    def _open_daily_review(self):
        tasks = self.db.get_tasks_by_date(self._selected_date_str())
        completed = [task for task in tasks if task.completed]
        pending = [task for task in tasks if not task.completed]
        postponed = [task for task in tasks if task.postpone_reason]
        dialog = QDialog(self)
        dialog.setWindowTitle("Revisão diária")
        dialog.setMinimumSize(520, 420)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        title = QLabel("Revisão do dia")
        title.setObjectName("modalTitle")
        layout.addWidget(title)
        layout.addWidget(QLabel(
            f"Concluídas: {len(completed)} · Pendentes: {len(pending)} · "
            f"Adiadamentos registrados: {len(postponed)}"
        ))
        notes = QTextEdit()
        notes.setPlaceholderText("Notas rápidas sobre o dia...")
        notes.setText(self.db.get_setting(f"daily_review:{self._selected_date_str()}", ""))
        layout.addWidget(notes, stretch=1)
        move_pending = QCheckBox("Mover pendentes para amanhã")
        layout.addWidget(move_pending)
        button_row = QHBoxLayout()
        save_btn = QPushButton("Salvar")
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setObjectName("secondaryButton")
        button_row.addStretch()
        button_row.addWidget(cancel_btn)
        button_row.addWidget(save_btn)
        layout.addLayout(button_row)
        cancel_btn.clicked.connect(dialog.reject)

        def save_review():
            self.db.set_setting(f"daily_review:{self._selected_date_str()}", notes.toPlainText().strip())
            if move_pending.isChecked():
                tomorrow = (self.selected_date + timedelta(days=1)).strftime(DATE_FORMAT)
                for task in pending:
                    self.db.postpone_task_with_reason(task.id, tomorrow, "revisão diária")
            dialog.accept()

        save_btn.clicked.connect(save_review)
        if dialog.exec():
            self._refresh_all_calendars()
            self._load_tasks_for_selected_date()

    def _auto_plan_selected_day(self):
        tasks = [task for task in self.db.get_tasks_by_date(self._selected_date_str()) if not task.completed]
        if not tasks:
            return
        ordered = sorted(
            tasks,
            key=lambda task: (
                0 if task.has_scheduled_time else 1,
                task.start_time or "99:99",
                {"high": 0, "normal": 1, "low": 2}.get(task.priority, 1),
                {"hard": 0, "medium": 1, "easy": 2}.get(task.difficulty, 1),
                task.created_at,
            ),
        )
        self.db.update_task_order([task.id for task in ordered])
        QMessageBox.information(
            self,
            "Dia planejado",
            "As tarefas pendentes foram reorganizadas por horário, prioridade e dificuldade.",
        )
        self._load_tasks_for_selected_date()

    def _open_focus_mode(self):
        tasks = [task for task in self.db.get_tasks_by_date(self._selected_date_str()) if not task.completed]
        if not tasks:
            QMessageBox.information(self, "Modo foco", "Não há tarefas pendentes para focar neste dia.")
            return
        task = tasks[0]

        dialog = QDialog(self)
        dialog.setWindowTitle("Modo foco")
        dialog.setMinimumSize(380, 260)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        title = QLabel(task.title)
        title.setObjectName("modalTitle")
        title.setWordWrap(True)
        layout.addWidget(title)

        mode = QComboBox()
        mode.addItem("25 min foco", 25 * 60)
        mode.addItem("50 min foco", 50 * 60)
        mode.addItem("5 min pausa", 5 * 60)
        layout.addWidget(mode)

        timer_label = QLabel("25:00")
        timer_label.setObjectName("metricsValue")
        timer_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(timer_label)

        state = {"remaining": 25 * 60, "running": False}
        timer = QTimer(dialog)

        def render():
            minutes, seconds = divmod(state["remaining"], 60)
            timer_label.setText(f"{minutes:02d}:{seconds:02d}")

        def reset_duration():
            if state["running"]:
                return
            state["remaining"] = mode.currentData()
            render()

        def tick():
            state["remaining"], finished = advance_countdown(state["remaining"])
            render()
            if finished:
                timer.stop()
                state["running"] = False
                start_btn.setText("Iniciar")
                if self.tray_icon:
                    self.tray_icon.showMessage("Modo foco", "Sessão concluída.", QSystemTrayIcon.Information, 5000)

        def toggle():
            state["running"] = not state["running"]
            if state["running"]:
                start_btn.setText("Pausar")
                timer.start(1000)
            else:
                start_btn.setText("Iniciar")
                timer.stop()

        mode.currentIndexChanged.connect(reset_duration)
        timer.timeout.connect(tick)

        button_row = QHBoxLayout()
        start_btn = QPushButton("Iniciar")
        start_btn.clicked.connect(toggle)
        reset_btn = QPushButton("Reiniciar")
        reset_btn.setObjectName("secondaryButton")
        reset_btn.clicked.connect(lambda: (timer.stop(), state.update({"running": False, "remaining": mode.currentData()}), start_btn.setText("Iniciar"), render()))
        close_btn = QPushButton("Fechar")
        close_btn.setObjectName("secondaryButton")
        close_btn.clicked.connect(dialog.accept)
        button_row.addWidget(start_btn)
        button_row.addWidget(reset_btn)
        button_row.addWidget(close_btn)
        layout.addLayout(button_row)

        dialog.exec()

    def _save_new_task_from_data(self, data: dict):
        aligned_date = self.db.align_date_to_recurrence(
            self.selected_date, data["recurrence"], data["recurrence_days"]
        )
        new_task_id = self.db.add_task(
            title=data["title"],
            description=data["description"],
            task_date=aligned_date.strftime("%Y-%m-%d"),
            start_time=data["start_time"],
            end_time=data["end_time"],
            priority=data["priority"],
            category_id=data["category_id"],
            recurrence=data["recurrence"],
            recurrence_days=data["recurrence_days"],
            recurrence_count=data["recurrence_count"],
            difficulty=data["difficulty"],
        )
        if data["recurrence"] != "none":
            self.db.generate_recurring_tasks(
                new_task_id,
                data["recurrence"],
                data["recurrence_days"],
                data["recurrence_count"],
            )
        self._select_rescheduled_task_date(new_task_id)
        self.quick_add_input.clear()
        self._refresh_all_calendars()
        self._load_tasks_for_selected_date()

    # ------------------------------------------------------------------
    # Ações de tarefa: criar / concluir / editar / excluir
    # ------------------------------------------------------------------
    def _open_new_task_modal_from_quick_add(self):
        prefilled_title = self.quick_add_input.text().strip()
        dialog = NewTaskDialog(self, default_title=prefilled_title, db=self.db)
        if dialog.exec():
            self._save_new_task_from_data(dialog.get_result())

    def _on_task_toggled(self, task_id: int, completed: bool):
        self.db.toggle_complete(task_id, completed)
        if not completed:
            self._select_rescheduled_task_date(task_id)
        self._load_tasks_for_selected_date()
        self._refresh_all_calendars()

    def _on_external_event_sent(self, event_id: int, sent: bool):
        """Atualiza a conclusão na aba de lembretes sem tocar no banco do Auxiliar."""
        self.db.set_external_event_sent(event_id, sent)
        self._load_tasks_for_selected_date()
        self._refresh_all_calendars()

    def _on_postpone_task_requested(self, task_id: int):
        task = self.db.get_task_by_id(task_id)
        if task is None:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Adiar tarefa")
        dialog.setModal(True)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        title_label = QLabel(f'Adiar "{task.title}"')
        title_label.setObjectName("modalTitle")
        layout.addWidget(title_label)

        info_label = QLabel("Escolha para quando esta tarefa deve ser movida.")
        info_label.setObjectName("subtitleLabel")
        layout.addWidget(info_label)

        date_edit = QDateEdit()
        today = QDate.currentDate()
        tomorrow = today.addDays(1)
        date_edit.setDisplayFormat("dd/MM/yyyy")
        date_edit.setCalendarPopup(True)
        date_edit.setMinimumDate(today)
        date_edit.setDate(tomorrow)
        layout.addWidget(date_edit)

        reason_input = QLineEdit()
        reason_input.setPlaceholderText("Motivo do adiamento (opcional)")
        layout.addWidget(reason_input)

        selected_date = None

        def choose_date(qdate: QDate):
            nonlocal selected_date
            selected_date = qdate
            dialog.accept()

        button_row = QHBoxLayout()
        if task.task_date != today.toString(Qt.DateFormat.ISODate):
            today_btn = QPushButton("Mover para hoje")
            today_btn.clicked.connect(lambda: choose_date(today))
            button_row.addWidget(today_btn)

        tomorrow_btn = QPushButton("Amanhã")
        tomorrow_btn.clicked.connect(lambda: choose_date(tomorrow))
        button_row.addWidget(tomorrow_btn)
        custom_btn = QPushButton("Usar data")
        custom_btn.clicked.connect(lambda: choose_date(date_edit.date()))
        button_row.addWidget(custom_btn)
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setObjectName("secondaryButton")
        cancel_btn.clicked.connect(dialog.reject)
        button_row.addWidget(cancel_btn)
        layout.addLayout(button_row)

        if not dialog.exec() or selected_date is None:
            return

        self.db.postpone_task_with_reason(
            task_id,
            selected_date.toString(Qt.DateFormat.ISODate),
            reason_input.text(),
        )
        self._select_rescheduled_task_date(task_id)
        self._refresh_all_calendars()
        self._load_tasks_for_selected_date()

    def _on_edit_task_requested(self, task_id: int):
        task = self.db.get_task_by_id(task_id)
        if task is None:
            return

        series_base_id = task.parent_id or task.id
        series_base_task = (
            self.db.get_task_by_id(series_base_id)
            if task.parent_id is not None
            else task
        )
        if series_base_task is None:
            series_base_task = task

        # Ocorrências antigas podem ter sido geradas antes de recurrence_days
        # ser preservado nas filhas. Usa a tarefa-base para mostrar/alterar a
        # configuração real da série no modal.
        dialog_task = task
        if task.parent_id is not None:
            dialog_task = replace(
                task,
                recurrence=series_base_task.recurrence,
                recurrence_days=series_base_task.recurrence_days,
                recurrence_count=series_base_task.recurrence_count,
            )

        dialog = NewTaskDialog(self, task=dialog_task, db=self.db)
        if dialog.exec():
            data = dialog.get_result()
            previous_recurrence = series_base_task.recurrence
            previous_recurrence_days = getattr(series_base_task, "recurrence_days", "")
            previous_recurrence_count = getattr(series_base_task, "recurrence_count", 0)
            current_task_date = date.fromisoformat(task.recurrence_date or task.task_date)
            aligned_date = self.db.align_date_to_recurrence(
                current_task_date, data["recurrence"], data["recurrence_days"]
            )
            series_base_date = date.fromisoformat(series_base_task.recurrence_date or series_base_task.task_date)
            aligned_series_base_date = self.db.align_date_to_recurrence(
                series_base_date, data["recurrence"], data["recurrence_days"]
            )
            self.db.update_task(
                task_id=task_id,
                title=data["title"],
                description=data["description"],
                task_date=aligned_date.strftime("%Y-%m-%d"),
                start_time=data["start_time"],
                end_time=data["end_time"],
                priority=data["priority"],
                category_id=data["category_id"],
                recurrence=data["recurrence"],
                recurrence_days=data["recurrence_days"],
                recurrence_count=data["recurrence_count"],
                difficulty=data["difficulty"],
            )
            # Se a recorrência foi definida ou alterada durante a edição
            # (ex.: a tarefa era única e o usuário passou a marcá-la como
            # diária/semanal/mensal, ou trocou os dias da semana de uma
            # recorrência semanal já existente), gera as ocorrências
            # futuras agora. Só dispara quando algo relevante realmente
            # mudou, para não duplicar tarefas toda vez que a tarefa é
            # apenas editada sem alterar a recorrência.
            recurrence_changed = data["recurrence"] != previous_recurrence
            days_changed = data["recurrence_days"] != previous_recurrence_days
            count_changed = data["recurrence_count"] != previous_recurrence_count
            if recurrence_changed or days_changed or count_changed:
                if series_base_id != task_id:
                    self.db.update_task(
                        task_id=series_base_id,
                        title=data["title"],
                        description=data["description"],
                        task_date=aligned_series_base_date.strftime("%Y-%m-%d"),
                        start_time=data["start_time"],
                        end_time=data["end_time"],
                        priority=data["priority"],
                        category_id=data["category_id"],
                        recurrence=data["recurrence"],
                        recurrence_days=data["recurrence_days"],
                        recurrence_count=data["recurrence_count"],
                        difficulty=data["difficulty"],
                    )
                # BUGFIX: antes de regerar as ocorrências com a NOVA
                # configuração de recorrência, é preciso excluir as
                # ocorrências futuras da configuração ANTIGA que ainda não
                # foram concluídas. Sem isso, elas ficam "órfãs" no banco
                # (não correspondem mais à recorrência atual da tarefa mãe)
                # e a lista acaba com dias duplicados/errados. Ocorrências
                # já concluídas são preservadas (fazem parte do histórico).
                self.db.delete_pending_children(series_base_id)
                if data["recurrence"] != "none":
                    self.db.generate_recurring_tasks(
                        series_base_id,
                        data["recurrence"],
                        data["recurrence_days"],
                        data["recurrence_count"],
                    )
                self._refresh_all_calendars()
            self._select_rescheduled_task_date(task_id)
            self._load_tasks_for_selected_date()

    def _on_delete_task_requested(self, task_id: int):
        task = self.db.get_task_by_id(task_id)
        if task is None:
            return

        is_recurring_task = task.parent_id is not None or task.recurrence != "none"
        if not is_recurring_task:
            confirm = QMessageBox.question(
                self,
                "Excluir tarefa",
                "Tem certeza que deseja excluir esta tarefa? Esta ação não pode ser desfeita.",
                QMessageBox.Yes | QMessageBox.No,
            )
            if confirm != QMessageBox.Yes:
                return
            self.db.delete_task(task_id)
            self._refresh_all_calendars()
            self._load_tasks_for_selected_date()
            return

        msg = QMessageBox(self)
        msg.setWindowTitle("Excluir tarefa recorrente")
        msg.setIcon(QMessageBox.Question)
        msg.setText("Esta tarefa faz parte de uma recorrência. O que você deseja excluir?")
        only_this_btn = msg.addButton("Apenas esta tarefa", QMessageBox.AcceptRole)
        future_btn = msg.addButton("Esta e posteriores", QMessageBox.DestructiveRole)
        cancel_btn = msg.addButton("Cancelar", QMessageBox.RejectRole)
        msg.setDefaultButton(only_this_btn)
        msg.exec()

        clicked = msg.clickedButton()
        if clicked == cancel_btn:
            return
        if clicked == only_this_btn:
            self.db.delete_task(task_id)
        elif clicked == future_btn:
            series_base_id = task.parent_id or task.id
            self.db.delete_series_from_date(series_base_id, task.task_date)

        self._refresh_all_calendars()
        self._load_tasks_for_selected_date()

    def _refresh_all_calendars(self):
        """Atualiza os indicadores de tarefas no calendário mensal e no strip semanal."""
        self.calendar.refresh_task_dates()
        self.week_strip.refresh_task_dates(
            self.db.get_all_task_dates(),
            self.db.get_pending_count_by_date(),
        )

    # ------------------------------------------------------------------
    # Atualização periódica das barras de prazo
    # ------------------------------------------------------------------
    def _refresh_deadline_visuals(self):
        """
        Chamado pelo QTimer a cada 60 s. Atualiza as barras de urgência
        e verifica se alguma tarefa entrou no estado danger para notificar.
        """
        for card in self.task_cards:
            card.refresh_deadline_visual()
        self._check_danger_notifications()

    def _sync_auxiliary_events(self, silent: bool = True, refresh: bool = True):
        """Atualiza a cópia local sem jamais abrir a origem para escrita."""
        result = self.db.sync_auxiliary_events()
        self._last_external_sync_result = result
        if result["status"] == "success":
            self.sync_cobrancas_btn.setToolTip(
                "Lembretes sincronizados: "
                f"{result['promises']} promessa(s), "
                f"{result['installments']} parcela(s)"
            )
            due_today = self.db.get_external_events_by_date(date.today().isoformat())
            new_due = [
                event for event in due_today
                if not event.sent and event.id not in self._notified_external_event_ids
            ]
            if new_due and self.tray_icon is not None:
                self._notified_external_event_ids.update(event.id for event in new_due)
                self.tray_icon.showMessage(
                    "Lembretes de cobrança para hoje",
                    f"Há {len(new_due)} promessa(s) ou parcela(s) para acompanhar.",
                    QSystemTrayIcon.Information,
                    6000,
                )
            if not silent:
                QMessageBox.information(
                    self,
                    "Cobranças sincronizadas",
                    f"{result['promises']} promessa(s) e "
                    f"{result['installments']} parcela(s) identificada(s) na origem.\n"
                    "Os lembretes concluídos permanecem na listagem.",
                )
        else:
            self.sync_cobrancas_btn.setToolTip(
                "Falha na última sincronização: " + result.get("error", "erro desconhecido")
            )
            if not silent:
                QMessageBox.warning(
                    self,
                    "Sincronização não realizada",
                    result.get("error", "Não foi possível ler o Auxiliar de Cobranças."),
                )
        if refresh:
            self._refresh_all_calendars()
            self._load_tasks_for_selected_date()
        return result

    # ------------------------------------------------------------------
    # Encerramento da aplicação
    # ------------------------------------------------------------------
    def closeEvent(self, event):
        """Salva a posição da janela e encerra o programa normalmente."""
        self._save_window_placement()
        event.accept()


def main():
    configure_windows_app_identity()
    app = QApplication(sys.argv)
    app.setApplicationName("Gerenciador de Tarefas Pessoal")
    app.setWindowIcon(QIcon(APP_ICON_PATH))

    window = MainWindow()
    window.show_with_saved_placement()

    sys.exit(app.exec())


if __name__ == '__main__':
    raise SystemExit('Inicie a plataforma pelo Iniciar.cmd da pasta raiz.')
