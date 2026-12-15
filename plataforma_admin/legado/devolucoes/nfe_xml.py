from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from .validators import cnpj_digits, is_valid_cnpj


MAX_XML_SIZE = 10 * 1024 * 1024


class NfeImportError(ValueError):
    """Erro de validação de um XML selecionado para importação."""


@dataclass(frozen=True)
class NfeReturnItem:
    description: str
    quantity: str
    unit: str
    total_cents: int | None

    @property
    def quantity_display(self) -> str:
        return f"{self.quantity} {self.unit}".strip()


@dataclass(frozen=True)
class NfeReturnData:
    supplier_name: str
    supplier_cnpj: str
    invoice_number: str
    issued_on: str
    total_cents: int
    total_text: str
    original_invoice: str
    access_key: str
    items: tuple[NfeReturnItem, ...]

    @property
    def product_description(self) -> str:
        return "; ".join(item.description for item in self.items)

    @property
    def quantity_summary(self) -> str:
        return "; ".join(item.quantity_display for item in self.items)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _direct_child(element: ET.Element | None, name: str) -> ET.Element | None:
    if element is None:
        return None
    return next((child for child in element if _local_name(child.tag) == name), None)


def _descendant(element: ET.Element, name: str) -> ET.Element | None:
    return next((node for node in element.iter() if _local_name(node.tag) == name), None)


def _path(element: ET.Element | None, *names: str) -> ET.Element | None:
    current = element
    for name in names:
        current = _direct_child(current, name)
        if current is None:
            return None
    return current


def _text(element: ET.Element | None) -> str:
    return "" if element is None or element.text is None else element.text.strip()


def _path_text(element: ET.Element | None, *names: str) -> str:
    return _text(_path(element, *names))


def _decimal(text: str, field: str) -> Decimal:
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise NfeImportError(f"O XML possui {field} inválido") from exc
    if not value.is_finite():
        raise NfeImportError(f"O XML possui {field} inválido")
    return value


def _money_cents(text: str, field: str, *, required: bool = True) -> int | None:
    if not text:
        if required:
            raise NfeImportError(f"O XML não informa {field}")
        return None
    value = _decimal(text, field)
    if required and value <= 0:
        raise NfeImportError(f"O XML possui {field} igual ou inferior a zero")
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _decimal_display(text: str, field: str) -> str:
    value = _decimal(text, field)
    if value <= 0:
        raise NfeImportError(f"O XML possui {field} igual ou inferior a zero")
    rendered = format(value.normalize(), "f")
    if "." in rendered:
        rendered = rendered.rstrip("0").rstrip(".")
    return rendered.replace(".", ",")


def _currency_text(cents: int) -> str:
    value = Decimal(cents) / Decimal(100)
    return f"{value:.2f}".replace(".", ",")


def _invoice_from_access_key(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) != 44:
        return ""
    number = digits[25:34]
    return str(int(number)) if number.isdigit() else ""


def _original_invoice(inf_nfe: ET.Element) -> str:
    ide = _direct_child(inf_nfe, "ide")
    if ide is None:
        return ""
    for reference in ide:
        if _local_name(reference.tag) != "NFref":
            continue
        ref_key = _path_text(reference, "refNFe")
        if ref_key:
            return _invoice_from_access_key(ref_key)
        number = _path_text(reference, "refNF", "nNF")
        if number:
            return number.lstrip("0") or "0"
    return ""


