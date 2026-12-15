"""Validações de domínio e formatação usadas pela interface e pelos testes."""

from __future__ import annotations

import re
import unicodedata
from calendar import monthrange
from datetime import date, datetime
from decimal import Decimal, InvalidOperation


MONEY_QUANTUM = Decimal("0.01")
MAX_INVOICE_VALUE = Decimal("999999999.99")


def only_digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def normalize_cnpj(value: str) -> str:
    return only_digits(value)


def format_cnpj(value: str) -> str:
    digits = normalize_cnpj(value)
    if len(digits) != 14:
        return value.strip()
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"


def normalize_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def format_cep(value: str) -> str:
    digits = only_digits(value)
    if not digits:
        return ""
    if len(digits) != 8:
        raise ValueError("Informe um CEP com 8 dígitos.")
    return f"{digits[:5]}-{digits[5:]}"


def format_phone(value: str) -> str:
    digits = only_digits(value)
    if not digits:
        return ""
    if len(digits) == 8:
        return f"{digits[:4]}-{digits[4:]}"
    if len(digits) == 9:
        return f"{digits[:5]}-{digits[5:]}"
    if len(digits) == 10:
        return f"({digits[:2]}) {digits[2:6]}-{digits[6:]}"
    if len(digits) == 11:
        return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"
    raise ValueError("Informe um telefone com 8 a 11 dígitos, incluindo o DDD quando houver.")


def normalize_erp_code(value: str) -> str:
    code = normalize_spaces(value).upper()
    if not code:
        return ""
    if not re.fullmatch(r"[A-Z0-9]+", code):
        raise ValueError("O código ERP deve conter somente letras e números, sem espaços.")
    return code


def standardize_company_data(data: dict) -> dict:
    standardized = {
        key: normalize_spaces(str(data.get(key) or ""))
        for key in ("sacado", "endereco", "cidade_estado", "cep", "telefone", "cnpj", "ie", "codigo_erp")
    }
    for key in ("sacado", "endereco", "cidade_estado", "ie"):
        standardized[key] = standardized[key].upper()
    cnpj_digits = normalize_cnpj(standardized["cnpj"])
    standardized["cnpj"] = format_cnpj(cnpj_digits) if cnpj_digits else ""
    standardized["cep"] = format_cep(standardized["cep"])
    standardized["telefone"] = format_phone(standardized["telefone"])
    standardized["codigo_erp"] = normalize_erp_code(standardized["codigo_erp"])
    for key in ("periodo_dia_inicio", "periodo_dia_fim", "vencimento_dia"):
        value = data.get(key)
        standardized[key] = int(value) if value not in (None, "") else None
    return standardized


def validate_billing_cycle(start_day: int, end_day: int, due_day: int) -> None:
    for value, label in (
        (start_day, "início do período"),
        (end_day, "fim do período"),
        (due_day, "vencimento"),
    ):
        if not 1 <= int(value) <= 31:
            raise ValueError(f"O dia de {label} deve estar entre 1 e 31.")


def _date_with_clamped_day(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, monthrange(year, month)[1]))


def company_invoice_dates(reference_date: date, start_day: int, end_day: int, due_day: int) -> tuple[date, date, date]:
    """Calcula ciclo recorrente e vencimento no mês seguinte à referência."""
    validate_billing_cycle(start_day, end_day, due_day)
    if start_day <= end_day:
        period_start = _date_with_clamped_day(reference_date.year, reference_date.month, start_day)
    else:
        previous_month = 12 if reference_date.month == 1 else reference_date.month - 1
        previous_year = reference_date.year - 1 if reference_date.month == 1 else reference_date.year
        period_start = _date_with_clamped_day(previous_year, previous_month, start_day)
    period_end = _date_with_clamped_day(reference_date.year, reference_date.month, end_day)
    next_month = 1 if reference_date.month == 12 else reference_date.month + 1
    next_year = reference_date.year + 1 if reference_date.month == 12 else reference_date.year
    due_date = _date_with_clamped_day(next_year, next_month, due_day)
    return period_start, period_end, due_date


def automatic_invoice_number(reference_date: date, erp_code: str) -> str:
    code = normalize_erp_code(erp_code)
    if not code:
        raise ValueError("Informe o código ERP no cadastro do convênio.")
    return f"{reference_date:%m/%y}-{code}"


def validate_cnpj(value: str) -> bool:
    digits = normalize_cnpj(value)
    if len(digits) != 14 or len(set(digits)) == 1:
        return False
    numbers = [int(char) for char in digits]
    for index, weights in enumerate(
        (
            (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2),
            (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2),
        ),
        start=12,
    ):
        remainder = sum(number * weight for number, weight in zip(numbers, weights)) % 11
        expected = 0 if remainder < 2 else 11 - remainder
        if numbers[index] != expected:
            return False
    return True


def parse_brl(value: str | Decimal | int | float) -> Decimal:
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, int):
        parsed = Decimal(value)
    elif isinstance(value, float):
        parsed = Decimal(str(value))
    else:
        text = str(value).strip().replace("R$", "").replace(" ", "")
        if not text:
            raise ValueError("Informe o valor da fatura.")
        if "," in text:
            text = text.replace(".", "").replace(",", ".")
        try:
            parsed = Decimal(text)
        except InvalidOperation as error:
            raise ValueError("Informe um valor monetário válido.") from error
    if not parsed.is_finite():
        raise ValueError("O valor precisa ser um número finito.")
    if parsed <= 0:
        raise ValueError("O valor da fatura precisa ser maior que zero.")
    if parsed > MAX_INVOICE_VALUE:
        raise ValueError("O valor da fatura excede o limite permitido.")
    if parsed.quantize(MONEY_QUANTUM) != parsed:
        raise ValueError("Use no máximo duas casas decimais no valor.")
    return parsed.quantize(MONEY_QUANTUM)


def format_brl(value: Decimal) -> str:
    value = parse_brl(value)
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {text}"


def parse_date_br(value: str) -> date:
    try:
        return datetime.strptime(value.strip(), "%d/%m/%Y").date()
    except (ValueError, AttributeError) as error:
        raise ValueError("Use uma data válida no formato dd/mm/aaaa.") from error


def validate_invoice_dates(issue_date: date, due_date: date, period_start: date, period_end: date) -> None:
    if due_date < issue_date:
        raise ValueError("O vencimento não pode ser anterior à emissão.")
    if period_end < period_start:
        raise ValueError("O fim do período não pode ser anterior ao início.")


def safe_filename_component(value: str, fallback: str = "sem_nome", limit: int = 80) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_value).strip("._- ")
    cleaned = re.sub(r"_+", "_", cleaned)
    return (cleaned[:limit].rstrip("._- ") or fallback)
