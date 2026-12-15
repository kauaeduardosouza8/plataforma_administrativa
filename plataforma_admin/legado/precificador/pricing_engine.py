from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
import re
from typing import Iterable
import unicodedata


MONEY = Decimal("0.01")
UNIT_COST = Decimal("0.0001")
PERCENT = Decimal("0.01")
RATE = Decimal("0.000001")
HUNDRED = Decimal("100")
JUDICIAL_MEDICINE_MARGINS = (
    Decimal("10.00"),
    Decimal("15.00"),
    Decimal("20.00"),
)


def decimal_value(value: object, default: str = "0") -> Decimal:
    if isinstance(value, Decimal):
        return value
    text = str(value if value not in (None, "") else default).strip()
    text = text.replace("R$", "").replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Valor numérico inválido: {value!r}") from exc


def money(value: object) -> Decimal:
    return decimal_value(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def unit_cost(value: object) -> Decimal:
    return decimal_value(value).quantize(UNIT_COST, rounding=ROUND_HALF_UP)


def percent(value: object) -> Decimal:
    return decimal_value(value).quantize(PERCENT, rounding=ROUND_HALF_UP)


def rate(value: object) -> Decimal:
    return decimal_value(value).quantize(RATE, rounding=ROUND_HALF_UP)


def normalize_ncm(value: object) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if not digits:
        return ""
    if len(digits) > 8:
        digits = digits[:8]
    return digits.zfill(8) if len(digits) >= 7 else digits


def normalize_rule_pattern(value: object) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    return digits[:8]


def product_resolution_key(ncm: object, description: object) -> str:
    normalized_description = unicodedata.normalize("NFKD", str(description or ""))
    normalized_description = "".join(
        character
        for character in normalized_description
        if not unicodedata.combining(character)
    )
    normalized_description = re.sub(
        r"\s+",
        " ",
        normalized_description.casefold(),
    ).strip()
    return f"{normalize_ncm(ncm)}|{normalized_description}"


@dataclass(frozen=True)
class TaxProfile:
    id: str
    name: str
    color: str
    icms_pct: Decimal = Decimal("0")
    pis_cofins_pct: Decimal = Decimal("0")
    ampara_pct: Decimal = Decimal("0")
    description: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "TaxProfile":
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            color=str(data.get("color", "#5C6BC0")),
            icms_pct=rate(data.get("icms_pct", 0)),
            pis_cofins_pct=rate(data.get("pis_cofins_pct", 0)),
            ampara_pct=rate(data.get("ampara_pct", 0)),
            description=str(data.get("description", "")),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "icms_pct": float(self.icms_pct),
            "pis_cofins_pct": float(self.pis_cofins_pct),
            "ampara_pct": float(self.ampara_pct),
            "description": self.description,
        }


@dataclass(frozen=True)
class NcmGroup:
    id: str
    name: str
    target_margin_pct: Decimal
    reference_markup_pct: Decimal
    description: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "NcmGroup":
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            target_margin_pct=percent(data.get("target_margin_pct", 15)),
            reference_markup_pct=percent(data.get("reference_markup_pct", 0)),
            description=str(data.get("description", "")),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "target_margin_pct": float(self.target_margin_pct),
            "reference_markup_pct": float(self.reference_markup_pct),
            "description": self.description,
        }


