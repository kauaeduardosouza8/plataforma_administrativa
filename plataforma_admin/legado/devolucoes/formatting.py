from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def format_currency(cents: int | None, original: str = "") -> str:
    if cents is None:
        return original or "—"
    value = Decimal(cents) / Decimal(100)
    rendered = f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {rendered}"


def parse_currency(text: str) -> int:
    cleaned = text.strip().replace("R$", "").replace(" ", "")
    if not cleaned:
        raise ValueError("Informe o valor da devolução")
    if "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("Informe um valor válido, por exemplo 159,90") from exc
    if value <= 0:
        raise ValueError("O valor deve ser maior que zero")
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def format_date(iso_date: str | None) -> str:
    if not iso_date:
        return "—"
    try:
        return datetime.strptime(iso_date, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return iso_date
