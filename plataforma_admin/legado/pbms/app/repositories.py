"""
PBMS Tracker — Data Access Objects & Repository Layer
Headless data access layer providing parameterized, indexed, and transaction-safe
queries for products, suppliers, pending queue items, history, and settings.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Dict, List, Optional

from .models import (
    AppSettings,
    PendingItem,
    Product,
    ReceivedHistory,
    Supplier,
)


def escape_like(s: str) -> str:
    """
    Escapes SQLite LIKE wildcards (% and _) and backslash escape characters.
    """
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ============================================================================
# 1. ProductRepository
# ============================================================================

class ProductRepository:
    """
    Data Access Object for products table.
    Provides CRUD, parameterized multi-field search, and idempotent upsert.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def _row_to_product(self, row: sqlite3.Row) -> Product:
        return Product(
            code=row["code"],
            ean=row["ean"] or "",
            description=row["description"],
            active_principle=row["active_principle"] or "",
            manufacturer=row["manufacturer"] or "",
            purchase_price=float(row["purchase_price"] or 0.0),
            sale_price=float(row["sale_price"] or 0.0),
            ms_registry=row["ms_registry"] or "",
            created_at=row["created_at"] if "created_at" in row.keys() else "",
            updated_at=row["updated_at"] if "updated_at" in row.keys() else "",
        )

    def get_by_code(self, code: int) -> Optional[Product]:
        """
        Retrieves a product by primary key code. Returns None if not found.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT code, ean, description, active_principle, manufacturer,
                   purchase_price, sale_price, ms_registry, created_at, updated_at
            FROM products
            WHERE code = ?
            """,
            (code,),
        )
        row = cursor.fetchone()
        return self._row_to_product(row) if row else None

    def get_by_ean(self, ean: str) -> Optional[Product]:
        """
        Retrieves a product by exact EAN barcode. Returns None if not found.
        """
        cleaned_ean = ean.strip()
        if not cleaned_ean:
            return None
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT code, ean, description, active_principle, manufacturer,
                   purchase_price, sale_price, ms_registry, created_at, updated_at
            FROM products
            WHERE ean = ?
            """,
            (cleaned_ean,),
        )
        row = cursor.fetchone()
        return self._row_to_product(row) if row else None

    def search(self, query: str, limit: int = 50) -> List[Product]:
        """
        Multi-field search across description, active_principle, ean, code, and manufacturer.
        Supports multi-term AND matching with relevance ordering.
        """
        cleaned = query.strip()
        if not cleaned:
            return self.list_all(limit=limit)

        terms = [t for t in cleaned.split() if t]
        if not terms:
            return self.list_all(limit=limit)

        clauses = []
        params: List[Any] = []

        for term in terms:
            escaped = escape_like(term)
            pattern = f"%{escaped}%"
            clauses.append(
                """(
                    description LIKE ? ESCAPE '\\'
                    OR active_principle LIKE ? ESCAPE '\\'
                    OR ean LIKE ? ESCAPE '\\'
                    OR CAST(code AS TEXT) LIKE ? ESCAPE '\\'
                    OR manufacturer LIKE ? ESCAPE '\\'
                )"""
            )
            params.extend([pattern, pattern, pattern, pattern, pattern])

        where_clause = " AND ".join(clauses)

        # Relevance ranking: exact EAN -> exact Code -> starts with description -> description contains
        order_params: List[Any] = [cleaned, cleaned, f"{escape_like(cleaned)}%", f"%{escape_like(cleaned)}%"]

        sql = f"""
            SELECT code, ean, description, active_principle, manufacturer,
                   purchase_price, sale_price, ms_registry, created_at, updated_at
            FROM products
            WHERE {where_clause}
            ORDER BY
                CASE
                    WHEN ean = ? THEN 0
                    WHEN CAST(code AS TEXT) = ? THEN 1
                    WHEN description LIKE ? ESCAPE '\\' THEN 2
                    WHEN description LIKE ? ESCAPE '\\' THEN 3
                    ELSE 4
                END,
                description COLLATE NOCASE ASC, code ASC
            LIMIT ?
        """

        full_params = params + order_params + [limit]
        cursor = self.conn.cursor()
        cursor.execute(sql, full_params)
        return [self._row_to_product(row) for row in cursor.fetchall()]

    def list_all(self, limit: int = 500, offset: int = 0) -> List[Product]:
        """
        Lists all products ordered by description with pagination.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT code, ean, description, active_principle, manufacturer,
                   purchase_price, sale_price, ms_registry, created_at, updated_at
            FROM products
            ORDER BY description COLLATE NOCASE ASC, code ASC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        return [self._row_to_product(row) for row in cursor.fetchall()]

    def count(self) -> int:
        """
        Returns total number of registered products.
        """
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM products")
        row = cursor.fetchone()
        return row[0] if row else 0

    def create(self, product: Product, commit: bool = True) -> Product:
        """
        Inserts a new product. If product.code is 0 or None, SQLite auto-generates it.
        """
        cursor = self.conn.cursor()
        if product.code:
            cursor.execute(
                """
                INSERT INTO products (
                    code, ean, description, active_principle, manufacturer,
                    purchase_price, sale_price, ms_registry, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?,
                          COALESCE(NULLIF(?, ''), strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
                          strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
                """,
                (
                    product.code,
                    product.ean or None,
                    product.description,
                    product.active_principle or None,
                    product.manufacturer or None,
                    product.purchase_price,
                    product.sale_price,
                    product.ms_registry or None,
                    product.created_at,
                ),
            )
        else:
            cursor.execute(
                """
                INSERT INTO products (
                    ean, description, active_principle, manufacturer,
                    purchase_price, sale_price, ms_registry, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?,
                          COALESCE(NULLIF(?, ''), strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
                          strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
                """,
                (
                    product.ean or None,
                    product.description,
                    product.active_principle or None,
                    product.manufacturer or None,
                    product.purchase_price,
                    product.sale_price,
                    product.ms_registry or None,
                    product.created_at,
                ),
            )
            product.code = cursor.lastrowid

        if commit:
            self.conn.commit()
        return product

    def upsert(self, product: Product, commit: bool = True) -> Product:
        """
        Inserts or updates a product on conflict of primary key (code).
        Essential for idempotent XLSX spreadsheet re-imports.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO products (
                code, ean, description, active_principle, manufacturer,
                purchase_price, sale_price, ms_registry, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?,
                      COALESCE(NULLIF(?, ''), strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
                      strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
            ON CONFLICT(code) DO UPDATE SET
                ean = excluded.ean,
                description = excluded.description,
                active_principle = excluded.active_principle,
                manufacturer = excluded.manufacturer,
                purchase_price = excluded.purchase_price,
                sale_price = excluded.sale_price,
                ms_registry = excluded.ms_registry,
                updated_at = strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime');
            """,
            (
                product.code,
                product.ean or None,
                product.description,
                product.active_principle or None,
                product.manufacturer or None,
                product.purchase_price,
                product.sale_price,
                product.ms_registry or None,
                product.created_at,
            ),
        )
        if commit:
            self.conn.commit()
        return product

    def upsert_many(self, products: List[Product], commit: bool = True) -> int:
        """
        Batch upserts multiple products efficiently using executemany.
        """
        if not products:
            return 0
        cursor = self.conn.cursor()
        param_list = [
            (
                p.code,
                p.ean or None,
                p.description,
                p.active_principle or None,
                p.manufacturer or None,
                p.purchase_price,
                p.sale_price,
                p.ms_registry or None,
                p.created_at,
            )
            for p in products
        ]
        cursor.executemany(
            """
            INSERT INTO products (
                code, ean, description, active_principle, manufacturer,
                purchase_price, sale_price, ms_registry, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?,
                      COALESCE(NULLIF(?, ''), strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
                      strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
            ON CONFLICT(code) DO UPDATE SET
                ean = excluded.ean,
                description = excluded.description,
                active_principle = excluded.active_principle,
                manufacturer = excluded.manufacturer,
                purchase_price = excluded.purchase_price,
                sale_price = excluded.sale_price,
                ms_registry = excluded.ms_registry,
                updated_at = strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime');
            """,
            param_list,
        )
        if commit:
            self.conn.commit()
        return len(products)

    def update(self, product: Product, commit: bool = True) -> bool:
        """
        Updates an existing product. Returns True if row was updated.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            UPDATE products
            SET ean = ?,
                description = ?,
                active_principle = ?,
                manufacturer = ?,
                purchase_price = ?,
                sale_price = ?,
                ms_registry = ?,
                updated_at = strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')
            WHERE code = ?
            """,
            (
                product.ean or None,
                product.description,
                product.active_principle or None,
                product.manufacturer or None,
                product.purchase_price,
                product.sale_price,
                product.ms_registry or None,
                product.code,
            ),
        )
        if commit:
            self.conn.commit()
        return cursor.rowcount > 0

    def delete(self, code: int, commit: bool = True) -> bool:
        """
        Deletes a product by code.
        Raises sqlite3.IntegrityError if referenced in pending_items or received_history.
        """
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM products WHERE code = ?", (code,))
        if commit:
            self.conn.commit()
        return cursor.rowcount > 0


