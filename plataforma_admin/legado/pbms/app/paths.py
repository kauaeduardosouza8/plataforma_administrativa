"""Paths anchored to the project, independent of the working directory."""
from pathlib import Path

SOURCE_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = SOURCE_DIR.parent
DATA_DIR = PROJECT_DIR / "Dados"
DB_PATH = DATA_DIR / "pbms_tracker.db"
ASSETS_DIR = SOURCE_DIR / "assets"
IMPORT_DIR = PROJECT_DIR / "Importacoes"
