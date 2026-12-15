from __future__ import annotations

import sys
import ctypes

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from .backups import BackupManager
from .database import SCHEMA_VERSION, Database
from .main_window import MainWindow
from .paths import default_database_path, default_icon_path
from .theme import (
    DEFAULT_ACCENT,
    DEFAULT_FONT_SIZE,
    DEFAULT_LIST_FONT_SIZE,
    DEFAULT_THEME,
    build_stylesheet,
    normalize_accent,
    normalize_font_size,
    normalize_list_font_size,
)


def prepare_database() -> Database:
    database_path = default_database_path()
    backup_manager = BackupManager(database_path)
    previous_version = backup_manager.schema_version()
    if database_path.exists() and previous_version != SCHEMA_VERSION:
        backup_manager.create_pre_migration_backup(previous_version)
    database = Database(database_path)
    database.initialize()
    backup_manager.create_daily_backup()
    return database


def configure_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
        "PlataformaAdmin.ControleDevolucoes"
    )


def main() -> int:
    configure_windows_app_id()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Controle de Devoluções")
    app.setOrganizationName("Plataforma Administrativa")
    app.setStyle("Fusion")
    settings = QSettings("Plataforma Administrativa", "Controle de Devoluções")
    theme = str(settings.value("appearance/theme", DEFAULT_THEME))
    accent = normalize_accent(settings.value("appearance/accent", DEFAULT_ACCENT))
    font_size = normalize_font_size(
        settings.value("appearance/font_size", DEFAULT_FONT_SIZE)
    )
    list_font_size = normalize_list_font_size(
        settings.value("appearance/list_font_size", DEFAULT_LIST_FONT_SIZE)
    )
    app.setStyleSheet(build_stylesheet(theme, accent, font_size, list_font_size))
    icon_path = default_icon_path()
    app_icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)
    try:
        database = prepare_database()
        window = MainWindow(database, settings)
        if not app_icon.isNull():
            window.setWindowIcon(app_icon)
        window.show()
        return app.exec()
    except Exception as exc:
        QMessageBox.critical(
            None,
            "Falha ao iniciar",
            f"Não foi possível iniciar o Controle de Devoluções.\n\n{exc}",
        )
        return 1


if __name__ == '__main__':
    raise SystemExit('Inicie a plataforma pelo Iniciar.cmd da pasta raiz.')
