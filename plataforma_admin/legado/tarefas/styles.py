"""
styles.py
---------
Centraliza as folhas de estilo (QSS - Qt Style Sheets) da aplicação.

ATUALIZAÇÃO — Personalização de Cor de Destaque (Accent Color):
  - get_stylesheet() agora aceita um parâmetro `accent` (hex string).
  - A cor de destaque é injetada dinamicamente via f-string, substituindo
    todos os valores hardcoded anteriores (#5C6BC0 no claro, #7C8AE0 no escuro).
  - PRIORITY_COLORS["normal"] e TODAY_HIGHLIGHT_COLOR continuam sendo dicts
    estáticos, mas são sobrescritos em runtime pelo MainWindow ao chamar
    _apply_accent() após qualquer mudança de cor de destaque.
"""

# ---------------------------------------------------------------------------
# Paletas e constantes exportadas para outros módulos
# ---------------------------------------------------------------------------
URGENCY_COLORS = {
    "safe":    "#43A047",   # verde   → ainda há tempo até o prazo
    "warning": "#FB8C00",   # laranja → se aproximando do prazo
    "danger":  "#E53935",   # vermelho → prazo muito próximo ou estourado
    "done":    "#9E9E9E",   # cinza   → tarefa concluída (sem urgência)
}

PRIORITY_COLORS = {
    "low":    "#6F7F87",    # cinza-azulado suave → baixa prioridade
    "normal": "#5C6BC0",    # accent padrão → prioridade normal (atualizado em runtime)
    "high":   "#9F2F2F",    # vermelho escuro suave → alta prioridade
}

# Cor do contorno do dia-de-hoje no calendário — atualizada em runtime
# junto com a accent color para manter consistência visual.
TODAY_HIGHLIGHT_COLOR = {
    "light": "#5C6BC0",
    "dark":  "#9AA6F5",
    "darker": "#9AA6F5",
}

# Accent padrão aplicado quando nenhuma preferência foi salva pelo usuário
DEFAULT_ACCENT = "#5C6BC0"


# ---------------------------------------------------------------------------
# Helpers internos de cor
# ---------------------------------------------------------------------------
def _darken(hex_color: str, factor: float = 0.85) -> str:
    """
    Escurece uma cor hexadecimal multiplicando cada canal RGB pelo fator.
    Usado para gerar os estados :hover e :pressed dos botões de destaque
    sem precisar de valores manuais adicionais.
    """
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return "#{:02X}{:02X}{:02X}".format(
        max(0, int(r * factor)),
        max(0, int(g * factor)),
        max(0, int(b * factor)),
    )


def _lighten(hex_color: str, alpha: float = 0.15) -> str:
    """
    Gera uma versão muito clara da cor (mistura com branco) para fundos
    de hover no tema claro — ex.: botão iconButton ao passar o mouse.
    """
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r2 = int(r + (255 - r) * (1 - alpha))
    g2 = int(g + (255 - g) * (1 - alpha))
    b2 = int(b + (255 - b) * (1 - alpha))
    return "#{:02X}{:02X}{:02X}".format(r2, g2, b2)


def _accent_for_dark(hex_color: str) -> str:
    """
    Gera a variante mais clara da accent color para o tema escuro
    (onde o fundo é escuro e a cor de destaque precisa ser mais brilhante
    para manter contraste adequado).
    """
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r2 = min(255, int(r + (255 - r) * 0.35))
    g2 = min(255, int(g + (255 - g) * 0.35))
    b2 = min(255, int(b + (255 - b) * 0.35))
    return "#{:02X}{:02X}{:02X}".format(r2, g2, b2)


