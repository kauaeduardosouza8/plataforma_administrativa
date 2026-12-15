from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from plataforma_admin.legado.precificador.nfe_importer import is_medicine_ncm, parse_nfe_for_pricing


class NfeImporterTest(unittest.TestCase):
    def test_identifica_ncm_de_medicamento_com_ou_sem_pontuacao(self):
        self.assertTrue(is_medicine_ncm("3004.90.99"))
        self.assertTrue(is_medicine_ncm("3003"))
        self.assertFalse(is_medicine_ncm("21069090"))

    def test_importa_custos_creditos_e_identificacao(self):
        fixture = Path(__file__).parent / "fixtures" / "nfe_teste.xml"
        invoice = parse_nfe_for_pricing(fixture)

        self.assertEqual(invoice.number, "1234")
        self.assertEqual(len(invoice.products), 1)
        self.assertEqual(len(invoice.skipped_medicines), 1)
        medicine = invoice.skipped_medicines[0]
        self.assertEqual(medicine.code, "MED-001")
        self.assertEqual(medicine.ncm, "30049099")
        self.assertEqual(medicine.anvisa_code, "1234567890123")
        self.assertEqual(medicine.pmc, Decimal("18.90"))
        self.assertIn("PMC informado", medicine.detection_reason)
        food = invoice.products[0]
        self.assertEqual(food.gross_unit_cost, Decimal("25.0000"))
        self.assertEqual(food.icms_credit_unit, Decimal("0.0000"))

    def test_ncm_de_medicamento_e_excluido_mesmo_sem_pmc(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <NFe xmlns="http://www.portalfiscal.inf.br/nfe">
          <infNFe Id="NFe1">
            <ide><nNF>9</nNF></ide>
            <emit><xNome>Fornecedor</xNome></emit>
            <det nItem="1">
              <prod>
                <cProd>M1</cProd><xProd>Medicamento sem PMC</xProd>
                <NCM>30049099</NCM><CFOP>5102</CFOP>
                <qCom>1</qCom><vProd>10</vProd>
              </prod>
              <imposto/>
            </det>
          </infNFe>
        </NFe>"""
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "medicamento.xml"
            path.write_text(xml, encoding="utf-8")
            invoice = parse_nfe_for_pricing(path)
        self.assertEqual(invoice.products, ())
        self.assertEqual(len(invoice.skipped_medicines), 1)
        self.assertIn("NCM de medicamento", invoice.skipped_medicines[0].detection_reason)

    def test_rejeita_arquivo_sem_nfe(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "invalido.xml"
            path.write_text("<raiz/>", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "infNFe"):
                parse_nfe_for_pricing(path)

    def test_credito_icms_respeita_cst_e_csosn(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <NFe xmlns="http://www.portalfiscal.inf.br/nfe">
          <infNFe Id="NFe2">
            <ide><nNF>10</nNF></ide><emit><xNome>Fornecedor</xNome></emit>
            <det nItem="1">
              <prod><cProd>A</cProd><xProd>Crédito normal</xProd><NCM>21069090</NCM>
                <CFOP>5102</CFOP><qCom>1</qCom><vProd>10</vProd></prod>
              <imposto><ICMS><ICMS00><orig>0</orig><CST>00</CST>
                <vICMS>1.70</vICMS></ICMS00></ICMS></imposto>
            </det>
            <det nItem="2">
              <prod><cProd>B</cProd><xProd>Simples com crédito</xProd><NCM>21069090</NCM>
                <CFOP>5102</CFOP><qCom>1</qCom><vProd>10</vProd></prod>
              <imposto><ICMS><ICMSSN101><orig>0</orig><CSOSN>101</CSOSN>
                <vCredICMSSN>0.31</vCredICMSSN></ICMSSN101></ICMS></imposto>
            </det>
            <det nItem="3">
              <prod><cProd>C</cProd><xProd>Simples sem crédito</xProd><NCM>21069090</NCM>
                <CFOP>5102</CFOP><qCom>1</qCom><vProd>10</vProd></prod>
              <imposto><ICMS><ICMSSN102><orig>0</orig><CSOSN>102</CSOSN>
                <vCredICMSSN>9.99</vCredICMSSN></ICMSSN102></ICMS></imposto>
            </det>
          </infNFe>
        </NFe>"""
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "creditos.xml"
            path.write_text(xml, encoding="utf-8")
            invoice = parse_nfe_for_pricing(path)

        self.assertEqual(
            [product.icms_credit_unit for product in invoice.products],
            [Decimal("1.7000"), Decimal("0.3100"), Decimal("0.0000")],
        )

    def test_metadados_da_nfe_ficam_apenas_disponiveis_para_auditoria(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <NFe xmlns="http://www.portalfiscal.inf.br/nfe">
          <infNFe Id="NFe123">
            <ide><nNF>10</nNF><dhEmi>2026-06-01T10:00:00-03:00</dhEmi></ide>
            <emit><CNPJ>12345678000199</CNPJ><xNome>Fornecedor</xNome></emit>
            <det nItem="1">
              <prod><cProd>A</cProd><cEAN>7891234567890</cEAN>
                <xProd>Produto</xProd><NCM>21069090</NCM>
                <CFOP>5102</CFOP><qCom>1</qCom><vProd>10</vProd></prod>
              <imposto/>
            </det>
          </infNFe>
        </NFe>"""
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "metadados.xml"
            path.write_text(xml, encoding="utf-8")
            invoice = parse_nfe_for_pricing(path)

        self.assertEqual(invoice.issue_date, "2026-06-01")
        self.assertEqual(invoice.emitter_tax_id, "12345678000199")
        self.assertEqual(invoice.products[0].gtin, "7891234567890")
        self.assertEqual(invoice.products[0].supplier_tax_id, "12345678000199")

    def test_icms_desonerado_so_e_deduzido_quando_indicador_for_um(self):
        template = """<?xml version="1.0" encoding="UTF-8"?>
        <NFe xmlns="http://www.portalfiscal.inf.br/nfe">
          <infNFe Id="NFe123">
            <ide><nNF>10</nNF></ide><emit><xNome>Fornecedor</xNome></emit>
            <det nItem="1">
              <prod><cProd>A</cProd><xProd>Produto</xProd><NCM>21069090</NCM>
                <CFOP>5102</CFOP><qCom>1</qCom><vProd>100</vProd></prod>
              <imposto><ICMS><ICMS40><vICMSDeson>10</vICMSDeson>{indicator}</ICMS40></ICMS></imposto>
            </det>
          </infNFe>
        </NFe>"""
        costs = []
        with tempfile.TemporaryDirectory() as temporary:
            for index, indicator in enumerate(
                ("", "<indDeduzDeson>0</indDeduzDeson>", "<indDeduzDeson>1</indDeduzDeson>")
            ):
                path = Path(temporary) / f"desonerado-{index}.xml"
                path.write_text(template.format(indicator=indicator), encoding="utf-8")
                costs.append(parse_nfe_for_pricing(path).products[0].gross_unit_cost)

        self.assertEqual(costs, [Decimal("100.0000"), Decimal("100.0000"), Decimal("90.0000")])


if __name__ == "__main__":
    raise SystemExit("Inicie a plataforma pelo Iniciar.cmd da pasta raiz.")
