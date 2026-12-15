"""Adaptadores dos programas. Todas as gravacoes usam copias locais."""
from contextlib import closing
from dataclasses import dataclass
import importlib
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys

from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtGui import QAction, QShortcut
from PySide6.QtWidgets import QMainWindow

from .paths import PROJECT_ROOT

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModuleSpec:
    id: str
    title: str
    description: str
    icon: str


MODULES = (
    ModuleSpec('cmed', 'Consulta CMED', 'Medicamentos e tabelas de preços', 'medicine'),
    ModuleSpec('convenios', 'Convênios', 'Vendas parceladas, competências e conferência', 'card'),
    ModuleSpec('devolucoes', 'Devoluções', 'Coletas e recebimentos de crédito', 'return'),
    ModuleSpec('tarefas', 'Tarefas', 'Agenda e atividades do dia', 'tasks'),
    ModuleSpec('faturas', 'Faturas', 'Convênios e emissão de documentos', 'receipt'),
    ModuleSpec('uso_interno', 'Uso interno', 'Consumo e listas de produtos', 'box'),
    ModuleSpec('pbms', 'PBMS', 'Vendas aguardando reposição', 'restock'),
    ModuleSpec('precificador', 'Precificador', 'Custos, preços e controle diário de NF-e', 'price'),
)
SPECS = {m.id: m for m in MODULES}
_WINDOW_CLASSES = {}


def scoped_settings(paths, key):
    def settings(*args, **kwargs):
        return QSettings(str(paths.config / (key + '.ini')), QSettings.Format.IniFormat)
    return settings


def isolate_settings(paths, key):
    prefix = 'plataforma_admin.legado.' + key
    for name, module in tuple(sys.modules.items()):
        if (name == prefix or name.startswith(prefix + '.')) and hasattr(module, 'QSettings'):
            module.QSettings = scoped_settings(paths, key)


class EmbeddedMixin:
    """Neutraliza comportamento de janela independente, conservando seus fluxos."""
    def showMaximized(self):
        pass

    def _toggle_fullscreen(self):
        host = self.window()
        if host is not self:
            host.showNormal() if host.isFullScreen() else host.showFullScreen()

    def setStyleSheet(self, stylesheet):
        # As paginas herdam o padrao visual da plataforma.
        QMainWindow.setStyleSheet(self, '')

    def _setup_tray(self):
        self.tray_icon = None

    def _setup_system_tray(self):
        self._tray_icon = None

    def _restore_geometry(self):
        pass

    def _restore_window_state(self):
        pass

    def restore_window_state(self):
        pass

    def _restore_window_placement(self):
        pass

    def _restaurar_estado_janela(self):
        self._restoring_state = False

    def restore_window_placement(self):
        pass

    def _apply_windows_titlebar(self):
        pass

    def _apply_windows_title_bar(self):
        pass


class ModuleHandle:
    def __init__(self, key, window, cleanup=None):
        self.key = key
        self.window = window
        self.cleanup = cleanup
        self.paused_timers = []
        self.paused_actions = {}
        self.window.setWindowFlags(Qt.WindowType.Widget)
        self.window.setMinimumSize(0, 0)
        self.window.setMaximumSize(16777215, 16777215)
        self.window.setObjectName('module_' + key)

    def active(self, enabled):
        for shortcut in self.window.findChildren(QShortcut):
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.setEnabled(enabled)
        for action in self.window.findChildren(QAction):
            if action.shortcut().isEmpty():
                continue
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            if enabled:
                if action in self.paused_actions:
                    action.setEnabled(self.paused_actions.pop(action))
            elif action not in self.paused_actions:
                self.paused_actions[action] = action.isEnabled()
                action.setEnabled(False)
        if enabled:
            for timer, interval in self.paused_timers:
                timer.start(interval)
            self.paused_timers.clear()
        else:
            for timer in self.window.findChildren(QTimer):
                if timer.isActive():
                    self.paused_timers.append((timer, timer.interval()))
                    timer.stop()

    def shutdown(self):
        self.active(False)
        self.window.close()
        if self.cleanup:
            self.cleanup()


