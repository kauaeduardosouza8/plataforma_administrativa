from __future__ import annotations

from contextlib import closing, contextmanager

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Iterable
import unicodedata

from plataforma_admin.legado.precificador.pricing_engine import ProductPricingInput, decimal_value, money


MOVEMENT_STATUSES = {"draft", "review", "finalized"}
ITEM_DECISIONS = {"pending", "suggested", "kept", "custom"}


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


@dataclass(frozen=True)
class HistoryMovement:
    id: int
    control_date: str
    title: str
    notes: str
    status: str
    revision: int
    created_at: str
    updated_at: str
    finalized_at: str
    calculation_snapshot: str


@dataclass(frozen=True)
class HistoryDocument:
    id: int
    movement_id: int
    document_key: str
    access_key: str
    file_hash: str
    source_name: str
    source_path: str
    invoice_number: str
    emitter: str
    emitter_tax_id: str
    issue_date: str
    product_count: int
    skipped_medicine_count: int
    imported_at: str


@dataclass(frozen=True)
class HistoryItem:
    id: int
    movement_id: int
    document_id: int
    line_index: int
    product_key: str
    identity_basis: str
    code: str
    gtin: str
    description: str
    ncm: str
    cest: str
    cfop: str
    quantity: Decimal
    gross_unit_cost: Decimal
    icms_credit_unit: Decimal
    profile_id: str
    target_margin_pct: Decimal | None
    previous_cost: Decimal | None
    previous_price: Decimal | None
    suggested_price: Decimal | None
    approved_price: Decimal | None
    decision: str
    calculation_valid: bool
    conflict_pending: bool
    warnings: str


@dataclass(frozen=True)
class ManualPricingSearch:
    id: int
    searched_at: str
    description: str
    ncm: str
    gross_unit_cost: Decimal
    icms_credit_unit: Decimal
    group_name: str
    profile_name: str
    target_margin_pct: Decimal | None
    custom_margin: bool
    variable_burden_pct: Decimal
    suggested_price: Decimal
    actual_margin_pct: Decimal
    markup_pct: Decimal
    warnings: str


def document_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def document_key(access_key: object, content_hash: str) -> str:
    digits = re.sub(r"\D", "", str(access_key or ""))
    return f"nfe:{digits}" if len(digits) == 44 else f"sha256:{content_hash}"


def _normalized_text(value: object) -> str:
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    normalized = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )
    return re.sub(r"\s+", " ", normalized.casefold()).strip()


def product_history_key(item: ProductPricingInput) -> tuple[str, str]:
    gtin_digits = re.sub(r"\D", "", str(item.gtin or ""))
    if len(gtin_digits) in {8, 12, 13, 14} and set(gtin_digits) != {"0"}:
        return f"gtin:{gtin_digits}", "GTIN"
    supplier_digits = re.sub(r"\D", "", str(item.supplier_tax_id or ""))
    code = _normalized_text(item.code)
    if supplier_digits and code:
        return f"supplier:{supplier_digits}|code:{code}", "Fornecedor + código"
    description = _normalized_text(item.description)
    return (
        f"approx:ncm:{item.ncm}|description:{description}",
        "Descrição + NCM (aproximado)",
    )


