"""
PBMS Tracker — Core Domain Models & Data Structures
Pure Python dataclasses for domain entities (0% Qt dependency).
Provides robust validation, sanitization, wait days calculation,
and roundtrip serialization (to_dict, from_dict, from_row).
"""

from __future__ import annotations

import re
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple, Union

# =====================================================================
# Canonical Status Constants
# =====================================================================
STATUS_PENDING = "pending"
STATUS_WAITING = "aguardando_recebimento"
STATUS_RECEIVED = "received"
STATUS_CANCELLED = "cancelled"

VALID_STATUSES = {
    STATUS_PENDING,
    STATUS_WAITING,
    STATUS_RECEIVED,
    STATUS_CANCELLED,
}


def normalize_status(status_str: Optional[str]) -> str:
    """
    Normalizes Portuguese and English queue status strings to canonical 'pending',
    'received', or 'cancelled'.
    """
    if not status_str:
        return STATUS_PENDING
    s = str(status_str).strip().lower()
    if s in ("pending", "aguardando_recebimento", "aguardando", "waiting"):
        return STATUS_PENDING
    if s in ("received", "recebido"):
        return STATUS_RECEIVED
    if s in ("cancelled", "canceled", "cancelado"):
        return STATUS_CANCELLED
    return STATUS_PENDING


# =====================================================================
# Sanitization & Formatting Helpers
# =====================================================================

def positive_integer(value: Any, label: str) -> int:
    """Reject fractional numbers and booleans instead of silently truncating."""
    try:
        number = int(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f"{label} deve ser um inteiro positivo.") from None
    if isinstance(value, bool) or number <= 0 or (isinstance(value, float) and value != number):
        raise ValueError(f"{label} deve ser um inteiro positivo.")
    return number
def sanitize_ean(raw_val: Any) -> str:
    """
    Sanitizes EAN barcodes from int, float, or string representations.
    Prevents scientific notation (e.g. 7.8966E+12) and trims whitespace.
    """
    if raw_val is None:
        return ""
    if isinstance(raw_val, float):
        if raw_val.is_integer():
            return str(int(raw_val)).strip()
        return f"{raw_val:.0f}".strip()
    return str(raw_val).strip()


def sanitize_ms_registry(raw_val: Any) -> str:
    """
    Sanitizes Ministry of Health (Anvisa) registration codes.
    Returns empty string if the value contains no numeric digits (e.g. ' .    .    .   - ').
    """
    if raw_val is None:
        return ""
    s = str(raw_val).strip()
    if not any(c.isdigit() for c in s):
        return ""
    return s


def parse_iso_datetime(dt_val: Union[str, datetime, date, None]) -> datetime:
    """
    Robust datetime parser handling ISO-8601, SQLite timestamps, and date strings.
    Defaults to datetime.now() on invalid or empty input.
    """
    if isinstance(dt_val, datetime):
        return dt_val
    if isinstance(dt_val, date):
        return datetime(dt_val.year, dt_val.month, dt_val.day)
    if not dt_val or not isinstance(dt_val, str):
        return datetime.now()

    cleaned = dt_val.strip()
    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%d",
    )
    for fmt in formats:
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(cleaned)
    except Exception:
        return datetime.now()


def format_currency_br(value: Union[float, int, str]) -> str:
    """
    Formats a numeric value to Brazilian Real currency format (e.g. R$ 1.234,56).
    """
    try:
        f = float(value)
    except (ValueError, TypeError):
        f = 0.0
    formatted = f"{f:,.2f}"
    parts = formatted.split(".")
    integer_part = parts[0].replace(",", ".")
    decimal_part = parts[1]
    return f"R$ {integer_part},{decimal_part}"


