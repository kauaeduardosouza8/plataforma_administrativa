"""
PBMS Tracker — Core Application & Domain Layer
Headless business domain, SQLite database engine, data models, and repositories.
Completely decoupled from presentation (0% Qt dependency).
"""

from __future__ import annotations

from .database import (
    DEFAULT_DB_DIR,
    DEFAULT_DB_PATH,
    SCHEMA_DDL,
    configure_connection,
    get_connection,
    get_db_context,
    init_db,
    resolve_db_path,
    transaction,
)
from .models import (
    STATUS_CANCELLED,
    STATUS_PENDING,
    STATUS_RECEIVED,
    STATUS_WAITING,
    VALID_STATUSES,
    AppSettings,
    ImportResult,
    PendingItem,
    Product,
    ReceivedHistory,
    Supplier,
    format_currency_br,
    normalize_status,
    parse_iso_datetime,
    sanitize_ean,
    sanitize_ms_registry,
)
from .repositories import (
    PendingItemRepository,
    ProductRepository,
    ReceivedHistoryRepository,
    SettingsRepository,
    SupplierRepository,
    escape_like,
)

__all__ = [
    # Database
    "DEFAULT_DB_DIR",
    "DEFAULT_DB_PATH",
    "SCHEMA_DDL",
    "resolve_db_path",
    "configure_connection",
    "get_connection",
    "init_db",
    "get_db_context",
    "transaction",
    # Models
    "Product",
    "Supplier",
    "PendingItem",
    "ReceivedHistory",
    "AppSettings",
    "ImportResult",
    "STATUS_PENDING",
    "STATUS_WAITING",
    "STATUS_RECEIVED",
    "STATUS_CANCELLED",
    "VALID_STATUSES",
    "normalize_status",
    "format_currency_br",
    "sanitize_ean",
    "sanitize_ms_registry",
    "parse_iso_datetime",
    # Repositories
    "ProductRepository",
    "SupplierRepository",
    "PendingItemRepository",
    "ReceivedHistoryRepository",
    "SettingsRepository",
    "escape_like",
]
