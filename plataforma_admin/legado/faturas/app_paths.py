"""Caminhos, migração não destrutiva e persistência atômica da aplicação."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


APP_FOLDER = "GeradorDeFaturas"
VENDOR_FOLDER = "PlataformaAdmin"
SOURCE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else SOURCE_DIR
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", SOURCE_DIR))


@dataclass(frozen=True)
class AppPaths:
    project_dir: Path
    data_dir: Path
    database: Path
    preferences: Path
    output_dir: Path
    backup_dir: Path
    log_dir: Path
    template: Path
    icon: Path


def build_paths(data_dir: str | os.PathLike[str] | None = None) -> AppPaths:
    override = data_dir or os.environ.get("GERADOR_FATURAS_DATA_DIR")
    if override:
        root = Path(override).expanduser().resolve()
    else:
        local_app_data = Path(os.environ.get("LOCALAPPDATA", PROJECT_DIR))
        root = local_app_data / VENDOR_FOLDER / APP_FOLDER
    legacy_dir = PROJECT_DIR
    if getattr(sys, "frozen", False) and not (legacy_dir / "convenios.db").exists():
        parent_candidate = legacy_dir.parent
        if (parent_candidate / "convenios.db").exists():
            legacy_dir = parent_candidate
    # Em uso normal, os documentos ficam visíveis junto ao projeto. Execuções
    # com --data-dir continuam totalmente isoladas para testes e diagnósticos.
    output_dir = root / "faturas_geradas" if override else legacy_dir / "faturas_geradas"
    return AppPaths(
        project_dir=legacy_dir,
        data_dir=root,
        database=root / "convenios.db",
        preferences=root / "preferencias.json",
        output_dir=output_dir,
        backup_dir=root / "backups",
        log_dir=root / "logs",
        template=(PROJECT_DIR / "molde_fatura.docx") if (PROJECT_DIR / "molde_fatura.docx").is_file() else RESOURCE_DIR / "molde_fatura.docx",
        # O PNG é usado pelo Qt para escolher a escala correta na janela e na
        # barra/bandeja do Windows. O ICO continua reservado ao executável no spec.
        icon=(PROJECT_DIR / "assets" / "app_icon.png") if (PROJECT_DIR / "assets" / "app_icon.png").is_file() else RESOURCE_DIR / "assets" / "app_icon.png",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_verified(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.migrando")
    shutil.copy2(source, temporary)
    if sha256_file(source) != sha256_file(temporary):
        temporary.unlink(missing_ok=True)
        raise OSError(f"Falha na verificação da cópia de {source.name}")
    temporary.replace(destination)


def ensure_storage(paths: AppPaths | None = None) -> AppPaths:
    """Cria a área de dados e copia o legado sem mover nem apagar originais."""
    paths = paths or build_paths()
    for directory in (paths.data_dir, paths.output_dir, paths.backup_dir, paths.log_dir):
        directory.mkdir(parents=True, exist_ok=True)

    legacy_database = paths.project_dir / "convenios.db"
    if not paths.database.exists() and legacy_database.exists():
        _copy_verified(legacy_database, paths.database)

    legacy_preferences = paths.project_dir / "preferencias.json"
    if not paths.preferences.exists() and legacy_preferences.exists():
        _copy_verified(legacy_preferences, paths.preferences)

    legacy_output = paths.project_dir / "faturas_geradas"
    if legacy_output.is_dir() and legacy_output.resolve() != paths.output_dir.resolve():
        for source in legacy_output.glob("*.docx"):
            destination = paths.output_dir / source.name
            if not destination.exists():
                _copy_verified(source, destination)
    return paths


def load_preferences(paths: AppPaths) -> dict:
    try:
        with paths.preferences.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def save_preferences_atomic(paths: AppPaths, preferences: dict) -> None:
    paths.preferences.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".preferencias-", suffix=".json", dir=paths.preferences.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(preferences, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, paths.preferences)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise
