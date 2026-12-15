from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Sequence

from .constants import (
    STATUS_AGUARDANDO_COLETA,
    STATUS_AGUARDANDO_CREDITO,
    STATUS_FINALIZADA,
    STATUS_ORDER,
)
from .database import Database, ReturnInput


@dataclass(frozen=True)
class ImportResult:
    imported: int
    skipped: int
    by_status: dict[str, int]


FALLBACK_HEADERS = (
    "Data",
    "Produto",
    "Motivo",
    "QT",
    "Valor",
    "Fornecedor",
    "PROTOCOLO",
    "NF ORIGEM",
    "Nº N.f",
    "DATA DA COLETA",
    "PAGAMENTO",
)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _normalized(value: str) -> str:
    plain = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", plain.upper()).strip()


def excel_date_to_iso(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float)) and value > 0:
        return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
    text = _text(value)
    for pattern in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    return date.today().isoformat()


def date_from_legacy_note(value: str) -> str | None:
    match = re.search(r"\b([0-3]?\d)[/-]([01]?\d)[/-](\d{2}|\d{4})\b", value)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    if year < 100:
        year += 2000
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def payment_date_from_legacy_note(value: str) -> str | None:
    normalized = _normalized(value)
    event_pattern = re.compile(
        r"(?:"
        r"CREDITO\s+(?:CONCEDIDO|PAGO|FINALIZADO)|"
        r"ABATIMENTO\s+(?:CONCEDIDO|REALIZADO)|"
        r"CONCLUIDO|"
        r"ENTROU\s+O\s+PIX|"
        r"PAGO\s+VIA\s+(?:PIX|DEPOSITO)|"
        r"PAGO\s+EM|"
        r"PAGOU(?:\s+VIA\s+[A-Z]+)?(?:\s+EM)?"
        r")"
    )
    date_pattern = re.compile(r"\b[0-3]?\d[/-][01]?\d[/-](?:\d{2}|\d{4})\b")
    for event in event_pattern.finditer(normalized):
        tail = normalized[event.end():event.end() + 70]
        date_match = date_pattern.search(tail)
        if date_match and "VENC" not in tail[:date_match.start()]:
            return date_from_legacy_note(date_match.group(0))
    return None


def parse_amount(value: Any) -> tuple[int | None, str]:
    original = _text(value)
    if value is None or original == "":
        return None, ""
    if isinstance(value, (int, float, Decimal)):
        decimal_value = Decimal(str(value))
    else:
        cleaned = original.replace("R$", "").replace(" ", "")
        if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})*,\d{1,2}", cleaned):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"-?\d+,\d{1,2}", cleaned):
            cleaned = cleaned.replace(",", ".")
        elif not re.fullmatch(r"-?\d+(?:\.\d{1,2})?", cleaned):
            return None, original
        try:
            decimal_value = Decimal(cleaned)
        except InvalidOperation:
            return None, original
    cents = int((decimal_value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return cents, original


def infer_status(sheet_name: str, observation: str) -> str:
    if _normalized(sheet_name) == "CREDITOS PAGOS":
        return STATUS_FINALIZADA
    normalized_observation = _normalized(observation)
    collected_markers = (
        "COLET",
        "POSTAD",
        "ENVIAD",
        "RETIRAD",
        "DESCARTAD",
    )
    if any(marker in normalized_observation for marker in collected_markers):
        return STATUS_AGUARDANDO_CREDITO
    return STATUS_AGUARDANDO_COLETA


def import_workbook(
    database: Database,
    workbook_path: str | Path,
    *,
    forced_status: str | None = None,
    register_relations: bool = False,
    excluded_sheets: Sequence[str] = (),
) -> ImportResult:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - depends on operator setup
        raise RuntimeError("A migração requer o pacote openpyxl") from exc

    workbook_path = Path(workbook_path)
    if forced_status is not None and forced_status not in STATUS_ORDER:
        raise ValueError("Status forçado inválido")
    workbook = load_workbook(workbook_path, data_only=True, read_only=True)
    imported = 0
    skipped = 0
    by_status = {
        STATUS_AGUARDANDO_COLETA: 0,
        STATUS_AGUARDANDO_CREDITO: 0,
        STATUS_FINALIZADA: 0,
    }
    excluded_keys = {_normalized(name) for name in excluded_sheets}

    try:
        for sheet in workbook.worksheets:
            if _normalized(sheet.title) in excluded_keys:
                continue
            first_row = next(
                sheet.iter_rows(min_row=1, max_row=1, values_only=True)
            )
            headers = [_normalized(_text(value)) for value in first_row]
            has_header = "PRODUTO" in headers
            if not has_header:
                headers = [_normalized(header) for header in FALLBACK_HEADERS]
            header_index = {header: index for index, header in enumerate(headers) if header}

            def get(row: tuple[Any, ...], *names: str) -> Any:
                for name in names:
                    index = header_index.get(_normalized(name))
                    if index is not None and index < len(row):
                        return row[index]
                return None

            first_data_row = 2 if has_header else 1
            for row_number, cells in enumerate(
                sheet.iter_rows(min_row=first_data_row, values_only=True),
                start=first_data_row,
            ):
                description = _text(get(cells, "Produto"))
                if not description:
                    continue
                amount_cents, amount_original = parse_amount(get(cells, "Valor"))
                notes = _text(get(cells, "OBS"))
                collection = _text(get(cells, "DATA DA COLETA"))
                payment = _text(get(cells, "PAGAMENTO"))
                combined_notes = " | ".join(part for part in (notes, collection, payment) if part)
                status = forced_status or infer_status(sheet.title, combined_notes)
                collected_on = None
                credit_received_on = None
                if status in (
                    STATUS_AGUARDANDO_CREDITO,
                    STATUS_FINALIZADA,
                ) and collection:
                    collected_on = date_from_legacy_note(collection)
                if status == STATUS_FINALIZADA and forced_status is None:
                    credit_received_on = payment_date_from_legacy_note(payment)

                reason = _text(get(cells, "Motivo")) or "NÃO INFORMADO"
                supplier = _text(get(cells, "Fornecedor")) or "NÃO INFORMADO"
                supplier_id = None
                reason_id = None
                if register_relations:
                    supplier_id = database.get_or_create_legacy_supplier(supplier)
                    reason_id = database.get_or_create_return_reason(reason)

                data = ReturnInput(
                    registered_on=excel_date_to_iso(get(cells, "Data")),
                    product_description=description,
                    quantity=_text(get(cells, "QT")) or "Não informada",
                    amount_cents=amount_cents,
                    amount_original=amount_original,
                    reason=reason,
                    supplier=supplier,
                    supplier_id=supplier_id,
                    reason_id=reason_id,
                    protocol=_text(get(cells, "PROTOCOLO")),
                    origin_invoice=_text(get(cells, "NF ORIGEM")),
                    return_invoice=_text(get(cells, "Nº N.f", "N N.F")),
                    notes=combined_notes,
                )
                try:
                    database.create_return(
                        data,
                        status=status,
                        collected_on=collected_on,
                        credit_received_on=credit_received_on,
                        credit_reference=(
                            payment if status == STATUS_FINALIZADA else ""
                        ),
                        source="PLANILHA",
                        source_sheet=sheet.title,
                        source_row=row_number,
                    )
                except Exception as exc:
                    if "UNIQUE constraint failed" in str(exc):
                        skipped += 1
                        continue
                    raise
                imported += 1
                by_status[status] += 1
    finally:
        workbook.close()

    return ImportResult(imported=imported, skipped=skipped, by_status=by_status)