# ============================================================================
# 2. SupplierRepository
# ============================================================================

class SupplierRepository:
    """
    Data Access Object for suppliers table.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def _row_to_supplier(self, row: sqlite3.Row) -> Supplier:
        return Supplier(
            id=row["id"],
            name=row["name"],
            contact=row["contact"] or "",
            notes=row["notes"] or "",
            created_at=row["created_at"] if "created_at" in row.keys() else "",
        )

    def get_by_id(self, supplier_id: int) -> Optional[Supplier]:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT id, name, contact, notes, created_at FROM suppliers WHERE id = ?",
            (supplier_id,),
        )
        row = cursor.fetchone()
        return self._row_to_supplier(row) if row else None

    def get_by_name(self, name: str) -> Optional[Supplier]:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT id, name, contact, notes, created_at FROM suppliers WHERE name = ? COLLATE NOCASE",
            (name.strip(),),
        )
        row = cursor.fetchone()
        return self._row_to_supplier(row) if row else None

    def search(self, query: str, limit: int = 50) -> List[Supplier]:
        cleaned = query.strip()
        if not cleaned:
            return self.list_all(limit=limit)
        pattern = f"%{escape_like(cleaned)}%"
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT id, name, contact, notes, created_at
            FROM suppliers
            WHERE name LIKE ? ESCAPE '\\' OR contact LIKE ? ESCAPE '\\'
            ORDER BY name COLLATE NOCASE ASC
            LIMIT ?
            """,
            (pattern, pattern, limit),
        )
        return [self._row_to_supplier(row) for row in cursor.fetchall()]

    def list_all(self, limit: int = 500, offset: int = 0) -> List[Supplier]:
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT id, name, contact, notes, created_at
            FROM suppliers
            ORDER BY name COLLATE NOCASE ASC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        )
        return [self._row_to_supplier(row) for row in cursor.fetchall()]

    def count(self) -> int:
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM suppliers")
        row = cursor.fetchone()
        return row[0] if row else 0

    def create(self, supplier: Supplier, commit: bool = True) -> Supplier:
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO suppliers (name, contact, notes, created_at)
            VALUES (?, ?, ?, COALESCE(NULLIF(?, ''), strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')))
            """,
            (
                supplier.name.strip(),
                supplier.contact or None,
                supplier.notes or None,
                supplier.created_at,
            ),
        )
        supplier.id = cursor.lastrowid
        if commit:
            self.conn.commit()
        return supplier

    def update(self, supplier: Supplier, commit: bool = True) -> bool:
        cursor = self.conn.cursor()
        cursor.execute(
            """
            UPDATE suppliers
            SET name = ?, contact = ?, notes = ?
            WHERE id = ?
            """,
            (
                supplier.name.strip(),
                supplier.contact or None,
                supplier.notes or None,
                supplier.id,
            ),
        )
        if commit:
            self.conn.commit()
        return cursor.rowcount > 0

    def delete(self, supplier_id: int, commit: bool = True) -> bool:
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM suppliers WHERE id = ?", (supplier_id,))
        if commit:
            self.conn.commit()
        return cursor.rowcount > 0


# ============================================================================
# 3. PendingItemRepository
# ============================================================================

class PendingItemRepository:
    """
    Data Access Object for pending_items table.
    Powers the Dashboard (R1) with JOIN queries to hydrate product data.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def _row_to_pending_item(self, row: sqlite3.Row) -> PendingItem:
        product = None
        if "p_code" in row.keys() and row["p_code"] is not None:
            product = Product(
                code=row["p_code"],
                ean=row["p_ean"] or "",
                description=row["p_description"] or "",
                active_principle=row["p_active_principle"] or "",
                manufacturer=row["p_manufacturer"] or "",
                purchase_price=float(row["p_purchase_price"] or 0.0),
                sale_price=float(row["p_sale_price"] or 0.0),
                ms_registry=row["p_ms_registry"] or "",
                created_at=row["p_created_at"] if "p_created_at" in row.keys() else "",
                updated_at=row["p_updated_at"] if "p_updated_at" in row.keys() else "",
            )

        return PendingItem(
            id=row["id"],
            product_code=row["product_code"],
            product=product,
            quantity=int(row["quantity"]) if ("quantity" in row.keys() and row["quantity"] is not None) else 1,
            added_at=row["added_at"],
            status=row["status"],
            notes=row["notes"] or "",
            created_at=row["created_at"] if "created_at" in row.keys() else "",
        )

    def add(self, item: PendingItem, commit: bool = True) -> PendingItem:
        """
        Adds a product to the pending queue with status 'pending'.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO pending_items (product_code, quantity, added_at, status, notes, created_at)
            VALUES (?,
                    ?,
                    COALESCE(NULLIF(?, ''), strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
                    COALESCE(NULLIF(?, ''), 'pending'),
                    ?,
                    COALESCE(NULLIF(?, ''), strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')))
            """,
            (
                item.product_code,
                item.quantity,
                item.added_at,
                item.status,
                item.notes or None,
                getattr(item, "created_at", None) or item.added_at,
            ),
        )
        item.id = cursor.lastrowid

        # Hydrate product relationship if not already attached
        if item.product is None:
            cursor.execute(
                """
                SELECT code, ean, description, active_principle, manufacturer,
                       purchase_price, sale_price, ms_registry, created_at, updated_at
                FROM products WHERE code = ?
                """,
                (item.product_code,),
            )
            p_row = cursor.fetchone()
            if p_row:
                item.product = Product(
                    code=p_row["code"],
                    ean=p_row["ean"] or "",
                    description=p_row["description"],
                    active_principle=p_row["active_principle"] or "",
                    manufacturer=p_row["manufacturer"] or "",
                    purchase_price=float(p_row["purchase_price"] or 0.0),
                    sale_price=float(p_row["sale_price"] or 0.0),
                    ms_registry=p_row["ms_registry"] or "",
                    created_at=p_row["created_at"],
                    updated_at=p_row["updated_at"],
                )

        if commit:
            self.conn.commit()
        return item

    def get_by_id(self, item_id: int) -> Optional[PendingItem]:
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT
                pi.id, pi.product_code, COALESCE(pi.quantity, 1) AS quantity,
                pi.added_at, pi.status, pi.notes, pi.created_at,
                p.code AS p_code, p.ean AS p_ean, p.description AS p_description,
                p.active_principle AS p_active_principle, p.manufacturer AS p_manufacturer,
                p.purchase_price AS p_purchase_price, p.sale_price AS p_sale_price,
                p.ms_registry AS p_ms_registry, p.created_at AS p_created_at, p.updated_at AS p_updated_at
            FROM pending_items pi
            JOIN products p ON pi.product_code = p.code
            WHERE pi.id = ?
            """,
            (item_id,),
        )
        row = cursor.fetchone()
        return self._row_to_pending_item(row) if row else None

    def list_pending(self) -> List[PendingItem]:
        """
        Lists all items currently awaiting receipt ('pending' or 'aguardando_recebimento').
        Ordered by added_at ASC so oldest items appear first.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT
                pi.id, pi.product_code, COALESCE(pi.quantity, 1) AS quantity,
                pi.added_at, pi.status, pi.notes, pi.created_at,
                p.code AS p_code, p.ean AS p_ean, p.description AS p_description,
                p.active_principle AS p_active_principle, p.manufacturer AS p_manufacturer,
                p.purchase_price AS p_purchase_price, p.sale_price AS p_sale_price,
                p.ms_registry AS p_ms_registry, p.created_at AS p_created_at, p.updated_at AS p_updated_at
            FROM pending_items pi
            JOIN products p ON pi.product_code = p.code
            WHERE pi.status IN ('pending', 'aguardando_recebimento')
            ORDER BY pi.added_at ASC
            """
        )
        return [self._row_to_pending_item(row) for row in cursor.fetchall()]

    def list_all(self, limit: int = 500, offset: int = 0, status: Optional[str] = None) -> List[PendingItem]:
        cursor = self.conn.cursor()
        if status:
            cursor.execute(
                """
                SELECT
                    pi.id, pi.product_code, pi.quantity, pi.added_at, pi.status, pi.notes, pi.created_at,
                    p.code AS p_code, p.ean AS p_ean, p.description AS p_description,
                    p.active_principle AS p_active_principle, p.manufacturer AS p_manufacturer,
                    p.purchase_price AS p_purchase_price, p.sale_price AS p_sale_price,
                    p.ms_registry AS p_ms_registry, p.created_at AS p_created_at, p.updated_at AS p_updated_at
                FROM pending_items pi
                JOIN products p ON pi.product_code = p.code
                WHERE pi.status = ?
                ORDER BY pi.added_at DESC
                LIMIT ? OFFSET ?
                """,
                (status, limit, offset),
            )
        else:
            cursor.execute(
                """
                SELECT
                    pi.id, pi.product_code, pi.quantity, pi.added_at, pi.status, pi.notes, pi.created_at,
                    p.code AS p_code, p.ean AS p_ean, p.description AS p_description,
                    p.active_principle AS p_active_principle, p.manufacturer AS p_manufacturer,
                    p.purchase_price AS p_purchase_price, p.sale_price AS p_sale_price,
                    p.ms_registry AS p_ms_registry, p.created_at AS p_created_at, p.updated_at AS p_updated_at
                FROM pending_items pi
                JOIN products p ON pi.product_code = p.code
                ORDER BY pi.added_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            )
        return [self._row_to_pending_item(row) for row in cursor.fetchall()]

    def update_status(self, item_id: int, status: str, notes: Optional[str] = None, commit: bool = True, expected_status: Optional[str] = None) -> bool:
        """
        Updates the status ('pending', 'received', 'cancelled') of a pending item.
        """
        cursor = self.conn.cursor()
        assignments = "status = ?" + (", notes = ?" if notes is not None else "")
        params = [status] + ([notes] if notes is not None else []) + [item_id]
        condition = ""
        if expected_status is not None:
            condition = " AND status = ?"
            params.append(expected_status)
        cursor.execute(f"UPDATE pending_items SET {assignments} WHERE id = ?{condition}", params)
        if commit:
            self.conn.commit()
        return cursor.rowcount > 0

    def delete(self, item_id: int, commit: bool = True) -> bool:
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM pending_items WHERE id = ?", (item_id,))
        if commit:
            self.conn.commit()
        return cursor.rowcount > 0

    def count_pending(self) -> int:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM pending_items WHERE status IN ('pending', 'aguardando_recebimento')"
        )
        row = cursor.fetchone()
        return row[0] if row else 0