@dataclass(frozen=True)
class NcmRule:
    pattern: str
    description: str
    profile_id: str
    target_margin_pct: Decimal = Decimal("15")
    exclusions: tuple[str, ...] = ()
    source: str = "Base demonstrativa inicial"
    effective_from: str = "2023-10-30"
    effective_to: str = ""
    review_required: bool = True
    group_id: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "NcmRule":
        return cls(
            pattern=normalize_rule_pattern(data.get("pattern", "")),
            description=str(data.get("description", "")),
            profile_id=str(data.get("profile_id", "integral_17_pis_cofins")),
            target_margin_pct=percent(data.get("target_margin_pct", 15)),
            exclusions=tuple(normalize_ncm(value) for value in data.get("exclusions", [])),
            source=str(data.get("source", "Base demonstrativa inicial")),
            effective_from=str(data.get("effective_from", "2023-10-30")),
            effective_to=str(data.get("effective_to", "")),
            review_required=bool(data.get("review_required", True)),
            group_id=str(data.get("group_id", "")),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "pattern": self.pattern,
            "description": self.description,
            "profile_id": self.profile_id,
            "target_margin_pct": float(self.target_margin_pct),
            "exclusions": list(self.exclusions),
            "source": self.source,
            "effective_from": self.effective_from,
            "effective_to": self.effective_to,
            "review_required": self.review_required,
            "group_id": self.group_id,
        }

    def is_effective(self, reference_date: date | None = None) -> bool:
        reference = reference_date or date.today()
        try:
            start = date.fromisoformat(self.effective_from) if self.effective_from else None
            end = date.fromisoformat(self.effective_to) if self.effective_to else None
        except ValueError:
            # Uma data inválida deve permanecer visível para correção, em vez de
            # desativar silenciosamente a regra.
            return True
        return not ((start and reference < start) or (end and reference > end))

    def matches(self, ncm: str, reference_date: date | None = None) -> bool:
        normalized = normalize_ncm(ncm)
        return (
            bool(self.pattern)
            and normalized.startswith(self.pattern)
            and normalized not in self.exclusions
            and self.is_effective(reference_date)
        )


@dataclass
class CompanySettings:
    irpj_pct: Decimal = Decimal("1.50")
    irpj_additional_pct: Decimal = Decimal("0.50")
    csll_pct: Decimal = Decimal("1.00")
    card_pct: Decimal = Decimal("2.50")
    delivery_pct: Decimal = Decimal("3.50")
    other_variable_pct: Decimal = Decimal("0")
    default_margin_pct: Decimal = Decimal("15")
    default_profile_id: str = "integral_17_pis_cofins"
    price_endings: tuple[Decimal, ...] = (Decimal("0.50"), Decimal("0.99"))
    allow_icms_credit: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "CompanySettings":
        endings = tuple(
            decimal_value(value).quantize(MONEY)
            for value in data.get("price_endings", [0.50, 0.99])
        )
        return cls(
            irpj_pct=rate(data.get("irpj_pct", 1.50)),
            irpj_additional_pct=rate(data.get("irpj_additional_pct", 0.50)),
            csll_pct=rate(data.get("csll_pct", 1.00)),
            card_pct=rate(data.get("card_pct", 2.50)),
            delivery_pct=rate(data.get("delivery_pct", 3.50)),
            other_variable_pct=rate(data.get("other_variable_pct", 0)),
            default_margin_pct=percent(data.get("default_margin_pct", 15)),
            default_profile_id=str(
                data.get("default_profile_id", "integral_17_pis_cofins")
            ),
            price_endings=endings or (Decimal("0.50"), Decimal("0.99")),
            allow_icms_credit=bool(data.get("allow_icms_credit", True)),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "irpj_pct": float(self.irpj_pct),
            "irpj_additional_pct": float(self.irpj_additional_pct),
            "csll_pct": float(self.csll_pct),
            "card_pct": float(self.card_pct),
            "delivery_pct": float(self.delivery_pct),
            "other_variable_pct": float(self.other_variable_pct),
            "default_margin_pct": float(self.default_margin_pct),
            "default_profile_id": self.default_profile_id,
            "price_endings": [float(value) for value in self.price_endings],
            "allow_icms_credit": self.allow_icms_credit,
        }


def global_variable_burden_pct(settings: CompanySettings) -> Decimal:
    return sum(
        (
            settings.irpj_pct,
            settings.irpj_additional_pct,
            settings.csll_pct,
            settings.card_pct,
            settings.delivery_pct,
            settings.other_variable_pct,
        ),
        Decimal("0"),
    )