# =====================================================================
# Domain Model: Product
# =====================================================================
@dataclass
class Product:
    """
    Master pharmaceutical product entity matching PRODUTOS-PBMS.xlsx schema.
    """
    code: int
    ean: str = ""
    description: str = ""
    active_principle: str = ""
    manufacturer: str = ""
    purchase_price: float = 0.0
    sale_price: float = 0.0
    ms_registry: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    )
    updated_at: str = field(
        default_factory=lambda: datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    )

    def __post_init__(self):
        # 1. Enforce integer code > 0
        self.code = positive_integer(self.code, "Código do produto")

        # 2. Sanitize barcode
        self.ean = sanitize_ean(self.ean)

        # 3. Validate description
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("Product description cannot be empty")
        self.description = self.description.strip()

        # 4. Clean strings
        self.active_principle = (self.active_principle or "").strip()
        self.manufacturer = (self.manufacturer or "").strip()
        self.ms_registry = sanitize_ms_registry(self.ms_registry)

        # 5. Validate and round prices
        try:
            self.purchase_price = float(self.purchase_price if self.purchase_price is not None else 0.0)
        except (ValueError, TypeError):
            raise ValueError(f"Invalid purchase price: {self.purchase_price!r}")
        if not math.isfinite(self.purchase_price) or self.purchase_price < 0.0:
            raise ValueError(f"Purchase price cannot be negative, got {self.purchase_price}")
        self.purchase_price = round(self.purchase_price, 2)

        try:
            self.sale_price = float(self.sale_price if self.sale_price is not None else 0.0)
        except (ValueError, TypeError):
            raise ValueError(f"Invalid sale price: {self.sale_price!r}")
        if not math.isfinite(self.sale_price) or self.sale_price < 0.0:
            raise ValueError(f"Sale price cannot be negative, got {self.sale_price}")
        self.sale_price = round(self.sale_price, 2)

        # 6. Default timestamps
        if not self.created_at:
            self.created_at = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        if not self.updated_at:
            self.updated_at = self.created_at

    @property
    def formatted_purchase_price(self) -> str:
        return format_currency_br(self.purchase_price)

    @property
    def formatted_sale_price(self) -> str:
        return format_currency_br(self.sale_price)

    @property
    def display_name(self) -> str:
        return f"{self.description} ({self.code})"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "ean": self.ean,
            "description": self.description,
            "active_principle": self.active_principle,
            "manufacturer": self.manufacturer,
            "purchase_price": self.purchase_price,
            "sale_price": self.sale_price,
            "ms_registry": self.ms_registry,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Product":
        code = data.get("code") or data.get("codigo") or data.get("id")
        ean = data.get("ean") if "ean" in data else data.get("barras", "")
        description = data.get("description") or data.get("descricao") or ""
        active_principle = data.get("active_principle") or data.get("principio_ativo") or ""
        manufacturer = data.get("manufacturer") or data.get("fabricante") or ""
        purchase_price = data.get("purchase_price") if "purchase_price" in data else data.get("preco_custo", 0.0)
        sale_price = data.get("sale_price") if "sale_price" in data else data.get("preco_venda", 0.0)
        ms_registry = data.get("ms_registry") if "ms_registry" in data else data.get("registro_ms", "")
        created_at = data.get("created_at") or ""
        updated_at = data.get("updated_at") or ""

        return cls(
            code=code,
            ean=ean,
            description=description,
            active_principle=active_principle,
            manufacturer=manufacturer,
            purchase_price=purchase_price,
            sale_price=sale_price,
            ms_registry=ms_registry,
            created_at=created_at,
            updated_at=updated_at,
        )

    @classmethod
    def from_row(cls, row: Any) -> "Product":
        if hasattr(row, "keys"):
            return cls.from_dict({k: row[k] for k in row.keys()})
        elif isinstance(row, dict):
            return cls.from_dict(row)
        elif isinstance(row, (tuple, list)):
            return cls(
                code=row[0],
                ean=row[1] if len(row) > 1 else "",
                description=row[2] if len(row) > 2 else "",
                active_principle=row[3] if len(row) > 3 else "",
                manufacturer=row[4] if len(row) > 4 else "",
                purchase_price=row[5] if len(row) > 5 else 0.0,
                sale_price=row[6] if len(row) > 6 else 0.0,
                ms_registry=row[7] if len(row) > 7 else "",
                created_at=row[8] if len(row) > 8 else "",
                updated_at=row[9] if len(row) > 9 else "",
            )
        raise TypeError(f"Unsupported row type: {type(row)}")


