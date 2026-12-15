"""Camada SQLite com migrações, histórico e operações transacionais."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from plataforma_admin.legado.faturas.app_paths import AppPaths, build_paths
from plataforma_admin.legado.faturas.validators import normalize_cnpj, standardize_company_data


SCHEMA_VERSION = 3

COMPANY_COLUMNS = (
    "sacado", "endereco", "cidade_estado", "cep", "telefone", "cnpj", "ie",
    "codigo_erp", "periodo_dia_inicio", "periodo_dia_fim", "vencimento_dia",
)


def _company_values(data: dict) -> tuple:
    text_columns = set(COMPANY_COLUMNS[:8])
    return tuple(data.get(key, "") if key in text_columns else data.get(key) for key in COMPANY_COLUMNS)


def _standardize_existing_companies(conn: sqlite3.Connection) -> None:
    """Padroniza formato sem inventar ou corrigir o conteúdo cadastral."""
    for row in conn.execute("SELECT * FROM empresas ORDER BY id").fetchall():
        original = dict(row)
        try:
            standardized = standardize_company_data(original)
        except ValueError:
            # Um dado legado fora do formato aceito não pode impedir a migração.
            # Ele permanece intacto para revisão manual na tela dedicada.
            continue
        conn.execute(
            """
            UPDATE empresas SET sacado=?,endereco=?,cidade_estado=?,cep=?,telefone=?,cnpj=?,ie=?,codigo_erp=?
            WHERE id=?
            """,
            tuple(standardized[key] for key in COMPANY_COLUMNS[:8]) + (row["id"],),
        )


def _database_path(db_path: str | Path | None = None) -> Path:
    return Path(db_path) if db_path else build_paths().database


@contextmanager
def connection(db_path: str | Path | None = None):
    path = _database_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database(db_path: str | Path | None = None) -> None:
    with connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS empresas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sacado TEXT NOT NULL,
                endereco TEXT,
                cidade_estado TEXT,
                cep TEXT,
                telefone TEXT,
                cnpj TEXT,
                ie TEXT,
                codigo_erp TEXT,
                periodo_dia_inicio INTEGER,
                periodo_dia_fim INTEGER,
                vencimento_dia INTEGER
            );

            CREATE TABLE IF NOT EXISTS schema_info (
                chave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS faturas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa_id INTEGER REFERENCES empresas(id) ON DELETE SET NULL,
                sacado_snapshot TEXT NOT NULL,
                endereco_snapshot TEXT,
                cidade_estado_snapshot TEXT,
                cep_snapshot TEXT,
                telefone_snapshot TEXT,
                cnpj_snapshot TEXT,
                ie_snapshot TEXT,
                numero TEXT,
                valor_centavos INTEGER,
                data_emissao TEXT,
                data_vencimento TEXT,
                periodo_inicio TEXT,
                periodo_fim TEXT,
                caminho_arquivo TEXT NOT NULL UNIQUE,
                sha256 TEXT,
                status TEXT NOT NULL DEFAULT 'gerada',
                criado_em TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_empresas_sacado ON empresas(sacado COLLATE NOCASE);
            CREATE INDEX IF NOT EXISTS idx_faturas_criado_em ON faturas(criado_em DESC);
            CREATE INDEX IF NOT EXISTS idx_faturas_empresa ON faturas(empresa_id);
            """
        )
        existing_columns = {row["name"] for row in conn.execute("PRAGMA table_info(empresas)")}
        for column, definition in (
            ("codigo_erp", "TEXT"),
            ("periodo_dia_inicio", "INTEGER"),
            ("periodo_dia_fim", "INTEGER"),
            ("vencimento_dia", "INTEGER"),
        ):
            if column not in existing_columns:
                conn.execute(f"ALTER TABLE empresas ADD COLUMN {column} {definition}")
        _standardize_existing_companies(conn)
        duplicate = conn.execute(
            """
            SELECT 1 FROM empresas
            WHERE trim(coalesce(cnpj, '')) <> ''
            GROUP BY replace(replace(replace(replace(cnpj, '.', ''), '/', ''), '-', ''), ' ', '')
            HAVING count(*) > 1 LIMIT 1
            """
        ).fetchone()
        if duplicate is None:
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_empresas_cnpj_normalizado
                ON empresas(replace(replace(replace(replace(cnpj, '.', ''), '/', ''), '-', ''), ' ', ''))
                WHERE trim(coalesce(cnpj, '')) <> ''
                """
            )
        duplicate_code = conn.execute(
            """
            SELECT 1 FROM empresas WHERE trim(coalesce(codigo_erp, '')) <> ''
            GROUP BY upper(trim(codigo_erp)) HAVING count(*) > 1 LIMIT 1
            """
        ).fetchone()
        if duplicate_code is None:
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_empresas_codigo_erp
                ON empresas(upper(trim(codigo_erp)))
                WHERE trim(coalesce(codigo_erp, '')) <> ''
                """
            )
        conn.execute(
            "INSERT OR REPLACE INTO schema_info(chave, valor) VALUES('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def create_daily_backup(paths: AppPaths) -> Path | None:
    if not paths.database.exists():
        return None
    destination = paths.backup_dir / f"convenios_{date.today():%Y-%m-%d}.sqlite3"
    if destination.exists():
        return destination
    temporary = destination.with_suffix(".migrando")
    paths.backup_dir.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(paths.database)
    target = sqlite3.connect(temporary)
    try:
        source.backup(target)
        result = target.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise sqlite3.DatabaseError(f"Backup inválido: {result}")
    finally:
        target.close()
        source.close()
    temporary.replace(destination)
    backups = sorted(paths.backup_dir.glob("convenios_*.sqlite3"), reverse=True)
    for old_backup in backups[30:]:
        old_backup.unlink(missing_ok=True)
    return destination


def integrity_check(db_path: str | Path | None = None) -> str:
    with connection(db_path) as conn:
        return str(conn.execute("PRAGMA integrity_check").fetchone()[0])


def insert_company(data: dict, db_path: str | Path | None = None) -> int:
    with connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO empresas(sacado,endereco,cidade_estado,cep,telefone,cnpj,ie,codigo_erp,
                                 periodo_dia_inicio,periodo_dia_fim,vencimento_dia)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            _company_values(data),
        )
        return int(cursor.lastrowid)


