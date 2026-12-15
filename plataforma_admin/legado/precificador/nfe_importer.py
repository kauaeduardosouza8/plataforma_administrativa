from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from plataforma_admin.legado.precificador.pricing_engine import ProductPricingInput, money


POSITIVE_COST_TAGS = (
    "vProd",
    "vFrete",
    "vSeg",
    "vOutro",
    "vIPI",
    "vII",
    "vICMSST",
    "vFCPST",
    "vICMSMonoReten",
    "vIPIDevol",
    "vIS",
    "vIBS",
    "vCBS",
)


@dataclass(frozen=True)
class ImportedInvoice:
    source_path: Path
    number: str
    emitter: str
    access_key: str
    products: tuple[ProductPricingInput, ...]
    skipped_medicines: tuple["SkippedMedicine", ...] = ()
    issue_date: str = ""
    emitter_tax_id: str = ""


@dataclass(frozen=True)
class SkippedMedicine:
    code: str
    description: str
    ncm: str
    anvisa_code: str
    pmc: Decimal | None
    detection_reason: str


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child(element: ET.Element | None, name: str) -> ET.Element | None:
    if element is None:
        return None
    return next((node for node in element if local_name(node.tag) == name), None)


def descendants(element: ET.Element | None, name: str) -> list[ET.Element]:
    if element is None:
        return []
    return [node for node in element.iter() if local_name(node.tag) == name]


def text_at(element: ET.Element | None, *path: str) -> str:
    node = element
    for part in path:
        node = child(node, part)
        if node is None:
            return ""
    return (node.text or "").strip()


def first_descendant_text(element: ET.Element | None, name: str) -> str:
    if element is None:
        return ""
    node = next(
        (item for item in element.iter() if local_name(item.tag) == name),
        None,
    )
    return (node.text or "").strip() if node is not None else ""


def decimal_text(value: str) -> Decimal:
    try:
        return Decimal(value or "0")
    except InvalidOperation:
        return Decimal("0")


def is_medicine_ncm(value: object) -> bool:
    digits = re.sub(r"\D", "", str(value or ""))
    return digits.startswith(("3003", "3004"))


def _summed_tax_if_indicated(imposto: ET.Element | None, group: str, value_tag: str) -> Decimal:
    group_node = child(imposto, group)
    if group_node is None or first_descendant_text(group_node, "indSoma" + group) != "1":
        return Decimal("0")
    return decimal_text(first_descendant_text(group_node, value_tag))


def _effective_item_total(
    det: ET.Element,
    prod: ET.Element,
    imposto: ET.Element | None,
) -> Decimal:
    total = sum(
        (
            decimal_text(text_at(prod, tag))
            if tag in {"vProd", "vFrete", "vSeg", "vOutro"}
            else decimal_text(first_descendant_text(det, tag))
            for tag in POSITIVE_COST_TAGS
        ),
        Decimal("0"),
    )
    total += _summed_tax_if_indicated(imposto, "PISST", "vPIS")
    total += _summed_tax_if_indicated(imposto, "COFINSST", "vCOFINS")
    total -= decimal_text(text_at(prod, "vDesc"))
    if first_descendant_text(imposto, "indDeduzDeson") == "1":
        total -= decimal_text(first_descendant_text(imposto, "vICMSDeson"))
    if text_at(prod, "indTot") == "0":
        return Decimal("0")
    return money(total)


def _icms_credit(imposto: ET.Element | None) -> Decimal:
    icms = child(imposto, "ICMS")
    tax_group = next(iter(icms), None) if icms is not None else None
    if tax_group is None:
        return Decimal("0.00")

    csosn = text_at(tax_group, "CSOSN")
    if csosn:
        if csosn != "101":
            return Decimal("0.00")
        return money(text_at(tax_group, "vCredICMSSN"))

    cst = text_at(tax_group, "CST")
    creditable_cst = {"00", "10", "20", "51", "70", "90"}
    if cst not in creditable_cst:
        return Decimal("0.00")
    return money(text_at(tax_group, "vICMS"))