def read_return_nfe(path: str | Path) -> NfeReturnData:
    xml_path = Path(path)
    if xml_path.suffix.lower() != ".xml":
        raise NfeImportError("Selecione um arquivo XML")
    try:
        size = xml_path.stat().st_size
    except OSError as exc:
        raise NfeImportError("Não foi possível acessar o arquivo selecionado") from exc
    if size <= 0:
        raise NfeImportError("O arquivo XML está vazio")
    if size > MAX_XML_SIZE:
        raise NfeImportError("O arquivo XML excede o limite de 10 MB")
    try:
        raw_xml = xml_path.read_bytes()
    except OSError as exc:
        raise NfeImportError("Não foi possível ler o arquivo selecionado") from exc
    if b"<!DOCTYPE" in raw_xml.upper():
        raise NfeImportError("XML com declaração DOCTYPE não é aceito")
    try:
        root = ET.fromstring(raw_xml)
    except ET.ParseError as exc:
        raise NfeImportError("O arquivo não contém um XML válido") from exc

    inf_nfe = _descendant(root, "infNFe")
    if inf_nfe is None:
        raise NfeImportError("O arquivo não contém uma NF-e")
    ide = _direct_child(inf_nfe, "ide")
    if ide is None or _path_text(ide, "mod") != "55":
        raise NfeImportError("O arquivo não é uma NF-e modelo 55")
    if _path_text(ide, "finNFe") != "4":
        raise NfeImportError(
            "Importação recusada: a finalidade da NF-e não é devolução (finNFe 4)"
        )
    if _path_text(ide, "tpNF") != "1":
        raise NfeImportError(
            "Importação recusada: selecione uma NF-e de devolução de saída"
        )

    protocol = _descendant(root, "infProt")
    status = _path_text(protocol, "cStat")
    if status and status != "100":
        reason = _path_text(protocol, "xMotivo")
        suffix = f" ({reason})" if reason else ""
        raise NfeImportError(f"A NF-e não está autorizada: cStat {status}{suffix}")

    supplier = _direct_child(inf_nfe, "dest")
    supplier_name = _path_text(supplier, "xNome")
    supplier_cnpj = cnpj_digits(_path_text(supplier, "CNPJ"))
    if not supplier_name:
        raise NfeImportError("O XML não informa a razão social do fornecedor destinatário")
    if not is_valid_cnpj(supplier_cnpj):
        raise NfeImportError("O XML não informa um CNPJ válido para o fornecedor destinatário")

    invoice_text = _path_text(ide, "nNF")
    if not invoice_text or not invoice_text.isdigit():
        raise NfeImportError("O XML não informa um número válido para a NF-e")
    invoice_number = invoice_text.lstrip("0") or "0"
    issued_text = _path_text(ide, "dhEmi") or _path_text(ide, "dEmi")
    issued_on = issued_text[:10]
    try:
        date.fromisoformat(issued_on)
    except ValueError as exc:
        raise NfeImportError("O XML não informa uma data de emissão válida") from exc

    total_text = _path_text(inf_nfe, "total", "ICMSTot", "vNF")
    if not total_text:
        total_text = _path_text(inf_nfe, "total", "IBSCBSTot", "vNFTot")
    total_cents = _money_cents(total_text, "o valor total da NF-e")
    assert total_cents is not None

    items: list[NfeReturnItem] = []
    for detail in inf_nfe:
        if _local_name(detail.tag) != "det":
            continue
        product = _direct_child(detail, "prod")
        description = _path_text(product, "xProd")
        quantity_text = _path_text(product, "qCom") or _path_text(product, "qTrib")
        unit = _path_text(product, "uCom") or _path_text(product, "uTrib")
        if not description or not quantity_text:
            raise NfeImportError("O XML possui um item sem descrição ou quantidade")
        item_total = _money_cents(
            _path_text(product, "vProd"), "valor do item", required=False
        )
        items.append(
            NfeReturnItem(
                description=description,
                quantity=_decimal_display(quantity_text, "quantidade do item"),
                unit=unit,
                total_cents=item_total,
            )
        )
    if not items:
        raise NfeImportError("A NF-e não possui produtos para importar")

    access_key = re.sub(r"\D", "", inf_nfe.attrib.get("Id", ""))
    if len(access_key) != 44:
        access_key = re.sub(r"\D", "", _path_text(protocol, "chNFe"))

    return NfeReturnData(
        supplier_name=supplier_name,
        supplier_cnpj=supplier_cnpj,
        invoice_number=invoice_number,
        issued_on=issued_on,
        total_cents=total_cents,
        total_text=_currency_text(total_cents),
        original_invoice=_original_invoice(inf_nfe),
        access_key=access_key,
        items=tuple(items),
    )