# =====================================================================
# Domain Model: Supplier
# =====================================================================
@dataclass
class Supplier:
    """
    Distributor or laboratory entity providing pharmaceutical replenishment.
    """
    name: str
    id: Optional[int] = None
    contact: str = ""
    notes: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    )

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Supplier name cannot be empty")
        self.name = self.name.strip()
        if self.id is not None:
            self.id = int(self.id)
        self.contact = (self.contact or "").strip()
        self.notes = (self.notes or "").strip()
        if not self.created_at:
            self.created_at = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "contact": self.contact,
            "notes": self.notes,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Supplier":
        return cls(
            id=data.get("id"),
            name=data.get("name") or data.get("nome") or "",
            contact=data.get("contact") or data.get("contato") or "",
            notes=data.get("notes") or data.get("observacoes") or "",
            created_at=data.get("created_at") or "",
        )

    @classmethod
    def from_row(cls, row: Any) -> "Supplier":
        if hasattr(row, "keys"):
            return cls.from_dict({k: row[k] for k in row.keys()})
        elif isinstance(row, dict):
            return cls.from_dict(row)
        elif isinstance(row, (tuple, list)):
            return cls(
                id=row[0],
                name=row[1],
                contact=row[2] if len(row) > 2 else "",
                notes=row[3] if len(row) > 3 else "",
                created_at=row[4] if len(row) > 4 else "",
            )
        raise TypeError(f"Unsupported row type: {type(row)}")


# =====================================================================
# Domain Model: PendingItem
# =====================================================================
@dataclass
class PendingItem:
    """
    Queue item representing an order awaiting physical delivery from supplier.
    """
    product_code: int
    id: Optional[int] = None
    product: Optional[Product] = None
    quantity: int = 1
    added_at: str = field(
        default_factory=lambda: datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    )
    status: str = STATUS_PENDING
    notes: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    )
    _wait_days_override: Optional[int] = None

    def __post_init__(self):
        if not isinstance(self.product_code, int):
            self.product_code = int(self.product_code)
        if self.product_code <= 0:
            raise ValueError("PendingItem product_code must be positive")
        if self.id is not None:
            self.id = int(self.id)
        self.quantity = positive_integer(self.quantity, "Quantidade")
        self.notes = (self.notes or "").strip()
        self.status = normalize_status(self.status)
        if not self.added_at:
            self.added_at = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        if not self.created_at:
            self.created_at = self.added_at

    def compute_wait_days(self, as_of: Optional[Union[datetime, date]] = None) -> int:
        """
        Calculates elapsed full calendar days since added_at.
        Supports override parameter for deterministic unit testing.
        """
        if self._wait_days_override is not None:
            return max(0, self._wait_days_override)
        if not self.added_at:
            return 0
        try:
            added_dt = parse_iso_datetime(self.added_at)
            if as_of is None:
                ref_date = datetime.now().date()
            elif isinstance(as_of, datetime):
                ref_date = as_of.date()
            else:
                ref_date = as_of
            days = (ref_date - added_dt.date()).days
            return max(0, days)
        except Exception:
            return 0

    @property
    def wait_days(self) -> int:
        return self.compute_wait_days()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "product_code": self.product_code,
            "product": self.product.to_dict() if self.product else None,
            "quantity": self.quantity,
            "added_at": self.added_at,
            "status": self.status,
            "notes": self.notes,
            "created_at": self.created_at,
            "wait_days": self.wait_days,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PendingItem":
        prod_data = data.get("product")
        product = Product.from_dict(prod_data) if isinstance(prod_data, dict) else None
        p_code = data.get("product_code") or data.get("produto_codigo") or data.get("produto_id")
        return cls(
            id=data.get("id"),
            product_code=int(p_code),
            product=product,
            quantity=int(data.get("quantity") or data.get("quantidade") or 1),
            added_at=data.get("added_at") or data.get("data_solicitacao") or "",
            status=data.get("status", STATUS_PENDING),
            notes=data.get("notes") or data.get("observacoes") or "",
            created_at=data.get("created_at") or "",
            _wait_days_override=data.get("_wait_days_override") if data.get("_wait_days_override") is not None else data.get("wait_days"),
        )

    @classmethod
    def from_row(cls, row: Any, product: Optional[Product] = None) -> "PendingItem":
        if hasattr(row, "keys"):
            d = {k: row[k] for k in row.keys()}
            p_code = d.get("product_code") or d.get("produto_codigo") or d.get("produto_id") or d.get("p_code") or d.get("code")
            # Automatically hydrate product from JOIN result if available
            if product is None and (("description" in d or "descricao" in d or "p_description" in d) and p_code):
                try:
                    product_data = {
                        "code": d.get("p_code") or d.get("code") or p_code,
                        "ean": d.get("p_ean") or d.get("ean") or "",
                        "description": d.get("p_description") or d.get("description") or d.get("descricao") or "",
                        "active_principle": d.get("p_active_principle") or d.get("active_principle") or d.get("principio_ativo") or "",
                        "manufacturer": d.get("p_manufacturer") or d.get("manufacturer") or d.get("fabricante") or "",
                        "purchase_price": d.get("p_purchase_price") if "p_purchase_price" in d else d.get("purchase_price", 0.0),
                        "sale_price": d.get("p_sale_price") if "p_sale_price" in d else d.get("sale_price", 0.0),
                        "ms_registry": d.get("p_ms_registry") or d.get("ms_registry") or "",
                    }
                    product = Product.from_dict(product_data)
                except Exception:
                    product = None
            return cls(
                id=d.get("id"),
                product_code=int(p_code),
                product=product,
                quantity=int(d.get("quantity") or d.get("quantidade") or 1),
                added_at=d.get("added_at") or d.get("data_solicitacao") or "",
                status=d.get("status", STATUS_PENDING),
                notes=d.get("notes") or d.get("observacoes") or "",
                created_at=d.get("created_at") or "",
            )
        elif isinstance(row, (tuple, list)):
            return cls(
                id=row[0],
                product_code=row[1],
                added_at=row[2] if len(row) > 2 else "",
                status=row[3] if len(row) > 3 else STATUS_PENDING,
                notes=row[4] if len(row) > 4 else "",
                created_at=row[5] if len(row) > 5 else "",
                product=product,
            )
        raise TypeError(f"Unsupported row type: {type(row)}")