def _detect_medicine(prod: ET.Element) -> SkippedMedicine | None:
    medicine_group = child(prod, "med")
    pmc_text = text_at(medicine_group, "vPMC")
    anvisa_code = text_at(medicine_group, "cProdANVISA")
    ncm = text_at(prod, "NCM")
    reasons: list[str] = []
    if medicine_group is not None:
        reasons.append("grupo <med> da NF-e")
    if pmc_text:
        reasons.append("PMC informado")
    if anvisa_code:
        reasons.append("código ANVISA informado")
    if is_medicine_ncm(ncm):
        reasons.append("NCM de medicamento")
    if not reasons:
        return None
    return SkippedMedicine(
        code=text_at(prod, "cProd"),
        description=text_at(prod, "xProd"),
        ncm=ncm,
        anvisa_code=anvisa_code,
        pmc=money(pmc_text) if pmc_text else None,
        detection_reason=", ".join(reasons),
    )


def parse_nfe_for_pricing(xml_path: str | Path) -> ImportedInvoice:
    path = Path(xml_path)
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ValueError(f"Não foi possível ler a NF-e '{path.name}': {exc}") from exc

    inf_nfe = next(
        (node for node in root.iter() if local_name(node.tag) == "infNFe"),
        None,
    )
    if inf_nfe is None:
        raise ValueError(f"O arquivo '{path.name}' não contém uma estrutura infNFe.")

    ide = child(inf_nfe, "ide")
    emit = child(inf_nfe, "emit")
    protocol = next(
        (node for node in root.iter() if local_name(node.tag) == "infProt"),
        None,
    )
    invoice_number = text_at(ide, "nNF")
    issue_date = text_at(ide, "dhEmi") or text_at(ide, "dEmi")
    issue_date = issue_date[:10]
    emitter_tax_id = text_at(emit, "CNPJ") or text_at(emit, "CPF")
    access_key = text_at(protocol, "chNFe")
    if not access_key:
        access_key = inf_nfe.attrib.get("Id", "").removeprefix("NFe")

    products: list[ProductPricingInput] = []
    skipped_medicines: list[SkippedMedicine] = []
    item_count = 0
    for det in descendants(inf_nfe, "det"):
        prod = child(det, "prod")
        if prod is None:
            continue
        item_count += 1
        medicine = _detect_medicine(prod)
        if medicine is not None:
            skipped_medicines.append(medicine)
            continue
        imposto = child(det, "imposto")
        quantity = decimal_text(text_at(prod, "qCom"))
        notes: list[str] = []
        if quantity <= 0:
            quantity = Decimal("1")
            notes.append("Quantidade comercial ausente ou zero; considerado 1.")
        effective_total = _effective_item_total(det, prod, imposto)
        credit_total = _icms_credit(imposto)
        products.append(
            ProductPricingInput(
                code=text_at(prod, "cProd"),
                gtin=text_at(prod, "cEAN"),
                description=text_at(prod, "xProd"),
                ncm=text_at(prod, "NCM"),
                cest=text_at(prod, "CEST"),
                cfop=text_at(prod, "CFOP"),
                quantity=quantity,
                gross_unit_cost=effective_total / quantity,
                icms_credit_unit=credit_total / quantity,
                source_file=path.name,
                invoice_number=invoice_number,
                supplier_tax_id=emitter_tax_id,
                notes=" ".join(notes),
            )
        )

    if item_count == 0:
        raise ValueError(f"A NF-e '{path.name}' não possui itens de produto.")
    return ImportedInvoice(
        source_path=path,
        number=invoice_number,
        emitter=text_at(emit, "xNome"),
        access_key=access_key,
        products=tuple(products),
        skipped_medicines=tuple(skipped_medicines),
        issue_date=issue_date,
        emitter_tax_id=emitter_tax_id,
    )
