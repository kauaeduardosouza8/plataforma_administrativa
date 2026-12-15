"""
PBMS Tracker — Excel XLSX Product Importer
Headless openpyxl parser reading PRODUTOS-PBMS.xlsx and uploaded spreadsheets.
Extracts mapped columns (0, 1, 2, 3, 7, 12, 16, 17), sanitizes data types,
detects headers, skips invalid rows, and batch upserts into SQLite.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
import math
import unicodedata
from typing import Any, List, Optional, Tuple, Union

import openpyxl

from .models import ImportResult, Product
from .repositories import ProductRepository


# Mapped column indices (0-based)
COL_CODE = 0               # Código (PK int)
COL_EAN = 1                # Código de barras EAN (str)
COL_PURCHASE_PRICE = 2     # Último Preço de Entrada (float)
COL_DESCRIPTION = 3        # Descrição/Nome do produto (str)
COL_SALE_PRICE = 7         # Preço de Venda (float)
COL_MS_REGISTRY = 12       # Registro MS (str)
COL_ACTIVE_PRINCIPLE = 16  # Nome Princípio Ativo (str)
COL_MANUFACTURER = 17      # Fabricante / Laboratório (str)

HEADER_KEYWORDS = {
    "código",
    "codigo",
    "code",
    "barras",
    "descrição",
    "descricao",
    "preço",
    "preco",
    "custo",
}

# Header-based imports also accept exports with reordered or fewer columns.
FIELD_COLUMNS = {
    "code": COL_CODE, "ean": COL_EAN, "purchase_price": COL_PURCHASE_PRICE,
    "description": COL_DESCRIPTION, "sale_price": COL_SALE_PRICE,
    "ms_registry": COL_MS_REGISTRY, "active_principle": COL_ACTIVE_PRINCIPLE,
    "manufacturer": COL_MANUFACTURER,
}
HEADER_ALIASES = {
    "code": ("Código", "Código do Produto", "Code"),
    "ean": ("EAN", "Barras", "Código de barras", "Código EAN"),
    "description": ("Descrição", "Nome do produto", "Descrição/Nome do produto", "Produto", "Description"),
    "purchase_price": ("Último Preço de Entrada", "Último Preço Entrada", "Preço de Compra", "Preço Compra", "Preço de Custo", "Purchase Price", "Custo", "Preço", "PrecoEntrada"),
    "sale_price": ("Preço de Venda", "Preço Venda", "Sale Price"),
    "ms_registry": ("Registro MS", "MS Registry"),
    "active_principle": ("Nome Princípio Ativo", "Princípio Ativo", "Active Principle"),
    "manufacturer": ("Fabricante", "Laboratório", "Fabricante / Laboratório", "Manufacturer"),
}


def normalize_header(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(c for c in text.casefold() if c.isalnum() and not unicodedata.combining(c))


def detect_header_columns(row: Tuple[Any, ...]) -> Optional[dict]:
    aliases = {normalize_header(alias): field for field, names in HEADER_ALIASES.items() for alias in names}
    columns = {}
    for index, value in enumerate(row):
        field = aliases.get(normalize_header(value))
        if field:
            if field in columns:
                raise ValueError(f"Cabeçalho duplicado para {field}.")
            columns[field] = index
    return columns if "code" in columns and "description" in columns else None


def parse_code(val: Any) -> Optional[int]:
    """
    Parses product code to a positive integer.
    Returns None if invalid, non-numeric, negative, or header text.
    """
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val if val > 0 else None
    if isinstance(val, float):
        return int(val) if val.is_integer() and int(val) > 0 else None
    if isinstance(val, str):
        cleaned = val.strip()
        if cleaned.isdigit():
            n = int(cleaned)
            return n if n > 0 else None
    return None


def parse_ean(val: Any) -> str:
    """
    Sanitizes barcode from int, float, or scientific string to clean numeric string.
    Prevents scientific notation (e.g. 7.8966E+12) and trims whitespace.
    """
    if val is None:
        return ""
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val)).strip()
        return f"{val:.0f}".strip()
    s = str(val).strip()
    if "e+" in s.lower():
        try:
            return f"{int(float(s))}"
        except Exception:
            pass
    if s.endswith(".0"):
        prefix = s[:-2]
        if prefix.isdigit():
            return prefix
    return s


def parse_price(val: Any, default: float = 0.0) -> float:
    """
    Parses numeric or string price with comma or dot decimal separators.
    Handles Brazilian format (e.g. '12,50', '1.250,50', 'R$ 12,50').
    """
    if val is None:
        return default
    if isinstance(val, (int, float)):
        if not math.isfinite(float(val)) or val < 0:
            raise ValueError(f"Preço inválido: {val!r}")
        return round(float(val), 2)
    if isinstance(val, str):
        s = val.strip().replace("R$", "").replace("r$", "").strip()
        if not s:
            return default
        # Brazilian comma decimal separator
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        try:
            p = float(s)
        except (ValueError, TypeError):
            return default
        if not math.isfinite(p) or p < 0:
            raise ValueError(f"Preço inválido: {val!r}")
        return round(p, 2)
    return default


def parse_ms_registry(val: Any) -> str:
    """
    Cleanses Ministry of Health (Anvisa) MS registry code.
    Strips punctuation masks without digits (e.g. ' .    .    .   - ') to empty string.
    """
    if val is None:
        return ""
    s = str(val).strip()
    if not any(c.isdigit() for c in s):
        return ""
    return s


# Compatibility aliases for data sanitization
sanitize_ean = parse_ean
sanitize_ms_registry = parse_ms_registry


def safe_get_cell(row: Tuple[Any, ...], idx: int, default: Any = None) -> Any:
    """
    Safely retrieves cell value by column index from variable-length row tuples.
    Avoids IndexError when rows have fewer columns than expected.
    """
    if row is not None and 0 <= idx < len(row):
        val = row[idx]
        return default if val is None else val
    return default


def is_header_row(row: Tuple[Any, ...], row_idx: int) -> bool:
    """
    Detects whether row is a column header.
    Row 1 with non-integer code or matching header keywords is identified as header.
    """
    if row_idx == 1:
        first_val = safe_get_cell(row, COL_CODE)
        if isinstance(first_val, str) and first_val.strip().lower() in HEADER_KEYWORDS:
            return True
        if parse_code(first_val) is None:
            return True
    return False


def is_empty_row(row: Tuple[Any, ...]) -> bool:
    """
    Checks if entire row or all cells are None or empty whitespace.
    """
    if not row:
        return True
    return all(c is None or str(c).strip() == "" for c in row)


def import_products_from_excel(
    file_path: Union[str, Path],
    conn: sqlite3.Connection,
    batch_size: int = 100,
) -> ImportResult:
    """
    Imports products from an Excel workbook (.xlsx) into SQLite via openpyxl.

    Reads mapped columns:
    - 0: code (PK int)
    - 1: ean (str)
    - 2: purchase_price (float)
    - 3: description (str, mandatory)
    - 7: sale_price (float)
    - 12: ms_registry (str, cleansed)
    - 16: active_principle (str)
    - 17: manufacturer (str)

    Uses header names when present, or the original positional export otherwise.
    All valid rows are saved atomically; unexpected failures undo every batch.
    """
    if not file_path:
        raise FileNotFoundError("Caminho do arquivo Excel não especificado")

    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo Excel não encontrado: {file_path}")
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size < 1:
        raise ValueError("O tamanho do lote deve ser um inteiro positivo.")

    repo = ProductRepository(conn)
    total_read = 0
    imported = 0
    skipped = 0
    errors: List[str] = []
    product_batch: List[Product] = []

    wb = None
    savepoint_started = False
    columns = dict(FIELD_COLUMNS)
    header_checked = False
    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        ws = wb.active if wb.active is not None else wb.worksheets[0]
        conn.execute("SAVEPOINT import_products")
        savepoint_started = True

        for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            total_read += 1

            # 1. Skip completely empty rows
            if is_empty_row(row):
                skipped += 1
                continue

            if not header_checked:
                mapped = detect_header_columns(row)
                header_checked = True
                if mapped is not None:
                    columns = mapped
                    skipped += 1
                    errors.append(f"Linha {row_idx}: cabeçalho ignorado")
                    continue

            # 2. Original export header compatibility
            if is_header_row(row, row_idx):
                skipped += 1
                first_val = safe_get_cell(row, COL_CODE)
                errors.append(f"Linha {row_idx}: cabeçalho ignorado ('{first_val}')")
                continue

            # 3. Parse and validate Primary Key (Code)
            raw_code = safe_get_cell(row, columns["code"])
            code = parse_code(raw_code)
            if code is None:
                skipped += 1
                errors.append(f"Linha {row_idx}: código inválido ({raw_code!r})")
                continue

            # 4. Parse and validate Description (Mandatory)
            raw_desc = safe_get_cell(row, columns["description"], "")
            description = str(raw_desc).strip() if raw_desc is not None else ""
            if not description:
                skipped += 1
                errors.append(f"Linha {row_idx}: descrição vazia para o código {code}")
                continue

            # 5. Parse remaining mapped columns
            try:
                existing = repo.get_by_code(code) if len(columns) < len(FIELD_COLUMNS) else None
                def cell(field, default=""):
                    if field not in columns:
                        return getattr(existing, field, default) if existing else default
                    return safe_get_cell(row, columns[field], default)
                ean = parse_ean(cell("ean"))
                purchase_price = parse_price(cell("purchase_price", 0.0))
                sale_price = parse_price(cell("sale_price", 0.0))
                ms_registry = parse_ms_registry(cell("ms_registry"))
                active_principle = str(cell("active_principle") or "").strip()
                manufacturer = str(cell("manufacturer") or "").strip()
                prod = Product(
                    code=code,
                    ean=ean,
                    description=description,
                    active_principle=active_principle,
                    manufacturer=manufacturer,
                    purchase_price=purchase_price,
                    sale_price=sale_price,
                    ms_registry=ms_registry,
                )
                product_batch.append(prod)
                imported += 1
            except (ValueError, TypeError, OverflowError) as e:
                skipped += 1
                errors.append(f"Linha {row_idx}: erro ao criar produto ({e})")

            # Batch flush if threshold reached
            if len(product_batch) >= batch_size:
                repo.upsert_many(product_batch, commit=False)
                product_batch.clear()

        # Flush remaining batch
        if product_batch:
            repo.upsert_many(product_batch, commit=False)
            product_batch.clear()
        conn.execute("RELEASE SAVEPOINT import_products")
        savepoint_started = False
    except Exception:
        if savepoint_started:
            conn.execute("ROLLBACK TO SAVEPOINT import_products")
            conn.execute("RELEASE SAVEPOINT import_products")
        raise
    finally:
        if wb is not None:
            wb.close()

    return ImportResult(
        total_read=total_read,
        imported=imported,
        skipped=skipped,
        errors=errors,
    )
