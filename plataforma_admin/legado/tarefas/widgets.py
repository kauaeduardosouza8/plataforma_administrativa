"""
widgets.py
----------
Widgets customizados reutilizáveis da aplicação:

- DeadlineBar: a barra de progresso que representa visualmente a
  urgência do prazo de uma tarefa (verde -> amarelo -> vermelho).
- TaskCardWidget: o "card" de cada tarefa na lista diária, com
  checkbox, título, metadados e a DeadlineBar embutida.
- NewTaskDialog: o modal (QDialog) usado para criar/editar uma tarefa.

Estes widgets dependem apenas de PySide6 e da entidade `Task` do
database.py — nunca acessam o banco diretamente (quem decide
persistir é a camada de UI principal em main.py).
"""

import sqlite3
from datetime import date, datetime, timedelta
from PySide6.QtCore import (
    Qt, Signal, QTime, QDate, QMimeData,
)
from PySide6.QtGui import QColor, QFontMetrics, QDrag
from PySide6.QtWidgets import (
    QFrame, QLabel, QCheckBox, QPushButton, QVBoxLayout,
    QHBoxLayout, QProgressBar, QDialog, QLineEdit, QTextEdit,
    QComboBox, QSizePolicy, QStyle, QStyleOption, QStylePainter,
    QColorDialog, QMessageBox, QListWidget, QListWidgetItem, QInputDialog,
    QStackedWidget, QTimeEdit, QSpinBox, QApplication, QGridLayout,
    QScrollArea, QWidget,
)

from plataforma_admin.legado.tarefas.database import Task, ExternalEvent, DatabaseManager
from plataforma_admin.legado.tarefas.styles import URGENCY_COLORS, PRIORITY_COLORS


