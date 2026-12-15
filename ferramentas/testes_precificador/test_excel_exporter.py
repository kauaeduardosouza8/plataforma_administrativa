from pathlib import Path
import tempfile
import unittest
import zipfile

from plataforma_admin.legado.precificador.defaults import DEFAULT_PROFILES, default_rules
from plataforma_admin.legado.precificador.excel_exporter import ExportRow, export_pricing_workbook
from plataforma_admin.legado.precificador.pricing_engine import CompanySettings, NcmRule, ProductPricingInput, TaxProfile, calculate_price


class ExcelExporterTest(unittest.TestCase):
    def test_gera_planilha_com_formulas_e_abas_de_auditoria(self):
        profiles = [TaxProfile.from_dict(item) for item in DEFAULT_PROFILES]
        rules = [NcmRule.from_dict(item) for item in default_rules()]
        item = ProductPricingInput(
            code="P-1",
            description="Produto teste",
            ncm="04090000",
            gross_unit_cost="20",
            icms_credit_unit="2",
        )
        result = calculate_price(item, profiles[0], CompanySettings(), rules[0])

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "precos.xlsx"
            export_pricing_workbook(
                path,
                [ExportRow(item, result)],
                CompanySettings(),
                profiles,
                rules,
            )
            self.assertTrue(path.exists())
            with zipfile.ZipFile(path) as archive:
                workbook_xml = archive.read("xl/workbook.xml").decode("utf-8")
                pricing_xml = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
                shared_strings = archive.read("xl/sharedStrings.xml").decode("utf-8")
            for sheet_name in ("Precificação", "Perfis fiscais", "Regras NCM", "Parâmetros"):
                self.assertIn(sheet_name, workbook_xml)
            self.assertIn("IFERROR", pricing_xml)
            self.assertIn("INT(", pricing_xml)
            self.assertIn("Markup", shared_strings)
            self.assertNotIn("Despesa fixa", shared_strings)
            self.assertNotIn("Margem mínima", shared_strings)
            self.assertNotIn("Preço mínimo", shared_strings)


if __name__ == "__main__":
    raise SystemExit("Inicie a plataforma pelo Iniciar.cmd da pasta raiz.")