# =====================================================================
# Domain Model: ReceivedHistory
# =====================================================================
@dataclass
class ReceivedHistory:
    """
    Immutable audit record representing a fulfilled PBM delivery.
    """
    product_code: int
    id: Optional[int] = None
    pending_item_id: Optional[int] = None
    product: Optional[Product] = None
    supplier_id: Optional[int] = None
    supplier_name: str = ""
    quantity: int = 1
    added_at: str = ""
    received_at: str = field(
        default_factory=lambda: datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    )
    wait_days: int = 0
    notes: str = ""

    def __post_init__(self):
        if not isinstance(self.product_code, int):
            self.product_code = int(self.product_code)
        if self.id is not None:
            self.id = int(self.id)
        if self.pending_item_id is not None:
            self.pending_item_id = int(self.pending_item_id)
        if self.supplier_id is not None:
            self.supplier_id = int(self.supplier_id)
        self.quantity = positive_integer(self.quantity, "Quantidade")
        self.supplier_name = (self.supplier_name or "").strip()
        self.notes = (self.notes or "").strip()
        if not self.received_at:
            self.received_at = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

        # Automatically compute wait_days snapshot if not set and dates exist
        if self.wait_days == 0 and self.added_at and self.received_at:
            try:
                a_dt = parse_iso_datetime(self.added_at)
                r_dt = parse_iso_datetime(self.received_at)
                self.wait_days = max(0, (r_dt.date() - a_dt.date()).days)
            except Exception:
                pass

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "pending_item_id": self.pending_item_id,
            "product_code": self.product_code,
            "product": self.product.to_dict() if self.product else None,
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier_name,
            "quantity": self.quantity,
            "added_at": self.added_at,
            "received_at": self.received_at,
            "wait_days": self.wait_days,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReceivedHistory":
        prod_data = data.get("product")
        product = Product.from_dict(prod_data) if isinstance(prod_data, dict) else None
        p_code = data.get("product_code") or data.get("produto_codigo") or data.get("produto_id")
        return cls(
            id=data.get("id"),
            pending_item_id=data.get("pending_item_id"),
            product_code=int(p_code),
            product=product,
            supplier_id=data.get("supplier_id") or data.get("fornecedor_id"),
            supplier_name=data.get("supplier_name") or data.get("fornecedor_nome") or "",
            quantity=int(data.get("quantity") or data.get("quantidade") or 1),
            added_at=data.get("added_at") or data.get("data_solicitacao") or "",
            received_at=data.get("received_at") or data.get("data_recebimento") or "",
            wait_days=int(data.get("wait_days", 0)),
            notes=data.get("notes") or data.get("observacoes") or "",
        )

    @classmethod
    def from_row(cls, row: Any, product: Optional[Product] = None) -> "ReceivedHistory":
        if hasattr(row, "keys"):
            d = {k: row[k] for k in row.keys()}
            p_code = d.get("product_code") or d.get("produto_codigo") or d.get("produto_id") or d.get("p_code") or d.get("code")
            if product is None and (("description" in d or "descricao" in d or "p_description" in d) and p_code):
                try:
                    product_data = {
                        "code": d.get("p_code") or d.get("code") or p_code,
                        "ean": d.get("p_ean") or d.get("ean") or "",
                        "description": d.get("p_description") or d.get("description") or d.get("descricao") or "",
                        "active_principle": d.get("p_active_principle") or d.get("active_principle") or d.get("principio_ativo") or "",
                        "manufacturer": d.get("p_manufacturer") or d.get("manufacturer") or d.get("fabricante") or "",
                        "purchase_price": d.get("p_purchase_price") if "p_purchase_price" in d else d.get("purchase_price", 0.0),
                        "sale_price": d.get("p_sale_price") if "p_sale_price" in d else d.get("sale_price", 0.0),
                        "ms_registry": d.get("p_ms_registry") or d.get("ms_registry") or "",
                    }
                    product = Product.from_dict(product_data)
                except Exception:
                    product = None
            return cls(
                id=d.get("id"),
                pending_item_id=d.get("pending_item_id"),
                product_code=int(p_code),
                product=product,
                supplier_id=d.get("supplier_id") or d.get("fornecedor_id"),
                supplier_name=d.get("supplier_name") or d.get("fornecedor_nome") or "",
                quantity=int(d.get("quantity") or d.get("quantidade") or 1),
                added_at=d.get("added_at") or d.get("data_solicitacao") or "",
                received_at=d.get("received_at") or d.get("data_recebimento") or "",
                wait_days=int(d.get("wait_days", 0)),
                notes=d.get("notes") or d.get("observacoes") or "",
            )
        elif isinstance(row, (tuple, list)):
            return cls(
                id=row[0],
                pending_item_id=row[1] if len(row) > 1 else None,
                product_code=row[2] if len(row) > 2 else 0,
                supplier_id=row[3] if len(row) > 3 else None,
                added_at=row[4] if len(row) > 4 else "",
                received_at=row[5] if len(row) > 5 else "",
                wait_days=row[6] if len(row) > 6 else 0,
                notes=row[7] if len(row) > 7 else "",
                product=product,
            )
        raise TypeError(f"Unsupported row type: {type(row)}")


