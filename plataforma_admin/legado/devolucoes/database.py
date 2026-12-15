from __future__ import annotations

import hashlib
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterator, Mapping, Sequence

from .constants import (
    NEXT_STATUS,
    STATUS_AGUARDANDO_COLETA,
    STATUS_AGUARDANDO_CREDITO,
    STATUS_FINALIZADA,
    STATUS_ORDER,
)
from .validators import cnpj_digits, is_valid_cnpj


SCHEMA_VERSION = 8

VALIDITY_REASON_WITH_DATE = re.compile(
    r"^VALIDADE\s*(?:[-–—:]\s*)?\d{1,2}\s*[/.-]\s*\d{2,4}$"
)


@dataclass(frozen=True)
class ReturnItemInput:
    description: str
    quantity: str
    amount_cents: int | None = None
    amount_original: str = ""
    unit: str = ""


@dataclass(frozen=True)
class ReturnInput:
    product_description: str
    quantity: str
    amount_cents: int | None
    amount_original: str
    reason: str
    supplier: str
    protocol: str = ""
    origin_invoice: str = ""
    return_invoice: str = ""
    registered_on: str = ""
    notes: str = ""
    supplier_id: int | None = None
    reason_id: int | None = None
    items: tuple[ReturnItemInput, ...] = ()
    nfe_access_key: str = ""