def embedded(base):
    if base not in _WINDOW_CLASSES:
        name = 'Integrated_' + base.__module__.replace('.', '_') + '_' + base.__name__
        _WINDOW_CLASSES[base] = type(name, (EmbeddedMixin, base), {'__module__': __name__})
    return _WINDOW_CLASSES[base]


def configure_database_defaults(paths, key, database):
    target = paths.db(key)
    if hasattr(database, 'DB_PATH'):
        database.DB_PATH = str(target)
    if hasattr(database, 'DEFAULT_DB_PATH'):
        database.DEFAULT_DB_PATH = target
    if key == 'convenios':
        database.get_default_db_path = lambda: str(target)
    return target


def load_module(key, paths, *, quick=False):
    if key not in SPECS:
        raise KeyError(key)
    # Nenhum import usa as pastas dos aplicativos originais no sys.path.
    prefix = 'plataforma_admin.legado.' + key
    root = PROJECT_ROOT / 'plataforma_admin/legado' / key
    target = paths.db(key)
    settings = scoped_settings(paths, key)
    cleanup = None

    if key == 'cmed':
        module = importlib.import_module(prefix + '.main')
        isolate_settings(paths, key)

        def data_root():
            folder = paths.module_dir(key)
            for name in ('backups', 'imports', 'logs', 'temp', 'cache'):
                (folder / name).mkdir(exist_ok=True)
            return folder

        module.data_root = data_root
        module.database_path = lambda: target
        module.BASE_DB = target
        module.initialize_database(target)
        settings().setValue('tema', 'Escuro')
        if quick:
            from .quick_cmed import QuickCmedWindow
            window = QuickCmedWindow(module)
            LOG.info('Modulo %s aberto no banco %s', key, target)
            return ModuleHandle(key, window)
        window = embedded(module.MainWindow)()

    elif key == 'convenios':
        database = importlib.import_module(prefix + '.database')
        configure_database_defaults(paths, key, database)
        database.init_db(target)
        if quick:
            from .quick_convenios import QuickConveniosWindow
            return ModuleHandle(key, QuickConveniosWindow(target, settings()))
        from .convenios_page import ConveniosWindow
        window = ConveniosWindow(target)

    elif key == 'devolucoes':
        database = importlib.import_module(prefix + '.database')
        module = importlib.import_module(prefix + '.main_window')
        path_module = importlib.import_module(prefix + '.paths')
        path_module.default_database_path = lambda: target
        path_module.default_icon_path = lambda: root / 'assets/icone_devolucoes.ico'
        isolate_settings(paths, key)
        db = database.Database(target)
        db.initialize()
        if quick:
            from .quick_devolucoes import QuickReturnsWindow
            return ModuleHandle(key, QuickReturnsWindow(db, settings()))
        window = embedded(module.MainWindow)(db, settings())

    elif key == 'tarefas':
        database = importlib.import_module(prefix + '.database')
        module = importlib.import_module(prefix + '.main')
        isolate_settings(paths, key)
        auxiliary_default = None
        auxiliary_override = None
        if quick:
            from .qml_validation import AUXILIARY_RELATIVE, VALIDATION_ROOT
            if paths.root == VALIDATION_ROOT:
                auxiliary_override = paths.root / AUXILIARY_RELATIVE
        db = database.DatabaseManager(str(target), auxiliary_default=auxiliary_default,
                                      auxiliary_override=auxiliary_override)
        if quick:
            from .quick_tarefas import QuickTasksWindow
            return ModuleHandle(key, QuickTasksWindow(db))
        window = embedded(module.MainWindow)(db)
        window.wallpaper_timer.stop()

    elif key == 'faturas':
        app_paths = importlib.import_module(prefix + '.app_paths')
        database = importlib.import_module(prefix + '.database')
        module = importlib.import_module(prefix + '.main')
        isolate_settings(paths, key)
        directory = paths.module_dir(key)
        output = paths.documents / key
        for folder in (output, directory / 'backups', paths.logs / key):
            folder.mkdir(parents=True, exist_ok=True)
        app = app_paths.AppPaths(
            project_dir=root, data_dir=directory, database=target,
            preferences=directory / 'preferencias.json', output_dir=output,
            backup_dir=directory / 'backups', log_dir=paths.logs / key,
            template=(directory / 'molde_fatura.docx') if (directory / 'molde_fatura.docx').is_file() else (root / 'molde_fatura.docx'), icon=root / 'assets/app_icon.png')
        app_paths.build_paths = lambda *args, **kwargs: app
        database.build_paths = app_paths.build_paths
        # A origem ja esta no schema atual: evitar padronizacao cadastral silenciosa.
        with closing(sqlite3.connect(target)) as conn:
            version = conn.execute('PRAGMA user_version').fetchone()[0]
        if version != database.SCHEMA_VERSION:
            database.initialize_database(target)
        prefs = app_paths.load_preferences(app)
        prefs.update({'usar_cor_wallpaper': False, 'tema': 'dark'})
        if quick:
            from .quick_faturas import QuickFaturasWindow
            window = QuickFaturasWindow(app)
        else:
            window = embedded(module.MainWindow)(app, prefs)
        # Caminhos historicos sao traduzidos apenas em memoria ao abrir o documento.
        map_file = directory / 'documentos_legados.json'
        mapping = json.loads(map_file.read_text(encoding='utf-8')) if map_file.exists() else {}
        original_open = window.open_path

        from .qml_validation import VALIDATION_ROOT, local_document
        validation = paths.root == VALIDATION_ROOT

        def resolve_document(path):
            resolved = Path(path).resolve()
            local = mapping.get(os.path.normcase(str(resolved)))
            if validation:
                translated = local_document(paths, resolved, local).resolve()
                permitted = paths.root
            else:
                translated = (paths.project / local if local else resolved).resolve()
                permitted = paths.project
            if not translated.is_relative_to(permitted):
                raise PermissionError('Documento legado nao foi copiado para o projeto.')
            return translated

        window.open_path = lambda path: original_open(resolve_document(path))
        if quick:
            window.resolve_document = resolve_document
            return ModuleHandle(key, window)

    elif key == 'uso_interno':
        module = importlib.import_module(prefix + '.main')
        module.DB_PATH = str(target)
        module.CONFIG_PATH = str(paths.module_dir(key) / 'configuracoes_uso_interno.json')
        if quick:
            from .quick_uso_interno import QuickUsageWindow
            db = module.Database(str(target))
            try:
                window = QuickUsageWindow(db)
            except Exception:
                db.close()
                raise
            return ModuleHandle(key, window, db.close)
        window = embedded(module.App)(db_path=str(target), config_path=module.CONFIG_PATH)
        window.wallpaper_theme = False
        window.wallpaper_timer.stop()

    elif key == 'pbms':
        database = importlib.import_module(prefix + '.app.database')
        configure_database_defaults(paths, key, database)
        path_module = importlib.import_module(prefix + '.app.paths')
        path_module.DATABASE_PATH = target
        path_module.DB_PATH = target
        if quick:
            from .quick_pbms import QuickPbmsWindow
            conn = database.init_db(target)
            try:
                window = QuickPbmsWindow(conn, settings())
            except Exception:
                conn.close()
                raise
            return ModuleHandle(key, window, conn.close)
        repo = importlib.import_module(prefix + '.app.repositories')
        module = importlib.import_module(prefix + '.ui.main_window')
        isolate_settings(paths, key)
        conn = database.init_db(target)
        repository = repo.SettingsRepository(conn)
        app_settings = repository.get_app_settings()
        app_settings.window_maximized = False
        window = embedded(module.MainWindow)(conn, app_settings, repository)
        cleanup = conn.close

    elif key == 'precificador':
        if quick:
            from .quick_precificador import QuickPricingWindow
            return ModuleHandle(key, QuickPricingWindow(paths, settings()))
        from .pricing_module import create_pricing_window
        window = create_pricing_window(paths)

    from .module_layout import standardize_module
    standardize_module(key, window, settings())
    LOG.info('Modulo %s aberto no banco %s', key, target)
    return ModuleHandle(key, window, cleanup)
