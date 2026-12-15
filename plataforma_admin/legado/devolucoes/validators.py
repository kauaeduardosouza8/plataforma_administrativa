from __future__ import annotations

import re


def cnpj_digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def is_valid_cnpj(value: str) -> bool:
    digits = cnpj_digits(value)
    if len(digits) != 14 or digits == digits[0] * 14:
        return False

    def check_digit(base: str, weights: tuple[int, ...]) -> str:
        total = sum(int(number) * weight for number, weight in zip(base, weights))
        remainder = total % 11
        return "0" if remainder < 2 else str(11 - remainder)

    first = check_digit(digits[:12], (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    second = check_digit(digits[:12] + first, (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2))
    return digits[-2:] == first + second


def format_cnpj(value: str) -> str:
    if str(value).startswith("PENDENTE:"):
        return "Pendente"
    digits = cnpj_digits(value)
    if len(digits) != 14:
        return value
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"
