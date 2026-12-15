from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


BACKUP_NAME = re.compile(
    r"^devolucoes_(?P<kind>automatico|manual|antes-migracao-v\d+|antes-restauracao)_"
    r"(?P<stamp>\d{8}(?:_\d{6})?)(?:_\d+)?\.sqlite3$"
)


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    kind: str
    created_at: datetime
    size_bytes: int


class BackupManager:
    def __init__(
        self,
        database_path: str | Path,
        backup_directory: str | Path | None = None,
        *,
        automatic_retention: int = 30,
    ):
        self.database_path = Path(database_path)
        self.backup_directory = (
            Path(backup_directory)
            if backup_directory is not None
            else self.database_path.parent / "backups"
        )
        self.automatic_retention = max(1, int(automatic_retention))

    def schema_version(self) -> int | None:
        if not self.database_path.exists():
            return None
        connection = self._connect_read_only(self.database_path)
        try:
            table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_meta'"
            ).fetchone()
            if table is None:
                return 0
            row = connection.execute(
                "SELECT value FROM schema_meta WHERE key='version'"
            ).fetchone()
            if row is None:
                return 0
            return int(row[0])
        except (sqlite3.Error, ValueError):
            return 0
        finally:
            connection.close()

    def create_backup(
        self, kind: str = "manual", *, force: bool = True
    ) -> BackupInfo:
        if not self.database_path.exists():
            raise FileNotFoundError("O banco de dados ainda não existe")
        normalized_kind = self._normalize_kind(kind)
        self.backup_directory.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        if normalized_kind == "automatico":
            stamp = now.strftime("%Y%m%d")
        else:
            stamp = now.strftime("%Y%m%d_%H%M%S")
        target = self.backup_directory / f"devolucoes_{normalized_kind}_{stamp}.sqlite3"
        if target.exists() and not force:
            self.validate(target)
            return self._backup_info(target)
        if target.exists():
            suffix = 1
            while target.exists():
                target = self.backup_directory / (
                    f"devolucoes_{normalized_kind}_{stamp}_{suffix}.sqlite3"
                )
                suffix += 1

        source = self._connect_read_only(self.database_path)
        destination = sqlite3.connect(target)
        try:
            source.backup(destination)
            destination.commit()
        except Exception:
            destination.close()
            source.close()
            target.unlink(missing_ok=True)
            raise
        destination.close()
        source.close()
        self.validate(target)
        if normalized_kind == "automatico":
            self._prune_automatic_backups()
        return self._backup_info(target)

    def create_daily_backup(self) -> BackupInfo:
        return self.create_backup("automatico", force=False)

    def create_pre_migration_backup(self, schema_version: int | None) -> BackupInfo:
        version = 0 if schema_version is None else max(0, int(schema_version))
        return self.create_backup(f"antes-migracao-v{version}")

    def list_backups(self) -> list[BackupInfo]:
        if not self.backup_directory.exists():
            return []
        backups: list[BackupInfo] = []
        for path in self.backup_directory.glob("devolucoes_*.sqlite3"):
            try:
                backups.append(self._backup_info(path))
            except (OSError, ValueError):
                continue
        return sorted(backups, key=lambda item: item.created_at, reverse=True)

    def restore(self, backup_path: str | Path) -> BackupInfo:
        selected = Path(backup_path).resolve()
        backup_root = self.backup_directory.resolve()
        if selected.parent != backup_root or not selected.exists():
            raise ValueError("Selecione um backup pertencente a este programa")
        self.validate(selected)
        safety = self.create_backup("antes-restauracao")
        source = self._connect_read_only(selected)
        destination = sqlite3.connect(self.database_path, timeout=5)
        try:
            destination.execute("PRAGMA busy_timeout = 5000")
            source.backup(destination)
            destination.commit()
        finally:
            destination.close()
            source.close()
        self.validate(self.database_path)
        return safety

    @staticmethod
    def validate(path: str | Path) -> None:
        connection = BackupManager._connect_read_only(Path(path))
        try:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
            if integrity is None or integrity[0] != "ok":
                raise ValueError("O arquivo não passou na verificação de integridade")
            foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
            if foreign_keys:
                raise ValueError("O arquivo possui vínculos inválidos")
        finally:
            connection.close()

    @staticmethod
    def _connect_read_only(path: Path) -> sqlite3.Connection:
        return sqlite3.connect(
            f"file:{path.resolve().as_posix()}?mode=ro", uri=True, timeout=5
        )

    @staticmethod
    def _normalize_kind(kind: str) -> str:
        normalized = re.sub(r"[^a-z0-9-]+", "-", str(kind).strip().lower())
        allowed = re.fullmatch(
            r"automatico|manual|antes-migracao-v\d+|antes-restauracao", normalized
        )
        if allowed is None:
            raise ValueError("Tipo de backup inválido")
        return normalized

    def _backup_info(self, path: Path) -> BackupInfo:
        match = BACKUP_NAME.match(path.name)
        if match is None:
            raise ValueError("Nome de backup inválido")
        stamp = match.group("stamp")
        date_format = "%Y%m%d_%H%M%S" if "_" in stamp else "%Y%m%d"
        return BackupInfo(
            path=path,
            kind=match.group("kind"),
            created_at=datetime.strptime(stamp, date_format),
            size_bytes=path.stat().st_size,
        )

    def _prune_automatic_backups(self) -> None:
        automatic = [
            item for item in self.list_backups() if item.kind == "automatico"
        ]
        for item in automatic[self.automatic_retention :]:
            item.path.unlink(missing_ok=True)