# ============================================================================
# 4. ReceivedHistoryRepository
# ============================================================================

class ReceivedHistoryRepository:
    """
    Data Access Object for received_history table.
    Audit log of fulfilled PBM items with supplier and wait days.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def _row_to_history(self, row: sqlite3.Row) -> ReceivedHistory:
        product = None
        if "p_code" in row.keys() and row["p_code"] is not None:
            product = Product(
                code=row["p_code"],
                ean=row["p_ean"] or "",
                description=row["p_description"] or "",
                active_principle=row["p_active_principle"] or "",
                manufacturer=row["p_manufacturer"] or "",
                purchase_price=float(row["p_purchase_price"] or 0.0),
                sale_price=float(row["p_sale_price"] or 0.0),
                ms_registry=row["p_ms_registry"] or "",
            )

        supplier_name = row["supplier_name"] if "supplier_name" in row.keys() and row["supplier_name"] else ""

        return ReceivedHistory(
            id=row["id"],
            pending_item_id=row["pending_item_id"],
            product_code=row["product_code"],
            supplier_id=row["supplier_id"],
            added_at=row["added_at"],
            received_at=row["received_at"],
            wait_days=int(row["wait_days"] or 0),
            notes=row["notes"] or "",
            product=product,
            supplier_name=supplier_name,
            quantity=row["quantity"],
        )

    def add(self, history: ReceivedHistory, commit: bool = True) -> ReceivedHistory:
        """
        Adds a record to received history.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO received_history (
                pending_item_id, product_code, supplier_id, quantity, added_at, received_at, wait_days, notes
            ) VALUES (?, ?, ?, ?, ?,
                      COALESCE(NULLIF(?, ''), strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
                      ?, ?)
            """,
            (
                history.pending_item_id,
                history.product_code,
                history.supplier_id,
                history.quantity,
                history.added_at,
                history.received_at,
                history.wait_days,
                history.notes or None,
            ),
        )
        history.id = cursor.lastrowid
        if commit:
            self.conn.commit()
        return history

    def get_by_id(self, history_id: int) -> Optional[ReceivedHistory]:
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT
                rh.id, rh.pending_item_id, rh.product_code, rh.supplier_id, rh.quantity,
                rh.added_at, rh.received_at, rh.wait_days, rh.notes,
                p.code AS p_code, p.ean AS p_ean, p.description AS p_description,
                p.active_principle AS p_active_principle, p.manufacturer AS p_manufacturer,
                p.purchase_price AS p_purchase_price, p.sale_price AS p_sale_price,
                p.ms_registry AS p_ms_registry,
                s.name AS supplier_name
            FROM received_history rh
            JOIN products p ON rh.product_code = p.code
            LEFT JOIN suppliers s ON rh.supplier_id = s.id
            WHERE rh.id = ?
            """,
            (history_id,),
        )
        row = cursor.fetchone()
        return self._row_to_history(row) if row else None

    def list_history(self, limit: int = 100, offset: int = 0, query: str = "") -> List[ReceivedHistory]:
        """
        Lists reception history ordered by received_at DESC with joined product and supplier.
        """
        cursor = self.conn.cursor()
        pattern = f"%{escape_like(query.strip())}%"
        cursor.execute(
            """
            SELECT
                rh.id, rh.pending_item_id, rh.product_code, rh.supplier_id, rh.quantity,
                rh.added_at, rh.received_at, rh.wait_days, rh.notes,
                p.code AS p_code, p.ean AS p_ean, p.description AS p_description,
                p.active_principle AS p_active_principle, p.manufacturer AS p_manufacturer,
                p.purchase_price AS p_purchase_price, p.sale_price AS p_sale_price,
                p.ms_registry AS p_ms_registry,
                s.name AS supplier_name
            FROM received_history rh
            JOIN products p ON rh.product_code = p.code
            LEFT JOIN suppliers s ON rh.supplier_id = s.id
            WHERE (? = '' OR p.description LIKE ? ESCAPE '\\'
                   OR CAST(rh.product_code AS TEXT) LIKE ? ESCAPE '\\'
                   OR s.name LIKE ? ESCAPE '\\' OR rh.notes LIKE ? ESCAPE '\\')
            ORDER BY rh.received_at DESC, rh.id DESC
            LIMIT ? OFFSET ?
            """,
            (query.strip(), pattern, pattern, pattern, pattern, limit, offset),
        )
        return [self._row_to_history(row) for row in cursor.fetchall()]

    def delete(self, history_id: int, commit: bool = True) -> bool:
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM received_history WHERE id = ?", (history_id,))
        if commit:
            self.conn.commit()
        return cursor.rowcount > 0

    def count(self) -> int:
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM received_history")
        row = cursor.fetchone()
        return row[0] if row else 0


