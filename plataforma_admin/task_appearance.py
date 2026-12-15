"""Organização original de Tarefas com as cores definidas pela plataforma."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import QBoxLayout, QToolButton
from .icons import module_icon


def task_stylesheet(c):
    return f'''
    QWidget#module_tarefas {{ background:{c['bg']}; }}
    QFrame#leftPanel, QFrame#rightPanel {{ background:{c['surface']};
        border:1px solid {c['border']}; border-radius:16px; }}
    QFrame#rightPanel {{ background:{c['bg']}; }}
    QFrame#dayHero {{ background:{c['surface']}; border:1px solid {c['border']}; border-radius:12px; }}
    QLabel#dayHeaderLabel {{ font-size:12pt; font-weight:600; }}
    QLabel#headerClockLabel {{ background:{c['field']}; color:{c['text']}; border:1px solid {c['border']};
        border-radius:12px; font-size:13pt; font-weight:700; padding:4px 8px; }}
    QWidget#module_tarefas QPushButton#secondaryButton {{ padding:4px 6px; }}
    QWidget#module_tarefas QPushButton#primaryAction {{ background:{c['accent']}; color:{c['accent_text']}; }}
    QLabel#subtitleLabel, QLabel#taskMeta, QLabel#taskDateOnly, QLabel#taskTime {{ color:{c['muted']}; font-size:9pt; }}
    QFrame#taskCard, QFrame#taskCardCompleted {{ background:{c['surface']}; border:1px solid {c['border']}; border-radius:12px; }}
    QLabel#taskTitle, QLabel#taskTitleCompleted {{ color:{c['text']}; font-weight:600; }}
    QLabel#taskTitleCompleted {{ color:{c['muted']}; text-decoration:line-through; }}
    QFrame#taskToolsFrame, QFrame#taskColumnsFrame, QFrame#taskColumn {{ background:transparent; border:0; }}
    QTabBar#taskViewTabs::tab {{ background:transparent; color:{c['muted']}; border:0;
        border-bottom:2px solid transparent; border-radius:0; padding:8px 3px; margin:0; font-size:9pt; }}
    QTabBar#taskViewTabs::tab:selected {{ color:{c['text']}; border-bottom:2px solid {c['accent']}; }}
    QCalendarWidget {{ background:{c['deep']}; border:0; }}
    QCalendarWidget QAbstractItemView:enabled {{ background:{c['deep']}; color:{c['text']};
        selection-background-color:{c['surface']}; selection-color:{c['text']}; outline:none; }}
    QCalendarWidget QWidget#qt_calendar_navigationbar {{ background:{c['field']}; }}
    QCalendarWidget QToolButton {{ background:transparent; color:{c['text']}; border:0; padding:4px; }}
    QCalendarWidget QHeaderView::section {{ background:{c['surface']}; color:{c['text']}; border:0; }}
    QFrame#weekStrip {{ background:{c['deep']}; border-radius:8px; }}
    QWidget#module_tarefas QScrollArea {{ background:transparent; }}
    '''


def apply_task_appearance(window, c):
    # Atualizar estado visual em memória; não gravar tema ou destaque no banco.
    from .legado.tarefas import styles
    window.current_theme = 'dark' if c['is_dark'] else 'light'
    window.current_accent = c['accent']
    window.day_header_label.ensurePolished()
    window.toggle_task_tools_btn.ensurePolished()
    margins = window.day_hero.layout().contentsMargins()
    content_height = max(2 * window.day_header_label.fontMetrics().lineSpacing(),
                         window.toggle_task_tools_btn.sizeHint().height())
    window.day_hero.setFixedHeight(content_height + margins.top() + margins.bottom() + 2)
    window.root_layout.setDirection(QBoxLayout.Direction.RightToLeft
                                    if c.get('interface_style') == 'atelie'
                                    else QBoxLayout.Direction.LeftToRight)
    styles.update_accent_globals(c['accent'], window.current_theme)
    window.calendar.set_theme(window.current_theme)
    for name, icon in (('qt_calendar_prevmonth', 'collapse'), ('qt_calendar_nextmonth', 'expand')):
        button = window.calendar.findChild(QToolButton, name)
        if button:
            button.setArrowType(Qt.ArrowType.NoArrow)
            button.setIcon(module_icon(icon, color=c['text']))
            button.setIconSize(QSize(16, 16))
    weekend = QTextCharFormat()
    weekend.setForeground(QColor(c['danger']))
    for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
        window.calendar.setWeekdayTextFormat(day, weekend)
    window._refresh_header_icons()