def update_company(company_id: int, data: dict, db_path: str | Path | None = None) -> None:
    with connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE empresas SET sacado=?,endereco=?,cidade_estado=?,cep=?,telefone=?,cnpj=?,ie=?,
                                codigo_erp=?,periodo_dia_inicio=?,periodo_dia_fim=?,vencimento_dia=?
            WHERE id=?
            """,
            _company_values(data) + (company_id,),
        )
        if cursor.rowcount != 1:
            raise LookupError("Convênio não encontrado.")


def delete_company(company_id: int, db_path: str | Path | None = None) -> None:
    with connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM empresas WHERE id=?", (company_id,))
        if cursor.rowcount != 1:
            raise LookupError("Convênio não encontrado.")


def list_companies(search: str = "", db_path: str | Path | None = None) -> list[sqlite3.Row]:
    with connection(db_path) as conn:
        if search.strip():
            pattern = f"%{search.strip()}%"
            return conn.execute(
                """
                SELECT * FROM empresas
                WHERE sacado LIKE ? COLLATE NOCASE OR cnpj LIKE ? OR cidade_estado LIKE ? COLLATE NOCASE
                ORDER BY sacado COLLATE NOCASE, id
                """,
                (pattern, pattern, pattern),
            ).fetchall()
        return conn.execute("SELECT * FROM empresas ORDER BY sacado COLLATE NOCASE, id").fetchall()


def get_company(company_id: int, db_path: str | Path | None = None) -> sqlite3.Row | None:
    with connection(db_path) as conn:
        return conn.execute("SELECT * FROM empresas WHERE id=?", (company_id,)).fetchone()


def cnpj_in_use(cnpj: str, excluding_id: int | None = None, db_path: str | Path | None = None) -> bool:
    normalized = normalize_cnpj(cnpj)
    if not normalized:
        return False
    sql = """
        SELECT 1 FROM empresas
        WHERE replace(replace(replace(replace(cnpj, '.', ''), '/', ''), '-', ''), ' ', '') = ?
    """
    params: list[object] = [normalized]
    if excluding_id is not None:
        sql += " AND id <> ?"
        params.append(excluding_id)
    with connection(db_path) as conn:
        return conn.execute(sql, params).fetchone() is not None


def erp_code_in_use(code: str, excluding_id: int | None = None, db_path: str | Path | None = None) -> bool:
    normalized = (code or "").strip().upper()
    if not normalized:
        return False
    sql = "SELECT 1 FROM empresas WHERE upper(trim(codigo_erp)) = ?"
    params: list[object] = [normalized]
    if excluding_id is not None:
        sql += " AND id <> ?"
        params.append(excluding_id)
    with connection(db_path) as conn:
        return conn.execute(sql, params).fetchone() is not None


def record_invoice(
    company: dict,
    number: str,
    value: Decimal,
    issue_date: date,
    due_date: date,
    period_start: date,
    period_end: date,
    path: Path,
    sha256: str,
    db_path: str | Path | None = None,
) -> int:
    with connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO faturas(
                empresa_id,sacado_snapshot,endereco_snapshot,cidade_estado_snapshot,cep_snapshot,
                telefone_snapshot,cnpj_snapshot,ie_snapshot,numero,valor_centavos,data_emissao,
                data_vencimento,periodo_inicio,periodo_fim,caminho_arquivo,sha256,status,criado_em
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                company.get("id"), company.get("sacado", ""), company.get("endereco", ""),
                company.get("cidade_estado", ""), company.get("cep", ""), company.get("telefone", ""),
                company.get("cnpj", ""), company.get("ie", ""), number, int(value * 100),
                issue_date.isoformat(), due_date.isoformat(), period_start.isoformat(), period_end.isoformat(),
                str(path), sha256, "gerada", datetime.now().astimezone().isoformat(timespec="seconds"),
            ),
        )
        return int(cursor.lastrowid)


def import_legacy_documents(output_dir: Path, db_path: str | Path | None = None) -> int:
    imported = 0
    with connection(db_path) as conn:
        # Busca documentos na raiz e nas subpastas, incluindo as de emissões antigas.
        for path in sorted(output_dir.rglob("*.docx")):
            if path.name.startswith(".") or path.name.endswith(".tmp.docx"):
                continue
            resolved = str(path.resolve())
            exists = conn.execute("SELECT 1 FROM faturas WHERE caminho_arquivo=?", (resolved,)).fetchone()
            if exists:
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            payload = path.stem.removeprefix("Fatura_")
            display = re.sub(r"_\d{4}-\d{2}-\d{2}$", "", payload).replace("_", " ")
            created = datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")
            conn.execute(
                """
                INSERT INTO faturas(sacado_snapshot,caminho_arquivo,sha256,status,criado_em)
                VALUES(?,?,?,?,?)
                """,
                (display, resolved, digest, "legado", created),
            )
            imported += 1
    return imported


def list_invoices(search: str = "", db_path: str | Path | None = None) -> list[sqlite3.Row]:
    with connection(db_path) as conn:
        if search.strip():
            pattern = f"%{search.strip()}%"
            return conn.execute(
                """
                SELECT * FROM faturas
                WHERE sacado_snapshot LIKE ? COLLATE NOCASE OR numero LIKE ? COLLATE NOCASE
                ORDER BY criado_em DESC, id DESC
                """,
                (pattern, pattern),
            ).fetchall()
        return conn.execute("SELECT * FROM faturas ORDER BY criado_em DESC, id DESC").fetchall()