class PricingHistoryRepository:
    def __init__(self, base_dir: Path | None = None, *, database_path: Path | None = None):
        self.base_dir = database_path.parent if database_path else (base_dir or Path(__file__).resolve().parent) / "dados"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.database_path = database_path or self.base_dir / "historico_precificacao.sqlite3"
        self._initialize()

    @contextmanager
    def _connect(self):
        # Conexão padrão mantém o autorizador SQLite da plataforma ativo.
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 5000")
            with connection:
                yield connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode = WAL;

                CREATE TABLE IF NOT EXISTS movements (
                    id INTEGER PRIMARY KEY,
                    control_date TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'draft'
                        CHECK (status IN ('draft', 'review', 'finalized')),
                    revision INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    finalized_at TEXT NOT NULL DEFAULT '',
                    calculation_snapshot TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY,
                    movement_id INTEGER NOT NULL
                        REFERENCES movements(id) ON DELETE CASCADE,
                    document_key TEXT NOT NULL UNIQUE,
                    access_key TEXT NOT NULL DEFAULT '',
                    file_hash TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    source_path TEXT NOT NULL DEFAULT '',
                    invoice_number TEXT NOT NULL DEFAULT '',
                    emitter TEXT NOT NULL DEFAULT '',
                    emitter_tax_id TEXT NOT NULL DEFAULT '',
                    issue_date TEXT NOT NULL DEFAULT '',
                    product_count INTEGER NOT NULL DEFAULT 0,
                    skipped_medicine_count INTEGER NOT NULL DEFAULT 0,
                    imported_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS items (
                    id INTEGER PRIMARY KEY,
                    movement_id INTEGER NOT NULL
                        REFERENCES movements(id) ON DELETE CASCADE,
                    document_id INTEGER NOT NULL
                        REFERENCES documents(id) ON DELETE CASCADE,
                    line_index INTEGER NOT NULL,
                    product_key TEXT NOT NULL,
                    identity_basis TEXT NOT NULL,
                    code TEXT NOT NULL DEFAULT '',
                    gtin TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    ncm TEXT NOT NULL DEFAULT '',
                    cest TEXT NOT NULL DEFAULT '',
                    cfop TEXT NOT NULL DEFAULT '',
                    quantity TEXT NOT NULL DEFAULT '1',
                    gross_unit_cost TEXT NOT NULL DEFAULT '0',
                    icms_credit_unit TEXT NOT NULL DEFAULT '0',
                    profile_id TEXT NOT NULL DEFAULT '',
                    target_margin_pct TEXT,
                    previous_cost TEXT,
                    previous_price TEXT,
                    suggested_price TEXT,
                    approved_price TEXT,
                    decision TEXT NOT NULL DEFAULT 'pending'
                        CHECK (decision IN ('pending', 'suggested', 'kept', 'custom')),
                    calculation_valid INTEGER NOT NULL DEFAULT 0,
                    conflict_pending INTEGER NOT NULL DEFAULT 0,
                    warnings TEXT NOT NULL DEFAULT '',
                    UNIQUE(document_id, line_index)
                );

                CREATE INDEX IF NOT EXISTS idx_items_product_key
                    ON items(product_key);
                CREATE INDEX IF NOT EXISTS idx_items_movement
                    ON items(movement_id);

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY,
                    movement_id INTEGER NOT NULL
                        REFERENCES movements(id) ON DELETE CASCADE,
                    occurred_at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS revision_snapshots (
                    id INTEGER PRIMARY KEY,
                    movement_id INTEGER NOT NULL
                        REFERENCES movements(id) ON DELETE CASCADE,
                    revision INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    UNIQUE(movement_id, revision)
                );

                CREATE TABLE IF NOT EXISTS manual_pricing_searches (
                    id INTEGER PRIMARY KEY,
                    searched_at TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    ncm TEXT NOT NULL,
                    gross_unit_cost TEXT NOT NULL,
                    icms_credit_unit TEXT NOT NULL DEFAULT '0',
                    group_name TEXT NOT NULL DEFAULT '',
                    profile_name TEXT NOT NULL DEFAULT '',
                    target_margin_pct TEXT NOT NULL,
                    custom_margin INTEGER NOT NULL DEFAULT 0,
                    variable_burden_pct TEXT NOT NULL,
                    suggested_price TEXT NOT NULL,
                    actual_margin_pct TEXT NOT NULL,
                    markup_pct TEXT NOT NULL,
                    warnings TEXT NOT NULL DEFAULT ''
                );

                CREATE INDEX IF NOT EXISTS idx_manual_searches_searched_at
                    ON manual_pricing_searches(searched_at DESC);
                """
            )
            manual_columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(manual_pricing_searches)"
                ).fetchall()
            }
            if "custom_margin" not in manual_columns:
                connection.execute(
                    """
                    ALTER TABLE manual_pricing_searches
                    ADD COLUMN custom_margin INTEGER NOT NULL DEFAULT 0
                    """
                )

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    @staticmethod
    def _movement(row: sqlite3.Row | None) -> HistoryMovement | None:
        return HistoryMovement(**dict(row)) if row is not None else None

    @staticmethod
    def _document(row: sqlite3.Row) -> HistoryDocument:
        return HistoryDocument(**dict(row))

    @staticmethod
    def _optional_decimal(value: object) -> Decimal | None:
        return None if value in (None, "") else decimal_value(value)

    @classmethod
    def _item(cls, row: sqlite3.Row) -> HistoryItem:
        data = dict(row)
        for field_name in (
            "quantity",
            "gross_unit_cost",
            "icms_credit_unit",
        ):
            data[field_name] = decimal_value(data[field_name])
        for field_name in (
            "target_margin_pct",
            "previous_cost",
            "previous_price",
            "suggested_price",
            "approved_price",
        ):
            data[field_name] = cls._optional_decimal(data[field_name])
        data["calculation_valid"] = bool(data["calculation_valid"])
        data["conflict_pending"] = bool(data["conflict_pending"])
        return HistoryItem(**data)

    def get_movement_by_date(self, control_date: str) -> HistoryMovement | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM movements WHERE control_date = ?",
                (control_date,),
            ).fetchone()
        return self._movement(row)

    @classmethod
    def _manual_search(cls, row: sqlite3.Row) -> ManualPricingSearch:
        data = dict(row)
        for field_name in (
            "gross_unit_cost",
            "icms_credit_unit",
            "variable_burden_pct",
            "suggested_price",
            "actual_margin_pct",
            "markup_pct",
        ):
            data[field_name] = decimal_value(data[field_name])
        data["target_margin_pct"] = cls._optional_decimal(data["target_margin_pct"])
        data["custom_margin"] = bool(data["custom_margin"])
        return ManualPricingSearch(**data)

    def save_manual_search(
        self,
        *,
        description: str,
        ncm: str,
        gross_unit_cost: Decimal,
        icms_credit_unit: Decimal,
        group_name: str,
        profile_name: str,
        target_margin_pct: Decimal | None,
        custom_margin: bool,
        variable_burden_pct: Decimal,
        suggested_price: Decimal,
        actual_margin_pct: Decimal,
        markup_pct: Decimal,
        warnings: str,
    ) -> ManualPricingSearch:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO manual_pricing_searches (
                    searched_at, description, ncm, gross_unit_cost,
                    icms_credit_unit, group_name, profile_name,
                    target_margin_pct, custom_margin, variable_burden_pct, suggested_price,
                    actual_margin_pct, markup_pct, warnings
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self._now(),
                    description,
                    ncm,
                    str(gross_unit_cost),
                    str(icms_credit_unit),
                    group_name,
                    profile_name,
                    str(target_margin_pct) if target_margin_pct is not None else "",
                    int(custom_margin),
                    str(variable_burden_pct),
                    str(suggested_price),
                    str(actual_margin_pct),
                    str(markup_pct),
                    warnings,
                ),
            )
            row = connection.execute(
                "SELECT * FROM manual_pricing_searches WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        assert row is not None
        return self._manual_search(row)

    def list_manual_searches(self, limit: int = 100) -> list[ManualPricingSearch]:
        safe_limit = max(1, min(int(limit), 1000))
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM manual_pricing_searches
                ORDER BY searched_at DESC, id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [self._manual_search(row) for row in rows]

    def delete_manual_search(self, search_id: int) -> None:
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM manual_pricing_searches WHERE id = ?",
                (int(search_id),),
            )

    def get_movement(self, movement_id: int) -> HistoryMovement | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM movements WHERE id = ?",
                (movement_id,),
            ).fetchone()
        return self._movement(row)

    def save_movement(
        self,
        control_date: str,
        title: str = "",
        notes: str = "",
    ) -> HistoryMovement:
        try:
            datetime.strptime(control_date, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("A data de controle deve estar no formato AAAA-MM-DD.") from exc
        now = self._now()
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT * FROM movements WHERE control_date = ?",
                (control_date,),
            ).fetchone()
            if existing is None:
                cursor = connection.execute(
                    """
                    INSERT INTO movements
                        (control_date, title, notes, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (control_date, title.strip(), notes.strip(), now, now),
                )
                movement_id = int(cursor.lastrowid)
                self._log_event(
                    connection,
                    movement_id,
                    "movement_created",
                    f"Data de controle: {control_date}",
                )
            else:
                if existing["status"] == "finalized":
                    raise ValueError(
                        "A movimentação está finalizada. Reabra-a explicitamente antes de editar."
                    )
                movement_id = int(existing["id"])
                connection.execute(
                    """
                    UPDATE movements
                    SET title = ?, notes = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (title.strip(), notes.strip(), now, movement_id),
                )
                self._log_event(
                    connection,
                    movement_id,
                    "movement_metadata_updated",
                    "Título e observações atualizados.",
                )
        movement = self.get_movement(movement_id)
        assert movement is not None
        return movement

    def calendar_entries(self) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    m.control_date,
                    m.status,
                    COUNT(DISTINCT d.id) AS document_count,
                    COUNT(i.id) AS item_count,
                    SUM(CASE
                        WHEN COALESCE(i.approved_price, i.suggested_price) IS NOT NULL
                         AND (
                            i.previous_price IS NULL
                            OR CAST(COALESCE(i.approved_price, i.suggested_price) AS REAL)
                               <> CAST(i.previous_price AS REAL)
                         )
                        THEN 1 ELSE 0 END
                    ) AS adjustment_count,
                    SUM(CASE
                        WHEN i.decision = 'pending'
                          OR i.calculation_valid = 0
                          OR i.conflict_pending = 1
                        THEN 1 ELSE 0 END
                    ) AS pending_count,
                    SUM(CASE WHEN i.calculation_valid = 0 THEN 1 ELSE 0 END)
                        AS invalid_count,
                    SUM(CASE WHEN i.conflict_pending = 1 THEN 1 ELSE 0 END)
                        AS conflict_count
                FROM movements m
                LEFT JOIN documents d ON d.movement_id = m.id
                LEFT JOIN items i ON i.movement_id = m.id
                GROUP BY m.id
                ORDER BY m.control_date
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def find_document(self, key: str) -> dict[str, object] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT d.*, m.control_date, m.status
                FROM documents d
                JOIN movements m ON m.id = d.movement_id
                WHERE d.document_key = ?
                """,
                (key,),
            ).fetchone()
        return dict(row) if row is not None else None

    def add_document(
        self,
        movement_id: int,
        *,
        document_key_value: str,
        access_key: str,
        file_hash: str,
        source_name: str,
        source_path: str,
        invoice_number: str,
        emitter: str,
        emitter_tax_id: str,
        issue_date: str,
        skipped_medicine_count: int,
        items: Iterable[ProductPricingInput],
    ) -> HistoryDocument:
        item_list = list(items)
        now = self._now()
        with self._connect() as connection:
            movement = connection.execute(
                "SELECT * FROM movements WHERE id = ?",
                (movement_id,),
            ).fetchone()
            if movement is None:
                raise ValueError("Movimentação não encontrada.")
            if movement["status"] == "finalized":
                raise ValueError("Não é possível vincular XMLs a uma movimentação finalizada.")
            duplicate = connection.execute(
                "SELECT movement_id FROM documents WHERE document_key = ?",
                (document_key_value,),
            ).fetchone()
            if duplicate is not None:
                raise ValueError("Este XML já está vinculado ao histórico.")
            cursor = connection.execute(
                """
                INSERT INTO documents (
                    movement_id, document_key, access_key, file_hash,
                    source_name, source_path, invoice_number, emitter,
                    emitter_tax_id, issue_date, product_count,
                    skipped_medicine_count, imported_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    movement_id,
                    document_key_value,
                    access_key,
                    file_hash,
                    source_name,
                    source_path,
                    invoice_number,
                    emitter,
                    emitter_tax_id,
                    issue_date,
                    len(item_list),
                    skipped_medicine_count,
                    now,
                ),
            )
            document_id = int(cursor.lastrowid)
            for line_index, item in enumerate(item_list, 1):
                product_key, identity_basis = product_history_key(item)
                connection.execute(
                    """
                    INSERT INTO items (
                        movement_id, document_id, line_index, product_key,
                        identity_basis, code, gtin, description, ncm, cest,
                        cfop, quantity, gross_unit_cost, icms_credit_unit,
                        profile_id, target_margin_pct, warnings
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        movement_id,
                        document_id,
                        line_index,
                        product_key,
                        identity_basis,
                        item.code,
                        item.gtin,
                        item.description,
                        item.ncm,
                        item.cest,
                        item.cfop,
                        str(item.quantity),
                        str(item.gross_unit_cost),
                        str(item.icms_credit_unit),
                        item.profile_id,
                        (
                            str(item.target_margin_pct)
                            if item.target_margin_pct is not None
                            else None
                        ),
                        item.notes,
                    ),
                )
            connection.execute(
                """
                UPDATE movements
                SET status = 'review', calculation_snapshot = '', updated_at = ?
                WHERE id = ?
                """,
                (now, movement_id),
            )
            self._log_event(
                connection,
                movement_id,
                "document_linked",
                f"{source_name}: {len(item_list)} produto(s).",
            )
            row = connection.execute(
                "SELECT * FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
        assert row is not None
        return self._document(row)

    def list_documents(self, movement_id: int) -> list[HistoryDocument]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM documents
                WHERE movement_id = ?
                ORDER BY imported_at, id
                """,
                (movement_id,),
            ).fetchall()
        return [self._document(row) for row in rows]

    def list_items(self, movement_id: int) -> list[HistoryItem]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM items
                WHERE movement_id = ?
                ORDER BY description COLLATE NOCASE, id
                """,
                (movement_id,),
            ).fetchall()
        return [self._item(row) for row in rows]

    def get_item(self, item_id: int) -> HistoryItem | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM items WHERE id = ?",
                (item_id,),
            ).fetchone()
        return self._item(row) if row is not None else None

    def previous_reference(
        self,
        product_key: str,
        control_date: str,
    ) -> tuple[Decimal | None, Decimal | None]:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT i.gross_unit_cost, i.approved_price
                FROM items i
                JOIN movements m ON m.id = i.movement_id
                WHERE i.product_key = ?
                  AND m.status = 'finalized'
                  AND m.control_date < ?
                  AND i.approved_price IS NOT NULL
                ORDER BY m.control_date DESC, m.revision DESC, i.id DESC
                LIMIT 1
                """,
                (product_key, control_date),
            ).fetchone()
        if row is None:
            return None, None
        return decimal_value(row["gross_unit_cost"]), decimal_value(row["approved_price"])

    def previous_daily_reference(
        self,
        product_key: str,
        control_date: str,
    ) -> tuple[Decimal | None, Decimal | None]:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    i.gross_unit_cost,
                    COALESCE(i.approved_price, i.suggested_price) AS reference_price
                FROM items i
                JOIN movements m ON m.id = i.movement_id
                WHERE i.product_key = ?
                  AND m.control_date < ?
                  AND COALESCE(i.approved_price, i.suggested_price) IS NOT NULL
                ORDER BY m.control_date DESC, i.id DESC
                LIMIT 1
                """,
                (product_key, control_date),
            ).fetchone()
        if row is None:
            return None, None
        return (
            decimal_value(row["gross_unit_cost"]),
            decimal_value(row["reference_price"]),
        )

    def update_calculation(
        self,
        item_id: int,
        *,
        profile_id: str,
        previous_cost: Decimal | None,
        previous_price: Decimal | None,
        suggested_price: Decimal | None,
        calculation_valid: bool,
        conflict_pending: bool,
        warnings: str,
    ) -> None:
        now = self._now()
        with self._connect() as connection:
            movement = connection.execute(
                """
                SELECT m.* FROM movements m
                JOIN items i ON i.movement_id = m.id
                WHERE i.id = ?
                """,
                (item_id,),
            ).fetchone()
            if movement is None:
                raise ValueError("Item do histórico não encontrado.")
            if movement["status"] == "finalized":
                raise ValueError("Não é possível recalcular uma movimentação finalizada.")
            connection.execute(
                """
                UPDATE items
                SET profile_id = ?, previous_cost = ?, previous_price = ?,
                    suggested_price = ?, calculation_valid = ?,
                    conflict_pending = ?, warnings = ?,
                    approved_price = NULL, decision = 'pending'
                WHERE id = ?
                """,
                (
                    profile_id,
                    str(previous_cost) if previous_cost is not None else None,
                    str(previous_price) if previous_price is not None else None,
                    str(suggested_price) if suggested_price is not None else None,
                    int(calculation_valid),
                    int(conflict_pending),
                    warnings,
                    item_id,
                ),
            )
            connection.execute(
                "UPDATE movements SET status = 'review', updated_at = ? WHERE id = ?",
                (now, int(movement["id"])),
            )

    def decide_item(
        self,
        item_id: int,
        approved_price: Decimal,
        decision: str,
    ) -> None:
        if decision not in ITEM_DECISIONS - {"pending"}:
            raise ValueError("Decisão de preço inválida.")
        price = money(approved_price)
        if price < 0:
            raise ValueError("O preço aprovado não pode ser negativo.")
        now = self._now()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT i.*, m.status
                FROM items i
                JOIN movements m ON m.id = i.movement_id
                WHERE i.id = ?
                """,
                (item_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Item do histórico não encontrado.")
            if row["status"] == "finalized":
                raise ValueError("A movimentação está finalizada.")
            if not row["calculation_valid"] or row["conflict_pending"]:
                raise ValueError("Resolva o cálculo e o conflito fiscal antes de aprovar.")
            connection.execute(
                """
                UPDATE items
                SET approved_price = ?, decision = ?
                WHERE id = ?
                """,
                (str(price), decision, item_id),
            )
            connection.execute(
                "UPDATE movements SET updated_at = ? WHERE id = ?",
                (now, int(row["movement_id"])),
            )
            self._log_event(
                connection,
                int(row["movement_id"]),
                "price_decided",
                f"Item {item_id}: {decision}, preço {price}.",
            )

    def delete_document(self, document_id: int) -> None:
        now = self._now()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT d.*, m.status
                FROM documents d
                JOIN movements m ON m.id = d.movement_id
                WHERE d.id = ?
                """,
                (document_id,),
            ).fetchone()
            if row is None:
                raise ValueError("XML vinculado não encontrado.")
            if row["status"] == "finalized":
                raise ValueError("Não é possível remover XML de uma movimentação finalizada.")
            connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            connection.execute(
                """
                UPDATE items
                SET previous_cost = NULL, previous_price = NULL,
                    suggested_price = NULL, approved_price = NULL,
                    decision = 'pending', calculation_valid = 0,
                    conflict_pending = 0,
                    warnings = ''
                WHERE movement_id = ?
                """,
                (int(row["movement_id"]),),
            )
            connection.execute(
                """
                UPDATE movements
                SET calculation_snapshot = '', status = 'review', updated_at = ?
                WHERE id = ?
                """,
                (now, int(row["movement_id"])),
            )
            self._log_event(
                connection,
                int(row["movement_id"]),
                "document_removed",
                str(row["source_name"]),
            )

    def save_calculation_snapshot(self, movement_id: int, snapshot: str) -> None:
        with self._connect() as connection:
            movement = connection.execute(
                "SELECT status FROM movements WHERE id = ?",
                (movement_id,),
            ).fetchone()
            if movement is None:
                raise ValueError("Movimentação não encontrada.")
            if movement["status"] == "finalized":
                raise ValueError("A movimentação está finalizada.")
            connection.execute(
                """
                UPDATE movements
                SET calculation_snapshot = ?, updated_at = ?
                WHERE id = ?
                """,
                (snapshot, self._now(), movement_id),
            )

    def readiness(self, movement_id: int) -> dict[str, int]:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    COUNT(*) AS item_count,
                    SUM(CASE WHEN calculation_valid = 0 THEN 1 ELSE 0 END)
                        AS invalid_count,
                    SUM(CASE WHEN conflict_pending = 1 THEN 1 ELSE 0 END)
                        AS conflict_count,
                    SUM(CASE WHEN decision = 'pending' THEN 1 ELSE 0 END)
                        AS pending_count
                FROM items
                WHERE movement_id = ?
                """,
                (movement_id,),
            ).fetchone()
            inconsistent = connection.execute(
                """
                SELECT COUNT(*) AS count
                FROM (
                    SELECT product_key
                    FROM items
                    WHERE movement_id = ? AND approved_price IS NOT NULL
                    GROUP BY product_key
                    HAVING COUNT(DISTINCT approved_price) > 1
                )
                """,
                (movement_id,),
            ).fetchone()
        assert row is not None
        result = {key: int(row[key] or 0) for key in row.keys()}
        result["inconsistent_count"] = int(inconsistent["count"] or 0)
        return result

    def finalize(self, movement_id: int) -> HistoryMovement:
        readiness = self.readiness(movement_id)
        if readiness["item_count"] == 0:
            raise ValueError("Vincule ao menos um produto antes de finalizar.")
        if readiness["invalid_count"]:
            raise ValueError("Existem cálculos inválidos.")
        if readiness["conflict_count"]:
            raise ValueError("Existem conflitos fiscais pendentes.")
        if readiness["pending_count"]:
            raise ValueError("Existem preços aguardando decisão do usuário.")
        if readiness["inconsistent_count"]:
            raise ValueError(
                "O mesmo produto possui preços definidos diferentes nesta data."
            )
        now = self._now()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM movements WHERE id = ?",
                (movement_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Movimentação não encontrada.")
            if not row["calculation_snapshot"]:
                raise ValueError("Recalcule a movimentação antes de finalizá-la.")
            connection.execute(
                """
                UPDATE movements
                SET status = 'finalized', finalized_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (now, now, movement_id),
            )
            self._save_revision_snapshot(
                connection,
                movement_id,
                int(row["revision"]),
                "finalized",
            )
            self._log_event(
                connection,
                movement_id,
                "movement_finalized",
                f"Revisão {int(row['revision'])}.",
            )
        movement = self.get_movement(movement_id)
        assert movement is not None
        return movement

    def reopen(self, movement_id: int) -> HistoryMovement:
        now = self._now()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM movements WHERE id = ?",
                (movement_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Movimentação não encontrada.")
            if row["status"] != "finalized":
                raise ValueError("Somente uma movimentação finalizada pode ser reaberta.")
            revision = int(row["revision"]) + 1
            connection.execute(
                """
                UPDATE movements
                SET status = 'review', revision = ?, finalized_at = '',
                    updated_at = ?
                WHERE id = ?
                """,
                (revision, now, movement_id),
            )
            self._log_event(
                connection,
                movement_id,
                "movement_reopened",
                f"Reaberta como revisão {revision}.",
            )
        movement = self.get_movement(movement_id)
        assert movement is not None
        return movement

    def later_finalized_dates(self, control_date: str) -> list[str]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT control_date FROM movements
                WHERE status = 'finalized' AND control_date > ?
                ORDER BY control_date
                """,
                (control_date,),
            ).fetchall()
        return [str(row["control_date"]) for row in rows]

    def events(self, movement_id: int) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT occurred_at, action, details
                FROM events
                WHERE movement_id = ?
                ORDER BY id
                """,
                (movement_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def revision_snapshots(self, movement_id: int) -> list[dict[str, object]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT revision, created_at, reason, snapshot_json
                FROM revision_snapshots
                WHERE movement_id = ?
                ORDER BY revision
                """,
                (movement_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _save_revision_snapshot(
        self,
        connection: sqlite3.Connection,
        movement_id: int,
        revision: int,
        reason: str,
    ) -> None:
        movement = connection.execute(
            "SELECT * FROM movements WHERE id = ?",
            (movement_id,),
        ).fetchone()
        documents = connection.execute(
            "SELECT * FROM documents WHERE movement_id = ? ORDER BY id",
            (movement_id,),
        ).fetchall()
        items = connection.execute(
            "SELECT * FROM items WHERE movement_id = ? ORDER BY id",
            (movement_id,),
        ).fetchall()
        snapshot = json.dumps(
            {
                "movement": dict(movement) if movement is not None else {},
                "documents": [dict(row) for row in documents],
                "items": [dict(row) for row in items],
            },
            ensure_ascii=False,
            indent=2,
        )
        connection.execute(
            """
            INSERT OR REPLACE INTO revision_snapshots (
                movement_id, revision, created_at, reason, snapshot_json
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (movement_id, revision, self._now(), reason, snapshot),
        )

    def _log_event(
        self,
        connection: sqlite3.Connection,
        movement_id: int,
        action: str,
        details: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO events (movement_id, occurred_at, action, details)
            VALUES (?, ?, ?, ?)
            """,
            (movement_id, self._now(), action, details),
        )
