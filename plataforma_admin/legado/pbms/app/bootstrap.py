"""Single application bootstrap used by both launchers."""
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from plataforma_admin.legado.pbms.app.database import init_db
from plataforma_admin.legado.pbms.app.paths import ASSETS_DIR, DB_PATH
from plataforma_admin.legado.pbms.app.repositories import SettingsRepository
from plataforma_admin.legado.pbms.ui.main_window import MainWindow
from plataforma_admin.legado.pbms.ui.theme import ThemeManager


def main(db_path=None, *, smoke_test=False) -> int:
    """Launch the app; smoke mode uses a disposable database and exits via Qt."""
    if smoke_test and db_path is None:
        raise ValueError("O teste de abertura exige um banco temporário explícito.")
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("farmacia.pbms.tracker.1.0")
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("PBMS Tracker")
    app.setOrganizationName("Farmacia")
    app.setApplicationDisplayName("PBMS Tracker")
    app.setWindowIcon(QIcon(str(ASSETS_DIR / "icons" / "app_icon.ico")))
    conn = init_db(db_path if db_path is not None else DB_PATH)
    try:
        settings_repo = SettingsRepository(conn)
        settings = settings_repo.get_app_settings()
        ThemeManager.apply_theme(settings.theme, settings.accent_color, settings.font_size)
        window = MainWindow(conn, settings, settings_repo)
        window.show()
        if smoke_test:
            from PySide6.QtCore import QTimer
            QTimer.singleShot(200, window.close)
        return app.exec()
    finally:
        conn.close()