@dataclass(frozen=True)
class ReturnFilters:
    registered_from: str = ""
    registered_to: str = ""
    supplier_id: int | None = None
    reason_id: int | None = None
    credit_method_id: int | None = None
    minimum_amount_cents: int | None = None
    maximum_amount_cents: int | None = None
    incomplete_only: bool = False

    def active_count(self) -> int:
        return sum(
            (
                bool(self.registered_from),
                bool(self.registered_to),
                self.supplier_id is not None,
                self.reason_id is not None,
                self.credit_method_id is not None,
                self.minimum_amount_cents is not None,
                self.maximum_amount_cents is not None,
                self.incomplete_only,
            )
        )


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode = WAL;

                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS suppliers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    legal_name TEXT NOT NULL COLLATE NOCASE,
                    cnpj TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_suppliers_legal_name
                    ON suppliers(legal_name COLLATE NOCASE);

                CREATE TABLE IF NOT EXISTS return_reasons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS credit_methods (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    name_key TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS returns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    registered_on TEXT NOT NULL,
                    product_description TEXT NOT NULL,
                    quantity TEXT NOT NULL,
                    amount_cents INTEGER,
                    amount_original TEXT NOT NULL DEFAULT '',
                    reason TEXT NOT NULL,
                    supplier TEXT NOT NULL,
                    supplier_id INTEGER REFERENCES suppliers(id),
                    reason_id INTEGER REFERENCES return_reasons(id),
                    protocol TEXT NOT NULL DEFAULT '',
                    origin_invoice TEXT NOT NULL DEFAULT '',
                    return_invoice TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL CHECK (status IN (
                        'AGUARDANDO_COLETA',
                        'AGUARDANDO_CREDITO',
                        'FINALIZADA'
                    )),
                    notes TEXT NOT NULL DEFAULT '',
                    collected_on TEXT,
                    credit_received_on TEXT,
                    credit_reference TEXT NOT NULL DEFAULT '',
                    credit_method_id INTEGER REFERENCES credit_methods(id),
                    nfe_access_key TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'APLICATIVO',
                    source_sheet TEXT,
                    source_row INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(source, source_sheet, source_row)
                );

                CREATE INDEX IF NOT EXISTS idx_returns_status
                    ON returns(status);
                CREATE INDEX IF NOT EXISTS idx_returns_supplier
                    ON returns(supplier COLLATE NOCASE);
                CREATE INDEX IF NOT EXISTS idx_returns_registered_on
                    ON returns(registered_on DESC);

                CREATE TABLE IF NOT EXISTS return_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    return_id INTEGER NOT NULL,
                    position INTEGER NOT NULL,
                    description TEXT NOT NULL,
                    quantity TEXT NOT NULL,
                    unit TEXT NOT NULL DEFAULT '',
                    amount_cents INTEGER,
                    amount_original TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(return_id) REFERENCES returns(id) ON DELETE CASCADE,
                    UNIQUE(return_id, position)
                );

                CREATE INDEX IF NOT EXISTS idx_return_items_return
                    ON return_items(return_id, position);
                CREATE INDEX IF NOT EXISTS idx_return_items_description
                    ON return_items(description COLLATE NOCASE);

                CREATE TABLE IF NOT EXISTS status_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    return_id INTEGER NOT NULL,
                    previous_status TEXT,
                    new_status TEXT NOT NULL,
                    event_at TEXT NOT NULL,
                    event_date TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY(return_id) REFERENCES returns(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_status_history_return
                    ON status_history(return_id, event_at DESC);

                CREATE TABLE IF NOT EXISTS credit_receipts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    return_id INTEGER NOT NULL,
                    received_on TEXT NOT NULL,
                    credit_method_id INTEGER REFERENCES credit_methods(id),
                    method_snapshot TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
                    reference TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    reversed_at TEXT,
                    reversal_reason TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY(return_id) REFERENCES returns(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_credit_receipts_return
                    ON credit_receipts(return_id, received_on, id);
                CREATE INDEX IF NOT EXISTS idx_credit_receipts_method
                    ON credit_receipts(credit_method_id);
                """
            )
            columns = {
                str(row["name"])
                for row in connection.execute("PRAGMA table_info(returns)").fetchall()
            }
            if "supplier_id" not in columns:
                connection.execute(
                    "ALTER TABLE returns ADD COLUMN supplier_id INTEGER REFERENCES suppliers(id)"
                )
            if "reason_id" not in columns:
                connection.execute(
                    "ALTER TABLE returns ADD COLUMN reason_id INTEGER REFERENCES return_reasons(id)"
                )
            if "credit_method_id" not in columns:
                connection.execute(
                    "ALTER TABLE returns ADD COLUMN credit_method_id INTEGER REFERENCES credit_methods(id)"
                )
            if "nfe_access_key" not in columns:
                connection.execute(
                    "ALTER TABLE returns ADD COLUMN nfe_access_key TEXT NOT NULL DEFAULT ''"
                )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_returns_supplier_id ON returns(supplier_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_returns_reason_id ON returns(reason_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_returns_credit_method_id "
                "ON returns(credit_method_id)"
            )
            self._normalize_return_reason_registry(connection)
            now = datetime.now().isoformat(timespec="seconds")
            previous_schema_row = connection.execute(
                "SELECT value FROM schema_meta WHERE key = 'version'"
            ).fetchone()
            previous_schema = (
                int(previous_schema_row["value"])
                if previous_schema_row is not None
                else None
            )
            if previous_schema is None or previous_schema < 5:
                for name in ("Bonificação", "Crédito no boleto"):
                    connection.execute(
                        "INSERT OR IGNORE INTO credit_methods(name, name_key, created_at) VALUES (?, ?, ?)",
                        (name, self._registry_name_key(name), now),
                    )
            self._link_registered_credit_methods(connection)
            self._backfill_nfe_access_keys(connection)
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_returns_nfe_access_key
                    ON returns(nfe_access_key) WHERE nfe_access_key != ''
                """
            )
            self._migrate_finalized_credit_receipts(connection, now)
            connection.execute(
                """
                INSERT INTO return_items (
                    return_id, position, description, quantity, unit,
                    amount_cents, amount_original, created_at, updated_at
                )
                SELECT r.id, 0, r.product_description, r.quantity, '',
                       r.amount_cents, r.amount_original, ?, ?
                  FROM returns r
                 WHERE NOT EXISTS (
                       SELECT 1 FROM return_items ri WHERE ri.return_id = r.id
                 )
                """,
                (now, now),
            )
            connection.execute(
                "INSERT INTO schema_meta(key, value) VALUES('version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(SCHEMA_VERSION),),
            )

    def count_returns(self) -> int:
        with self.connect() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM returns").fetchone()[0])

    def _migrate_finalized_credit_receipts(
        self, connection: sqlite3.Connection, created_at: str
    ) -> None:
        connection.execute(
            """
            INSERT INTO credit_receipts (
                return_id, received_on, credit_method_id, method_snapshot,
                amount_cents, reference, notes, created_at
            )
            SELECT r.id,
                   COALESCE(NULLIF(r.credit_received_on, ''), r.registered_on),
                   r.credit_method_id,
                   COALESCE(NULLIF(r.credit_reference, ''), 'Referência legada'),
                   r.amount_cents,
                   '',
                   'Recebimento integral migrado do histórico anterior',
                   ?
              FROM returns r
             WHERE r.status = ?
               AND r.amount_cents > 0
               AND NOT EXISTS (
                   SELECT 1 FROM credit_receipts cr WHERE cr.return_id = r.id
               )
            """,
            (created_at, STATUS_FINALIZADA),
        )

    def _backfill_nfe_access_keys(self, connection: sqlite3.Connection) -> None:
        used = {
            str(row["nfe_access_key"])
            for row in connection.execute(
                "SELECT nfe_access_key FROM returns WHERE nfe_access_key != ''"
            ).fetchall()
        }
        rows = connection.execute(
            """
            SELECT id, notes
              FROM returns
             WHERE nfe_access_key = ''
               AND notes LIKE '%Chave da NF-e importada:%'
             ORDER BY id
            """
        ).fetchall()
        for row in rows:
            match = re.search(
                r"Chave da NF-e importada:\s*(\d{44})", str(row["notes"])
            )
            if match is None or match.group(1) in used:
                continue
            access_key = match.group(1)
            connection.execute(
                "UPDATE returns SET nfe_access_key = ? WHERE id = ?",
                (access_key, int(row["id"])),
            )
            used.add(access_key)

    def get_return_by_access_key(self, access_key: str) -> sqlite3.Row | None:
        normalized = re.sub(r"\D", "", str(access_key))
        if len(normalized) != 44:
            return None
        with self.connect() as connection:
            return connection.execute(
                "SELECT * FROM returns WHERE nfe_access_key = ?", (normalized,)
            ).fetchone()

    def delete_supplier(self, supplier_id: int) -> None:
        self._delete_registry("supplier", supplier_id)

    def delete_return_reason(self, reason_id: int) -> None:
        self._delete_registry("reason", reason_id)

    def delete_credit_method(self, method_id: int) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            record = connection.execute(
                "SELECT id, name, name_key FROM credit_methods WHERE id = ?",
                (method_id,),
            ).fetchone()
            if record is None:
                raise LookupError("Forma de recebimento não encontrada")
            linked_rows = connection.execute(
                """
                SELECT r.id, r.status, r.credit_reference,
                       EXISTS(
                           SELECT 1 FROM credit_receipts cr
                            WHERE cr.return_id = r.id AND cr.credit_method_id = ?
                       ) AS receipt_linked,
                       EXISTS(
                           SELECT 1 FROM credit_receipts cr
                            WHERE cr.return_id = r.id
                       ) AS has_receipts
                  FROM returns r
                 WHERE EXISTS(
                           SELECT 1 FROM credit_receipts cr
                            WHERE cr.return_id = r.id AND cr.credit_method_id = ?
                       )
                    OR (
                        r.status = ?
                        AND r.credit_reference != ''
                        AND NOT EXISTS (
                            SELECT 1 FROM credit_receipts existing
                             WHERE existing.return_id = r.id
                        )
                    )
                """,
                (method_id, method_id, STATUS_FINALIZADA),
            ).fetchall()
            linked_ids = {
                int(row["id"])
                for row in linked_rows
                if bool(row["receipt_linked"])
                or self._registry_name_key(
                    str(row["credit_reference"])
                )
                == str(record["name_key"])
            }
            count = len(linked_ids)
            if count:
                finalized = sum(
                    1
                    for row in linked_rows
                    if int(row["id"]) in linked_ids
                    and str(row["status"]) == STATUS_FINALIZADA
                )
                if finalized == count:
                    noun = (
                        "devolução finalizada"
                        if count == 1
                        else "devoluções finalizadas"
                    )
                else:
                    noun = (
                        "devolução com recebimento registrado"
                        if count == 1
                        else "devoluções com recebimentos registrados"
                    )
                raise ValueError(
                    f"Esta forma de recebimento está registrada em {count} {noun}. "
                    "A exclusão foi bloqueada para preservar o histórico. "
                    "Nenhuma devolução ou informação histórica foi apagada."
                )
            connection.execute("DELETE FROM credit_methods WHERE id = ?", (method_id,))

    def create_credit_method(self, name: str) -> int:
        normalized_name = re.sub(r"\s+", " ", str(name)).strip()
        if not normalized_name:
            raise ValueError("Informe a forma de recebimento")
        if len(normalized_name) > 80:
            raise ValueError("A forma de recebimento deve ter no máximo 80 caracteres")
        key = self._registry_name_key(normalized_name)
        if not key:
            raise ValueError("Informe um nome para a forma de recebimento")
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with self.connect() as connection:
                cursor = connection.execute(
                    "INSERT INTO credit_methods(name, name_key, created_at) VALUES (?, ?, ?)",
                    (normalized_name, key, now),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("Esta forma de recebimento já está cadastrada") from exc

    def get_credit_method(self, method_id: int) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute(
                "SELECT * FROM credit_methods WHERE id = ?", (method_id,)
            ).fetchone()

    def update_credit_method(self, method_id: int, name: str) -> None:
        normalized_name = re.sub(r"\s+", " ", str(name)).strip()
        if not normalized_name:
            raise ValueError("Informe a forma de recebimento")
        if len(normalized_name) > 80:
            raise ValueError("A forma de recebimento deve ter no máximo 80 caracteres")
        key = self._registry_name_key(normalized_name)
        if not key:
            raise ValueError("Informe um nome para a forma de recebimento")
        try:
            with self.connect() as connection:
                cursor = connection.execute(
                    "UPDATE credit_methods SET name = ?, name_key = ? WHERE id = ?",
                    (normalized_name, key, method_id),
                )
                if cursor.rowcount == 0:
                    raise LookupError("Forma de recebimento não encontrada")
        except sqlite3.IntegrityError as exc:
            raise ValueError("Esta forma de recebimento já está cadastrada") from exc

    def list_credit_methods(self, search: str = "") -> list[sqlite3.Row]:
        parameters: list[object] = []
        where = ""
        if search.strip():
            where = "WHERE cm.name LIKE ? COLLATE NOCASE"
            parameters.append(f"%{search.strip()}%")
        with self.connect() as connection:
            return list(
                connection.execute(
                    f"""
                    SELECT cm.*,
                           COUNT(DISTINCT cr.return_id) AS usage_returns,
                           COUNT(DISTINCT CASE WHEN r.status = ? THEN r.id END)
                               AS finalized_returns,
                           COUNT(DISTINCT cr.return_id) AS total_returns,
                           0 AS pending_returns,
                           COALESCE(SUM(cr.amount_cents), 0) AS total_amount_cents,
                           MAX(cr.received_on) AS last_used_on
                      FROM credit_methods cm
                      LEFT JOIN credit_receipts cr
                        ON cr.credit_method_id = cm.id AND cr.reversed_at IS NULL
                      LEFT JOIN returns r ON r.id = cr.return_id
                      {where}
                     GROUP BY cm.id
                     ORDER BY cm.name COLLATE NOCASE, cm.id
                    """,
                    [STATUS_FINALIZADA, *parameters],
                ).fetchall()
            )

    def _link_registered_credit_methods(
        self, connection: sqlite3.Connection
    ) -> None:
        methods_by_key = {
            str(row["name_key"]): int(row["id"])
            for row in connection.execute(
                "SELECT id, name_key FROM credit_methods"
            ).fetchall()
        }
        rows = connection.execute(
            """
            SELECT id, credit_reference
              FROM returns
             WHERE status = ?
               AND credit_method_id IS NULL
               AND credit_reference != ''
            """,
            (STATUS_FINALIZADA,),
        ).fetchall()
        for row in rows:
            method_id = methods_by_key.get(
                self._registry_name_key(str(row["credit_reference"]))
            )
            if method_id is not None:
                connection.execute(
                    "UPDATE returns SET credit_method_id = ? WHERE id = ?",
                    (method_id, int(row["id"])),
                )

    def _delete_registry(self, kind: str, record_id: int) -> None:
        table, relation, label = {
            "supplier": ("suppliers", "supplier_id", "fornecedor"),
            "reason": ("return_reasons", "reason_id", "motivo"),
        }[kind]
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            record = connection.execute(
                f"SELECT id FROM {table} WHERE id = ?", (record_id,)
            ).fetchone()
            if record is None:
                raise LookupError(f"Cadastro de {label} não encontrado")
            count = connection.execute(
                f"SELECT COUNT(*) FROM returns WHERE {relation} = ?", (record_id,)
            ).fetchone()[0]
            if count:
                noun = "devolução" if count == 1 else "devoluções"
                raise ValueError(
                    f"Este {label} está vinculado a {count} {noun}, incluindo finalizadas. "
                    f"Altere o {label} nas devoluções vinculadas antes de excluir o cadastro. "
                    "Nenhuma devolução foi apagada."
                )
            connection.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))

    def create_supplier(self, legal_name: str, cnpj: str) -> int:
        legal_name = legal_name.strip()
        normalized_cnpj = cnpj_digits(cnpj)
        if not legal_name:
            raise ValueError("Informe a razão social")
        if not is_valid_cnpj(normalized_cnpj):
            raise ValueError("Informe um CNPJ válido")
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with self.connect() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO suppliers(legal_name, cnpj, created_at, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (legal_name, normalized_cnpj, now, now),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("Este CNPJ já está cadastrado") from exc

    @staticmethod
    def _registry_name_key(value: str, *, supplier: bool = False) -> str:
        plain = unicodedata.normalize("NFKD", value).encode(
            "ascii", "ignore"
        ).decode()
        words = re.findall(r"[A-Z0-9]+", plain.upper())
        if supplier:
            while words and words[-1] in {"LTDA", "ME", "EPP", "SA"}:
                words.pop()
        return "".join(words)

    @staticmethod
    def _normalize_return_reason_name(value: str) -> str:
        name = re.sub(r"\s+", " ", str(value)).strip().upper()
        if VALIDITY_REASON_WITH_DATE.fullmatch(name):
            return "VALIDADE"
        return name

    def _normalize_return_reason_registry(
        self, connection: sqlite3.Connection
    ) -> None:
        rows = connection.execute(
            "SELECT id, name FROM return_reasons ORDER BY id"
        ).fetchall()
        grouped: dict[str, list[sqlite3.Row]] = {}
        for row in rows:
            canonical_name = self._normalize_return_reason_name(row["name"])
            if canonical_name:
                grouped.setdefault(canonical_name, []).append(row)

        now = datetime.now().isoformat(timespec="seconds")
        canonical_ids: dict[str, int] = {}
        for canonical_name, matching_rows in grouped.items():
            exact_rows = [
                row for row in matching_rows if str(row["name"]) == canonical_name
            ]
            target = exact_rows[0] if exact_rows else matching_rows[0]
            target_id = int(target["id"])
            canonical_ids[canonical_name] = target_id

            for duplicate in matching_rows:
                duplicate_id = int(duplicate["id"])
                if duplicate_id == target_id:
                    continue
                connection.execute(
                    "UPDATE returns SET reason_id = ?, reason = ? WHERE reason_id = ?",
                    (target_id, canonical_name, duplicate_id),
                )
                connection.execute(
                    "DELETE FROM return_reasons WHERE id = ?", (duplicate_id,)
                )

            if str(target["name"]) != canonical_name:
                connection.execute(
                    "UPDATE return_reasons SET name = ?, updated_at = ? WHERE id = ?",
                    (canonical_name, now, target_id),
                )
            connection.execute(
                "UPDATE returns SET reason = ? WHERE reason_id = ?",
                (canonical_name, target_id),
            )

        validity_id = canonical_ids.get("VALIDADE")
        unlinked = connection.execute(
            "SELECT id, reason FROM returns WHERE reason_id IS NULL"
        ).fetchall()
        for row in unlinked:
            canonical_name = self._normalize_return_reason_name(row["reason"])
            reason_id = validity_id if canonical_name == "VALIDADE" else None
            connection.execute(
                "UPDATE returns SET reason = ?, reason_id = ? WHERE id = ?",
                (canonical_name, reason_id, int(row["id"])),
            )

    def get_or_create_legacy_supplier(self, legal_name: str) -> int:
        legal_name = re.sub(r"\s+", " ", legal_name).strip()
        if not legal_name:
            legal_name = "NÃO INFORMADO"
        name_key = self._registry_name_key(legal_name, supplier=True)
        now = datetime.now().isoformat(timespec="seconds")
        pending_cnpj = (
            "PENDENTE:"
            + hashlib.sha256(name_key.encode("utf-8")).hexdigest()[:24].upper()
        )
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT id, legal_name FROM suppliers ORDER BY id"
            ).fetchall()
            for row in rows:
                if self._registry_name_key(
                    str(row["legal_name"]), supplier=True
                ) == name_key:
                    return int(row["id"])
            cursor = connection.execute(
                """
                INSERT INTO suppliers(legal_name, cnpj, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (legal_name, pending_cnpj, now, now),
            )
            return int(cursor.lastrowid)

    def update_supplier(self, supplier_id: int, legal_name: str, cnpj: str) -> None:
        legal_name = legal_name.strip()
        normalized_cnpj = cnpj_digits(cnpj)
        if not legal_name:
            raise ValueError("Informe a razão social")
        if not is_valid_cnpj(normalized_cnpj):
            raise ValueError("Informe um CNPJ válido")
        try:
            with self.connect() as connection:
                cursor = connection.execute(
                    """
                    UPDATE suppliers
                       SET legal_name = ?, cnpj = ?, updated_at = ?
                     WHERE id = ?
                    """,
                    (
                        legal_name,
                        normalized_cnpj,
                        datetime.now().isoformat(timespec="seconds"),
                        supplier_id,
                    ),
                )
                if cursor.rowcount == 0:
                    raise LookupError(f"Fornecedor {supplier_id} não encontrado")
        except sqlite3.IntegrityError as exc:
            raise ValueError("Este CNPJ já está cadastrado") from exc

    def get_supplier(self, supplier_id: int) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute(
                "SELECT * FROM suppliers WHERE id = ?", (supplier_id,)
            ).fetchone()

    def get_supplier_by_cnpj(self, cnpj: str) -> sqlite3.Row | None:
        normalized_cnpj = cnpj_digits(cnpj)
        if not normalized_cnpj:
            return None
        with self.connect() as connection:
            return connection.execute(
                "SELECT * FROM suppliers WHERE cnpj = ?", (normalized_cnpj,)
            ).fetchone()

    def list_suppliers(self, search: str = "") -> list[sqlite3.Row]:
        parameters: list[object] = []
        where = ""
        if search.strip():
            term = f"%{search.strip()}%"
            where = "WHERE s.legal_name LIKE ? COLLATE NOCASE OR s.cnpj LIKE ?"
            parameters.extend((term, f"%{cnpj_digits(search)}%"))
        with self.connect() as connection:
            return list(
                connection.execute(
                    f"""
                    SELECT s.*,
                           COUNT(r.id) AS total_returns,
                           COALESCE(SUM(CASE WHEN r.status != ? THEN 1 ELSE 0 END), 0)
                               AS pending_returns,
                           COALESCE(SUM(r.amount_cents), 0) AS total_amount_cents
                      FROM suppliers s
                      LEFT JOIN returns r ON r.supplier_id = s.id
                      {where}
                     GROUP BY s.id
                     ORDER BY s.legal_name COLLATE NOCASE
                    """,
                    [STATUS_FINALIZADA, *parameters],
                ).fetchall()
            )

    def create_return_reason(self, name: str) -> int:
        name = self._normalize_return_reason_name(name)
        if not name:
            raise ValueError("Informe o motivo da devolução")
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with self.connect() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO return_reasons(name, created_at, updated_at)
                    VALUES (?, ?, ?)
                    """,
                    (name, now, now),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("Este motivo já está cadastrado") from exc

    def get_or_create_return_reason(self, name: str) -> int:
        name = self._normalize_return_reason_name(name) or "NÃO INFORMADO"
        name_key = self._registry_name_key(name)
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT id, name FROM return_reasons ORDER BY id"
            ).fetchall()
            for row in rows:
                if self._registry_name_key(str(row["name"])) == name_key:
                    return int(row["id"])
            now = datetime.now().isoformat(timespec="seconds")
            cursor = connection.execute(
                """
                INSERT INTO return_reasons(name, created_at, updated_at)
                VALUES (?, ?, ?)
                """,
                (name, now, now),
            )
            return int(cursor.lastrowid)

    def update_return_reason(self, reason_id: int, name: str) -> None:
        name = self._normalize_return_reason_name(name)
        if not name:
            raise ValueError("Informe o motivo da devolução")
        try:
            with self.connect() as connection:
                cursor = connection.execute(
                    """
                    UPDATE return_reasons
                       SET name = ?, updated_at = ?
                     WHERE id = ?
                    """,
                    (name, datetime.now().isoformat(timespec="seconds"), reason_id),
                )
                if cursor.rowcount == 0:
                    raise LookupError(f"Motivo {reason_id} não encontrado")
        except sqlite3.IntegrityError as exc:
            raise ValueError("Este motivo já está cadastrado") from exc

    def get_return_reason(self, reason_id: int) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute(
                "SELECT * FROM return_reasons WHERE id = ?", (reason_id,)
            ).fetchone()

    def list_return_reasons(self, search: str = "") -> list[sqlite3.Row]:
        parameters: list[object] = []
        where = ""
        if search.strip():
            where = "WHERE rr.name LIKE ? COLLATE NOCASE"
            parameters.append(f"%{search.strip()}%")
        with self.connect() as connection:
            return list(
                connection.execute(
                    f"""
                    SELECT rr.*,
                           COUNT(r.id) AS total_returns,
                           COALESCE(SUM(CASE WHEN r.status != ? THEN 1 ELSE 0 END), 0)
                               AS pending_returns,
                           COALESCE(SUM(r.amount_cents), 0) AS total_amount_cents
                      FROM return_reasons rr
                      LEFT JOIN returns r ON r.reason_id = rr.id
                      {where}
                     GROUP BY rr.id
                     ORDER BY rr.name COLLATE NOCASE
                    """,
                    [STATUS_FINALIZADA, *parameters],
                ).fetchall()
            )

    def create_return(
        self,
        data: ReturnInput,
        *,
        status: str = STATUS_AGUARDANDO_COLETA,
        collected_on: str | None = None,
        credit_received_on: str | None = None,
        credit_reference: str = "",
        source: str = "APLICATIVO",
        source_sheet: str | None = None,
        source_row: int | None = None,
    ) -> int:
        self._validate_input(data, status, require_registry=source != "PLANILHA")
        items = self._normalized_items(data)
        product_description, quantity = self._legacy_item_summaries(items)
        now = datetime.now().isoformat(timespec="seconds")
        registered_on = data.registered_on or date.today().isoformat()
        with self.connect() as connection:
            supplier_name = data.supplier.strip()
            reason_name = data.reason.strip()
            if source != "PLANILHA":
                supplier_row = connection.execute(
                    "SELECT legal_name FROM suppliers WHERE id = ?", (data.supplier_id,)
                ).fetchone()
                reason_row = connection.execute(
                    "SELECT name FROM return_reasons WHERE id = ?", (data.reason_id,)
                ).fetchone()
                if supplier_row is None:
                    raise ValueError("Selecione um fornecedor cadastrado")
                if reason_row is None:
                    raise ValueError("Selecione um motivo cadastrado")
                supplier_name = str(supplier_row["legal_name"])
                reason_name = str(reason_row["name"])
            credit_method_id = None
            normalized_credit_reference = credit_reference.strip()
            nfe_access_key = re.sub(r"\D", "", data.nfe_access_key)
            if data.nfe_access_key and len(nfe_access_key) != 44:
                raise ValueError("A chave da NF-e deve conter 44 dígitos")
            if nfe_access_key:
                duplicate = connection.execute(
                    "SELECT id FROM returns WHERE nfe_access_key = ?",
                    (nfe_access_key,),
                ).fetchone()
                if duplicate is not None:
                    raise ValueError(
                        f"Esta NF-e já está cadastrada na devolução #{duplicate['id']}"
                    )
            if status == STATUS_FINALIZADA and normalized_credit_reference:
                for method in connection.execute(
                    "SELECT id, name_key FROM credit_methods"
                ).fetchall():
                    if str(method["name_key"]) == self._registry_name_key(
                        normalized_credit_reference
                    ):
                        credit_method_id = int(method["id"])
                        break
            cursor = connection.execute(
                """
                INSERT INTO returns (
                    registered_on, product_description, quantity,
                    amount_cents, amount_original, reason, supplier,
                    supplier_id, reason_id,
                    protocol, origin_invoice, return_invoice, status, notes,
                    collected_on, credit_received_on, credit_reference,
                    credit_method_id, nfe_access_key,
                    source, source_sheet, source_row, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    registered_on,
                    product_description,
                    quantity,
                    data.amount_cents,
                    data.amount_original.strip(),
                    reason_name,
                    supplier_name,
                    data.supplier_id,
                    data.reason_id,
                    data.protocol.strip(),
                    data.origin_invoice.strip(),
                    data.return_invoice.strip(),
                    status,
                    data.notes.strip(),
                    collected_on,
                    credit_received_on,
                    normalized_credit_reference,
                    credit_method_id,
                    nfe_access_key,
                    source,
                    source_sheet,
                    source_row,
                    now,
                    now,
                ),
            )
            return_id = int(cursor.lastrowid)
            self._insert_return_items(connection, return_id, items, now)
            if (
                status == STATUS_FINALIZADA
                and data.amount_cents is not None
                and data.amount_cents > 0
            ):
                connection.execute(
                    """
                    INSERT INTO credit_receipts (
                        return_id, received_on, credit_method_id, method_snapshot,
                        amount_cents, reference, notes, created_at
                    ) VALUES (?, ?, ?, ?, ?, '', ?, ?)
                    """,
                    (
                        return_id,
                        credit_received_on or registered_on,
                        credit_method_id,
                        normalized_credit_reference or "Referência legada",
                        data.amount_cents,
                        "Recebimento integral registrado na importação",
                        now,
                    ),
                )
            connection.execute(
                """
                INSERT INTO status_history (
                    return_id, previous_status, new_status,
                    event_at, event_date, details
                ) VALUES (?, NULL, ?, ?, ?, ?)
                """,
                (
                    return_id,
                    status,
                    now,
                    registered_on,
                    (
                        "Registro importado da planilha"
                        if source == "PLANILHA"
                        else "Registro importado do XML da NF-e"
                        if source == "XML"
                        else "Cadastro realizado"
                    ),
                ),
            )
            return return_id

    def update_return(self, return_id: int, data: ReturnInput) -> None:
        current = self.get_return(return_id)
        if current is None:
            raise LookupError(f"Devolução {return_id} não encontrada")
        self._validate_input(data, str(current["status"]), require_registry=True)
        items = self._normalized_items(data)
        product_description, quantity = self._legacy_item_summaries(items)
        registered_on = data.registered_on or str(current["registered_on"])
        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as connection:
            supplier_row = connection.execute(
                "SELECT legal_name FROM suppliers WHERE id = ?", (data.supplier_id,)
            ).fetchone()
            reason_row = connection.execute(
                "SELECT name FROM return_reasons WHERE id = ?", (data.reason_id,)
            ).fetchone()
            if supplier_row is None:
                raise ValueError("Selecione um fornecedor cadastrado")
            if reason_row is None:
                raise ValueError("Selecione um motivo cadastrado")
            connection.execute(
                """
                UPDATE returns
                   SET registered_on = ?, product_description = ?, quantity = ?,
                       amount_cents = ?, amount_original = ?, reason = ?, supplier = ?,
                       supplier_id = ?, reason_id = ?,
                       protocol = ?, origin_invoice = ?, return_invoice = ?,
                       notes = ?, nfe_access_key = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    registered_on,
                    product_description,
                    quantity,
                    data.amount_cents,
                    data.amount_original.strip(),
                    str(reason_row["name"]),
                    str(supplier_row["legal_name"]),
                    data.supplier_id,
                    data.reason_id,
                    data.protocol.strip(),
                    data.origin_invoice.strip(),
                    data.return_invoice.strip(),
                    data.notes.strip(),
                    re.sub(r"\D", "", data.nfe_access_key),
                    now,
                    return_id,
                ),
            )
            connection.execute("DELETE FROM return_items WHERE return_id = ?", (return_id,))
            self._insert_return_items(connection, return_id, items, now)

    def delete_return(self, return_id: int) -> None:
        """Delete a return in any stage, including its items and status history.

        Foreign-key cascades run in the same transaction. Shared supplier and
        reason registries remain available for other and future returns.
        """
        with self.connect() as connection:
            cursor = connection.execute("DELETE FROM returns WHERE id = ?", (return_id,))
            if cursor.rowcount == 0:
                raise LookupError(f"Devolução {return_id} não encontrada")

    def credit_balance(self, return_id: int) -> dict[str, int]:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT r.amount_cents AS expected_cents,
                       COALESCE(SUM(CASE WHEN cr.reversed_at IS NULL
                                         THEN cr.amount_cents ELSE 0 END), 0)
                           AS received_cents
                  FROM returns r
                  LEFT JOIN credit_receipts cr ON cr.return_id = r.id
                 WHERE r.id = ?
                 GROUP BY r.id
                """,
                (return_id,),
            ).fetchone()
            if row is None:
                raise LookupError(f"Devolução {return_id} não encontrada")
            expected = int(row["expected_cents"] or 0)
            received = int(row["received_cents"] or 0)
            return {
                "expected_cents": expected,
                "received_cents": received,
                "remaining_cents": max(0, expected - received),
            }

    def list_credit_receipts(
        self, return_id: int, *, include_reversed: bool = True
    ) -> list[sqlite3.Row]:
        where = "return_id = ?"
        if not include_reversed:
            where += " AND reversed_at IS NULL"
        with self.connect() as connection:
            return list(
                connection.execute(
                    f"""
                    SELECT * FROM credit_receipts
                     WHERE {where}
                     ORDER BY received_on DESC, id DESC
                    """,
                    (return_id,),
                ).fetchall()
            )

    def add_credit_receipt(
        self,
        return_id: int,
        *,
        received_on: str,
        credit_method_id: int,
        amount_cents: int,
        reference: str = "",
        notes: str = "",
    ) -> str:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT status, amount_cents FROM returns WHERE id = ?", (return_id,)
            ).fetchone()
            if row is None:
                raise LookupError(f"Devolução {return_id} não encontrada")
            return self._add_credit_receipt_in_connection(
                connection,
                return_id,
                row,
                received_on=received_on,
                credit_method_id=credit_method_id,
                amount_cents=amount_cents,
                reference=reference,
                notes=notes,
            )

    def _add_credit_receipt_in_connection(
        self,
        connection: sqlite3.Connection,
        return_id: int,
        return_row: sqlite3.Row,
        *,
        received_on: str,
        credit_method_id: int | None,
        amount_cents: int | None,
        reference: str,
        notes: str,
    ) -> str:
        if str(return_row["status"]) != STATUS_AGUARDANDO_CREDITO:
            raise ValueError("Recebimentos só podem ser lançados enquanto o crédito estiver pendente")
        method = connection.execute(
            "SELECT id, name FROM credit_methods WHERE id = ?", (credit_method_id,)
        ).fetchone()
        if method is None:
            raise ValueError("Selecione uma forma de recebimento cadastrada")
        expected = int(return_row["amount_cents"] or 0)
        if expected <= 0:
            raise ValueError("A devolução precisa ter um valor válido para receber créditos")
        received = int(
            connection.execute(
                """
                SELECT COALESCE(SUM(amount_cents), 0)
                  FROM credit_receipts
                 WHERE return_id = ? AND reversed_at IS NULL
                """,
                (return_id,),
            ).fetchone()[0]
        )
        remaining = expected - received
        amount = remaining if amount_cents is None else int(amount_cents)
        if amount <= 0:
            raise ValueError("Informe um valor de recebimento maior que zero")
        if amount > remaining:
            raise ValueError(
                f"O recebimento excede o saldo pendente de {self._format_cents(remaining)}"
            )
        try:
            date.fromisoformat(received_on)
        except ValueError as exc:
            raise ValueError("Informe uma data de recebimento válida") from exc
        now = datetime.now().isoformat(timespec="seconds")
        connection.execute(
            """
            INSERT INTO credit_receipts (
                return_id, received_on, credit_method_id, method_snapshot,
                amount_cents, reference, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                return_id,
                received_on,
                int(method["id"]),
                str(method["name"]),
                amount,
                reference.strip(),
                notes.strip(),
                now,
            ),
        )
        total_after = received + amount
        completed = total_after == expected
        active_methods = connection.execute(
            """
            SELECT COUNT(DISTINCT credit_method_id) AS method_count,
                   MIN(credit_method_id) AS method_id,
                   COUNT(DISTINCT method_snapshot) AS snapshot_count,
                   MIN(method_snapshot) AS method_name,
                   MAX(received_on) AS last_received_on
              FROM credit_receipts
             WHERE return_id = ? AND reversed_at IS NULL
            """,
            (return_id,),
        ).fetchone()
        single_method = int(active_methods["method_count"] or 0) == 1
        single_snapshot = int(active_methods["snapshot_count"] or 0) == 1
        credit_reference = (
            str(active_methods["method_name"])
            if single_snapshot
            else "Múltiplas formas"
        )
        stored_method_id = (
            int(active_methods["method_id"]) if single_method else None
        )
        new_status = STATUS_FINALIZADA if completed else STATUS_AGUARDANDO_CREDITO
        connection.execute(
            """
            UPDATE returns
               SET status = ?, credit_received_on = ?, credit_reference = ?,
                   credit_method_id = ?, updated_at = ?
             WHERE id = ?
            """,
            (
                new_status,
                str(active_methods["last_received_on"]) if completed else None,
                credit_reference,
                stored_method_id,
                now,
                return_id,
            ),
        )
        event_label = "integral" if completed else "parcial"
        event_details = [
            f"Recebimento {event_label}: {self._format_cents(amount)}",
            f"Forma de recebimento: {method['name']}",
        ]
        if reference.strip():
            event_details.append(f"Referência: {reference.strip()}")
        if notes.strip():
            event_details.append(notes.strip())
        connection.execute(
            """
            INSERT INTO status_history (
                return_id, previous_status, new_status,
                event_at, event_date, details
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                return_id,
                STATUS_AGUARDANDO_CREDITO,
                new_status,
                now,
                received_on,
                "\n".join(event_details),
            ),
        )
        return new_status

    def reverse_credit_receipt(self, receipt_id: int, reason: str) -> str:
        reason = re.sub(r"\s+", " ", str(reason)).strip()
        if not reason:
            raise ValueError("Informe o motivo do estorno")
        with self.connect() as connection:
            receipt = connection.execute(
                "SELECT * FROM credit_receipts WHERE id = ?", (receipt_id,)
            ).fetchone()
            if receipt is None:
                raise LookupError("Recebimento não encontrado")
            if receipt["reversed_at"] is not None:
                raise ValueError("Este recebimento já foi estornado")
            now = datetime.now().isoformat(timespec="seconds")
            connection.execute(
                """
                UPDATE credit_receipts
                   SET reversed_at = ?, reversal_reason = ?
                 WHERE id = ?
                """,
                (now, reason, receipt_id),
            )
            return_id = int(receipt["return_id"])
            row = connection.execute(
                "SELECT status, amount_cents FROM returns WHERE id = ?", (return_id,)
            ).fetchone()
            previous = str(row["status"])
            active = connection.execute(
                """
                SELECT COALESCE(SUM(amount_cents), 0) AS received_cents,
                       COUNT(DISTINCT credit_method_id) AS method_count,
                       MIN(credit_method_id) AS method_id,
                       COUNT(DISTINCT method_snapshot) AS snapshot_count,
                       MIN(method_snapshot) AS method_name,
                       MAX(received_on) AS last_received_on
                  FROM credit_receipts
                 WHERE return_id = ? AND reversed_at IS NULL
                """,
                (return_id,),
            ).fetchone()
            received = int(active["received_cents"] or 0)
            expected = int(row["amount_cents"] or 0)
            new_status = (
                STATUS_FINALIZADA
                if expected > 0 and received == expected
                else STATUS_AGUARDANDO_CREDITO
            )
            single_method = int(active["method_count"] or 0) == 1
            single_snapshot = int(active["snapshot_count"] or 0) == 1
            credit_reference = (
                str(active["method_name"])
                if received and single_snapshot
                else "Múltiplas formas"
                if received
                else ""
            )
            connection.execute(
                """
                UPDATE returns
                   SET status = ?, credit_received_on = ?,
                       credit_reference = ?, credit_method_id = ?,
                       updated_at = ?
                 WHERE id = ?
                """,
                (
                    new_status,
                    str(active["last_received_on"])
                    if new_status == STATUS_FINALIZADA
                    else None,
                    credit_reference,
                    int(active["method_id"]) if received and single_method else None,
                    now,
                    return_id,
                ),
            )
            connection.execute(
                """
                INSERT INTO status_history (
                    return_id, previous_status, new_status,
                    event_at, event_date, details
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    return_id,
                    previous,
                    new_status,
                    now,
                    date.today().isoformat(),
                    f"Estorno de {self._format_cents(int(receipt['amount_cents']))}: {reason}",
                ),
            )
            return new_status

    @staticmethod
    def _format_cents(value: int) -> str:
        rendered = f"{int(value) / 100:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
        return f"R$ {rendered}"

    def advance_status(
        self,
        return_id: int,
        *,
        event_date: str,
        details: str = "",
        credit_method_id: int | None = None,
        credit_amount_cents: int | None = None,
        credit_reference: str = "",
    ) -> str:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT status, amount_cents FROM returns WHERE id = ?", (return_id,)
            ).fetchone()
            if row is None:
                raise LookupError(f"Devolução {return_id} não encontrada")
            previous = str(row["status"])
            if previous not in NEXT_STATUS:
                raise ValueError("A devolução já está finalizada")
            if previous == STATUS_AGUARDANDO_CREDITO:
                return self._add_credit_receipt_in_connection(
                    connection,
                    return_id,
                    row,
                    received_on=event_date,
                    credit_method_id=credit_method_id,
                    amount_cents=credit_amount_cents,
                    reference=credit_reference,
                    notes=details,
                )
            new_status = NEXT_STATUS[previous]
            now = datetime.now().isoformat(timespec="seconds")
            if new_status == STATUS_AGUARDANDO_CREDITO:
                connection.execute(
                    """
                    UPDATE returns
                       SET status = ?, collected_on = ?, updated_at = ?
                     WHERE id = ?
                    """,
                    (new_status, event_date, now, return_id),
                )
            connection.execute(
                """
                INSERT INTO status_history (
                    return_id, previous_status, new_status,
                    event_at, event_date, details
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    return_id,
                    previous,
                    new_status,
                    now,
                    event_date,
                    "\n".join(
                        part for part in (
                            details.strip(),
                        ) if part
                    ),
                ),
            )
            return new_status

    def restore_status(self, return_id: int, *, details: str = "Correção de etapa") -> str:
        previous_map = {
            STATUS_AGUARDANDO_CREDITO: STATUS_AGUARDANDO_COLETA,
            STATUS_FINALIZADA: STATUS_AGUARDANDO_CREDITO,
        }
        with self.connect() as connection:
            row = connection.execute(
                "SELECT status FROM returns WHERE id = ?", (return_id,)
            ).fetchone()
            if row is None:
                raise LookupError(f"Devolução {return_id} não encontrada")
            current = str(row["status"])
            if current not in previous_map:
                raise ValueError("A devolução já está na primeira etapa")
            restored = previous_map[current]
            now = datetime.now().isoformat(timespec="seconds")
            if current == STATUS_FINALIZADA:
                connection.execute(
                    """
                    UPDATE credit_receipts
                       SET reversed_at = ?, reversal_reason = ?
                     WHERE return_id = ? AND reversed_at IS NULL
                    """,
                    (now, details, return_id),
                )
                connection.execute(
                    """
                    UPDATE returns SET status = ?, credit_received_on = NULL,
                        credit_reference = '', credit_method_id = NULL,
                        updated_at = ? WHERE id = ?
                    """,
                    (restored, now, return_id),
                )
            else:
                connection.execute(
                    """
                    UPDATE returns SET status = ?, collected_on = NULL,
                        updated_at = ? WHERE id = ?
                    """,
                    (restored, now, return_id),
                )
            connection.execute(
                """
                INSERT INTO status_history (
                    return_id, previous_status, new_status,
                    event_at, event_date, details
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (return_id, current, restored, now, date.today().isoformat(), details),
            )
            return restored

    def get_return(self, return_id: int) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute(
                """
                SELECT r.*,
                       COALESCE(s.legal_name, r.supplier) AS supplier_display,
                       COALESCE(rr.name, r.reason) AS reason_display,
                       (SELECT COUNT(*) FROM return_items ri WHERE ri.return_id = r.id)
                           AS item_count,
                       COALESCE(
                           (SELECT ri.description FROM return_items ri
                             WHERE ri.return_id = r.id ORDER BY ri.position LIMIT 1),
                           r.product_description
                       ) AS first_product
                  FROM returns r
                  LEFT JOIN suppliers s ON s.id = r.supplier_id
                  LEFT JOIN return_reasons rr ON rr.id = r.reason_id
                 WHERE r.id = ?
                """,
                (return_id,),
            ).fetchone()

    def list_returns(
        self,
        status: str | None,
        search: str = "",
        *,
        limit: int | None = None,
        filters: ReturnFilters | None = None,
    ) -> list[sqlite3.Row]:
        if status is not None and status not in STATUS_ORDER:
            raise ValueError("Status inválido")
        filters = filters or ReturnFilters()
        parameters: list[object] = []
        clauses: list[str] = []
        if status is not None:
            clauses.append("r.status = ?")
            parameters.append(status)
        if search.strip():
            term = f"%{search.strip()}%"
            clauses.append("""(
                EXISTS (
                    SELECT 1 FROM return_items ri
                     WHERE ri.return_id = r.id
                       AND ri.description LIKE ? COLLATE NOCASE
                ) OR
                COALESCE(s.legal_name, r.supplier) LIKE ? COLLATE NOCASE OR
                COALESCE(rr.name, r.reason) LIKE ? COLLATE NOCASE OR
                r.protocol LIKE ? COLLATE NOCASE OR
                r.origin_invoice LIKE ? COLLATE NOCASE OR
                r.return_invoice LIKE ? COLLATE NOCASE OR
                r.notes LIKE ? COLLATE NOCASE OR
                r.credit_reference LIKE ? COLLATE NOCASE OR
                r.nfe_access_key LIKE ? OR
                EXISTS (
                    SELECT 1 FROM credit_receipts cr
                     WHERE cr.return_id = r.id
                       AND (
                           cr.reference LIKE ? COLLATE NOCASE OR
                           cr.notes LIKE ? COLLATE NOCASE OR
                           cr.method_snapshot LIKE ? COLLATE NOCASE
                       )
                )
            )""")
            parameters.extend([term] * 12)
        if filters.registered_from:
            clauses.append("r.registered_on >= ?")
            parameters.append(filters.registered_from)
        if filters.registered_to:
            clauses.append("r.registered_on <= ?")
            parameters.append(filters.registered_to)
        if filters.supplier_id is not None:
            clauses.append("r.supplier_id = ?")
            parameters.append(filters.supplier_id)
        if filters.reason_id is not None:
            clauses.append("r.reason_id = ?")
            parameters.append(filters.reason_id)
        if filters.credit_method_id is not None:
            clauses.append(
                """EXISTS (
                    SELECT 1 FROM credit_receipts cr
                     WHERE cr.return_id = r.id
                       AND cr.credit_method_id = ?
                       AND cr.reversed_at IS NULL
                )"""
            )
            parameters.append(filters.credit_method_id)
        if filters.minimum_amount_cents is not None:
            clauses.append("r.amount_cents >= ?")
            parameters.append(filters.minimum_amount_cents)
        if filters.maximum_amount_cents is not None:
            clauses.append("r.amount_cents <= ?")
            parameters.append(filters.maximum_amount_cents)
        if filters.incomplete_only:
            clauses.append(
                """(
                    r.origin_invoice = '' OR
                    r.return_invoice = '' OR r.supplier_id IS NULL OR
                    r.reason_id IS NULL
                )"""
            )
        where = " AND ".join(clauses) if clauses else "1 = 1"
        sql = f"""
            SELECT r.*,
                   COALESCE(s.legal_name, r.supplier) AS supplier_display,
                   COALESCE(rr.name, r.reason) AS reason_display,
                   (SELECT COUNT(*) FROM return_items ri WHERE ri.return_id = r.id)
                       AS item_count,
                   (SELECT GROUP_CONCAT(quantity, ' / ') FROM (
                       SELECT ri.quantity FROM return_items ri
                        WHERE ri.return_id = r.id ORDER BY ri.position, ri.id
                   )) AS item_quantities,
                   COALESCE(
                       (SELECT ri.description FROM return_items ri
                         WHERE ri.return_id = r.id ORDER BY ri.position LIMIT 1),
                       r.product_description
                   ) AS first_product,
                   COALESCE((
                       SELECT SUM(cr.amount_cents) FROM credit_receipts cr
                        WHERE cr.return_id = r.id AND cr.reversed_at IS NULL
                   ), 0) AS received_cents,
                   MAX(0, COALESCE(r.amount_cents, 0) - COALESCE((
                       SELECT SUM(cr.amount_cents) FROM credit_receipts cr
                        WHERE cr.return_id = r.id AND cr.reversed_at IS NULL
                   ), 0)) AS remaining_cents
              FROM returns r
              LEFT JOIN suppliers s ON s.id = r.supplier_id
              LEFT JOIN return_reasons rr ON rr.id = r.reason_id
             WHERE {where}
             ORDER BY r.registered_on DESC, r.id DESC
        """
        if limit is not None:
            sql += " LIMIT ?"
            parameters.append(limit)
        with self.connect() as connection:
            return list(connection.execute(sql, parameters).fetchall())

    def status_summary(self) -> dict[str, dict[str, int]]:
        result = {status: {"count": 0, "amount_cents": 0} for status in STATUS_ORDER}
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT status, COUNT(*) AS item_count,
                       COALESCE(SUM(amount_cents), 0) AS amount_cents
                  FROM returns
                 GROUP BY status
                """
            ).fetchall()
        for row in rows:
            result[str(row["status"])] = {
                "count": int(row["item_count"]),
                "amount_cents": int(row["amount_cents"]),
            }
        return result

    def data_quality_issues(self) -> list[dict[str, object]]:
        """Return read-only, actionable consistency findings."""
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT r.*,
                       COALESCE(s.legal_name, r.supplier) AS supplier_display,
                       COALESCE(rr.name, r.reason) AS reason_display,
                       (SELECT COUNT(*) FROM return_items ri
                         WHERE ri.return_id = r.id) AS item_count,
                       (SELECT COUNT(*) FROM return_items ri
                         WHERE ri.return_id = r.id AND ri.amount_cents IS NOT NULL)
                           AS priced_item_count,
                       COALESCE((SELECT SUM(ri.amount_cents) FROM return_items ri
                         WHERE ri.return_id = r.id), 0) AS item_amount_cents,
                       COALESCE((SELECT SUM(cr.amount_cents) FROM credit_receipts cr
                         WHERE cr.return_id = r.id AND cr.reversed_at IS NULL), 0)
                           AS received_cents
                  FROM returns r
                  LEFT JOIN suppliers s ON s.id = r.supplier_id
                  LEFT JOIN return_reasons rr ON rr.id = r.reason_id
                 ORDER BY r.registered_on DESC, r.id DESC
                """
            ).fetchall()

        issues: list[dict[str, object]] = []
        for row in rows:
            return_id = int(row["id"])
            common = {
                "return_id": return_id,
                "status": str(row["status"]),
                "supplier": str(row["supplier_display"] or "—"),
                "registered_on": str(row["registered_on"] or ""),
            }

            missing = []
            for column, label in (
                ("origin_invoice", "NF de origem"),
                ("return_invoice", "NF de devolução"),
            ):
                if not str(row[column] or "").strip():
                    missing.append(label)
            if row["supplier_id"] is None:
                missing.append("vínculo com fornecedor")
            if row["reason_id"] is None:
                missing.append("vínculo com motivo")
            if missing:
                issues.append(
                    {
                        **common,
                        "severity": "Atenção",
                        "category": "Cadastro incompleto",
                        "description": "Faltam: " + ", ".join(missing) + ".",
                    }
                )

            item_count = int(row["item_count"] or 0)
            if item_count == 0:
                issues.append(
                    {
                        **common,
                        "severity": "Crítico",
                        "category": "Produtos",
                        "description": "A devolução não possui produtos vinculados.",
                    }
                )
            elif (
                row["amount_cents"] is not None
                and int(row["priced_item_count"] or 0) == item_count
                and int(row["item_amount_cents"] or 0) != int(row["amount_cents"])
            ):
                issues.append(
                    {
                        **common,
                        "severity": "Atenção",
                        "category": "Valor divergente",
                        "description": (
                            "A soma dos produtos difere do valor total da devolução."
                        ),
                    }
                )

            if str(row["source"]).upper() == "XML" and not str(
                row["nfe_access_key"] or ""
            ).strip():
                issues.append(
                    {
                        **common,
                        "severity": "Atenção",
                        "category": "Origem XML",
                        "description": "Registro XML sem chave de acesso vinculada.",
                    }
                )

            total = int(row["amount_cents"] or 0)
            received = int(row["received_cents"] or 0)
            status = str(row["status"])
            credit_problem = ""
            if received > total and total > 0:
                credit_problem = "Os recebimentos superam o valor da devolução."
            elif status == STATUS_FINALIZADA and total > 0 and received != total:
                credit_problem = "Finalizada com saldo de crédito ainda pendente."
            elif status == STATUS_AGUARDANDO_CREDITO and total > 0 and received >= total:
                credit_problem = "Crédito integral registrado, mas a etapa não foi finalizada."
            elif status == STATUS_AGUARDANDO_COLETA and received:
                credit_problem = "Há recebimento registrado antes da coleta."
            if credit_problem:
                issues.append(
                    {
                        **common,
                        "severity": "Crítico",
                        "category": "Crédito inconsistente",
                        "description": credit_problem,
                    }
                )
        return issues

    def report_by_supplier(self) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(
                connection.execute(
                    """
                    WITH balances AS (
                        SELECT r.*,
                               COALESCE((SELECT SUM(cr.amount_cents)
                                   FROM credit_receipts cr
                                  WHERE cr.return_id = r.id
                                    AND cr.reversed_at IS NULL), 0) AS received_cents
                          FROM returns r
                    )
                    SELECT COALESCE(s.legal_name, b.supplier) AS name,
                           COUNT(*) AS total_returns,
                           SUM(CASE WHEN b.status <> ? THEN 1 ELSE 0 END) AS pending_returns,
                           COALESCE(SUM(b.amount_cents), 0) AS total_amount_cents,
                           COALESCE(SUM(CASE WHEN b.status <> ?
                               THEN MAX(0, COALESCE(b.amount_cents, 0) - b.received_cents)
                               ELSE 0 END), 0) AS pending_amount_cents,
                           AVG(CASE WHEN b.collected_on <> ''
                               THEN julianday(b.collected_on) - julianday(b.registered_on) END)
                               AS average_collection_days,
                           AVG(CASE WHEN b.credit_received_on <> ''
                               THEN julianday(b.credit_received_on) - julianday(b.registered_on) END)
                               AS average_completion_days
                      FROM balances b
                      LEFT JOIN suppliers s ON s.id = b.supplier_id
                     GROUP BY COALESCE(s.legal_name, b.supplier)
                     ORDER BY pending_amount_cents DESC, total_amount_cents DESC, name
                    """,
                    (STATUS_FINALIZADA, STATUS_FINALIZADA),
                ).fetchall()
            )

    def report_by_reason(self) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(
                connection.execute(
                    """
                    WITH balances AS (
                        SELECT r.*,
                               COALESCE((SELECT SUM(cr.amount_cents)
                                   FROM credit_receipts cr
                                  WHERE cr.return_id = r.id
                                    AND cr.reversed_at IS NULL), 0) AS received_cents
                          FROM returns r
                    )
                    SELECT COALESCE(rr.name, r.reason) AS name,
                           COUNT(*) AS total_returns,
                           SUM(CASE WHEN r.status <> ? THEN 1 ELSE 0 END) AS pending_returns,
                           COALESCE(SUM(r.amount_cents), 0) AS total_amount_cents,
                           COALESCE(SUM(CASE WHEN r.status <> ?
                               THEN MAX(0, COALESCE(r.amount_cents, 0) - r.received_cents)
                               ELSE 0 END), 0) AS pending_amount_cents
                      FROM balances r
                      LEFT JOIN return_reasons rr ON rr.id = r.reason_id
                     GROUP BY COALESCE(rr.name, r.reason)
                     ORDER BY total_returns DESC, total_amount_cents DESC, name
                    """,
                    (STATUS_FINALIZADA, STATUS_FINALIZADA),
                ).fetchall()
            )

    def report_aging(self, reference_date: str | None = None) -> list[dict[str, int | str]]:
        reference = date.fromisoformat(reference_date) if reference_date else date.today()
        bands: list[dict[str, int | str]] = [
            {"name": "0 a 7 dias", "minimum": 0, "maximum": 7, "count": 0, "amount_cents": 0},
            {"name": "8 a 15 dias", "minimum": 8, "maximum": 15, "count": 0, "amount_cents": 0},
            {"name": "16 a 30 dias", "minimum": 16, "maximum": 30, "count": 0, "amount_cents": 0},
            {"name": "Mais de 30 dias", "minimum": 31, "maximum": 10**9, "count": 0, "amount_cents": 0},
        ]
        rows = self.list_returns(None)
        for row in rows:
            if str(row["status"]) == STATUS_FINALIZADA:
                continue
            try:
                age = max(0, (reference - date.fromisoformat(str(row["registered_on"]))).days)
            except ValueError:
                age = 0
            for band in bands:
                if int(band["minimum"]) <= age <= int(band["maximum"]):
                    band["count"] = int(band["count"]) + 1
                    band["amount_cents"] = int(band["amount_cents"]) + int(
                        row["remaining_cents"] or 0
                    )
                    break
        return bands

    def history_for(self, return_id: int) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(
                connection.execute(
                    """
                    SELECT * FROM status_history
                     WHERE return_id = ?
                     ORDER BY event_at DESC, id DESC
                    """,
                    (return_id,),
                ).fetchall()
            )

    def list_return_items(self, return_id: int) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(
                connection.execute(
                    """
                    SELECT * FROM return_items
                     WHERE return_id = ?
                     ORDER BY position, id
                    """,
                    (return_id,),
                ).fetchall()
            )

    @staticmethod
    def _normalized_items(data: ReturnInput) -> tuple[ReturnItemInput, ...]:
        if data.items:
            return tuple(data.items)
        return (
            ReturnItemInput(
                description=data.product_description,
                quantity=data.quantity,
                amount_cents=data.amount_cents,
                amount_original=data.amount_original,
            ),
        )

    @staticmethod
    def _legacy_item_summaries(
        items: tuple[ReturnItemInput, ...],
    ) -> tuple[str, str]:
        descriptions = "; ".join(item.description.strip() for item in items)
        quantities = "; ".join(
            f"{item.quantity.strip()} {item.unit.strip()}".strip() for item in items
        )
        return descriptions, quantities

    @staticmethod
    def _insert_return_items(
        connection: sqlite3.Connection,
        return_id: int,
        items: tuple[ReturnItemInput, ...],
        now: str,
    ) -> None:
        connection.executemany(
            """
            INSERT INTO return_items (
                return_id, position, description, quantity, unit,
                amount_cents, amount_original, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                (
                    return_id,
                    position,
                    item.description.strip(),
                    item.quantity.strip(),
                    item.unit.strip(),
                    item.amount_cents,
                    item.amount_original.strip(),
                    now,
                    now,
                )
                for position, item in enumerate(items)
            ),
        )

    @staticmethod
    def _validate_input(
        data: ReturnInput, status: str, *, require_registry: bool
    ) -> None:
        if status not in STATUS_ORDER:
            raise ValueError("Status inválido")
        items = Database._normalized_items(data)
        required = {
            "Motivo": data.reason,
            "Fornecedor": data.supplier,
        }
        missing = [label for label, value in required.items() if not value.strip()]
        if missing:
            raise ValueError("Preencha: " + ", ".join(missing))
        if require_registry and data.supplier_id is None:
            raise ValueError("Selecione um fornecedor cadastrado")
        if require_registry and data.reason_id is None:
            raise ValueError("Selecione um motivo cadastrado")
        if data.amount_cents is not None and data.amount_cents < 0:
            raise ValueError("O valor não pode ser negativo")
        if not items:
            raise ValueError("Adicione ao menos um produto")
        for index, item in enumerate(items, start=1):
            missing_item = []
            if not item.description.strip():
                missing_item.append("descrição")
            if not item.quantity.strip():
                missing_item.append("quantidade")
            if missing_item:
                raise ValueError(
                    f"Produto {index}: informe " + " e ".join(missing_item)
                )
            if item.amount_cents is not None and item.amount_cents < 0:
                raise ValueError(f"Produto {index}: o valor não pode ser negativo")
