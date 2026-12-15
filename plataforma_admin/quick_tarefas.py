"""Calendário, agenda e lembretes de cobrança com apresentação Qt Quick."""

from dataclasses import asdict
from datetime import date, datetime, timedelta

from PySide6.QtCore import QDate, QLocale, QObject, Property, QTimer, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QMainWindow

from .legado.tarefas.widgets import DeadlineBar, calculate_week_metrics
from .quick_hub import QuickSurface, icon_source, presentation_theme


VIEWS = ('pending', 'completed', 'reminders')


def task_row(task):
    progress, color = DeadlineBar.calculate_urgency(task)
    return dict(asdict(task), progress=progress, urgency=color,
                remaining=DeadlineBar.format_time_remaining(task))


class TasksModel(QObject):
    changed = Signal()
    theme_changed = Signal()
    cards_changed = Signal()
    counters_changed = Signal()
    calendar_changed = Signal()
    week_changed = Signal()
    categories_changed = Signal()
    clock_changed = Signal()
    draft_changed = Signal()
    sync_changed = Signal()
    notice = Signal(str, str)

    def __init__(self, db, parent):
        super().__init__(parent)
        self.db = db
        self.date_locale = QLocale.system()
        self.colors = {}
        self.day = date.today()
        self.mode = 0
        self.calendar_visible = True
        self.tools = False
        self.reminder_tools = False
        self.filters = dict(search='', category=0, priority='all', reminder='all')
        self.draft = ''
        self.visible_cards = []
        self.day_tasks, self.day_events = [], []
        self.calendar_markers = {}
        self.week = []
        self.counts = {}
        self.sync_status = ''
        self.refresh()

    @Property('QVariantMap', notify=theme_changed)
    def theme(self):
        return self.colors

    @Property('QVariantMap', notify=changed)
    def state(self):
        return dict(day=self.day.isoformat(), view=self.mode, year=self.day.year, month=self.day.month - 1,
                    dateCaption=self.date_locale.toString(QDate(self.day.year, self.day.month, self.day.day),
                                                          'dddd, dd/MM/yyyy'),
                    calendar=self.calendar_visible, tools=self.tools, reminderTools=self.reminder_tools,
                    filters=self.filters.copy())

    @Property(str, constant=True)
    def dateLocale(self):
        return self.date_locale.name()

    @Property('QVariantList', constant=True)
    def weekdayNames(self):
        return [self.date_locale.standaloneDayName(day, QLocale.FormatType.ShortFormat)
                for day in range(1, 8)]

    @Property(str, notify=clock_changed)
    def clock(self):
        return datetime.now().strftime('%H:%M')

    @Property('QVariantMap', notify=counters_changed)
    def counters(self):
        return self.counts

    @Property('QVariantMap', notify=calendar_changed)
    def calendarMarkers(self):
        return self.calendar_markers

    @Property('QVariantList', notify=week_changed)
    def currentWeek(self):
        return self.week

    @Property('QVariantList', notify=cards_changed)
    def cards(self):
        return self.visible_cards

    @Property('QVariantList', notify=categories_changed)
    def categories(self):
        return [asdict(category) for category in self.db.get_all_categories()]

    @Property(str, notify=draft_changed)
    def quickTitle(self):
        return self.draft

    @Property(str, notify=sync_changed)
    def syncStatus(self):
        return self.sync_status

    @Slot(str, str, result=str)
    def icon(self, name, color):
        return icon_source(name, color)

    @Slot(str)
    def selectDate(self, value):
        try:
            day = date.fromisoformat(value)
        except ValueError:
            return
        if day != self.day:
            self.day = day
            self.changed.emit()
            self.load_day()

    @Slot(int)
    def selectView(self, index):
        if 0 <= index < len(VIEWS) and index != self.mode:
            self.mode = index
            self.changed.emit()
            self.update_cards()

    @Slot()
    def toggleCalendar(self):
        self.calendar_visible = not self.calendar_visible
        self.changed.emit()

    @Slot()
    def toggleTools(self):
        if self.mode == 2:
            self.reminder_tools = not self.reminder_tools
        else:
            self.tools = not self.tools
        self.changed.emit()

    @Slot(str, 'QVariant')
    def setFilter(self, key, value):
        if key in self.filters and self.filters[key] != value:
            self.filters[key] = value
            self.changed.emit()
            self.update_cards()

    @Slot(str)
    def setDraft(self, value):
        if value != self.draft:
            self.draft = value
            self.draft_changed.emit()

    def matches(self, task):
        search = self.filters['search'].strip().lower()
        category, priority = self.filters['category'], self.filters['priority']
        return (not search or search in f'{task.title} {task.description} {task.category_name or ""}'.lower()) and (
            not category or task.category_id == category) and (priority == 'all' or task.priority == priority)

    @Slot()
    def refresh(self):
        self.load_day()
        counts = self.db.get_pending_count_by_date()
        markers = dict.fromkeys(self.db.get_all_task_dates(), 0)
        markers.update(counts)
        if markers != self.calendar_markers:
            self.calendar_markers = markers
            self.calendar_changed.emit()
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        week = [dict(day=day.isoformat(), number=day.day, today=day == today)
                for day in (monday + timedelta(days=offset) for offset in range(7))]
        if week != self.week:
            self.week = week
            self.week_changed.emit()

    def load_day(self):
        day = self.day.isoformat()
        self.day_tasks = self.db.get_tasks_by_date(day)
        self.day_events = self.db.get_external_events_by_date(day)
        self.update_cards()

    def update_cards(self):
        tasks = [task for task in self.day_tasks if self.matches(task)]
        pending = sum(not task.completed for task in tasks)
        counts = dict(pending=pending, completed=len(tasks) - pending,
                      reminders=sum(not event.sent for event in self.day_events))
        if counts != self.counts:
            self.counts = counts
            self.counters_changed.emit()
        if self.mode == 2:
            status = self.filters['reminder']
            cards = [asdict(event) for event in self.day_events if status == 'all' or event.sent == (status == 'sent')]
        else:
            cards = [task_row(task) for task in tasks if task.completed == (self.mode == 1)]
        if cards != self.visible_cards:
            self.visible_cards = cards
            self.cards_changed.emit()

    @Slot(bool)
    def sync(self, manual=False):
        result = self.db.sync_auxiliary_events()
        if result['status'] == 'success':
            self.sync_status = f"{result['promises']} promessa(s) e {result['installments']} parcela(s) sincronizadas."
            if manual:
                self.notice.emit('Cobranças sincronizadas', self.sync_status)
        else:
            self.sync_status = result.get('error', 'Não foi possível ler o Auxiliar de Cobranças.')
            if manual:
                self.notice.emit('Sincronização não realizada', self.sync_status)
        self.sync_changed.emit()
        self.refresh()

    @Slot(int, bool)
    def complete(self, task_id, checked):
        self.db.toggle_complete(task_id, checked)
        self.refresh()

    @Slot(int, bool)
    def sent(self, event_id, checked):
        self.db.set_external_event_sent(event_id, checked)
        self.refresh()

    @Slot(int, result='QVariantMap')
    def edit(self, task_id):
        if not task_id:
            return dict(title=self.draft, priority='normal', difficulty='medium', recurrence='none',
                        recurrence_count=1, recurrence_days='')
        task = self.db.get_task_by_id(task_id)
        if task is None:
            return {}
        data = asdict(task)
        if task.parent_id:
            base = self.db.get_task_by_id(task.parent_id)
            if base:
                data.update(recurrence=base.recurrence, recurrence_count=base.recurrence_count,
                            recurrence_days=base.recurrence_days)
        return data

    def task_fields(self, raw):
        title = raw.get('title', '').strip()
        if not title:
            raise ValueError('Informe o título da tarefa.')
        start, end = raw.get('start_time') or None, raw.get('end_time') or None
        if start or end:
            if not start or not end:
                raise ValueError('Informe os horários de início e término.')
            start = datetime.strptime(start, '%H:%M').strftime('%H:%M')
            end = datetime.strptime(end, '%H:%M').strftime('%H:%M')
            if start == end:
                raise ValueError('O horário de término deve ser diferente do horário de início.')
        recurrence = raw.get('recurrence', 'none')
        days = raw.get('recurrence_days', '') if recurrence == 'weekly' else ''
        if recurrence == 'weekly' and not days:
            raise ValueError('Selecione pelo menos um dia da semana.')
        return dict(title=title, description=raw.get('description', '').strip(), start_time=start, end_time=end,
                    priority=raw.get('priority', 'normal'), category_id=raw.get('category_id') or None,
                    difficulty=raw.get('difficulty', 'medium'), recurrence=recurrence, recurrence_days=days,
                    recurrence_count=int(raw.get('recurrence_count', 1)) if recurrence != 'none' else 0)

    @Slot(int, 'QVariantMap', result=str)
    def save(self, task_id, raw):
        try:
            values = self.task_fields(raw)
            recurrence = tuple(values[key] for key in ('recurrence', 'recurrence_days', 'recurrence_count'))
            existing = self.db.get_task_by_id(task_id) if task_id else None
            if task_id and existing is None:
                raise ValueError('A tarefa não existe mais.')
            when = date.fromisoformat(existing.recurrence_date or existing.task_date) if existing else self.day
            target = self.db.align_date_to_recurrence(when, *recurrence[:2]).isoformat()
            if existing:
                base = self.db.get_task_by_id(existing.parent_id) if existing.parent_id else existing
                base = base or existing
                previous = (base.recurrence, base.recurrence_days, base.recurrence_count)
                self.db.update_task(task_id, task_date=target, **values)
                if previous != recurrence:
                    if base.id != task_id:
                        base_day = date.fromisoformat(base.recurrence_date or base.task_date)
                        new_day = self.db.align_date_to_recurrence(base_day, *recurrence[:2]).isoformat()
                        self.db.update_task(base.id, task_date=new_day, **values)
                    self.db.delete_pending_children(base.id)
                    if recurrence[0] != 'none':
                        self.db.generate_recurring_tasks(base.id, *recurrence)
            else:
                task_id = self.db.add_task(task_date=target, **values)
                if recurrence[0] != 'none':
                    self.db.generate_recurring_tasks(task_id, *recurrence)
                self.setDraft('')
            saved = self.db.get_task_by_id(task_id)
            self.day = date.fromisoformat(saved.task_date if saved else target)
            self.changed.emit()
            self.refresh()
            return ''
        except (ValueError, TypeError, ArithmeticError) as error:
            return str(error)

    @Slot(str, result=str)
    def capture(self, title):
        return self.save(0, dict(title=title))

    @Slot(int, str, str, result=str)
    def postpone(self, task_id, when, reason):
        try:
            value = when.strip()
            day = datetime.strptime(value, '%d/%m/%Y').date() if '/' in value else date.fromisoformat(value)
        except ValueError:
            return 'Informe uma data válida no formato DD/MM/AAAA.'
        try:
            if day < date.today():
                raise ValueError('Escolha hoje ou uma data posterior.')
            self.db.postpone_task_with_reason(task_id, day.isoformat(), reason)
            task = self.db.get_task_by_id(task_id)
            if task:
                self.day = date.fromisoformat(task.task_date)
                self.changed.emit()
            self.refresh()
            return ''
        except ValueError as error:
            return str(error)

    @Slot(int, bool)
    def remove(self, task_id, future):
        task = self.db.get_task_by_id(task_id)
        if task:
            if future:
                self.db.delete_series_from_date(task.parent_id or task.id, task.task_date)
            else:
                self.db.delete_task(task_id)
            self.refresh()

    @Slot(int, int, result=bool)
    def move(self, task_id, steps):
        if self.mode == 2 or not steps:
            return False
        day_tasks = self.db.get_tasks_by_date(self.day.isoformat())
        visible = [task.id for task in day_tasks if self.matches(task) and task.completed == (self.mode == 1)]
        if task_id not in visible:
            return False
        index = visible.index(task_id)
        target = max(0, min(len(visible) - 1, index + steps))
        if target == index:
            return False
        visible.insert(target, visible.pop(index))
        values = iter(visible)
        ids = set(visible)
        self.db.update_task_order([next(values) if task.id in ids else task.id for task in day_tasks])
        self.load_day()
        return True

    @Slot()
    def plan(self):
        tasks = [task for task in self.db.get_tasks_by_date(self.day.isoformat()) if not task.completed]
        ordered = sorted(tasks, key=lambda task: (
            not task.has_scheduled_time, task.start_time or '99:99',
            {'high': 0, 'normal': 1, 'low': 2}.get(task.priority, 1),
            {'hard': 0, 'medium': 1, 'easy': 2}.get(task.difficulty, 1), task.created_at))
        if ordered:
            self.db.update_task_order([task.id for task in ordered])
            self.refresh()
            self.notice.emit('Dia planejado', 'As tarefas pendentes foram reorganizadas por horário, prioridade e dificuldade.')

    @Slot(result='QVariantMap')
    def review(self):
        tasks = self.db.get_tasks_by_date(self.day.isoformat())
        return dict(completed=sum(task.completed for task in tasks), pending=sum(not task.completed for task in tasks),
                    postponed=sum(bool(task.postpone_reason) for task in tasks),
                    notes=self.db.get_setting('daily_review:' + self.day.isoformat(), ''))

    @Slot(str, bool)
    def saveReview(self, notes, postpone):
        day = self.day.isoformat()
        self.db.set_setting('daily_review:' + day, notes)
        if postpone:
            tomorrow = (self.day + timedelta(days=1)).isoformat()
            for task in self.db.get_tasks_by_date(day):
                if not task.completed:
                    self.db.postpone_task_with_reason(task.id, tomorrow, 'revisão diária')
        self.refresh()

    @Slot(result=str)
    def focusTitle(self):
        return next((task.title for task in self.db.get_tasks_by_date(self.day.isoformat()) if not task.completed), '')

    @Slot(result='QVariantMap')
    def monthAnalysis(self):
        first = self.day.replace(day=1)
        last = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        tasks = [task for task in self.db.get_tasks_between(first.isoformat(), last.isoformat()) if self.matches(task)]
        return dict(total=len(tasks), pending=sum(not task.completed for task in tasks),
                    completed=sum(task.completed for task in tasks), high=sum(task.priority == 'high' for task in tasks),
                    postponed=sum(bool(task.postpone_reason) for task in tasks), tasks=[task_row(task) for task in tasks])

    @Slot(result='QVariantMap')
    def weekMetrics(self):
        first = self.day - timedelta(days=self.day.weekday())
        last = first + timedelta(days=6)
        tasks = self.db.get_tasks_between(first.isoformat(), last.isoformat())
        result = calculate_week_metrics(tasks, self.day)
        result.update(week_start=first.isoformat(), week_end=last.isoformat())
        for day in result['daily']:
            day['date'] = day['date'].isoformat()
        return result

    @Slot(int, str, str, result=str)
    def saveCategory(self, record, name, color):
        try:
            if not name.strip() or not QColor(color).isValid():
                raise ValueError('Informe um nome e uma cor válidos.')
            if record:
                self.db.update_category(record, name.strip(), QColor(color).name())
            else:
                self.db.add_category(name.strip(), QColor(color).name())
            self.categories_changed.emit()
            self.refresh()
            return ''
        except Exception as error:
            return str(error)

    @Slot(int)
    def removeCategory(self, record):
        self.db.delete_category(record)
        if self.filters['category'] == record:
            self.filters['category'] = 0
            self.changed.emit()
        self.categories_changed.emit()
        self.refresh()


class QuickTasksWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.surface = QuickSurface()
        self.model = TasksModel(db, self)
        self._platform_layout = self
        self.presentation_changed = self.model.changed
        self.draft_changed = self.model.draft_changed
        self.setCentralWidget(self.surface)
        self.clock_timer = QTimer(self, interval=1000)
        self.clock_timer.timeout.connect(self.model.clock_changed)
        self.clock_timer.start()
        self.refresh_timer = QTimer(self, interval=60000)
        self.refresh_timer.timeout.connect(self.model.refresh)
        self.refresh_timer.start()
        self.external_sync_timer = QTimer(self, interval=300000)
        self.external_sync_timer.timeout.connect(lambda: self.model.sync())
        self.external_sync_timer.start()
        self.model.sync()

    def open_today(self):
        self.model.filters.update(search='', category=0, priority='all', reminder='all')
        self.model.day = date.today()
        self.model.mode = 0
        self.model.changed.emit()
        self.model.refresh()

    def draft_name(self):
        return 'Nova tarefa' if self.model.draft.strip() else ''

    def apply_quick_theme(self, style):
        self.model.colors = presentation_theme(style)
        self.surface.setClearColor(QColor(self.model.colors['bg']))
        if self.surface.source().isEmpty():
            self.surface.load_scene('Tarefas.qml', tasks=self.model)
        self.model.theme_changed.emit()

    def refresh_icons(self, dark=None):
        pass

    def capture_presentation(self):
        filters = self.model.filters
        return dict(version=1, navigation=VIEWS[self.model.mode], date=self.model.day.isoformat(),
                    tools=self.model.tools, reminder_tools=self.model.reminder_tools, calendar_visible=self.model.calendar_visible,
                    filters=dict(search_filter_input=filters['search'][:512], category_filter=dict(data=filters['category']),
                                 priority_filter=dict(data=filters['priority']), reminder_status_filter=dict(data=filters['reminder'])),
                    tables={}, splitters={}, scrolls={})

    def restore_presentation(self, state):
        self.model.tools = bool(state.get('tools', False))
        self.model.reminder_tools = bool(state.get('reminder_tools', False))
        self.model.calendar_visible = bool(state.get('calendar_visible', True))
        filters = state.get('filters')
        if isinstance(filters, dict):
            search = filters.get('search_filter_input')
            if isinstance(search, str):
                self.model.filters['search'] = search[:512]
            for key, name in (('category', 'category_filter'), ('priority', 'priority_filter'), ('reminder', 'reminder_status_filter')):
                item = filters.get(name)
                if isinstance(item, dict):
                    value = item.get('data')
                    if key == 'category' and type(value) is int or key != 'category' and isinstance(value, str):
                        self.model.filters[key] = value
        target = state.get('navigation')
        self.model.mode = VIEWS.index(target) if target in VIEWS else 0
        if isinstance(state.get('date'), str):
            try:
                self.model.day = date.fromisoformat(state['date'])
            except ValueError:
                pass
        self.model.changed.emit()
        self.model.load_day()