# =====================================================================
# Domain Model: AppSettings
# =====================================================================
@dataclass
class AppSettings:
    """
    Application configuration and UI geometry state persisting in SQLite.
    """
    theme: str = "light"
    accent_color: str = "#2563EB"
    font_size: int = 10
    window_width: int = 1100
    window_height: int = 750
    window_maximized: bool = False

    def __post_init__(self):
        # 1. Normalize theme
        self.theme = self.theme.lower().strip() if isinstance(self.theme, str) else "light"
        if self.theme not in ("light", "dark"):
            self.theme = "light"

        # 2. Validate accent color hex format
        if not isinstance(self.accent_color, str) or not re.match(
            r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$", self.accent_color.strip()
        ):
            self.accent_color = "#2563EB"
        else:
            self.accent_color = self.accent_color.strip()

        # 3. Clamp font size strictly within 8..20 pt
        try:
            self.font_size = int(self.font_size)
        except (ValueError, TypeError):
            self.font_size = 10
        self.font_size = max(8, min(20, self.font_size))

        # 4. Validate window dimensions (min 640x480)
        try:
            self.window_width = int(self.window_width)
        except (ValueError, TypeError):
            self.window_width = 1100
        if self.window_width < 640:
            self.window_width = 640

        try:
            self.window_height = int(self.window_height)
        except (ValueError, TypeError):
            self.window_height = 750
        if self.window_height < 480:
            self.window_height = 480

        # 5. Boolean window_maximized
        if isinstance(self.window_maximized, str):
            self.window_maximized = self.window_maximized.lower() in ("1", "true", "yes")
        else:
            self.window_maximized = bool(self.window_maximized)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "theme": self.theme,
            "accent_color": self.accent_color,
            "font_size": self.font_size,
            "window_width": self.window_width,
            "window_height": self.window_height,
            "window_maximized": self.window_maximized,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppSettings":
        return cls(
            theme=data.get("theme", "light"),
            accent_color=data.get("accent_color", "#2563EB"),
            font_size=data.get("font_size", 10),
            window_width=data.get("window_width", 1100),
            window_height=data.get("window_height", 750),
            window_maximized=data.get("window_maximized", False),
        )

    def to_db_rows(self) -> List[Tuple[str, str]]:
        """
        Serializes settings to a list of (key, value) pairs for SQLite table 'settings'.
        """
        return [
            ("theme", self.theme),
            ("accent_color", self.accent_color),
            ("font_size", str(self.font_size)),
            ("window_width", str(self.window_width)),
            ("window_height", str(self.window_height)),
            ("window_maximized", "1" if self.window_maximized else "0"),
        ]

    @classmethod
    def from_db_rows(cls, rows: Union[Dict[str, str], List[Any]]) -> "AppSettings":
        """
        Reconstructs AppSettings from a dict or list of key-value rows.
        """
        data: Dict[str, str] = {}
        if isinstance(rows, dict):
            data = rows
        elif isinstance(rows, (list, tuple)):
            for item in rows:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    data[str(item[0])] = str(item[1])
                elif hasattr(item, "__getitem__"):
                    try:
                        data[str(item["key"])] = str(item["value"])
                    except (KeyError, TypeError, IndexError):
                        pass

        theme = data.get("theme", "light")
        accent = data.get("accent_color", "#2563EB")
        try:
            font_size = int(data.get("font_size", 10))
        except (ValueError, TypeError):
            font_size = 10
        try:
            width = int(data.get("window_width", 1100))
        except (ValueError, TypeError):
            width = 1100
        try:
            height = int(data.get("window_height", 750))
        except (ValueError, TypeError):
            height = 750
        maximized = str(data.get("window_maximized", "0")).lower() in ("1", "true", "yes")

        return cls(
            theme=theme,
            accent_color=accent,
            font_size=font_size,
            window_width=width,
            window_height=height,
            window_maximized=maximized,
        )


