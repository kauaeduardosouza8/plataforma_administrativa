from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
import zipfile

from plataforma_admin.legado.precificador.history_exporter import export_history_report
from plataforma_admin.legado.precificador.history_repository import PricingHistoryRepository
from plataforma_admin.legado.precificador.pricing_engine import ProductPricingInput


class HistoryExporterTest(unittest.TestCase):
    def test_relatorio_separa_ajustes_xmls_e_auditoria(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            repository = PricingHistoryRepository(base)
            movement = repository.save_movement(
                "2026-07-24",
                "Reajuste controlado",
                "Data escolhida pelo usuário",
            )
            repository.add_document(
                movement.id,
                document_key_value="sha256:report",
                access_key="",
                file_hash="report",
                source_name="nota.xml",
                source_path="C:/nota.xml",
                invoice_number="10",
                emitter="Fornecedor",
                emitter_tax_id="12345678000199",
                issue_date="2026-06-01",
                skipped_medicine_count=2,
                items=[
                    ProductPricingInput(
                        code="A",
                        description="Produto",
                        ncm="21069090",
                        gross_unit_cost="10",
                    )
                ],
            )
            item = repository.list_items(movement.id)[0]
            repository.update_calculation(
                item.id,
                profile_id="perfil",
                previous_cost=Decimal("9"),
                previous_price=Decimal("14"),
                suggested_price=Decimal("15.50"),
                calculation_valid=True,
                conflict_pending=False,
                warnings="Revisar",
            )
            repository.save_calculation_snapshot(movement.id, "{}")
            movement = repository.get_movement(movement.id)
            destination = base / "relatorio.xlsx"

            export_history_report(
                destination,
                movement,
                repository.list_documents(movement.id),
                repository.list_items(movement.id),
                {"perfil": "Perfil"},
                repository.events(movement.id),
            )

            with zipfile.ZipFile(destination) as archive:
                workbook_xml = archive.read("xl/workbook.xml").decode("utf-8")
                strings = archive.read("xl/sharedStrings.xml").decode("utf-8")
            for name in ("Listagem do dia", "XMLs vinculados", "Auditoria"):
                self.assertIn(name, workbook_xml)
            self.assertIn("Data de controle", strings)
            self.assertIn("Emissão (informativa)", strings)
            self.assertIn("Reajuste controlado", strings)
            self.assertIn("Preço sugerido pelo cálculo", strings)


if __name__ == "__main__":
    raise SystemExit("Inicie a plataforma pelo Iniciar.cmd da pasta raiz.")