@dataclass
class ProductPricingInput:
    code: str = ""
    gtin: str = ""
    description: str = ""
    ncm: str = ""
    cest: str = ""
    cfop: str = ""
    quantity: Decimal = Decimal("1")
    gross_unit_cost: Decimal = Decimal("0")
    icms_credit_unit: Decimal = Decimal("0")
    target_margin_pct: Decimal | None = None
    profile_id: str = ""
    source_file: str = ""
    invoice_number: str = ""
    supplier_tax_id: str = ""
    notes: str = ""
    sale_price: Decimal | None = None

    def __post_init__(self) -> None:
        self.ncm = normalize_ncm(self.ncm)
        self.quantity = decimal_value(self.quantity, "1")
        self.gross_unit_cost = unit_cost(self.gross_unit_cost)
        self.icms_credit_unit = unit_cost(self.icms_credit_unit)
        if self.target_margin_pct is not None:
            self.target_margin_pct = percent(self.target_margin_pct)
        if self.sale_price is not None:
            sale_price = decimal_value(self.sale_price)
            if not sale_price.is_finite() or money(sale_price) <= 0:
                raise ValueError("Informe um preço de venda maior que zero.")
            self.sale_price = money(sale_price)

@dataclass(frozen=True)
class PricingResult:
    rule: NcmRule | None
    profile: TaxProfile
    gross_unit_cost: Decimal
    icms_credit_unit: Decimal
    net_unit_cost: Decimal
    target_margin_pct: Decimal | None
    variable_burden_pct: Decimal
    pricing_divisor: Decimal
    calculated_price: Decimal
    suggested_price: Decimal
    actual_margin_pct: Decimal
    unit_profit: Decimal
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def markup_factor(self) -> Decimal:
        if self.pricing_divisor <= 0:
            return Decimal("0.00")
        return (Decimal("1") / self.pricing_divisor).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

    @property
    def markup_pct(self) -> Decimal:
        if self.pricing_divisor <= 0:
            return Decimal("0.00")
        return (
            (Decimal("1") / self.pricing_divisor - Decimal("1")) * HUNDRED
        ).quantize(PERCENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class JudicialMedicineSuggestion:
    margin_pct: Decimal
    suggested_price: Decimal
    profit_amount: Decimal
    markup_pct: Decimal


def calculate_judicial_medicine_suggestions(
    cost_with_st: object,
    settings: CompanySettings | None = None,
) -> tuple[JudicialMedicineSuggestion, ...]:
    """Calculate fixed real-profit options from a medicine cost including ST.

    The informed cost is treated as the complete acquisition cost: there is no
    ICMS credit, fixed commission or output-tax profile.  The global operating
    rates from the spreadsheet base still apply over the sale value.  The
    regulatory PMVG ceiling cannot be derived from cost alone and must be
    checked separately for the medicine and presentation being quoted.
    """
    cost = unit_cost(cost_with_st)
    if cost <= 0:
        raise ValueError("O custo do medicamento com ST deve ser maior que zero.")

    company_settings = settings or CompanySettings()
    variable_burden_pct = global_variable_burden_pct(company_settings)
    variable_burden_rate = variable_burden_pct / HUNDRED

    suggestions: list[JudicialMedicineSuggestion] = []
    for margin_pct in JUDICIAL_MEDICINE_MARGINS:
        divisor = Decimal("1") - variable_burden_rate - margin_pct / HUNDRED
        if divisor <= 0:
            raise ValueError(
                "A soma dos encargos globais e da margem judicial deve ser menor que 100%."
            )
        suggested_price = (cost / divisor).quantize(MONEY, rounding=ROUND_HALF_UP)
        profit_amount = (
            suggested_price * (Decimal("1") - variable_burden_rate) - cost
        ).quantize(
            MONEY,
            rounding=ROUND_HALF_UP,
        )
        markup_pct = (
            (suggested_price / cost - Decimal("1")) * HUNDRED
        ).quantize(PERCENT, rounding=ROUND_HALF_UP)
        suggestions.append(
            JudicialMedicineSuggestion(
                margin_pct=margin_pct,
                suggested_price=suggested_price,
                profit_amount=profit_amount,
                markup_pct=markup_pct,
            )
        )
    return tuple(suggestions)


def find_rule(
    ncm: object,
    rules: Iterable[NcmRule],
    reference_date: date | None = None,
) -> NcmRule | None:
    candidates = matching_rules(ncm, rules, reference_date)
    if not candidates:
        return None
    return candidates[0]


def matching_rules(
    ncm: object,
    rules: Iterable[NcmRule],
    reference_date: date | None = None,
) -> list[NcmRule]:
    normalized = normalize_ncm(ncm)
    candidates = [
        rule for rule in rules if rule.matches(normalized, reference_date)
    ]
    return sorted(candidates, key=lambda rule: len(rule.pattern), reverse=True)


def round_up_to_endings(
    value: object,
    endings: Iterable[Decimal] = (Decimal("0.50"), Decimal("0.99")),
) -> Decimal:
    price = decimal_value(value)
    if price <= 0:
        return Decimal("0.00")
    ordered = sorted({decimal_value(item).quantize(MONEY) for item in endings})
    if not ordered:
        return price.quantize(MONEY, rounding=ROUND_CEILING)
    whole = price.to_integral_value(rounding=ROUND_FLOOR)
    for ending in ordered:
        candidate = whole + ending
        if candidate >= price:
            return candidate.quantize(MONEY)
    return (whole + Decimal("1") + ordered[0]).quantize(MONEY)


def calculate_price(
    item: ProductPricingInput,
    profile: TaxProfile,
    settings: CompanySettings,
    rule: NcmRule | None = None,
) -> PricingResult:
    warnings: list[str] = []
    credit = item.icms_credit_unit if settings.allow_icms_credit else Decimal("0")
    if credit > item.gross_unit_cost:
        warnings.append("Crédito de ICMS limitado ao custo bruto informado.")
        credit = item.gross_unit_cost
    net_cost = unit_cost(item.gross_unit_cost - credit)
    variable_burden = (
        profile.icms_pct
        + profile.pis_cofins_pct
        + profile.ampara_pct
        + global_variable_burden_pct(settings)
    )
    if item.sale_price is None:
        target_margin = (
            item.target_margin_pct
            if item.target_margin_pct is not None
            else rule.target_margin_pct if rule else settings.default_margin_pct
        )
        denominator = Decimal("1") - (variable_burden + target_margin) / HUNDRED
        if denominator <= 0:
            raise ValueError(
                "A soma da carga variável com a margem deve ser inferior a 100%."
            )
        calculated_price = (net_cost / denominator).quantize(
            UNIT_COST,
            rounding=ROUND_CEILING,
        )
        suggested = round_up_to_endings(calculated_price, settings.price_endings)
    else:
        target_margin = None
        calculated_price = suggested = item.sale_price
        denominator = net_cost / suggested
    raw_unit_profit = (
        suggested * (Decimal("1") - variable_burden / HUNDRED)
        - net_cost
    )
    actual_margin = (
        (raw_unit_profit / suggested * HUNDRED).quantize(
            PERCENT,
            rounding=ROUND_HALF_UP,
        )
        if suggested
        else Decimal("0")
    )
    unit_profit = raw_unit_profit.quantize(MONEY, rounding=ROUND_HALF_UP)
    if rule is None:
        warnings.append("NCM sem regra: perfil fiscal padrão aplicado.")
    elif rule.review_required:
        warnings.append("Regra demonstrativa inicial; validar vigência fiscal.")
    if target_margin is not None and actual_margin < target_margin:
        warnings.append("A margem após arredondamento ficou abaixo da meta.")
    return PricingResult(
        rule=rule,
        profile=profile,
        gross_unit_cost=item.gross_unit_cost,
        icms_credit_unit=credit,
        net_unit_cost=net_cost,
        target_margin_pct=target_margin,
        variable_burden_pct=variable_burden,
        pricing_divisor=denominator,
        calculated_price=calculated_price,
        suggested_price=suggested,
        actual_margin_pct=actual_margin,
        unit_profit=unit_profit,
        warnings=tuple(warnings),
    )
