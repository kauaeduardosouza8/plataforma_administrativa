"""Geração segura das faturas a partir do modelo Word."""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape
from zipfile import ZipFile, ZipInfo

from docx import Document
from docx.oxml.ns import qn
from lxml import etree
from num2words import num2words

from plataforma_admin.legado.faturas.validators import format_brl, parse_brl, safe_filename_component, validate_invoice_dates


REQUIRED_MARKERS = {
    "{{SACADO}}", "{{ENDERECO}}", "{{CIDADE_ESTADO}}", "{{CEP}}",
    "{{TELEFONE}}", "{{CNPJ}}", "{{IE}}", "{{NUMERO_FATURA}}",
    "{{VALOR}}", "{{VALOR_EXTENSO}}", "{{DATA_EMISSAO}}",
    "{{VENCIMENTO}}", "{{PERIODO}}",
}
MARKER_PATTERN = re.compile(r"\{\{[^{}]+\}\}")
CONTENT_PART_PATTERN = re.compile(
    r"^word/(?:document|header\d+|footer\d+|footnotes|endnotes)\.xml$"
)


@dataclass(frozen=True)
class InvoiceRequest:
    company: dict
    invoice_number: str
    value: Decimal
    issue_date: date
    due_date: date
    period_start: date
    period_end: date


@dataclass(frozen=True)
class GeneratedInvoice:
    path: Path
    sha256: str
    markers: dict[str, str]


def amount_in_words(value: Decimal) -> str:
    value = parse_brl(value)
    cents_total = int(value * 100)
    reais, cents = divmod(cents_total, 100)
    parts: list[str] = []
    if reais:
        suffix = "real" if reais == 1 else "reais"
        parts.append(f"{num2words(reais, lang='pt_BR')} {suffix}")
    if cents:
        suffix = "centavo" if cents == 1 else "centavos"
        parts.append(f"{num2words(cents, lang='pt_BR')} {suffix}")
    if not parts:
        parts.append("zero reais")
    return " e ".join(parts).capitalize()


def _replace_markers_in_paragraph(paragraph_xml, markers: dict[str, str]) -> set[str]:
    nodes = paragraph_xml.findall(".//" + qn("w:t"))
    if not nodes:
        return set()
    original = "".join(node.text or "" for node in nodes)
    matches: list[tuple[int, int, str]] = []
    found: set[str] = set()
    for marker, replacement in markers.items():
        start = 0
        while True:
            index = original.find(marker, start)
            if index < 0:
                break
            matches.append((index, index + len(marker), replacement))
            found.add(marker)
            start = index + len(marker)
    if not matches:
        return found

    spans: list[tuple[int, int]] = []
    cursor = 0
    for node in nodes:
        end = cursor + len(node.text or "")
        spans.append((cursor, end))
        cursor = end

    for match_start, match_end, replacement in sorted(matches, reverse=True):
        start_node = end_node = None
        start_offset = end_offset = 0
        for index, (node_start, node_end) in enumerate(spans):
            if start_node is None and node_start <= match_start < node_end:
                start_node, start_offset = index, match_start - node_start
            if node_start < match_end <= node_end:
                end_node, end_offset = index, match_end - node_start
                break
        if start_node is None or end_node is None:
            continue
        if start_node == end_node:
            text = nodes[start_node].text or ""
            nodes[start_node].text = text[:start_offset] + replacement + text[end_offset:]
        else:
            first = nodes[start_node].text or ""
            last = nodes[end_node].text or ""
            nodes[start_node].text = first[:start_offset] + replacement
            for index in range(start_node + 1, end_node):
                nodes[index].text = ""
            nodes[end_node].text = last[end_offset:]
        nodes[start_node].set(qn("xml:space"), "preserve")
    return found


def _iter_part_roots(document: Document):
    """Percorre somente partes que já existem, sem criar cabeçalhos/rodapés."""
    seen: set[int] = set()
    roots = []
    for part in document.part.package.parts:
        part_name = str(part.partname).lstrip("/")
        root = getattr(part, "_element", None)
        if root is not None and CONTENT_PART_PATTERN.fullmatch(part_name):
            roots.append(root)
    for root in roots:
        identity = id(root)
        if identity not in seen:
            seen.add(identity)
            yield root


def _document_text(document: Document) -> str:
    texts: list[str] = []
    for root in _iter_part_roots(document):
        texts.extend(node.text or "" for node in root.findall(".//" + qn("w:t")))
    return "".join(texts)


def replace_document_markers(document: Document, markers: dict[str, str]) -> None:
    before = set(MARKER_PATTERN.findall(_document_text(document)))
    missing = REQUIRED_MARKERS - before
    if missing:
        raise ValueError("O modelo não contém os marcadores obrigatórios: " + ", ".join(sorted(missing)))
    for root in _iter_part_roots(document):
        for paragraph in root.findall(".//" + qn("w:p")):
            _replace_markers_in_paragraph(paragraph, markers)
    unresolved = set(MARKER_PATTERN.findall(_document_text(document)))
    if unresolved:
        raise ValueError("Marcadores não substituídos: " + ", ".join(sorted(unresolved)))