# ---------------------------------------------------------------------------
# MODO CLARO (template com accent parametrizado)
# ---------------------------------------------------------------------------
def _build_light(accent: str) -> str:
    """
    Constrói o QSS do tema claro injetando a cor de destaque dinamicamente.
    Todas as ocorrências que antes eram '#5C6BC0' agora usam `accent` ou
    variantes calculadas por _darken() / _lighten().
    """
    acc        = accent                  # cor principal
    acc_dark   = _darken(acc, 0.88)      # hover dos botões primários
    acc_darker = _darken(acc, 0.75)      # pressed dos botões primários
    acc_light  = _lighten(acc, 0.12)     # fundo hover do iconButton

    return f"""
QWidget {{
    background-color: #F5F6FA;
    color: #2B2D33;
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}}
QMainWindow {{
    background-color: #F5F6FA;
}}

/* ---------- Painéis ---------- */
#leftPanel, #rightPanel {{
    background-color: #FFFFFF;
    border-radius: 12px;
}}
QFrame#taskToolsFrame {{
    border: none;
    background-color: transparent;
}}
#dayHeaderLabel {{
    font-size: 18px;
    font-weight: 600;
    color: #2B2D33;
}}
#headerClockLabel {{
    background-color: {acc_light};
    color: {acc_darker};
    border: 1px solid #D8DBE5;
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 14px;
    font-weight: 700;
}}
#subtitleLabel {{
    color: #8A8D93;
    font-size: 12px;
}}

/* ---------- Calendário ---------- */
QCalendarWidget {{
    background-color: #FFFFFF;
    border: none;
    border-radius: 10px;
}}
QCalendarWidget QToolButton {{
    color: #2B2D33;
    background-color: transparent;
    border-radius: 8px;
    padding: 6px;
    font-weight: 600;
}}
QCalendarWidget QToolButton:hover {{
    background-color: #EEF0F5;
}}
QCalendarWidget QMenu {{
    background-color: #FFFFFF;
    border: 1px solid #E0E2E8;
}}
QCalendarWidget QSpinBox {{
    background-color: #FFFFFF;
    border: 1px solid #E0E2E8;
    border-radius: 6px;
}}
QCalendarWidget QAbstractItemView:enabled {{
    background-color: #FFFFFF;
    selection-background-color: {acc};
    selection-color: #FFFFFF;
    outline: none;
}}
QCalendarWidget QWidget#qt_calendar_navigationbar {{
    background-color: #FAFBFC;
    border-bottom: 1px solid #ECEDF1;
}}

/* ---------- Botões principais ---------- */
QPushButton {{
    background-color: {acc};
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {acc_dark};
}}
QPushButton:pressed {{
    background-color: {acc_darker};
}}
QPushButton#secondaryButton {{
    background-color: #ECEDF3;
    color: #2B2D33;
}}
QPushButton#secondaryButton:hover {{
    background-color: #DFE1EA;
}}
QPushButton#iconButton {{
    background-color: transparent;
    color: {acc};
    border: 1px solid #C9CEDB;
    border-radius: 6px;
    padding: 2px 6px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton#iconButton:hover {{
    background-color: {acc_light};
    border-color: {acc};
}}
QPushButton#dangerButton {{
    background-color: transparent;
    color: #E53935;
    border: 1px solid #FACACA;
    border-radius: 6px;
    padding: 2px 6px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton#dangerButton:hover {{
    background-color: #FDEAEA;
    color: #B71C1C;
    border-color: #E53935;
}}

/* ---------- Campos de texto ---------- */
QLineEdit, QTextEdit, QDoubleSpinBox, QSpinBox, QComboBox {{
    background-color: #FFFFFF;
    border: 1px solid #E0E2E8;
    border-radius: 8px;
    padding: 6px 10px;
    selection-background-color: {acc};
}}
QLineEdit:focus, QTextEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {acc};
}}
QComboBox::drop-down {{
    border: none;
}}

/* ---------- Cards de tarefa ---------- */
QFrame#taskCard {{
    background-color: #FAFBFC;
    border: 1px solid #ECEDF1;
    border-radius: 10px;
}}
QFrame#taskCard:hover {{
    border: 1px solid #C9CEDB;
}}
QFrame#taskCardCompleted {{
    background-color: #F3F4F6;
    border: 1px solid #ECEDF1;
    border-radius: 10px;
}}
QLabel#taskTitle {{
    font-size: 14px;
    font-weight: 600;
    color: #2B2D33;
}}
QLabel#taskTitleCompleted {{
    font-size: 14px;
    font-weight: 600;
    color: #ACAFB6;
    text-decoration: line-through;
}}
QLabel#taskMeta {{
    color: #8A8D93;
    font-size: 11px;
}}

/* ---------- Botões de ação do card ---------- */
QPushButton#cardActionBtn {{
    background-color: #ECEDF3;
    color: #4A4E6A;
    border: none;
    border-radius: 4px;
    font-size: 10px;
    font-weight: 600;
    padding: 0px;
}}
QPushButton#cardActionBtn:hover {{
    background-color: #D8DAE8;
    color: #2B2D4A;
}}
QPushButton#cardActionBtn:disabled {{
    color: #BCBEC8;
    background-color: #F2F3F6;
}}
QPushButton#cardDeleteBtn {{
    background-color: #FDEAEA;
    color: #C62828;
    border: none;
    border-radius: 4px;
    font-size: 10px;
    font-weight: 600;
    padding: 0px;
}}
QPushButton#cardDeleteBtn:hover {{
    background-color: #F9C5C5;
    color: #B71C1C;
}}
QFrame#cardSeparator {{
    color: #ECEDF1;
    max-width: 1px;
}}

/* ---------- Checkbox ---------- */
QCheckBox::indicator {{
    width: 22px;
    height: 22px;
    border-radius: 11px;
    border: 2px solid #C9CEDB;
    background-color: #FFFFFF;
}}
QCheckBox::indicator:checked {{
    background-color: #43A047;
    border: 2px solid #43A047;
    image: none;
}}
QCheckBox::indicator:hover {{
    border: 2px solid {acc};
}}

/* ---------- Scrollbar ---------- */
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 0px 4px 0px;
}}
QScrollBar::handle:vertical {{
    background: #D6D9E0;
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: #B7BBC8;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

/* ---------- Progress bar de prazo ---------- */
QProgressBar#deadlineBar {{
    border: none;
    border-radius: 5px;
    background-color: #EAEBEF;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar#deadlineBar::chunk {{
    border-radius: 5px;
}}

/* ---------- Modal de tarefa ---------- */
QFrame#modalFrame {{
    background-color: #FFFFFF;
    border-radius: 14px;
    border: 1px solid #E6E8EE;
}}
QLabel#modalTitle {{
    font-size: 16px;
    font-weight: 700;
}}
QLabel#fieldLabel {{
    color: #6B6E76;
    font-size: 12px;
    font-weight: 600;
}}
QLabel#taskColumnTitle {{
    color: #2B2D33;
    font-size: 13px;
    font-weight: 700;
}}
QTabBar::tab {{
    background-color: #ECEDF3;
    color: #2B2D33;
    border: 1px solid #D8DBE5;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 7px 14px;
    margin-right: 2px;
    font-weight: 600;
}}
QTabBar::tab:selected {{
    background-color: {acc};
    color: white;
    border-color: {acc};
}}
QTabBar::tab:hover:!selected {{
    background-color: #DFE1EA;
}}

/* ---------- Categorias ---------- */
QLabel#categoryChip {{
    border-radius: 8px;
    padding: 2px 8px;
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 600;
}}
QFrame#categoryRow {{
    background-color: #FAFBFC;
    border: 1px solid #ECEDF1;
    border-radius: 8px;
}}
QPushButton#colorSwatchButton {{
    border-radius: 14px;
    border: 2px solid #E0E2E8;
}}

/* ---------- Strip semanal ---------- */
QFrame#weekStrip {{
    background-color: #FFFFFF;
    border-radius: 10px;
}}
QPushButton#weekDayBtn {{
    background-color: transparent;
    color: #4A4E6A;
    border: none;
    border-radius: 6px;
    font-size: 11px;
    padding: 3px 2px;
    text-align: center;
}}
QPushButton#weekDayBtn:hover {{
    background-color: #EEF0F5;
}}
QPushButton#weekDayBtnToday {{
    background-color: transparent;
    color: {acc};
    border: 2px solid {acc};
    border-radius: 6px;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 2px;
    text-align: center;
}}
QPushButton#weekDayBtnSelected {{
    background-color: {acc};
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 2px;
    text-align: center;
}}
QPushButton#weekDayBtnPending {{
    background-color: transparent;
    color: #4A4E6A;
    border: none;
    border-radius: 6px;
    font-size: 11px;
    padding: 3px 2px;
    text-align: center;
}}
QPushButton#weekDayBtnPending:hover {{
    background-color: #EEF0F5;
}}

/* ---------- Dashboard de Métricas ---------- */
QFrame#metricsPanel {{
    background-color: #FAFBFC;
    border: 1px solid #ECEDF1;
    border-radius: 10px;
}}
QFrame#metricsStatCard {{
    background-color: #FAFBFC;
    border: 1px solid #ECEDF1;
    border-radius: 10px;
}}
QScrollArea#metricsScroll, QWidget#metricsContent {{
    background: transparent;
    border: none;
}}
QLabel#metricsTitle {{
    font-size: 15px;
    font-weight: 700;
    color: #2B2D33;
}}
QLabel#metricsSectionLabel {{
    font-size: 12px;
    font-weight: 600;
    color: #6B6E76;
}}
QLabel#metricsValue {{
    font-size: 22px;
    font-weight: 700;
    color: {acc};
}}
QLabel#metricsStatLabel {{
    font-size: 12px;
    font-weight: 600;
    color: #2B2D33;
}}
QLabel#metricsCaption {{
    font-size: 11px;
    color: #777B86;
}}
QLabel#metricsCategoryLabel {{
    font-size: 11px;
    font-weight: 600;
}}
QProgressBar#metricsBar {{
    border: none;
    border-radius: 5px;
    background-color: #EAEBEF;
    height: 10px;
    text-align: center;
    color: transparent;
}}
QProgressBar#metricsBar::chunk {{
    border-radius: 5px;
    background-color: {acc};
}}

/* ---------- Dia de hoje no calendário ---------- */
/* ---------- Refinamento visual moderno ---------- */
#leftPanel, #rightPanel {{
    background-color: #FFFFFF;
    border: 1px solid #E7E9F0;
    border-radius: 18px;
}}
#rightPanel {{ background-color: #FCFCFE; }}
QLabel {{
    background-color: transparent;
    border: none;
}}
QCheckBox {{
    background-color: transparent;
    border: none;
    spacing: 0px;
}}
QFrame#taskColumnsFrame, QFrame#taskColumn,
QWidget#taskScrollViewport, QWidget#taskListContainer,
QStackedWidget#cardBottomStack, QFrame#cardInfoPage {{
    background-color: transparent;
    border: none;
}}
QFrame#dayHero {{
    background-color: #F7F8FB;
    border: 1px solid #E8EAF0;
    border-radius: 14px;
}}
QLabel#dayContextLabel {{
    color: {acc};
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QLabel#dayHeaderLabel {{
    color: #25272D;
    font-size: 19px;
    font-weight: 650;
}}
QLabel#daySubtitleLabel {{
    color: #858995;
    font-size: 10px;
}}
QLabel#headerClockLabel {{
    background-color: {acc_light};
    color: {acc_darker};
    border: 1px solid #DADDE6;
    border-radius: 13px;
    padding: 7px 12px;
    font-size: 21px;
    font-weight: 700;
}}
QFrame#taskToolsFrame {{
    background-color: #F5F6FA;
    border: 1px solid #E7E9F0;
    border-radius: 14px;
}}
QLabel#focusSummary {{
    background-color: transparent;
    color: #6F7380;
    border: none;
    padding: 2px 0px;
    font-size: 10px;
}}
QFrame#categoryStripeContainer, QFrame#taskCardContent,
QFrame#deadlinePage, QFrame#dateOnlyPage {{ background: transparent; border: none; }}
QPushButton#cardActionBtn, QPushButton#cardDeleteBtn {{
    border-radius: 6px;
    font-size: 9px;
}}
QLabel#taskTitle, QLabel#taskTitleCompleted {{ font-size: 13px; }}
QLabel#taskMeta {{ font-size: 10px; }}
QPushButton#cardActionBtn {{
    background-color: #F0F1F5;
    color: #555A68;
    border: 1px solid #E5E7ED;
}}
QPushButton#cardDeleteBtn {{
    background-color: #FAEEEE;
    color: #B44A4A;
    border: 1px solid #F2DDDD;
}}
QLineEdit#quickAddInput {{
    min-height: 22px;
    border-radius: 11px;
    padding: 5px 10px;
}}
QPushButton#primaryAction {{
    min-height: 22px;
    border-radius: 11px;
    padding: 5px 15px;
}}
QTabBar#taskViewTabs {{ background: transparent; }}
QTabBar#taskViewTabs::tab {{
    background-color: transparent;
    color: #777B86;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 6px 16px;
    margin-right: 4px;
}}
QTabBar#taskViewTabs::tab:hover {{
    color: #2B2D33;
    background-color: #F0F1F6;
    border-radius: 8px;
}}
QTabBar#taskViewTabs::tab:selected {{
    color: {acc};
    border-bottom: 2px solid {acc};
    background-color: transparent;
}}
QFrame#taskCard {{
    background-color: #FFFFFF;
    border: 1px solid #E5E8EF;
    border-radius: 12px;
}}
QFrame#taskCard:hover {{
    background-color: #FDFDFF;
    border: 1px solid #CCD1DC;
}}
QFrame#taskCardCompleted {{
    background-color: #F6F7F9;
    border: 1px solid #E9EAF0;
    border-radius: 12px;
}}
QScrollBar:vertical {{ width: 7px; margin: 6px 0px; }}
QScrollBar::handle:vertical {{
    background-color: #C9CDD7;
    border-radius: 3px;
    min-height: 32px;
}}
QMenu {{
    background-color: #FFFFFF;
    border: 1px solid #E1E4EB;
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{ border-radius: 7px; padding: 7px 22px 7px 10px; }}
QMenu::item:selected {{ background-color: {acc_light}; color: {acc_darker}; }}

QCalendarWidget QAbstractItemView:enabled {{
    background-color: #FFFFFF;
}}
"""


