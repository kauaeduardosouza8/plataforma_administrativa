"""
PBMS Tracker — SQLite Database Engine & Connection Management
Clean architecture data layer with stdlib sqlite3, WAL mode, foreign keys,
idempotent migrations, and transaction context managers.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional, Union

from .paths import DATA_DIR, DB_PATH

DEFAULT_DB_DIR = DATA_DIR
DEFAULT_DB_PATH = DB_PATH

# Complete idempotent schema DDL
SCHEMA_DDL = """
-- 1. Enable Foreign Key Enforcement
PRAGMA foreign_keys = ON;

-- 2. Products Master Catalog
CREATE TABLE IF NOT EXISTS products (
    code INTEGER PRIMARY KEY,
    ean TEXT,
    description TEXT NOT NULL,
    active_principle TEXT,
    manufacturer TEXT,
    purchase_price REAL NOT NULL DEFAULT 0.0 CHECK(purchase_price >= 0.0),
    sale_price REAL NOT NULL DEFAULT 0.0 CHECK(sale_price >= 0.0),
    ms_registry TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_products_ean ON products(ean);
CREATE INDEX IF NOT EXISTS idx_products_description ON products(description COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_products_active_principle ON products(active_principle COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_products_manufacturer ON products(manufacturer COLLATE NOCASE);

-- 3. Suppliers Master Catalog
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    contact TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_suppliers_name ON suppliers(name COLLATE NOCASE);

-- 4. Pending Queue (Aguardando Recebimento)
CREATE TABLE IF NOT EXISTS pending_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_code INTEGER NOT NULL REFERENCES products(code) ON DELETE RESTRICT,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK(quantity >= 1),
    added_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'received', 'cancelled')),
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_pending_status ON pending_items(status);
CREATE INDEX IF NOT EXISTS idx_pending_product ON pending_items(product_code);
CREATE INDEX IF NOT EXISTS idx_pending_added_at ON pending_items(added_at);

-- 5. Received History (Audit Log of Fulfilled PBM Items)
CREATE TABLE IF NOT EXISTS received_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pending_item_id INTEGER REFERENCES pending_items(id) ON DELETE SET NULL,
    product_code INTEGER NOT NULL REFERENCES products(code) ON DELETE RESTRICT,
    supplier_id INTEGER REFERENCES suppliers(id) ON DELETE SET NULL,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK(quantity >= 1),
    added_at TEXT NOT NULL,
    received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime')),
    wait_days INTEGER NOT NULL DEFAULT 0 CHECK(wait_days >= 0),
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_history_product ON received_history(product_code);
CREATE INDEX IF NOT EXISTS idx_history_supplier ON received_history(supplier_id);
CREATE INDEX IF NOT EXISTS idx_history_received_at ON received_history(received_at DESC);

-- 6. Application Settings Persistence
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY NOT NULL,
    value TEXT NOT NULL
);

-- Seed Default Settings (Idempotent: preserves existing user customizations)
INSERT OR IGNORE INTO settings (key, value) VALUES
    ('theme', 'light'),
    ('accent_color', '#2563EB'),
    ('font_size', '10'),
    ('window_width', '1100'),
    ('window_height', '750'),
    ('window_maximized', '0');
"""


def resolve_db_path(db_path: Optional[Union[str, Path]] = None) -> Union[str, Path]:
    """
    Resolves the provided database path to an absolute path or returns ':memory:'.
    Creates the destination directory if it does not already exist.
    """
    if db_path is None:
        target = DEFAULT_DB_PATH
    elif isinstance(db_path, str) and db_path == ":memory:":
        return ":memory:"
    else:
        target = Path(db_path).resolve()

    # Ensure enclosing directory exists for file databases
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def configure_connection(conn: sqlite3.Connection) -> sqlite3.Connection:
    """
    Applies standard PRAGMAs and row factory configuration to an open SQLite connection.
    - row_factory: sqlite3.Row for dict-like column access
    - foreign_keys = ON: Enables referential integrity enforcement
    - journal_mode = WAL: High concurrency for read/write without table locks
    - synchronous = NORMAL: Safe and fast write performance in WAL mode
    - busy_timeout = 5000: Prevents immediate locks by waiting up to 5s
    """
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")
    cursor.execute("PRAGMA journal_mode = WAL;")
    cursor.execute("PRAGMA synchronous = NORMAL;")
    cursor.execute("PRAGMA busy_timeout = 5000;")
    cursor.close()
    return conn


def get_connection(
    db_path: Optional[Union[str, Path]] = None,
    check_same_thread: bool = False,
    timeout: float = 5.0,
) -> sqlite3.Connection:
    """
    Factory function returning an open, configured sqlite3.Connection.
    Supports file paths, Path objects, None (uses default path), and ':memory:'.
    """
    target = resolve_db_path(db_path)
    conn = sqlite3.connect(
        str(target),
        timeout=timeout,
        check_same_thread=check_same_thread,
    )
    try:
        return configure_connection(conn)
    except Exception:
        conn.close()
        raise


def init_db(
    db_path: Optional[Union[str, Path]] = None,
    check_same_thread: bool = False,
) -> sqlite3.Connection:
    """
    Initializes the database schema idempotently.
    Creates all tables, indexes, and default settings if they do not exist.
    Returns the configured connection.
    """
    conn = get_connection(db_path=db_path, check_same_thread=check_same_thread)
    try:
        conn.executescript(SCHEMA_DDL)
        with conn:
            for table in ("pending_items", "received_history"):
                columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
                if "quantity" not in columns:
                    conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN quantity INTEGER NOT NULL "
                        "DEFAULT 1 CHECK(quantity >= 1)"
                    )
    except Exception:
        conn.close()
        raise
    return conn


@contextmanager
def get_db_context(
    db_path: Optional[Union[str, Path]] = None,
    check_same_thread: bool = False,
) -> Generator[sqlite3.Connection, None, None]:
    """
    Context manager that yields an open connection, commits on clean exit,
    rolls back on unhandled exceptions, and unconditionally closes the connection.
    """
    conn = get_connection(db_path=db_path, check_same_thread=check_same_thread)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Generator[sqlite3.Connection, None, None]:
    """
    Context manager for atomic transactions on an existing connection.
    Commits on success, rolls back on exception, leaves connection open.
    """
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
