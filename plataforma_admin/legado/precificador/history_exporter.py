from __future__ import annotations

from pathlib import Path


import plataforma_admin.legado.precificador.xlsxwriter as xlsxwriter
from plataforma_admin.legado.precificador.xlsxwriter.exceptions import XlsxWriterException

from plataforma_admin.legado.precificador.history_repository import HistoryDocument, HistoryItem, HistoryMovement


class HistoryExportError(RuntimeError):
    pass


def _adjustment_kind(item: HistoryItem) -> str:
    if item.approved_price is not None:
        return "Preço definido"
    if item.suggested_price is not None:
        return "Preço sugerido"
    return "Sem cálculo"


def export_history_report(
    destination: str | Path,
    movement: HistoryMovement,
    documents: list[HistoryDocument],
    items: list[HistoryItem],
    profile_names: dict[str, str],
    events: list[dict[str, object]],
) -> Path:
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    document_by_id = {document.id: document for document in documents}
    workbook = xlsxwriter.Workbook(path)
    try:
        workbook.set_properties(
            {
                "title": f"Histórico de precificação {movement.control_date}",
                "subject": "Ajustes definidos pelo usuário por data de controle",
                "author": "Precificador de Produtos",
                "comments": (
                    "A data de controle foi escolhida pelo usuário. "
                    "Datas de emissão dos XMLs são apenas informativas."
                ),
            }
        )
        title = workbook.add_format(
            {
                "bold": True,
                "font_size": 17,
                "font_color": "#FFFFFF",
                "bg_color": "#17324D",
                "valign": "vcenter",
            }
        )
        header = workbook.add_format(
            {
                "bold": True,
                "font_color": "#FFFFFF",
                "bg_color": "#1F4E78",
                "border": 1,
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        )
        text = workbook.add_format({"border": 1, "border_color": "#D9E2F3"})
        warning = workbook.add_format(
            {
                "border": 1,
                "border_color": "#D9E2F3",
                "bg_color": "#FFF2CC",
                "text_wrap": True,
            }
        )
        currency = workbook.add_format(
            {
                "border": 1,
                "border_color": "#D9E2F3",
                "num_format": '"R$" #,##0.00',
            }
        )
        unit_currency = workbook.add_format(
            {
                "border": 1,
                "border_color": "#D9E2F3",
                "num_format": '"R$" #,##0.0000',
            }
        )
        percentage = workbook.add_format(
            {
                "border": 1,
                "border_color": "#D9E2F3",
                "num_format": "0.00%",
            }
        )

        columns = [
            "Produto",
            "Código/GTIN",
            "NCM",
            "Identificação",
            "XML de origem",
            "Emissão do XML (informativa)",
            "Custo atual",
            "Preço sugerido",
            "Preço da listagem",
            "Classificação",
            "Origem do valor",
            "Perfil fiscal",
            "Alertas",
        ]

        def write_items_sheet(name: str, sheet_items: list[HistoryItem]) -> None:
            sheet = workbook.add_worksheet(name)
            sheet.hide_gridlines(2)
            sheet.set_row(0, 28)
            sheet.merge_range(
                0,
                0,
                0,
                len(columns) - 1,
                f"HISTÓRICO DE PREÇOS — DATA DE CONTROLE "
                f"{movement.control_date[8:10]}/{movement.control_date[5:7]}/"
                f"{movement.control_date[:4]}",
                title,
            )
            sheet.write(
                1,
                0,
                f"{movement.title or 'Sem título'} | "
                f"Status: {movement.status} | Revisão: {movement.revision}",
            )
            sheet.write(
                2,
                0,
                "A data de emissão do XML é informativa e não determina a data do histórico.",
            )
            header_row = 4
            for column, label in enumerate(columns):
                sheet.write(header_row, column, label, header)
            for offset, item in enumerate(sheet_items, 1):
                row = header_row + offset
                document = document_by_id.get(item.document_id)
                identifier = item.gtin or item.code
                values = [
                    item.description,
                    identifier,
                    item.ncm,
                    item.identity_basis,
                    document.source_name if document else "",
                    document.issue_date if document else "",
                ]
                for column, value in enumerate(values):
                    sheet.write(row, column, value, text)
                sheet.write(row, 6, float(item.gross_unit_cost), unit_currency)
                sheet.write(
                    row,
                    7,
                    float(item.suggested_price)
                    if item.suggested_price is not None
                    else None,
                    currency,
                )
                current_price = (
                    item.approved_price
                    if item.approved_price is not None
                    else item.suggested_price
                )
                sheet.write(
                    row,
                    8,
                    float(current_price) if current_price is not None else None,
                    currency,
                )
                sheet.write(row, 9, _adjustment_kind(item), text)
                sheet.write(
                    row,
                    10,
                    (
                        "Preço definido manualmente"
                        if item.approved_price is not None
                        else "Preço sugerido pelo cálculo"
                    ),
                    text,
                )
                sheet.write(
                    row,
                    11,
                    profile_names.get(item.profile_id, item.profile_id),
                    text,
                )
                sheet.write(row, 12, item.warnings, warning if item.warnings else text)
            last_row = max(header_row + len(sheet_items), header_row + 1)
            sheet.autofilter(header_row, 0, last_row, len(columns) - 1)
            sheet.freeze_panes(header_row + 1, 4)
            sheet.set_column("A:A", 38)
            sheet.set_column("B:F", 20)
            sheet.set_column("G:I", 17)
            sheet.set_column("J:L", 24)
            sheet.set_column("M:M", 55)

        write_items_sheet("Listagem do dia", items)

        xml_sheet = workbook.add_worksheet("XMLs vinculados")
        xml_headers = [
            "Arquivo",
            "NF-e",
            "Chave",
            "Fornecedor",
            "CNPJ/CPF",
            "Emissão (informativa)",
            "Produtos",
            "Medicamentos ignorados",
            "Vinculado em",
            "Caminho original",
        ]
        for column, label in enumerate(xml_headers):
            xml_sheet.write(0, column, label, header)
        for row, document in enumerate(documents, 1):
            values = [
                document.source_name,
                document.invoice_number,
                document.access_key,
                document.emitter,
                document.emitter_tax_id,
                document.issue_date,
                document.product_count,
                document.skipped_medicine_count,
                document.imported_at,
                document.source_path,
            ]
            for column, value in enumerate(values):
                xml_sheet.write(row, column, value, text)
        xml_sheet.autofilter(0, 0, max(1, len(documents)), len(xml_headers) - 1)
        xml_sheet.freeze_panes(1, 0)
        xml_sheet.set_column("A:F", 24)
        xml_sheet.set_column("G:I", 18)
        xml_sheet.set_column("J:J", 55)

        audit_sheet = workbook.add_worksheet("Auditoria")
        audit_sheet.write_row(0, 0, ["Campo", "Valor"], header)
        audit_values = [
            ("Data de controle", movement.control_date),
            ("Título", movement.title),
            ("Observação", movement.notes),
            ("Status", movement.status),
            ("Revisão", movement.revision),
            ("Criado em", movement.created_at),
            ("Atualizado em", movement.updated_at),
            ("Finalizado em", movement.finalized_at),
        ]
        for row, (field, value) in enumerate(audit_values, 1):
            audit_sheet.write(row, 0, field, text)
            audit_sheet.write(row, 1, value, text)
        event_row = len(audit_values) + 3
        audit_sheet.write_row(
            event_row,
            0,
            ["Data/hora", "Ação", "Detalhes"],
            header,
        )
        for offset, event in enumerate(events, 1):
            audit_sheet.write(event_row + offset, 0, event["occurred_at"], text)
            audit_sheet.write(event_row + offset, 1, event["action"], text)
            audit_sheet.write(event_row + offset, 2, event["details"], text)
        audit_sheet.set_column("A:A", 26)
        audit_sheet.set_column("B:B", 35)
        audit_sheet.set_column("C:C", 70)

        workbook.close()
    except (OSError, XlsxWriterException) as exc:
        raise HistoryExportError(str(exc)) from exc
    return path