def _markers_in_xml_part(xml_content: bytes) -> set[str]:
    root = etree.fromstring(xml_content)
    found: set[str] = set()
    for paragraph in root.iter(qn("w:p")):
        text = "".join(node.text or "" for node in paragraph.iter(qn("w:t")))
        found.update(MARKER_PATTERN.findall(text))
    return found


def _patch_xml_part(xml_content: bytes, markers: dict[str, str]) -> tuple[bytes, set[str]]:
    """Substitui texto preservando os bytes do XML sempre que o marcador não está fragmentado."""
    patched = xml_content
    found: set[str] = set()
    for marker, replacement in markers.items():
        encoded_marker = marker.encode("utf-8")
        if encoded_marker in patched:
            found.add(marker)
            patched = patched.replace(
                encoded_marker,
                xml_escape(str(replacement)).encode("utf-8"),
            )

    # O Word pode dividir um marcador entre vários runs. Nesse caso isolado,
    # usa-se a árvore XML apenas para a parte afetada.
    root = etree.fromstring(patched)
    split_marker_found = False
    for paragraph in root.iter(qn("w:p")):
        replaced = _replace_markers_in_paragraph(paragraph, markers)
        if replaced:
            found.update(replaced)
            split_marker_found = True
    if split_marker_found:
        patched = etree.tostring(
            root,
            encoding="UTF-8",
            xml_declaration=True,
            standalone=True,
        )
    return patched, found


def _write_patched_package(
    template_path: Path,
    destination: Path,
    markers: dict[str, str],
) -> None:
    """Copia o pacote DOCX alterando apenas os XMLs de conteúdo já existentes."""
    entries: list[tuple[ZipInfo, bytes]] = []
    found: set[str] = set()
    unresolved: set[str] = set()
    with ZipFile(template_path, "r") as source:
        archive_comment = source.comment
        for info in source.infolist():
            content = source.read(info.filename)
            if CONTENT_PART_PATTERN.fullmatch(info.filename):
                content, part_found = _patch_xml_part(content, markers)
                found.update(part_found)
                unresolved.update(_markers_in_xml_part(content))
            entries.append((info, content))

    missing = REQUIRED_MARKERS - found
    if missing:
        raise ValueError(
            "O modelo não contém os marcadores obrigatórios: " + ", ".join(sorted(missing))
        )
    if unresolved:
        raise ValueError("Marcadores não substituídos: " + ", ".join(sorted(unresolved)))

    with ZipFile(destination, "w") as target:
        target.comment = archive_comment
        for info, content in entries:
            target.writestr(info, content)


def _unique_destination(output_dir: Path, stem: str) -> Path:
    candidate = output_dir / f"{stem}.docx"
    counter = 2
    while candidate.exists():
        candidate = output_dir / f"{stem}_{counter}.docx"
        counter += 1
    return candidate


def generate_invoice(template_path: Path, output_dir: Path, request: InvoiceRequest) -> GeneratedInvoice:
    number = request.invoice_number.strip()
    if not number:
        raise ValueError("Informe o número da fatura.")
    value = parse_brl(request.value)
    validate_invoice_dates(request.issue_date, request.due_date, request.period_start, request.period_end)
    if not template_path.is_file():
        raise FileNotFoundError(f"Modelo não encontrado: {template_path}")

    company = request.company
    markers = {
        "{{SACADO}}": company.get("sacado") or "",
        "{{ENDERECO}}": company.get("endereco") or "",
        "{{CIDADE_ESTADO}}": company.get("cidade_estado") or "",
        "{{CEP}}": company.get("cep") or "",
        "{{TELEFONE}}": company.get("telefone") or "",
        "{{CNPJ}}": company.get("cnpj") or "",
        "{{IE}}": company.get("ie") or "",
        "{{NUMERO_FATURA}}": number,
        "{{VALOR}}": format_brl(value),
        "{{VALOR_EXTENSO}}": amount_in_words(value),
        "{{DATA_EMISSAO}}": request.issue_date.strftime("%d/%m/%Y"),
        "{{VENCIMENTO}}": request.due_date.strftime("%d/%m/%Y"),
        "{{PERIODO}}": f"{request.period_start:%d/%m/%Y} a {request.period_end:%d/%m/%Y}",
    }

    output_dir = output_dir / f"{request.issue_date:%Y-%m}"
    output_dir.mkdir(parents=True, exist_ok=True)
    company_name = safe_filename_component(str(company.get("sacado") or "empresa"))
    invoice_number = safe_filename_component(number, fallback="sem_numero", limit=40)
    stem = f"Fatura_{company_name}_{invoice_number}_{request.issue_date:%Y-%m-%d}"
    destination = _unique_destination(output_dir, stem)
    temporary = output_dir / f".{uuid.uuid4().hex}.tmp.docx"
    try:
        _write_patched_package(template_path, temporary, markers)
        while True:
            try:
                os.rename(temporary, destination)
                break
            except FileExistsError:
                destination = _unique_destination(output_dir, stem)
    finally:
        temporary.unlink(missing_ok=True)

    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    return GeneratedInvoice(destination, digest, markers)