# ---------------------------------------------------------------------------
# MODO ESCURO (template com accent parametrizado)
# ---------------------------------------------------------------------------
def _build_dark(accent: str) -> str:
    """
    Constrói o QSS do tema escuro. A accent para o dark é uma versão mais
    clara do accent escolhido, para manter contraste sobre fundo escuro.
    """
    acc        = _accent_for_dark(accent)    # versão clara p/ fundo escuro
    acc_dark   = _darken(acc, 0.82)
    acc_light  = _darken(acc, 0.25)          # fundo sutil hover no dark

    return f"""
QWidget {{
    background-color: #1E1F26;
    color: #E7E8EC;
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
}}
QMainWindow {{
    background-color: #1E1F26;
}}

#leftPanel, #rightPanel {{
    background-color: #262833;
    border-radius: 12px;
}}
QFrame#taskToolsFrame {{
    border: none;
    background-color: transparent;
}}
#dayHeaderLabel {{
    font-size: 18px;
    font-weight: 600;
    color: #F2F3F7;
}}
#headerClockLabel {{
    background-color: #323543;
    color: {acc};
    border: 1px solid #4A4E63;
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 14px;
    font-weight: 700;
}}
#subtitleLabel {{
    color: #8D90A0;
    font-size: 12px;
}}

QCalendarWidget {{
    background-color: #262833;
    border: none;
    border-radius: 10px;
}}
QCalendarWidget QToolButton {{
    color: #E7E8EC;
    background-color: transparent;
    border-radius: 8px;
    padding: 6px;
    font-weight: 600;
}}
QCalendarWidget QToolButton:hover {{
    background-color: #323543;
}}
QCalendarWidget QMenu {{
    background-color: #2C2E3B;
    border: 1px solid #3A3D4D;
    color: #E7E8EC;
}}
QCalendarWidget QSpinBox {{
    background-color: #2C2E3B;
    border: 1px solid #3A3D4D;
    border-radius: 6px;
    color: #E7E8EC;
}}
QCalendarWidget QAbstractItemView:enabled {{
    background-color: #262833;
    selection-background-color: {acc};
    selection-color: #1E1F26;
    color: #E7E8EC;
    outline: none;
}}
QCalendarWidget QWidget#qt_calendar_navigationbar {{
    background-color: #21222C;
    border-bottom: 1px solid #323543;
}}

QPushButton {{
    background-color: {acc};
    color: #1E1F26;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {_darken(acc, 0.88)};
}}
QPushButton:pressed {{
    background-color: {acc_dark};
}}
QPushButton#secondaryButton {{
    background-color: #323543;
    color: #E7E8EC;
}}
QPushButton#secondaryButton:hover {{
    background-color: #3D4153;
}}
QPushButton#iconButton {{
    background-color: transparent;
    color: {acc};
    border: 1px solid #4A4E63;
    border-radius: 6px;
    padding: 2px 6px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton#iconButton:hover {{
    background-color: #2C2E3B;
    border-color: {acc};
}}
QPushButton#dangerButton {{
    background-color: transparent;
    color: #FF6B6B;
    border: 1px solid #5C3030;
    border-radius: 6px;
    padding: 2px 6px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton#dangerButton:hover {{
    background-color: #3D2020;
    color: #FF8A8A;
    border-color: #FF6B6B;
}}

QLineEdit, QTextEdit, QDoubleSpinBox, QSpinBox, QComboBox {{
    background-color: #2C2E3B;
    border: 1px solid #3A3D4D;
    border-radius: 8px;
    padding: 6px 10px;
    color: #E7E8EC;
    selection-background-color: {acc};
}}
QLineEdit:focus, QTextEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {acc};
}}
QComboBox::drop-down {{
    border: none;
}}
QComboBox QAbstractItemView {{
    background-color: #2C2E3B;
    color: #E7E8EC;
    selection-background-color: #3A3D4D;
}}

QFrame#taskCard {{
    background-color: #2A2C38;
    border: 1px solid #353848;
    border-radius: 10px;
}}
QFrame#taskCard:hover {{
    border: 1px solid #4A4E63;
}}
QFrame#taskCardCompleted {{
    background-color: #24252F;
    border: 1px solid #2E303C;
    border-radius: 10px;
}}
QLabel#taskTitle {{
    font-size: 14px;
    font-weight: 600;
    color: #F2F3F7;
}}
QLabel#taskTitleCompleted {{
    font-size: 14px;
    font-weight: 600;
    color: #6D7080;
    text-decoration: line-through;
}}
QLabel#taskMeta {{
    color: #8D90A0;
    font-size: 11px;
}}

QPushButton#cardActionBtn {{
    background-color: #323543;
    color: #A0A4C0;
    border: none;
    border-radius: 4px;
    font-size: 10px;
    font-weight: 600;
    padding: 0px;
}}
QPushButton#cardActionBtn:hover {{
    background-color: #3D4055;
    color: #C8CCEE;
}}
QPushButton#cardActionBtn:disabled {{
    color: #555870;
    background-color: #2A2C38;
}}
QPushButton#cardDeleteBtn {{
    background-color: #3D2020;
    color: #FF8A8A;
    border: none;
    border-radius: 4px;
    font-size: 10px;
    font-weight: 600;
    padding: 0px;
}}
QPushButton#cardDeleteBtn:hover {{
    background-color: #5C2A2A;
    color: #FFAAAA;
}}
QFrame#cardSeparator {{
    color: #353848;
    max-width: 1px;
}}

QCheckBox::indicator {{
    width: 22px;
    height: 22px;
    border-radius: 11px;
    border: 2px solid #4A4E63;
    background-color: #2C2E3B;
}}
QCheckBox::indicator:checked {{
    background-color: #43A047;
    border: 2px solid #43A047;
    image: none;
}}
QCheckBox::indicator:hover {{
    border: 2px solid {acc};
}}

QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 0px 4px 0px;
}}
QScrollBar::handle:vertical {{
    background: #3A3D4D;
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: #4A4E63;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QProgressBar#deadlineBar {{
    border: none;
    border-radius: 5px;
    background-color: #353848;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar#deadlineBar::chunk {{
    border-radius: 5px;
}}

QFrame#modalFrame {{
    background-color: #262833;
    border-radius: 14px;
    border: 1px solid #353848;
}}
QLabel#modalTitle {{
    font-size: 16px;
    font-weight: 700;
    color: #F2F3F7;
}}
QLabel#fieldLabel {{
    color: #9A9DAB;
    font-size: 12px;
    font-weight: 600;
}}
QLabel#taskColumnTitle {{
    color: #E7E8EC;
    font-size: 13px;
    font-weight: 700;
}}
QTabBar::tab {{
    background-color: #323543;
    color: #E7E8EC;
    border: 1px solid #4A4E63;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 7px 14px;
    margin-right: 2px;
    font-weight: 600;
}}
QTabBar::tab:selected {{
    background-color: {acc};
    color: white;
    border-color: {acc};
}}
QTabBar::tab:hover:!selected {{
    background-color: #3D4153;
}}

QLabel#categoryChip {{
    border-radius: 8px;
    padding: 2px 8px;
    color: #1E1F26;
    font-size: 11px;
    font-weight: 600;
}}
QFrame#categoryRow {{
    background-color: #2A2C38;
    border: 1px solid #353848;
    border-radius: 8px;
}}
QPushButton#colorSwatchButton {{
    border-radius: 14px;
    border: 2px solid #3A3D4D;
}}

QFrame#weekStrip {{
    background-color: #262833;
    border-radius: 10px;
}}
QPushButton#weekDayBtn {{
    background-color: transparent;
    color: #A0A4C0;
    border: none;
    border-radius: 6px;
    font-size: 11px;
    padding: 3px 2px;
    text-align: center;
}}
QPushButton#weekDayBtn:hover {{
    background-color: #2C2E3B;
}}
QPushButton#weekDayBtnToday {{
    background-color: transparent;
    color: {acc};
    border: 2px solid {acc};
    border-radius: 6px;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 2px;
    text-align: center;
}}
QPushButton#weekDayBtnSelected {{
    background-color: {acc};
    color: #1E1F26;
    border: none;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 700;
    padding: 3px 2px;
    text-align: center;
}}
QPushButton#weekDayBtnPending {{
    background-color: transparent;
    color: #A0A4C0;
    border: none;
    border-radius: 6px;
    font-size: 11px;
    padding: 3px 2px;
    text-align: center;
}}
QPushButton#weekDayBtnPending:hover {{
    background-color: #2C2E3B;
}}

/* ---------- Dashboard de Métricas (dark) ---------- */
QFrame#metricsPanel {{
    background-color: #2A2C38;
    border: 1px solid #353848;
    border-radius: 10px;
}}
QFrame#metricsStatCard {{
    background-color: #2A2C38;
    border: 1px solid #353848;
    border-radius: 10px;
}}
QScrollArea#metricsScroll, QWidget#metricsContent {{
    background: transparent;
    border: none;
}}
QLabel#metricsTitle {{
    font-size: 15px;
    font-weight: 700;
    color: #F2F3F7;
}}
QLabel#metricsSectionLabel {{
    font-size: 12px;
    font-weight: 600;
    color: #9A9DAB;
}}
QLabel#metricsValue {{
    font-size: 22px;
    font-weight: 700;
    color: {acc};
}}
QLabel#metricsStatLabel {{
    font-size: 12px;
    font-weight: 600;
    color: #F2F3F7;
}}
QLabel#metricsCaption {{
    font-size: 11px;
    color: #9A9DAB;
}}
QLabel#metricsCategoryLabel {{
    font-size: 11px;
    font-weight: 600;
}}
QProgressBar#metricsBar {{
    border: none;
    border-radius: 5px;
    background-color: #353848;
    height: 10px;
    text-align: center;
    color: transparent;
}}
QProgressBar#metricsBar::chunk {{
    border-radius: 5px;
    background-color: {acc};
}}

/* ---------- Refinamento visual moderno (dark) ---------- */
#leftPanel, #rightPanel {{
    background-color: #252731;
    border: 1px solid #343744;
    border-radius: 18px;
}}
#rightPanel {{ background-color: #22242D; }}
QLabel {{
    background-color: transparent;
    border: none;
}}
QCheckBox {{
    background-color: transparent;
    border: none;
    spacing: 0px;
}}
QFrame#taskColumnsFrame, QFrame#taskColumn,
QWidget#taskScrollViewport, QWidget#taskListContainer,
QStackedWidget#cardBottomStack, QFrame#cardInfoPage {{
    background-color: transparent;
    border: none;
}}
QFrame#dayHero {{
    background-color: #272A34;
    border: 1px solid #353945;
    border-radius: 14px;
}}
QLabel#dayContextLabel {{
    color: {acc};
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QLabel#dayHeaderLabel {{
    color: #F3F4F7;
    font-size: 19px;
    font-weight: 650;
}}
QLabel#daySubtitleLabel {{
    color: #8F93A1;
    font-size: 10px;
}}
QLabel#headerClockLabel {{
    background-color: #303441;
    color: {acc};
    border: 1px solid #424758;
    border-radius: 13px;
    padding: 7px 12px;
    font-size: 21px;
    font-weight: 700;
}}
QFrame#taskToolsFrame {{
    background-color: #292C37;
    border: 1px solid #383B49;
    border-radius: 14px;
}}
QLabel#focusSummary {{
    background-color: transparent;
    color: #A3A7B4;
    border: none;
    padding: 2px 0px;
    font-size: 10px;
}}
QFrame#categoryStripeContainer, QFrame#taskCardContent,
QFrame#deadlinePage, QFrame#dateOnlyPage {{ background: transparent; border: none; }}
QPushButton#cardActionBtn, QPushButton#cardDeleteBtn {{
    border-radius: 6px;
    font-size: 9px;
}}
QLabel#taskTitle, QLabel#taskTitleCompleted {{ font-size: 13px; }}
QLabel#taskMeta {{ font-size: 10px; }}
QPushButton#cardActionBtn {{
    background-color: #2E313C;
    color: #B3B7C4;
    border: 1px solid #373B48;
}}
QPushButton#cardDeleteBtn {{
    background-color: #392628;
    color: #E78989;
    border: 1px solid #4A2E31;
}}
QLineEdit#quickAddInput {{
    min-height: 22px;
    border-radius: 11px;
    padding: 5px 10px;
}}
QPushButton#primaryAction {{
    min-height: 22px;
    border-radius: 11px;
    padding: 5px 15px;
}}
QTabBar#taskViewTabs {{ background: transparent; }}
QTabBar#taskViewTabs::tab {{
    background-color: transparent;
    color: #9296A6;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 6px 16px;
    margin-right: 4px;
}}
QTabBar#taskViewTabs::tab:hover {{
    color: #F2F3F7;
    background-color: #30333F;
    border-radius: 8px;
}}
QTabBar#taskViewTabs::tab:selected {{
    color: {acc};
    border-bottom: 2px solid {acc};
    background-color: transparent;
}}
QFrame#taskCard {{
    background-color: #292C36;
    border: 1px solid #343844;
    border-radius: 12px;
}}
QFrame#taskCard:hover {{
    background-color: #2C2F39;
    border: 1px solid #484D5C;
}}
QFrame#taskCardCompleted {{
    background-color: #252731;
    border: 1px solid #323540;
    border-radius: 12px;
}}
QScrollBar:vertical {{ width: 7px; margin: 6px 0px; }}
QScrollBar::handle:vertical {{
    background-color: #454957;
    border-radius: 3px;
    min-height: 32px;
}}
QMenu {{
    background-color: #292C36;
    border: 1px solid #3A3D4A;
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{ border-radius: 7px; padding: 7px 22px 7px 10px; }}
QMenu::item:selected {{ background-color: #353A4A; color: {acc}; }}
"""