# ============================================================================
# 5. SettingsRepository
# ============================================================================

class SettingsRepository:
    """
    Data Access Object for settings key-value persistence.
    Provides type-safe access to AppSettings dataclass.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        cursor = self.conn.cursor()
        cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        if row is None:
            return default
        return row["value"] if isinstance(row, sqlite3.Row) else row[0]

    def set(self, key: str, value: Any, commit: bool = True) -> None:
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value;
            """,
            (key, str(value)),
        )
        if commit:
            self.conn.commit()

    def get_all(self) -> Dict[str, str]:
        cursor = self.conn.cursor()
        cursor.execute("SELECT key, value FROM settings")
        rows = cursor.fetchall()
        result: Dict[str, str] = {}
        for r in rows:
            if isinstance(r, sqlite3.Row):
                result[r["key"]] = r["value"]
            else:
                result[r[0]] = r[1]
        return result

    def save_all(self, settings_dict: Dict[str, Any], commit: bool = True) -> None:
        if not settings_dict:
            return
        cursor = self.conn.cursor()
        items = [(k, str(v)) for k, v in settings_dict.items()]
        cursor.executemany(
            """
            INSERT INTO settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value;
            """,
            items,
        )
        if commit:
            self.conn.commit()

    def get_app_settings(self) -> AppSettings:
        """
        Loads all persisted configuration keys into an AppSettings dataclass instance.
        """
        data = self.get_all()
        return AppSettings(
            theme=data.get("theme", "light"),
            accent_color=data.get("accent_color", "#2563EB"),
            font_size=int(data.get("font_size", 10)),
            window_width=int(data.get("window_width", 1100)),
            window_height=int(data.get("window_height", 750)),
            window_maximized=(data.get("window_maximized", "0") in ("1", "true", "True")),
        )

    def save_app_settings(self, settings: AppSettings, commit: bool = True) -> None:
        """
        Persists an AppSettings dataclass instance into the settings table.
        """
        settings_dict = {
            "theme": settings.theme,
            "accent_color": settings.accent_color,
            "font_size": str(settings.font_size),
            "window_width": str(settings.window_width),
            "window_height": str(settings.window_height),
            "window_maximized": "1" if settings.window_maximized else "0",
        }
        self.save_all(settings_dict, commit=commit)
