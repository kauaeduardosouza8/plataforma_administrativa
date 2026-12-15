from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Iterable


import plataforma_admin.legado.precificador.xlsxwriter as xlsxwriter
from plataforma_admin.legado.precificador.xlsxwriter.utility import xl_rowcol_to_cell

from plataforma_admin.legado.precificador.pricing_engine import CompanySettings, NcmRule, PricingResult, ProductPricingInput, TaxProfile


@dataclass(frozen=True)
class ExportRow:
    item: ProductPricingInput
    result: PricingResult


def _commercial_formula(calculated_expression: str, endings: Iterable[Decimal]) -> str:
    ordered = sorted({Decimal(str(value)).quantize(Decimal("0.01")) for value in endings})
    if not ordered:
        return f"=ROUNDUP({calculated_expression},2)"
    expression = f"INT({calculated_expression})+1+{float(ordered[0]):.2f}"
    for ending in reversed(ordered):
        ending_text = f"{float(ending):.2f}"
        expression = (
            f"IF({calculated_expression}<=INT({calculated_expression})+{ending_text},"
            f"INT({calculated_expression})+{ending_text},{expression})"
        )
    return "=" + expression


def export_pricing_workbook(
    destination: str | Path,
    rows: Iterable[ExportRow],
    settings: CompanySettings,
    profiles: Iterable[TaxProfile],
    rules: Iterable[NcmRule],
) -> Path:
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    row_list = list(rows)
    has_informed_price = any(row.item.sale_price is not None for row in row_list)
    profile_list = list(profiles)
    rule_list = list(rules)
    workbook = xlsxwriter.Workbook(path)
    workbook.set_properties(
        {
            "title": "Análise e geração de preços",
            "subject": "Precificação auditável por NCM",
            "author": "Precificador de Produtos",
            "comments": "Regras demonstrativas iniciais sujeitas a validação fiscal.",
        }
    )
    workbook.set_calc_mode("auto")

    title = workbook.add_format(
        {
            "bold": True,
            "font_size": 18,
            "font_color": "#FFFFFF",
            "bg_color": "#17324D",
            "align": "left",
            "valign": "vcenter",
        }
    )
    subtitle = workbook.add_format(
        {"font_color": "#44546A", "italic": True, "text_wrap": True, "valign": "top"}
    )
    header = workbook.add_format(
        {
            "bold": True,
            "font_color": "#FFFFFF",
            "bg_color": "#1F4E78",
            "border": 1,
            "border_color": "#D9E2F3",
            "align": "center",
            "valign": "vcenter",
            "text_wrap": True,
        }
    )
    text = workbook.add_format({"border": 1, "border_color": "#D9E2F3"})
    integer = workbook.add_format(
        {"border": 1, "border_color": "#D9E2F3", "num_format": "0.0000"}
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
        {"border": 1, "border_color": "#D9E2F3", "num_format": "0.00%"}
    )
    warning = workbook.add_format(
        {
            "border": 1,
            "border_color": "#D9E2F3",
            "bg_color": "#FFF2CC",
            "font_color": "#7F6000",
            "text_wrap": True,
        }
    )

    sheet = workbook.add_worksheet("Precificação")
    sheet.hide_gridlines(2)
    sheet.set_tab_color("#ED7D31")
    sheet.set_row(0, 30)
    sheet.merge_range("A1:S1", "ANÁLISE E GERAÇÃO DE PREÇOS", title)
    sheet.merge_range(
        "A2:S2",
        "Valores calculados com regras editáveis por NCM. Confira os alertas e valide "
        "as regras fiscais com a contabilidade antes de usar os preços.",
        subtitle,
    )
    sheet.merge_range(
        "A3:S3",
        f"Gerado em {datetime.now():%d/%m/%Y %H:%M} | "
        "Os preços sugeridos seguem os finais comerciais configurados.",
        subtitle,
    )
    headers = [
        "Produto",
        "Código",
        "NCM",
        "CEST",
        "CFOP",
        "Quantidade",
        "Custo bruto unit.",
        "Crédito ICMS unit.",
        "Custo líquido unit.",
        "Perfil fiscal",
        "Carga variável",
        "Margem meta",
        "Preço de venda" if has_informed_price else "Preço sugerido",
        "Margem real",
        "Markup",
        "Lucro unitário",
        "Alertas",
        "NF-e",
        "Arquivo de origem",
    ]
    header_row = 4
    for col, label in enumerate(headers):
        sheet.write(header_row, col, label, header)
    sheet.set_row(header_row, 34)

    for offset, export_row in enumerate(row_list, 1):
        excel_row = header_row + offset
        item = export_row.item
        result = export_row.result
        profile_fill = workbook.add_format(
            {
                "border": 1,
                "border_color": "#D9E2F3",
                "bg_color": result.profile.color,
                "font_color": "#000000",
            }
        )
        def write_text(col: int, value: str, cell_format=text) -> None:
            if value:
                sheet.write_string(excel_row, col, value, cell_format)
            else:
                sheet.write_blank(excel_row, col, None, cell_format)

        write_text(0, item.description)
        write_text(1, item.code)
        write_text(2, item.ncm)
        write_text(3, item.cest)
        write_text(4, item.cfop)
        sheet.write_number(excel_row, 5, float(item.quantity), integer)
        sheet.write_number(excel_row, 6, float(result.gross_unit_cost), unit_currency)
        sheet.write_number(excel_row, 7, float(result.icms_credit_unit), unit_currency)
        cost_cell = xl_rowcol_to_cell(excel_row, 8)
        gross_cell = xl_rowcol_to_cell(excel_row, 6)
        credit_cell = xl_rowcol_to_cell(excel_row, 7)
        sheet.write_formula(
            excel_row,
            8,
            f"=MAX(0,{gross_cell}-{credit_cell})",
            unit_currency,
            float(result.net_unit_cost),
        )
        sheet.write_string(excel_row, 9, result.profile.name, profile_fill)
        sheet.write_number(
            excel_row, 10, float(result.variable_burden_pct / Decimal("100")), percentage
        )
        burden_cell = xl_rowcol_to_cell(excel_row, 10)
        margin_cell = xl_rowcol_to_cell(excel_row, 11)
        suggested_cell = xl_rowcol_to_cell(excel_row, 12)
        if result.target_margin_pct is None:
            sheet.write_blank(excel_row, 11, None, percentage)
            sheet.write_number(excel_row, 12, float(result.suggested_price), currency)
            markup_formula = f"=IFERROR({suggested_cell}/{cost_cell}-1,0)"
        else:
            sheet.write_number(
                excel_row, 11, float(result.target_margin_pct / Decimal("100")), percentage
            )
            calculated_expression = f"({cost_cell}/(1-{burden_cell}-{margin_cell}))"
            sheet.write_formula(
                excel_row,
                12,
                _commercial_formula(calculated_expression, settings.price_endings),
                currency,
                float(result.suggested_price),
            )
            markup_formula = f"=IFERROR(1/(1-{burden_cell}-{margin_cell})-1,0)"
        margin_formula = (
            f"=IFERROR(({suggested_cell}*(1-{burden_cell})-{cost_cell})"
            f"/{suggested_cell},0)"
        )
        sheet.write_formula(
            excel_row, 13, margin_formula, percentage, float(result.actual_margin_pct / 100)
        )
        sheet.write_formula(
            excel_row,
            14,
            markup_formula,
            percentage,
            float(result.markup_pct / 100),
        )
        profit_formula = f"={suggested_cell}*(1-{burden_cell})-{cost_cell}"
        sheet.write_formula(
            excel_row, 15, profit_formula, currency, float(result.unit_profit)
        )
        alert_text = " | ".join(
            part for part in (item.notes, *result.warnings) if part
        )
        write_text(16, alert_text, warning if alert_text else text)
        write_text(17, item.invoice_number)
        write_text(18, item.source_file)

    last_row = max(header_row + len(row_list), header_row + 1)
    sheet.autofilter(header_row, 0, last_row, len(headers) - 1)
    sheet.freeze_panes(header_row + 1, 6)
    sheet.set_column("A:A", 38)
    sheet.set_column("B:E", 14)
    sheet.set_column("F:F", 12)
    sheet.set_column("G:I", 18)
    sheet.set_column("J:J", 26)
    sheet.set_column("K:P", 17)
    sheet.set_column("Q:Q", 48)
    sheet.set_column("R:S", 22)
    sheet.write_comment(
        header_row,
        12,
        "O custo líquido é dividido por (1 - carga variável - margem) e o "
        "resultado é arredondado para cima para um dos finais comerciais configurados.",
        {"author": "Precificador de Produtos"},
    )

    profile_sheet = workbook.add_worksheet("Perfis fiscais")
    profile_sheet.hide_gridlines(2)
    profile_headers = [
        "ID",
        "Perfil",
        "Cor",
        "ICMS",
        "PIS/Cofins",
        "Adic. ICMS",
        "Carga específica",
        "Descrição",
    ]
    for col, label in enumerate(profile_headers):
        profile_sheet.write(0, col, label, header)
    for row_index, profile in enumerate(profile_list, 1):
        specific = profile.icms_pct + profile.pis_cofins_pct + profile.ampara_pct
        values = [
            profile.id,
            profile.name,
            profile.color,
            float(profile.icms_pct / 100),
            float(profile.pis_cofins_pct / 100),
            float(profile.ampara_pct / 100),
            float(specific / 100),
            profile.description,
        ]
        for col, value in enumerate(values):
            profile_sheet.write(
                row_index,
                col,
                value,
                percentage if 3 <= col <= 6 else text,
            )
    profile_sheet.freeze_panes(1, 0)
    profile_sheet.autofilter(0, 0, max(1, len(profile_list)), len(profile_headers) - 1)
    profile_sheet.set_column("A:A", 28)
    profile_sheet.set_column("B:B", 30)
    profile_sheet.set_column("C:C", 12)
    profile_sheet.set_column("D:G", 16)
    profile_sheet.set_column("H:H", 45)

    rules_sheet = workbook.add_worksheet("Regras NCM")
    rules_sheet.hide_gridlines(2)
    rule_headers = [
        "NCM/prefixo",
        "Descrição",
        "Perfil",
        "Margem meta",
        "Exceções",
        "Vigência inicial",
        "Vigência final",
        "Revisão necessária",
        "Fonte/observação",
    ]
    for col, label in enumerate(rule_headers):
        rules_sheet.write(0, col, label, header)
    profile_names = {profile.id: profile.name for profile in profile_list}
    for row_index, rule in enumerate(rule_list, 1):
        values = [
            rule.pattern,
            rule.description,
            profile_names.get(rule.profile_id, rule.profile_id),
            float(rule.target_margin_pct / 100),
            ", ".join(rule.exclusions),
            rule.effective_from,
            rule.effective_to,
            "SIM" if rule.review_required else "NÃO",
            rule.source,
        ]
        for col, value in enumerate(values):
            rules_sheet.write(
                row_index,
                col,
                value,
                percentage if col == 3 else (warning if col == 7 and value == "SIM" else text),
            )
    rules_sheet.freeze_panes(1, 0)
    rules_sheet.autofilter(0, 0, max(1, len(rule_list)), len(rule_headers) - 1)
    rules_sheet.set_column("A:A", 14)
    rules_sheet.set_column("B:C", 34)
    rules_sheet.set_column("D:D", 16)
    rules_sheet.set_column("E:H", 20)
    rules_sheet.set_column("I:I", 70)

    parameter_sheet = workbook.add_worksheet("Parâmetros")
    parameter_sheet.hide_gridlines(2)
    parameter_sheet.write_row(0, 0, ["Parâmetro", "Valor", "Observação"], header)
    parameters = [
        ("IRPJ", settings.irpj_pct / 100, "Percentual global editável"),
        ("Adicional de IRPJ", settings.irpj_additional_pct / 100, "Percentual global editável"),
        ("CSLL", settings.csll_pct / 100, "Percentual global editável"),
        ("Taxa de cartão", settings.card_pct / 100, "Percentual global editável"),
        ("Entrega", settings.delivery_pct / 100, "Percentual global editável"),
        ("Outras despesas variáveis", settings.other_variable_pct / 100, "Percentual global editável"),
        ("Margem padrão", settings.default_margin_pct / 100, "Aplicada quando não há regra NCM"),
        (
            "Finais comerciais",
            " / ".join(f"{value:.2f}" for value in settings.price_endings),
            "Arredondamento sempre para cima",
        ),
        (
            "Crédito de ICMS",
            "Habilitado" if settings.allow_icms_credit else "Desabilitado",
            "O aproveitamento depende do regime e da operação; validar com a contabilidade",
        ),
    ]
    for row_index, (name, value, note) in enumerate(parameters, 1):
        parameter_sheet.write(row_index, 0, name, text)
        fmt = percentage if isinstance(value, Decimal) else text
        parameter_sheet.write(row_index, 1, float(value) if isinstance(value, Decimal) else value, fmt)
        parameter_sheet.write(row_index, 2, note, text)
    parameter_sheet.set_column("A:A", 30)
    parameter_sheet.set_column("B:B", 20)
    parameter_sheet.set_column("C:C", 75)

    workbook.close()
    return path
