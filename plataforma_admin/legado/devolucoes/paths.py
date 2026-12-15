from __future__ import annotations

import sys
from pathlib import Path


def application_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def default_database_path() -> Path:
    return application_root() / "dados" / "devolucoes.sqlite3"


def default_workbook_path() -> Path:
    return application_root() / "Devoluções.xlsx"


def default_icon_path() -> Path:
    return application_root() / "assets" / "icone_devolucoes.ico"