# =====================================================================
# Domain Model: ImportResult
# =====================================================================
@dataclass
class ImportResult:
    """
    Summary report of an Excel spreadsheet import execution.
    """
    total_read: int = 0
    imported: int = 0
    skipped: int = 0
    errors: List[str] = field(default_factory=list)

    @property
    def is_success(self) -> bool:
        return self.imported > 0 and len(self.errors) == 0

    @property
    def summary_message(self) -> str:
        """
        Single-line Portuguese summary adhering to acceptance criteria.
        """
        prod_word = "produto importado" if self.imported == 1 else "produtos importados"
        skip_word = "registro ignorado" if self.skipped == 1 else "registros ignorados"
        msg = f"{self.imported} {prod_word}, {self.skipped} {skip_word}"
        if self.errors:
            msg += f" ({len(self.errors)} erros/avisos)"
        return msg

    def user_notification_text(self) -> str:
        """
        Formatted multi-line text for display in QMessageBox dialogs.
        """
        prod_word = "produto importado" if self.imported == 1 else "produtos importados"
        skip_word = "registro ignorado" if self.skipped == 1 else "registros ignorados"
        lines = [
            "Importação de Planilha Concluída",
            "",
            f"• {self.imported} {prod_word}",
            f"• {self.skipped} {skip_word} (registros inválidos ou cabeçalho)",
        ]
        if self.total_read > 0:
            lines.append(f"• {self.total_read} linhas processadas no total")
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_read": self.total_read,
            "imported": self.imported,
            "skipped": self.skipped,
            "errors": list(self.errors),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ImportResult":
        return cls(
            total_read=int(data.get("total_read", 0)),
            imported=int(data.get("imported", 0)),
            skipped=int(data.get("skipped", 0)),
            errors=list(data.get("errors", [])),
        )