# ---------------------------------------------------------------------------
# MODO MAIS ESCURO
# ---------------------------------------------------------------------------
def _build_darker(accent: str) -> str:
    """Variação mais escura do tema escuro, mantendo a mesma accent color."""
    qss = _build_dark(accent)
    replacements = {
        "#1E1F26": "#0F1016",
        "#262833": "#171923",
        "#21222C": "#12141D",
        "#2C2E3B": "#1C1F2A",
        "#323543": "#242735",
        "#3D4153": "#2D3242",
        "#3A3D4D": "#2B3040",
        "#353848": "#242838",
        "#4A4E63": "#3A4054",
        "#2A2C38": "#181B25",
    }
    for old, new in replacements.items():
        qss = qss.replace(old, new)
    return qss


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def get_stylesheet(theme: str, accent: str = DEFAULT_ACCENT) -> str:
    """
    Retorna o QSS completo para o tema e cor de destaque especificados.

    Parâmetros
    ----------
    theme  : "light", "dark" ou "darker"
    accent : cor hexadecimal da cor de destaque (ex.: "#5C6BC0")

    Esta função é chamada por MainWindow._apply_theme() e também por
    MainWindow._apply_accent() sempre que o usuário altera a accent color.
    """
    if theme == "darker":
        return _build_darker(accent)
    if theme == "dark":
        return _build_dark(accent)
    return _build_light(accent)


def update_accent_globals(accent: str, theme: str) -> None:
    """
    Atualiza os dicts globais PRIORITY_COLORS e TODAY_HIGHLIGHT_COLOR
    para refletir a nova cor de destaque em runtime.

    Deve ser chamado por MainWindow sempre que a accent mudar, para que
    widgets como PriorityBadge (que lê PRIORITY_COLORS diretamente)
    e TaskCalendarWidget (que lê TODAY_HIGHLIGHT_COLOR) usem a nova cor.
    """
    PRIORITY_COLORS["normal"] = accent
    acc_dark = _accent_for_dark(accent)
    TODAY_HIGHLIGHT_COLOR["light"] = accent
    TODAY_HIGHLIGHT_COLOR["dark"]  = acc_dark
    TODAY_HIGHLIGHT_COLOR["darker"] = acc_dark