# ===========================================================================
# ElideLabel — QLabel que trunca o texto com "…" no limite da largura
# ===========================================================================
class ElideLabel(QLabel):
    """
    QLabel customizado que elide (trunca com "…") o texto automaticamente
    quando ele não cabe na largura disponível, em vez de quebrar em nova
    linha ou forçar scroll horizontal.

    O cálculo é feito no paintEvent, que é chamado sempre que o widget
    é redimensionado — então a elide se recalcula dinamicamente quando o
    usuário redimensiona a janela ou recolhe o calendário.
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def setText(self, text: str):
        self._full_text = text
        super().setText(text)
        self.update()

    def minimumSizeHint(self):
        # Permite que o layout preserve os controles compactos e reduza o
        # texto com reticências em janelas estreitas, sem alargar o cartão.
        hint = super().minimumSizeHint()
        hint.setWidth(0)
        return hint

    def paintEvent(self, event):
        fm = QFontMetrics(self.font())
        available_width = self.contentsRect().width()
        elided = fm.elidedText(self._full_text, Qt.ElideRight, available_width)
        # Pintar não deve alterar texto/layout nem invalidar a pintura em curso.
        # O QLabel mantém o valor completo para leitura e acessibilidade.
        painter = QStylePainter(self)
        option = QStyleOption()
        option.initFrom(self)
        painter.drawPrimitive(QStyle.PE_Widget, option)
        painter.drawItemText(self.contentsRect(), self.alignment() | Qt.TextSingleLine,
                             self.palette(), self.isEnabled(), elided, self.foregroundRole())


# ===========================================================================
# WeekStripWidget — Coluna vertical com os 7 dias da semana atual
# ===========================================================================
class WeekStripWidget(QFrame):
    """
    Widget compacto exibido no painel esquerdo quando o calendário mensal
    está recolhido. Mostra os 7 dias da semana atual em coluna vertical,
    cada um com o dia da semana abreviado (Seg, Ter…) e o número do dia.

    Clicar em um dia emite o sinal date_clicked, que a janela principal
    usa para atualizar a lista de tarefas — mesma interface do calendário
    mensal. Dias com tarefas pendentes recebem um ponto indicador.
    """

    date_clicked = Signal(QDate)

    WEEKDAY_ABBR = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sab", "Dom"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("weekStrip")
        self._selected_date = QDate.currentDate()
        self._task_dates: set[str] = set()
        self._pending_dates: dict[str, int] = {}
        self._day_buttons: list[QPushButton] = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        # Margens mínimas para maximizar o espaço dos botões dentro da
        # largura fixa de ~96px que o painel esquerdo recebe ao minimizar.
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(2)

        # 7 botões, um por dia — expandem verticalmente para preencher
        # todo o painel, sem largura mínima forçada.
        for _ in range(7):
            btn = QPushButton()
            btn.setObjectName("weekDayBtn")
            # Altura mínima reduzida para caber os 7 dias mesmo em telas
            # de menor resolução vertical sem precisar de scroll.
            btn.setMinimumHeight(36)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            btn.clicked.connect(self._on_day_clicked)
            layout.addWidget(btn)
            self._day_buttons.append(btn)

        self._refresh_days()

    def _refresh_days(self):
        """Recalcula os dias da semana atual e atualiza os botões."""
        today = QDate.currentDate()
        # Encontra a segunda-feira da semana atual
        days_to_monday = today.dayOfWeek() - 1  # dayOfWeek: 1=Seg, 7=Dom
        monday = today.addDays(-days_to_monday)

        for i, btn in enumerate(self._day_buttons):
            day = monday.addDays(i)
            day_str = day.toString("yyyy-MM-dd")
            # Abreviação de 2 letras para caber na largura estreita (Se/Te/Qa...)
            weekday = self.WEEKDAY_ABBR[i][:2]
            number = day.day()

            # Ponto indicador de tarefa pendente — sobrescrito na linha do número
            has_pending = self._pending_dates.get(day_str, 0) > 0
            dot = "•" if day_str in self._task_dates else ""
            # Formato compacto: abreviação em cima, número embaixo, ponto opcional
            btn.setText(f"{weekday}\n{number:02d}\n{dot}" if dot else f"{weekday}\n{number:02d}")

            btn.setProperty("qdate_str", day_str)

            # Estilo visual: selecionado tem prioridade, depois hoje, pendente, normal
            if day == self._selected_date:
                btn.setObjectName("weekDayBtnSelected")
            elif day == today:
                btn.setObjectName("weekDayBtnToday")
            elif has_pending:
                btn.setObjectName("weekDayBtnPending")
            else:
                btn.setObjectName("weekDayBtn")

            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _on_day_clicked(self):
        btn = self.sender()
        day_str = btn.property("qdate_str")
        if not day_str:
            return
        qdate = QDate.fromString(day_str, "yyyy-MM-dd")
        self._selected_date = qdate
        self._refresh_days()
        self.date_clicked.emit(qdate)

    def set_selected_date(self, qdate: QDate):
        self._selected_date = qdate
        self._refresh_days()

    def refresh_task_dates(self, task_dates: set, pending_dates: dict):
        """Atualiza quais dias têm tarefas, para mostrar os indicadores."""
        self._task_dates = task_dates
        self._pending_dates = pending_dates
        self._refresh_days()


# ===========================================================================
# DeadlineBar — Barra visual de urgência do prazo
# ===========================================================================
class DeadlineBar(QProgressBar):
    """
    Barra de progresso que representa o quão perto a tarefa está do seu
    horário de término esperado (end_time), dentro da janela planejada
    start_time -> end_time.

    LÓGICA DE CÁLCULO (núcleo do requisito "Visualização Gráfica de Prazos"):

    1. Cada tarefa tem um horário de início esperado (start_time) e um
       horário de término esperado (end_time), ambos no dia da tarefa
       (task_date). Juntos formam a "janela planejada" da atividade.
    2. O "progresso decorrido" é a fração de tempo já consumida dentro
       dessa janela, calculada como:

           progresso = (agora - inicio) / (fim - inicio)

       Esse valor é limitado (clamp) entre 0% e 100%:
       - 0%   => ainda não chegou o horário de início planejado
       - 100% => já passou do horário de término planejado
    3. A cor da barra é definida por faixas dessa porcentagem:
           < 60%  -> verde   (dentro do horário, folga confortável)
           60-85% -> amarelo/laranja (se aproximando do fim da janela)
           > 85%  -> vermelho (muito perto do fim, ou já passou do horário)

       Esses limiares (60/85) foram escolhidos para dar uma margem de
       alerta antes do horário de término, evitando que o usuário só
       perceba a urgência quando já for tarde demais. Note que a cor
       vermelha é o ÚNICO indicador de atraso — não há texto explícito
       de "atrasada", apenas o sinal visual.
    4. Se a tarefa já está concluída, a barra fica neutra (cinza) e
       cheia, pois a urgência deixou de ser relevante.

    IMPORTANTE: esta barra representa apenas a janela planejada da tarefa
    e nunca altera dados.
    """

    # Limiares de transição de cor (em fração de 0.0 a 1.0)
    THRESHOLD_WARNING = 0.60
    THRESHOLD_DANGER = 0.85

    def __init__(self, task: Task, parent=None):
        super().__init__(parent)
        self.setObjectName("deadlineBar")
        self.setRange(0, 100)
        self.setTextVisible(False)
        self.setFixedHeight(8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.update_from_task(task)

    def update_from_task(self, task: Task):
        """Recalcula o progresso e a cor com base no estado atual da tarefa."""
        percent, color = self.calculate_urgency(task)
        self.setValue(int(percent * 100))
        # Define a cor do "chunk" (parte preenchida) dinamicamente via QSS inline.
        self.setStyleSheet(
            f"QProgressBar#deadlineBar::chunk {{ background-color: {color}; border-radius: 5px; }}"
        )

    @classmethod
    def calculate_urgency(cls, task: Task) -> tuple[float, str]:
        """
        Retorna (fracao_de_progresso, cor_hex) para a tarefa informada.
        Método isolado (classmethod) para poder ser testado/reaproveitado
        sem precisar instanciar o widget gráfico.
        """
        if task.completed:
            return 1.0, URGENCY_COLORS["done"]

        start = task.start_datetime()
        end = task.end_datetime()
        now = datetime.now()

        total_window = (end - start).total_seconds()
        elapsed = (now - start).total_seconds()

        if total_window <= 0:
            # Janela inválida/zero (fim <= início) -> trata como já vencido
            fraction = 1.0
        else:
            fraction = elapsed / total_window

        # Clamp entre 0.0 e 1.0
        fraction = max(0.0, min(1.0, fraction))

        if fraction < cls.THRESHOLD_WARNING:
            color = URGENCY_COLORS["safe"]
        elif fraction < cls.THRESHOLD_DANGER:
            color = URGENCY_COLORS["warning"]
        else:
            color = URGENCY_COLORS["danger"]

        return fraction, color

    @staticmethod
    def format_time_remaining(task: Task) -> str:
        """
        Gera um texto curto e legível sobre a janela planejada da tarefa.

        Com horário definido: 'Início às HH:MM' (antes de começar),
        'Até HH:MM' (durante a janela), ou 'HH:MM–HH:MM' (depois do
        término) — sem nenhuma palavra como "atrasada"; o atraso é
        comunicado somente pela cor vermelha da barra, nunca por texto.

        Sem horário definido: a legenda mostra a data da tarefa
        ('Hoje', 'Amanhã' ou 'DD/MM'), já que a urgência aqui é medida
        pelo dia inteiro, não por uma hora específica.
        """
        if task.completed:
            return "Concluída"

        now = datetime.now()

        if not task.has_scheduled_time:
            task_day = datetime.strptime(task.task_date, "%Y-%m-%d").date()
            today = now.date()
            if task_day == today:
                return "Hoje"
            elif task_day == today + timedelta(days=1):
                return "Amanhã"
            else:
                return task_day.strftime("%d/%m")

        start = task.start_datetime()
        end = task.end_datetime()

        if now < start:
            return f"Início às {task.start_time}"
        elif now <= end:
            return f"Até {task.end_time}"
        else:
            return f"{task.start_time}–{task.end_time}"


# ===========================================================================
# PriorityBadge — Etiqueta textual indicando o nível de prioridade
# ===========================================================================
class PriorityBadge(QLabel):
    """
    Etiqueta textual colorida para deixar a prioridade legível sem depender
    de um ícone pequeno.
    """

    PRIORITY_LABELS_PT = {
        "low": "Baixa",
        "normal": "Normal",
        "high": "Alta",
    }

    def __init__(self, priority: str, parent=None):
        super().__init__(parent)
        self.setObjectName("priorityBadge")
        self.setAlignment(Qt.AlignCenter)
        self.set_priority(priority)

    def set_priority(self, priority: str):
        color = PRIORITY_COLORS.get(priority, PRIORITY_COLORS["normal"])
        label = self.PRIORITY_LABELS_PT.get(priority, "Normal")
        self.setText(label)
        self.setToolTip(f"Prioridade {label.lower()}")
        self.setStyleSheet(
            f"""
            QLabel#priorityBadge {{
                background-color: {color};
                color: white;
                border-radius: 7px;
                padding: 2px 8px;
                font-size: 10px;
                font-weight: 700;
            }}
            """
        )


# ===========================================================================
# ExternalEventCardWidget — Lembrete somente leitura do sistema de cobranças
# ===========================================================================
class ExternalEventCardWidget(QFrame):
    """Lembrete com conclusão local, sem alterar o sistema de cobranças."""

    sent_changed = Signal(int, bool)
    COMPACT_HEIGHT = 76

    def __init__(self, event: ExternalEvent, parent=None):
        super().__init__(parent)
        self.external_event = event
        self.setObjectName("taskCard")
        self.setFrameShape(QFrame.NoFrame)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(self.COMPACT_HEIGHT)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        stripe_container = QFrame()
        stripe_container.setObjectName("categoryStripeContainer")
        stripe_container.setFixedWidth(13)
        stripe_layout = QVBoxLayout(stripe_container)
        stripe_layout.setContentsMargins(4, 5, 3, 5)
        stripe = QFrame()
        stripe.setFixedWidth(6)
        color = "#2E86DE" if event.source_type == "promise" else "#F39C12"
        stripe.setStyleSheet(f"background-color: {color}; border-radius: 3px;")
        stripe_layout.addWidget(stripe)
        root.addWidget(stripe_container)

        content = QFrame()
        content.setObjectName("taskCardContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(9, 6, 10, 6)
        layout.setSpacing(3)
        root.addWidget(content, stretch=1)

        top = QHBoxLayout()
        self.sent_checkbox = QCheckBox("Enviado")
        self.sent_checkbox.setChecked(event.sent)
        self.sent_checkbox.setToolTip(
            "Marcar que o lembrete foi enviado; não registra pagamento no Auxiliar"
        )
        self.sent_checkbox.toggled.connect(self._on_sent_toggled)
        top.addWidget(self.sent_checkbox)
        self.badge = QLabel("LEMBRETE DE COBRANÇA")
        self.badge.setObjectName("taskMeta")
        self.badge.setToolTip(
            "Sincronizado automaticamente; pagamento somente no Auxiliar de Cobranças"
        )
        top.addWidget(self.badge)
        top.addStretch()
        kind = "Promessa" if event.source_type == "promise" else "Parcela"
        kind_label = QLabel(kind)
        kind_label.setObjectName("taskMeta")
        top.addWidget(kind_label)
        layout.addLayout(top)

        self.title_label = ElideLabel(event.title)
        self.title_label.setObjectName("taskTitle")
        self.title_label.setToolTip(event.title)
        layout.addWidget(self.title_label)

        meta = event.description
        if event.erp_code:
            meta = f"Código {event.erp_code}  •  {meta}"
        if event.source_type == "promise":
            scheduled_at = "não informado"
            raw_timestamp = (event.source_created_at or "").strip()
            try:
                # Uma data sem horário não autoriza apresentar meia-noite.
                if len(raw_timestamp) >= 16:
                    scheduled_at = datetime.fromisoformat(raw_timestamp).strftime("%d/%m/%Y às %H:%M")
            except ValueError:
                pass
            meta = f"Agendado em: {scheduled_at}  •  {meta}"
        details = ElideLabel(meta)
        details.setObjectName("taskMeta")
        details.setToolTip(meta)
        layout.addWidget(details)
        self._apply_sent_state()

    def _on_sent_toggled(self, checked: bool):
        self.external_event.sent = checked
        self._apply_sent_state()
        self.sent_changed.emit(self.external_event.id, checked)

    def _apply_sent_state(self):
        if self.external_event.sent:
            self.setObjectName("taskCardCompleted")
            self.title_label.setObjectName("taskTitleCompleted")
            self.badge.setText("LEMBRETE ENVIADO")
        else:
            self.setObjectName("taskCard")
            self.title_label.setObjectName("taskTitle")
            self.badge.setText("LEMBRETE DE COBRANÇA")
        self.style().unpolish(self)
        self.style().polish(self)
        self.title_label.style().unpolish(self.title_label)
        self.title_label.style().polish(self.title_label)
        self.update()


class _TaskDragHandle(QLabel):
    def __init__(self, card):
        super().__init__("⠿", card)
        self._start_pos = None
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(26, 32)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Arrastar para reordenar")
        self.setAccessibleName(self.toolTip())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_pos = event.position().toPoint()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._start_pos = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self._start_pos is None or not event.buttons() & Qt.LeftButton:
            return
        if (event.position().toPoint() - self._start_pos).manhattanLength() < QApplication.startDragDistance():
            return

        card = self.parentWidget()
        hotspot = self.mapTo(card, self._start_pos)
        self._start_pos = None

        mime = QMimeData()
        mime.setData("application/x-task-id", str(card.task.id).encode("utf-8"))
        drag = QDrag(card)
        drag.setMimeData(mime)
        drag.setPixmap(card.grab())
        drag.setHotSpot(hotspot)
        drag.exec(Qt.MoveAction)


# ===========================================================================
# TaskCardWidget — Card individual de tarefa na lista diária
# ===========================================================================
class TaskCardWidget(QFrame):
    """
    Representa visualmente uma única tarefa na lista do painel direito.

    Sinais emitidos:
        toggled(task_id, bool)  -> quando o checkbox de conclusão muda
        edit_requested(task_id) -> quando o usuário pede para editar
        postpone_requested(task_id) -> quando o usuário pede para adiar
        delete_requested(task_id) -> quando o usuário pede para excluir
    """

    toggled = Signal(int, bool)
    edit_requested = Signal(int)
    postpone_requested = Signal(int)
    delete_requested = Signal(int)
    COMPACT_HEIGHT = 76

    def __init__(self, task: Task, parent=None):
        super().__init__(parent)
        self.task = task
        self.setObjectName("taskCard")
        self.setFrameShape(QFrame.NoFrame)
        # O cartão nunca deve absorver o espaço vertical restante da lista.
        # Isso mantém a mesma altura com uma ou muitas tarefas.
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(self.COMPACT_HEIGHT)
        self._build_ui()
        self._apply_completed_state(animate=False)

    def _build_ui(self):
        # Layout raiz: [faixa de categoria] + [ícone de reordenação] + [conteúdo]
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Faixa lateral de categoria (indicador visual de cor)
        stripe_container = QFrame()
        stripe_container.setObjectName("categoryStripeContainer")
        stripe_container.setFixedWidth(13)
        stripe_layout = QVBoxLayout(stripe_container)
        stripe_layout.setContentsMargins(4, 5, 3, 5)
        stripe_layout.setSpacing(0)
        self.category_stripe = QFrame()
        self.category_stripe.setFixedWidth(6)
        self._update_category_stripe_color()
        stripe_layout.addWidget(self.category_stripe)
        root.addWidget(stripe_container)
        root.addWidget(_TaskDragHandle(self), alignment=Qt.AlignVCenter)

        # --- Coluna de botões empilhados verticalmente à esquerda ---
        # Ficam na lateral esquerda do card, um em cima do outro, com
        # largura fixa — deixam o conteúdo (título/metadados) respirar
        # à direita sem competir horizontalmente com os controles.
        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(3)

        self.edit_btn = QPushButton("Editar")
        self.edit_btn.setObjectName("cardActionBtn")
        self.edit_btn.setFixedSize(44, 22)
        self.edit_btn.setToolTip("Editar tarefa")
        self.edit_btn.clicked.connect(lambda: self.edit_requested.emit(self.task.id))
        action_row.addWidget(self.edit_btn)

        self.postpone_btn = QPushButton("Adiar")
        self.postpone_btn.setObjectName("cardActionBtn")
        self.postpone_btn.setFixedSize(46, 22)
        self.postpone_btn.setToolTip("Adiar tarefa")
        self.postpone_btn.clicked.connect(lambda: self.postpone_requested.emit(self.task.id))
        action_row.addWidget(self.postpone_btn)

        self.delete_btn = QPushButton("Excluir")
        self.delete_btn.setObjectName("cardDeleteBtn")
        self.delete_btn.setFixedSize(50, 22)
        self.delete_btn.setToolTip("Excluir tarefa")
        self.delete_btn.clicked.connect(lambda: self.delete_requested.emit(self.task.id))
        action_row.addWidget(self.delete_btn)

        # --- Área de conteúdo: checkbox + prioridade + título + metadados + barra ---
        content = QFrame()
        content.setObjectName("taskCardContent")
        outer = QVBoxLayout(content)
        outer.setContentsMargins(7, 5, 9, 5)
        outer.setSpacing(2)
        root.addWidget(content, stretch=1)

        self.priority_bar = QFrame()
        self.priority_bar.setFixedHeight(3)
        self._update_priority_bar_color()
        outer.addWidget(self.priority_bar)

        # Linha 1: checkbox + etiqueta de prioridade + título
        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        top_row.setContentsMargins(0, 0, 0, 0)

        self.checkbox = QCheckBox()
        self.checkbox.setChecked(self.task.completed)
        self.checkbox.toggled.connect(self._on_toggle)
        top_row.addWidget(self.checkbox)

        self.priority_badge = PriorityBadge(self.task.priority)
        top_row.addWidget(self.priority_badge)

        self.title_label = ElideLabel(self.task.title)
        self.title_label.setWordWrap(False)  # sem wrap para manter altura compacta
        top_row.addWidget(self.title_label, stretch=1)
        top_row.addLayout(action_row)

        outer.addLayout(top_row)

        # Linha 2: metadados (horário, dificuldade e descrição)
        meta_text = self._build_meta_text()
        self.meta_label = ElideLabel(meta_text)
        self.meta_label.setObjectName("taskMeta")
        outer.addWidget(self.meta_label)

        # Linha 3: barra de prazo ou legenda de data
        self.deadline_page = QFrame()
        self.deadline_page.setObjectName("cardInfoPage")
        deadline_row = QHBoxLayout(self.deadline_page)
        deadline_row.setContentsMargins(0, 0, 0, 0)
        deadline_row.setSpacing(6)

        self.deadline_bar = DeadlineBar(self.task)
        deadline_row.addWidget(self.deadline_bar, stretch=1)

        self.time_label = QLabel(DeadlineBar.format_time_remaining(self.task))
        self.time_label.setObjectName("taskMeta")
        self.time_label.setMinimumWidth(84)
        self.time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        deadline_row.addWidget(self.time_label)

        self.date_only_page = QFrame()
        self.date_only_page.setObjectName("cardInfoPage")
        date_only_row = QHBoxLayout(self.date_only_page)
        date_only_row.setContentsMargins(0, 0, 0, 0)
        self.date_only_label = QLabel(DeadlineBar.format_time_remaining(self.task))
        self.date_only_label.setObjectName("taskMeta")
        self.date_only_label.setAlignment(Qt.AlignCenter)
        date_only_row.addWidget(self.date_only_label)

        self.bottom_stack = QStackedWidget()
        self.bottom_stack.setObjectName("cardBottomStack")
        self.bottom_stack.setMinimumHeight(17)
        self.bottom_stack.addWidget(self.deadline_page)
        self.bottom_stack.addWidget(self.date_only_page)
        self._update_bottom_stack_page()

        outer.addWidget(self.bottom_stack)

        # O QFrame "content" não deve ter sua própria borda/fundo distinto do
        # card pai (a aparência de card vem do objectName aplicado em `self`),
        # então mantemos `content` sem objectName estilizado próprio.

    def _update_category_stripe_color(self):
        """Define a cor da faixa lateral conforme a categoria da tarefa (ou neutra, se sem categoria)."""
        color = self.task.category_color or "#D6D9E0"
        self.category_stripe.setStyleSheet(
            f"background-color: {color}; border-radius: 3px;"
        )

    def _update_priority_bar_color(self):
        color = PRIORITY_COLORS.get(self.task.priority, PRIORITY_COLORS["normal"])
        self.priority_bar.setStyleSheet(
            f"background-color: {color}; border-radius: 2px;"
        )

    def _build_meta_text(self) -> str:
        if self.task.has_scheduled_time:
            text = f"🕐 {self.task.start_time} – {self.task.end_time}"
        else:
            text = "🕐 Sem horário definido"
        extras = []
        difficulty_label = {"easy": "fácil", "medium": "média", "hard": "difícil"}.get(
            self.task.difficulty, "média"
        )
        extras.append(difficulty_label)
        if self.task.postpone_reason:
            extras.append(f"adiada: {self.task.postpone_reason}")
        if extras:
            text += "  •  " + "  •  ".join(extras)
        if self.task.description:
            text += f"  •  {self.task.description}"
        return text

    def _on_toggle(self, checked: bool):
        self.task.completed = checked
        self._apply_completed_state(animate=True)
        self.toggled.emit(self.task.id, checked)

    def _update_bottom_stack_page(self):
        """
        Decide qual página mostrar na linha inferior do card:
          - apenas a legenda de data, sem barra (índice 1), se a tarefa
            não tem horário definido;
          - barra de prazo + tempo restante (índice 0), caso contrário.
        """
        if not self.task.has_scheduled_time:
            self.bottom_stack.setCurrentIndex(1)
        else:
            self.bottom_stack.setCurrentIndex(0)

    def _apply_completed_state(self, animate: bool):
        """
        Aplica o estado visual por estilo, sem composição de opacidade.

        O argumento animate mantém a compatibilidade com os chamadores.
        Efeitos sobre cartões roláveis podem guardar imagens recortadas;
        a conclusão é indicada pelo título riscado e pelo estilo alternativo.
        """
        if self.task.completed:
            self.setObjectName("taskCardCompleted")
            self.title_label.setObjectName("taskTitleCompleted")
        else:
            self.setObjectName("taskCard")
            self.title_label.setObjectName("taskTitle")

        # Reaplica o stylesheet do objeto (necessário após mudar objectName em runtime)
        self.style().unpolish(self)
        self.style().polish(self)
        self.title_label.style().unpolish(self.title_label)
        self.title_label.style().polish(self.title_label)

        self.update()

        self.deadline_bar.update_from_task(self.task)
        time_text = DeadlineBar.format_time_remaining(self.task)
        self.time_label.setText(time_text)
        self.date_only_label.setText(time_text)
        self._update_bottom_stack_page()

    def refresh_deadline_visual(self):
        """
        Chamado periodicamente (via timer da janela principal) para atualizar
        a barra de prazo (ou a legenda de data, se a tarefa não tem horário)
        sem recriar o card.
        """
        self.deadline_bar.update_from_task(self.task)
        time_text = DeadlineBar.format_time_remaining(self.task)
        self.time_label.setText(time_text)
        self.date_only_label.setText(time_text)


# ===========================================================================
# NewTaskDialog — Modal para criar/editar tarefa
# ===========================================================================
class NewTaskDialog(QDialog):
    """
    Modal (QDialog) para inclusão ou edição de uma tarefa, com campos
    para título, descrição e planejamento.
    """

    def __init__(
        self,
        parent=None,
        task: Task | None = None,
        default_title: str = "",
        db: DatabaseManager | None = None,
        preset: dict | None = None,
    ):
        super().__init__(parent)
        self.task = task  # se não-None, estamos editando uma tarefa existente
        self.db = db
        self.preset = preset or {}
        self.setWindowTitle("Editar Tarefa" if task else "Nova Tarefa")
        self.setMinimumSize(760, 560)
        self.setModal(True)
        self._build_ui(default_title)
        self._fit_to_screen()

    def _build_ui(self, default_title: str):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(14, 16, 14, 12)
        outer_layout.setSpacing(10)

        title_caption = QLabel("Editar Tarefa" if self.task else "Nova Tarefa")
        title_caption.setObjectName("modalTitle")
        outer_layout.addWidget(title_caption)

        form_container = QFrame()
        layout = QGridLayout(form_container)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setHorizontalSpacing(12)
        layout.setVerticalSpacing(7)
        outer_layout.addWidget(form_container, stretch=1)

        # --- Título ---
        layout.addWidget(self._field_label("Título"), 0, 0, 1, 2)
        title_value = self.task.title if self.task else self.preset.get("title", default_title)
        self.title_input = QLineEdit(title_value)
        self.title_input.setPlaceholderText("Ex.: Finalizar relatório mensal")
        layout.addWidget(self.title_input, 1, 0, 1, 2)

        # --- Descrição ---
        layout.addWidget(self._field_label("Descrição (opcional)"), 2, 0, 1, 2)
        description_value = (
            self.task.description if self.task else self.preset.get("description", "")
        )
        self.description_input = QTextEdit(description_value)
        self.description_input.setPlaceholderText("Detalhes adicionais sobre a tarefa...")
        self.description_input.setFixedHeight(48)
        layout.addWidget(self.description_input, 3, 0, 1, 2)

        # --- Horário de início e término esperados ---
        self.define_time_checkbox = QCheckBox("Definir horário")
        # Desmarcado por padrao para tarefas novas; ao editar, reflete o
        # estado real da tarefa (marcado apenas se ela ja tem horario).
        has_time_initially = bool(self.task and self.task.has_scheduled_time) or bool(
            self.preset.get("start_time") and self.preset.get("end_time")
        )
        self.define_time_checkbox.setChecked(has_time_initially)
        self.define_time_checkbox.toggled.connect(self._on_define_time_toggled)
        layout.addWidget(self.define_time_checkbox, 4, 0)

        self.time_fields_container = QFrame()
        time_fields_layout = QVBoxLayout(self.time_fields_container)
        time_fields_layout.setContentsMargins(0, 0, 0, 0)
        time_fields_layout.setSpacing(6)

        time_row = QHBoxLayout()
        time_row.setSpacing(8)

        start_block = QVBoxLayout()
        start_block.setSpacing(2)
        start_block.addWidget(self._field_label("Início"))
        self.start_time_input = QTimeEdit()
        self.start_time_input.setDisplayFormat("HH:mm")
        preset_start = self.preset.get("start_time")
        if self.task and self.task.start_time:
            self.start_time_input.setTime(QTime.fromString(self.task.start_time, "HH:mm"))
        elif preset_start:
            self.start_time_input.setTime(QTime.fromString(preset_start, "HH:mm"))
        else:
            # Sugestão padrão: próxima hora cheia a partir de agora
            now = QTime.currentTime()
            self.start_time_input.setTime(QTime(now.hour(), 0))
        start_block.addWidget(self.start_time_input)
        time_row.addLayout(start_block, stretch=1)

        end_block = QVBoxLayout()
        end_block.setSpacing(2)
        end_block.addWidget(self._field_label("Término"))
        self.end_time_input = QTimeEdit()
        self.end_time_input.setDisplayFormat("HH:mm")
        preset_end = self.preset.get("end_time")
        if self.task and self.task.end_time:
            self.end_time_input.setTime(QTime.fromString(self.task.end_time, "HH:mm"))
        elif preset_end:
            self.end_time_input.setTime(QTime.fromString(preset_end, "HH:mm"))
        else:
            now = QTime.currentTime()
            self.end_time_input.setTime(QTime(now.hour(), 0).addSecs(3600))  # +1h por padrão
        end_block.addWidget(self.end_time_input)
        time_row.addLayout(end_block, stretch=1)

        time_fields_layout.addLayout(time_row)

        self.time_warning_label = QLabel("")
        self.time_warning_label.setObjectName("taskMeta")
        self.time_warning_label.setStyleSheet("color: #E53935;")
        self.time_warning_label.setVisible(False)
        time_fields_layout.addWidget(self.time_warning_label)

        layout.addWidget(self.time_fields_container, 5, 0)
        self.time_fields_container.setVisible(has_time_initially)

        # --- Categoria ---
        layout.addWidget(self._field_label("Categoria"), 4, 1)
        category_row = QHBoxLayout()
        category_row.setSpacing(8)

        self.category_input = QComboBox()
        self._reload_category_options()
        category_row.addWidget(self.category_input, stretch=1)

        add_category_btn = QPushButton("+ Nova")
        add_category_btn.setObjectName("secondaryButton")
        add_category_btn.setFixedWidth(80)
        add_category_btn.clicked.connect(self._on_create_category_inline)
        category_row.addWidget(add_category_btn)

        layout.addLayout(category_row, 5, 1)

        # --- Prioridade ---
        layout.addWidget(self._field_label("Prioridade"), 6, 0)
        self.priority_input = QComboBox()
        self.priority_input.addItem("Baixa", "low")
        self.priority_input.addItem("Normal", "normal")
        self.priority_input.addItem("Alta", "high")
        preset_priority = self.preset.get("priority")
        if self.task:
            index_map = {"low": 0, "normal": 1, "high": 2}
            self.priority_input.setCurrentIndex(index_map.get(self.task.priority, 1))
        elif preset_priority:
            index_map = {"low": 0, "normal": 1, "high": 2}
            self.priority_input.setCurrentIndex(index_map.get(preset_priority, 1))
        else:
            self.priority_input.setCurrentIndex(1)
        layout.addWidget(self.priority_input, 7, 0)

        # --- Dificuldade ---
        planning_row = QHBoxLayout()
        planning_row.setSpacing(8)

        difficulty_block = QVBoxLayout()
        difficulty_block.setSpacing(2)
        difficulty_block.addWidget(self._field_label("Dificuldade"))
        self.difficulty_input = QComboBox()
        self.difficulty_input.addItem("Fácil", "easy")
        self.difficulty_input.addItem("Média", "medium")
        self.difficulty_input.addItem("Difícil", "hard")
        difficulty_value = (
            getattr(self.task, "difficulty", "medium")
            if self.task else self.preset.get("difficulty", "medium")
        )
        self.difficulty_input.setCurrentIndex({"easy": 0, "medium": 1, "hard": 2}.get(difficulty_value, 1))
        difficulty_block.addWidget(self.difficulty_input)
        planning_row.addLayout(difficulty_block, stretch=1)

        layout.addLayout(planning_row, 7, 1)

        # --- Recorrência ---
        layout.addWidget(self._field_label("Recorrência"), 8, 0)
        self.recurrence_input = QComboBox()
        self.recurrence_input.addItem("Nenhuma (tarefa única)",  "none")
        self.recurrence_input.addItem("Diária",                  "daily")
        self.recurrence_input.addItem("Semanal",                 "weekly")
        self.recurrence_input.addItem("Mensal",                  "monthly")
        # Ao editar uma tarefa existente, restaura a recorrência salva.
        # `getattr` com fallback 'none' garante compatibilidade com objetos
        # Task que ainda não possuem o atributo (banco de versão anterior).
        current_rec = (
            getattr(self.task, "recurrence", "none")
            if self.task else self.preset.get("recurrence", "none")
        )
        rec_index_map = {"none": 0, "daily": 1, "weekly": 2, "monthly": 3}
        self.recurrence_input.setCurrentIndex(rec_index_map.get(current_rec, 0))
        self.recurrence_input.currentIndexChanged.connect(self._on_recurrence_changed)
        layout.addWidget(self.recurrence_input, 9, 0)

        layout.addWidget(self._field_label("Quantidade de repetições"), 8, 1)
        self.recurrence_count_input = QSpinBox()
        self.recurrence_count_input.setRange(1, 365)
        self.recurrence_count_input.setSuffix(" vez(es)")
        saved_count = (
            getattr(self.task, "recurrence_count", 0)
            if self.task else self.preset.get("recurrence_count", 12)
        )
        self.recurrence_count_input.setValue(saved_count if saved_count > 0 else 12)
        layout.addWidget(self.recurrence_count_input, 9, 1)

        # --- Dias da semana (usado somente para recorrência "Semanal") ---
        # Permite escolher em quais dias específicos a tarefa deve se
        # repetir (ex.: só segunda/quarta/sexta), em vez de repetir
        # sempre no mesmo dia da semana da tarefa original.
        self.weekday_container = QFrame()
        weekday_container_layout = QVBoxLayout(self.weekday_container)
        weekday_container_layout.setContentsMargins(0, 4, 0, 0)
        weekday_container_layout.setSpacing(6)

        weekday_header = self._field_label("Dias da semana (recorrência semanal)")
        weekday_container_layout.addWidget(weekday_header)

        weekday_layout = QHBoxLayout()
        weekday_layout.setSpacing(4)

        self._weekday_codes = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        weekday_short_labels = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

        saved_days = (
            getattr(self.task, "recurrence_days", "")
            if self.task else self.preset.get("recurrence_days", "")
        )
        saved_day_set = {d.strip() for d in saved_days.split(",") if d.strip()}

        self.weekday_checkboxes = {}
        for code, label_text in zip(self._weekday_codes, weekday_short_labels):
            cb = QCheckBox(label_text)
            if code == "sun":
                cb.setToolTip("As ocorrências de domingo serão agendadas para a segunda-feira seguinte.")
            cb.setChecked(code in saved_day_set)
            self.weekday_checkboxes[code] = cb
            weekday_layout.addWidget(cb)

        weekday_container_layout.addLayout(weekday_layout)
        layout.addWidget(self.weekday_container, 10, 0, 1, 2)
        self._set_recurrence_options_enabled(current_rec)

        self.weekday_warning_label = QLabel("Selecione ao menos um dia da semana.")
        self.weekday_warning_label.setObjectName("taskMeta")
        self.weekday_warning_label.setStyleSheet("color: #E53935;")
        self.weekday_warning_label.setVisible(False)
        layout.addWidget(self.weekday_warning_label, 11, 0, 1, 2)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)

        # --- Botões ---
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setObjectName("secondaryButton")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        save_btn = QPushButton("Salvar Tarefa")
        save_btn.clicked.connect(self._on_save_clicked)
        btn_row.addWidget(save_btn)

        outer_layout.addLayout(btn_row)

        self.title_input.setFocus()

    def _fit_to_screen(self):
        screen = self.screen()
        if screen is None:
            self.resize(820, 620)
            return

        available = screen.availableGeometry()
        target_height = min(650, max(560, int(available.height() * 0.82)))
        target_width = min(900, max(760, int(available.width() * 0.60)))
        self.resize(target_width, target_height)

    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        return label

    def _reload_category_options(self):
        """
        Recarrega o combo de categorias a partir do banco. Chamado na
        construção do modal e novamente após o usuário criar uma nova
        categoria sem precisar fechar o diálogo de tarefa.
        """
        self.category_input.clear()
        self.category_input.addItem("Sem categoria", None)

        if self.db is None:
            return

        categories = self.db.get_all_categories()
        current_category_id = (
            self.task.category_id if self.task else self.preset.get("category_id")
        )
        selected_index = 0

        for cat in categories:
            self.category_input.addItem(cat.name, cat.id)
            if current_category_id is not None and cat.id == current_category_id:
                selected_index = self.category_input.count() - 1

        self.category_input.setCurrentIndex(selected_index)

    def _on_create_category_inline(self):
        """
        Permite criar uma categoria nova sem sair do modal de tarefa.
        Pede nome (QInputDialog) e cor (QColorDialog), salva no banco e
        já seleciona a categoria recém-criada no combo.
        """
        if self.db is None:
            return

        name, ok = QInputDialog.getText(self, "Nova Categoria", "Nome da categoria:")
        if not ok or not name.strip():
            return

        color = QColorDialog.getColor(QColor("#5C6BC0"), self, "Escolha a cor da categoria")
        if not color.isValid():
            return

        try:
            new_id = self.db.add_category(name.strip(), color.name())
        except sqlite3.IntegrityError:
            QMessageBox.warning(
                self, "Categoria já existe",
                "Já existe uma categoria com esse nome. Escolha outro nome.",
            )
            return

        self._reload_category_options()
        # Seleciona automaticamente a categoria recém-criada
        index = self.category_input.findData(new_id)
        if index >= 0:
            self.category_input.setCurrentIndex(index)

    def _on_define_time_toggled(self, checked: bool):
        """Mostra ou esconde os campos de início/término conforme o checkbox."""
        self.time_fields_container.setVisible(checked)
        if not checked:
            self.time_warning_label.setVisible(False)

    def _on_recurrence_changed(self, _index: int):
        """Habilita opções complementares conforme o tipo de recorrência."""
        current_rec = self.recurrence_input.currentData()
        self._set_recurrence_options_enabled(current_rec)
        if current_rec != "weekly":
            self.weekday_warning_label.setVisible(False)

    def _set_recurrence_options_enabled(self, recurrence: str):
        has_recurrence = recurrence != "none"
        self.recurrence_count_input.setEnabled(has_recurrence)
        self.weekday_container.setEnabled(recurrence == "weekly")

    def _on_save_clicked(self):
        if not self.title_input.text().strip():
            self.title_input.setStyleSheet("border: 1px solid #E53935;")
            self.title_input.setFocus()
            return

        # A validação só se aplica quando o usuário optou por definir um
        # horário; sem horário, não há janela a validar.
        #
        # BUGFIX: antes, qualquer "end <= start" era bloqueado, o que
        # impedia janelas "overnight" válidas (ex.: começa 23:00, termina
        # 01:00 do dia seguinte). Agora só bloqueamos o caso realmente sem
        # sentido — término IGUAL ao início (duração zero) — e permitimos
        # término menor que início, interpretando-o como um horário que
        # atravessa a meia-noite. O cálculo de urgência (DeadlineBar, via
        # Task.end_datetime) já sabe somar +1 dia nesse caso.
        if self.define_time_checkbox.isChecked():
            start = self.start_time_input.time()
            end = self.end_time_input.time()
            if end == start:
                self.time_warning_label.setText(
                    "O horário de término deve ser diferente do horário de início."
                )
                self.time_warning_label.setVisible(True)
                return

        # Para recorrência semanal, exige ao menos um dia da semana marcado
        # — sem isso não há como saber quando a tarefa deve se repetir.
        if self.recurrence_input.currentData() == "weekly":
            if not any(cb.isChecked() for cb in self.weekday_checkboxes.values()):
                self.weekday_warning_label.setVisible(True)
                return
        self.weekday_warning_label.setVisible(False)

        self.time_warning_label.setVisible(False)
        self.accept()

    def get_result(self) -> dict:
        """
        Retorna os dados preenchidos no modal em formato de dicionário.
        start_time/end_time vêm como None se o usuário desmarcou
        "Definir horário" — a tarefa fica agendada só para o dia, sem
        uma janela de horas específica.
        recurrence é uma string: 'none' | 'daily' | 'weekly' | 'monthly'.
        recurrence_days é uma string com códigos separados por vírgula
        (ex.: "mon,wed,fri"), preenchida apenas quando recurrence == 'weekly'.
        """
        has_time = self.define_time_checkbox.isChecked()
        is_weekly = self.recurrence_input.currentData() == "weekly"
        recurrence_days = (
            ",".join(code for code, cb in self.weekday_checkboxes.items() if cb.isChecked())
            if is_weekly else ""
        )
        return {
            "title":       self.title_input.text().strip(),
            "description": self.description_input.toPlainText().strip(),
            "start_time":  self.start_time_input.time().toString("HH:mm") if has_time else None,
            "end_time":    self.end_time_input.time().toString("HH:mm") if has_time else None,
            "priority":    self.priority_input.currentData(),
            "category_id": self.category_input.currentData(),
            "difficulty": self.difficulty_input.currentData(),
            "recurrence":  self.recurrence_input.currentData(),
            "recurrence_days": recurrence_days,
            "recurrence_count": self.recurrence_count_input.value() if self.recurrence_input.currentData() != "none" else 0,
        }


def calculate_week_metrics(tasks: list[Task], reference_date: date) -> dict:
    """Calcula indicadores da semana sem penalizar tarefas de dias futuros."""
    week_start = reference_date - timedelta(days=reference_date.weekday())
    week_end = week_start + timedelta(days=6)
    week_tasks = [
        task for task in tasks
        if week_start <= date.fromisoformat(task.task_date) <= week_end
    ]
    due_tasks = [
        task for task in week_tasks
        if date.fromisoformat(task.task_date) <= reference_date
    ]
    completed_due = sum(task.completed for task in due_tasks)
    pending_due = sum(not task.completed for task in due_tasks)
    future = sum(
        not task.completed and date.fromisoformat(task.task_date) > reference_date
        for task in week_tasks
    )

    daily = []
    for offset in range(7):
        current = week_start + timedelta(days=offset)
        day_tasks = [task for task in week_tasks if task.task_date == current.isoformat()]
        daily.append({
            "date": current,
            "total": len(day_tasks),
            "completed": sum(task.completed for task in day_tasks),
        })

    categories: dict[str, dict] = {}
    for task in week_tasks:
        name = task.category_name or "Sem categoria"
        bucket = categories.setdefault(
            name,
            {"name": name, "color": task.category_color or "#9E9E9E", "total": 0},
        )
        bucket["total"] += 1

    postponed = [task for task in week_tasks if task.postpone_reason]
    reasons: dict[str, int] = {}
    for task in postponed:
        reasons[task.postpone_reason] = reasons.get(task.postpone_reason, 0) + 1

    return {
        "week_start": week_start,
        "week_end": week_end,
        "total": len(week_tasks),
        "completed_total": sum(task.completed for task in week_tasks),
        "due_total": len(due_tasks),
        "completed_due": completed_due,
        "pending_due": pending_due,
        "future": future,
        "completion_rate": (completed_due / len(due_tasks) * 100) if due_tasks else 0.0,
        "scheduled": sum(task.has_scheduled_time for task in week_tasks),
        "postponed": len(postponed),
        "recurring": sum(
            task.recurrence != "none" or task.parent_id is not None
            for task in week_tasks
        ),
        "high_priority": sum(task.priority == "high" for task in week_tasks),
        "daily": daily,
        "categories": sorted(categories.values(), key=lambda item: (-item["total"], item["name"])),
        "top_postpone_reason": max(reasons.items(), key=lambda item: item[1]) if reasons else None,
    }


# ===========================================================================
# MetricsDashboardDialog — Dashboard de análise semanal
# ===========================================================================
class MetricsDashboardDialog(QDialog):
    """Resumo da semana completa, com desempenho calculado somente até hoje."""

    WEEKDAY_LABELS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

    def __init__(self, tasks_this_week: list[Task], parent=None, reference_date: date | None = None):
        super().__init__(parent)
        self.tasks = tasks_this_week
        self.reference_date = reference_date or date.today()
        self.metrics = calculate_week_metrics(self.tasks, self.reference_date)
        self.setWindowTitle("Métricas da Semana")
        self.setMinimumSize(720, 620)
        self.resize(820, 740)
        self.setModal(True)
        self._build_ui()

    def _metric_card(self, value: str, label: str, detail: str = "") -> QFrame:
        """Cria um cartão compacto com hierarquia visual consistente."""
        card = QFrame()
        card.setObjectName("metricsStatCard")
        card.setMinimumHeight(104)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(4)

        value_label = QLabel(value)
        value_label.setObjectName("metricsValue")
        label_widget = QLabel(label)
        label_widget.setObjectName("metricsStatLabel")
        label_widget.setWordWrap(True)
        card_layout.addWidget(value_label)
        card_layout.addWidget(label_widget)
        if detail:
            detail_widget = QLabel(detail)
            detail_widget.setObjectName("metricsCaption")
            detail_widget.setWordWrap(True)
            card_layout.addWidget(detail_widget)
        card_layout.addStretch()
        return card

    @staticmethod
    def _percent(part: int, total: int) -> float:
        return (part / total * 100) if total else 0.0

    @staticmethod
    def _panel(title: str) -> tuple[QFrame, QVBoxLayout]:
        panel = QFrame()
        panel.setObjectName("metricsPanel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 14, 16, 14)
        panel_layout.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("metricsSectionLabel")
        panel_layout.addWidget(heading)
        return panel, panel_layout

    @staticmethod
    def _progress_bar(value: float, color: str | None = None) -> QProgressBar:
        bar = QProgressBar()
        bar.setObjectName("metricsBar")
        bar.setRange(0, 100)
        bar.setValue(max(0, min(100, round(value))))
        bar.setTextVisible(False)
        bar.setFixedHeight(9)
        if color:
            bar.setStyleSheet(
                f"QProgressBar#metricsBar::chunk {{ background-color: {color}; border-radius: 4px; }}"
            )
        return bar

    # ------------------------------------------------------------------
    # Construção da UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(18, 18, 18, 18)
        outer_layout.setSpacing(12)

        title_lbl = QLabel("Métricas da semana atual")
        title_lbl.setObjectName("modalTitle")
        outer_layout.addWidget(title_lbl)

        start = self.metrics["week_start"].strftime("%d/%m")
        end = self.metrics["week_end"].strftime("%d/%m")
        subtitle = QLabel(
            f"{start} a {end}  ·  desempenho acumulado até {self.reference_date.strftime('%d/%m')}"
        )
        subtitle.setObjectName("metricsCaption")
        outer_layout.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setObjectName("metricsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("metricsContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(2, 4, 8, 4)
        layout.setSpacing(14)

        metrics = self.metrics

        overview_grid = QGridLayout()
        overview_grid.setSpacing(10)
        for column in range(4):
            overview_grid.setColumnStretch(column, 1)
        overview_grid.addWidget(
            self._metric_card(
                f"{metrics['completion_rate']:.0f}%",
                "Conclusão até hoje",
                f"{metrics['completed_due']} de {metrics['due_total']} tarefas",
            ), 0, 0
        )
        overview_grid.addWidget(
            self._metric_card(
                str(metrics["pending_due"]),
                "Pendentes até hoje",
                "Itens que precisam de atenção",
            ), 0, 1
        )
        overview_grid.addWidget(
            self._metric_card(
                str(metrics["future"]),
                "Próximos dias",
                "Planejadas após hoje",
            ), 0, 2
        )
        overview_grid.addWidget(
            self._metric_card(
                str(metrics["total"]),
                "Total da semana",
                f"{metrics['completed_total']} concluídas no período",
            ), 0, 3
        )
        layout.addLayout(overview_grid)

        progress_panel, progress_layout = self._panel("Progresso até hoje")
        progress_layout.addWidget(self._progress_bar(metrics["completion_rate"]))

        detail_lbl = QLabel(
            f"{metrics['completed_due']} concluída{'s' if metrics['completed_due'] != 1 else ''} · "
            f"{metrics['pending_due']} pendente{'s' if metrics['pending_due'] != 1 else ''}. "
            "Tarefas futuras não reduzem esta taxa."
        )
        detail_lbl.setObjectName("metricsCaption")
        detail_lbl.setWordWrap(True)
        progress_layout.addWidget(detail_lbl)
        layout.addWidget(progress_panel)

        daily_panel, daily_layout = self._panel("Ritmo por dia")
        for index, day in enumerate(metrics["daily"]):
            row = QHBoxLayout()
            row.setSpacing(10)
            day_label = QLabel(f"{self.WEEKDAY_LABELS[index]}  {day['date'].strftime('%d/%m')}")
            day_label.setObjectName("metricsCategoryLabel")
            day_label.setFixedWidth(78)
            row.addWidget(day_label)
            rate = self._percent(day["completed"], day["total"])
            row.addWidget(self._progress_bar(rate), stretch=1)
            count = QLabel(f"{day['completed']}/{day['total']}")
            count.setObjectName("metricsCaption")
            count.setFixedWidth(40)
            count.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(count)
            daily_layout.addLayout(row)
        layout.addWidget(daily_panel)

        category_panel, category_layout = self._panel("Distribuição por categoria")
        if metrics["categories"]:
            max_total = metrics["categories"][0]["total"]
            for category in metrics["categories"]:
                row = QHBoxLayout()
                row.setSpacing(10)
                name = QLabel(f"●  {category['name']}")
                name.setObjectName("metricsCategoryLabel")
                name.setStyleSheet(f"color: {category['color']};")
                name.setMinimumWidth(140)
                row.addWidget(name)
                row.addWidget(
                    self._progress_bar(
                        category["total"] / max_total * 100,
                        category["color"],
                    ),
                    stretch=1,
                )
                count = QLabel(str(category["total"]))
                count.setObjectName("metricsCaption")
                count.setFixedWidth(28)
                count.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                row.addWidget(count)
                category_layout.addLayout(row)
        else:
            no_categories = QLabel("Nenhuma tarefa cadastrada nesta semana.")
            no_categories.setObjectName("metricsCaption")
            category_layout.addWidget(no_categories)
        layout.addWidget(category_panel)

        planning_panel, planning_layout = self._panel("Qualidade do planejamento")

        signals_grid = QGridLayout()
        signals_grid.setSpacing(8)
        signals_grid.setColumnStretch(0, 1)
        signals_grid.setColumnStretch(1, 1)
        signals_grid.addWidget(
            self._metric_card(
                str(metrics["scheduled"]),
                "Com horário definido",
                f"{self._percent(metrics['scheduled'], metrics['total']):.0f}% do total",
            ), 0, 0
        )
        signals_grid.addWidget(
            self._metric_card(
                str(metrics["recurring"]),
                "Ocorrências recorrentes",
                "Rotinas previstas na semana",
            ), 0, 1
        )
        signals_grid.addWidget(
            self._metric_card(
                str(metrics["high_priority"]),
                "Alta prioridade",
                "Carga que exige atenção",
            ), 1, 0
        )
        signals_grid.addWidget(
            self._metric_card(
                str(metrics["postponed"]),
                "Adiamentos registrados",
                f"{self._percent(metrics['postponed'], metrics['total']):.0f}% do total",
            ), 1, 1
        )
        planning_layout.addLayout(signals_grid)

        notes = []
        if metrics["top_postpone_reason"]:
            reason, count = metrics["top_postpone_reason"]
            notes.append(f"Motivo de adiamento mais frequente: {reason} ({count}).")
        if metrics["pending_due"]:
            notes.append(f"Prioridade prática: revisar {metrics['pending_due']} pendência(s) acumulada(s) até hoje.")
        elif metrics["future"]:
            notes.append("A execução está em dia; o restante da semana já possui tarefas planejadas.")
        else:
            notes.append("A semana está em dia e sem pendências futuras cadastradas.")

        for note in notes:
            reason_label = QLabel(note)
            reason_label.setObjectName("metricsCaption")
            reason_label.setWordWrap(True)
            planning_layout.addWidget(reason_label)

        layout.addWidget(planning_panel)
        layout.addStretch()

        scroll.setWidget(content)
        outer_layout.addWidget(scroll, stretch=1)

        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = QPushButton("Fechar")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        outer_layout.addLayout(close_row)


# ===========================================================================
# CategoryManagerDialog — Tela de gerenciamento de categorias (CRUD)
# ===========================================================================
class CategoryManagerDialog(QDialog):
    """
    Modal dedicado a criar, renomear, recolorir e excluir categorias.
    Acessível pelo menu de Configurações na janela principal.
    """

    def __init__(self, db: DatabaseManager, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Gerenciar Categorias")
        self.setMinimumSize(360, 420)
        self.setModal(True)
        self._build_ui()
        self._reload_list()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Gerenciar Categorias")
        title.setObjectName("modalTitle")
        layout.addWidget(title)

        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget, stretch=1)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        add_btn = QPushButton("+ Nova Categoria")
        add_btn.clicked.connect(self._on_add)
        action_row.addWidget(add_btn)

        edit_btn = QPushButton("Editar")
        edit_btn.setObjectName("secondaryButton")
        edit_btn.clicked.connect(self._on_edit)
        action_row.addWidget(edit_btn)

        delete_btn = QPushButton("Excluir")
        delete_btn.setObjectName("dangerButton")
        delete_btn.clicked.connect(self._on_delete)
        action_row.addWidget(delete_btn)

        layout.addLayout(action_row)

        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = QPushButton("Fechar")
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        layout.addLayout(close_row)

    def _reload_list(self):
        self.list_widget.clear()
        for cat in self.db.get_all_categories():
            item = QListWidgetItem(f"●  {cat.name}")
            item.setData(Qt.UserRole, cat.id)
            item.setForeground(QColor(cat.color))
            self.list_widget.addItem(item)

    def _selected_category_id(self) -> int | None:
        item = self.list_widget.currentItem()
        if item is None:
            return None
        return item.data(Qt.UserRole)

    def _on_add(self):
        name, ok = QInputDialog.getText(self, "Nova Categoria", "Nome da categoria:")
        if not ok or not name.strip():
            return
        color = QColorDialog.getColor(QColor("#5C6BC0"), self, "Escolha a cor da categoria")
        if not color.isValid():
            return
        try:
            self.db.add_category(name.strip(), color.name())
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Categoria já existe", "Já existe uma categoria com esse nome.")
            return
        self._reload_list()

    def _on_edit(self):
        category_id = self._selected_category_id()
        if category_id is None:
            QMessageBox.information(self, "Nenhuma seleção", "Selecione uma categoria para editar.")
            return

        current = next((c for c in self.db.get_all_categories() if c.id == category_id), None)
        if current is None:
            return

        name, ok = QInputDialog.getText(self, "Editar Categoria", "Nome da categoria:", text=current.name)
        if not ok or not name.strip():
            return

        color = QColorDialog.getColor(QColor(current.color), self, "Escolha a cor da categoria")
        if not color.isValid():
            return

        try:
            self.db.update_category(category_id, name.strip(), color.name())
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Não foi possível salvar", "Já existe uma categoria com esse nome.")
            return
        self._reload_list()

    def _on_delete(self):
        category_id = self._selected_category_id()
        if category_id is None:
            QMessageBox.information(self, "Nenhuma seleção", "Selecione uma categoria para excluir.")
            return

        confirm = QMessageBox.question(
            self, "Excluir categoria",
            "Tem certeza? As tarefas que usam esta categoria ficarão sem categoria "
            "(elas não serão excluídas).",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            self.db.delete_category(category_id)
            self._reload_list()
