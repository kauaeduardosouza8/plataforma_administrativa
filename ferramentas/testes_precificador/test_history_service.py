from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from plataforma_admin.legado.precificador.defaults import DEFAULT_PROFILES
from plataforma_admin.legado.precificador.history_repository import PricingHistoryRepository
from plataforma_admin.legado.precificador.history_service import HistoryPricingService
from plataforma_admin.legado.precificador.pricing_engine import CompanySettings, NcmRule, ProductPricingInput, TaxProfile


class HistoryServiceTest(unittest.TestCase):
    def _service(self, repository, rules=None):
        profiles = [TaxProfile.from_dict(item) for item in DEFAULT_PROFILES]
        return HistoryPricingService(
            repository,
            CompanySettings(),
            profiles,
            rules
            or [
                NcmRule(
                    "2106",
                    "Alimentos",
                    "integral_17_pis_cofins",
                    review_required=False,
                )
            ],
        )

    def _movement_with_item(self, repository, date="2026-07-24", ncm="21069090"):
        movement = repository.save_movement(date)
        repository.add_document(
            movement.id,
            document_key_value=f"sha256:{date}",
            access_key="",
            file_hash=date,
            source_name="nota.xml",
            source_path="",
            invoice_number="1",
            emitter="Fornecedor",
            emitter_tax_id="12345678000199",
            issue_date="2025-01-01",
            skipped_medicine_count=0,
            items=[
                ProductPricingInput(
                    code="A",
                    gtin="7891234567890",
                    description="Produto",
                    ncm=ncm,
                    gross_unit_cost="10",
                )
            ],
        )
        return movement

    def test_recalculo_sugere_mas_nao_aprova_preco(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            movement = self._movement_with_item(repository)
            summary = self._service(repository).recalculate_movement(movement.id)
            item = repository.list_items(movement.id)[0]

            self.assertEqual(summary.valid_count, 1)
            self.assertIsNotNone(item.suggested_price)
            self.assertIsNone(item.approved_price)
            self.assertEqual(item.decision, "pending")

    def test_conflito_exige_escolha_entre_opcoes_reais(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            movement = self._movement_with_item(repository, ncm="39241000")
            rules = [
                NcmRule("39241000", "Classe A", "integral_17_pis_cofins"),
                NcmRule("39241000", "Classe B", "apenas_pis_cofins"),
            ]
            service = self._service(repository, rules)
            summary = service.recalculate_movement(movement.id)
            item = repository.list_items(movement.id)[0]
            self.assertEqual(summary.conflict_count, 1)
            self.assertTrue(item.conflict_pending)

            with self.assertRaisesRegex(ValueError, "não é uma opção"):
                service.resolve_conflict(item.id, "sem_tributacao_saida")
            service.resolve_conflict(item.id, "apenas_pis_cofins")
            resolved = repository.get_item(item.id)
            self.assertFalse(resolved.conflict_pending)
            self.assertEqual(resolved.profile_id, "apenas_pis_cofins")

    def test_recalcular_remove_decisao_anterior_para_nova_revisao(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            movement = self._movement_with_item(repository)
            service = self._service(repository)
            service.recalculate_movement(movement.id)
            item = repository.list_items(movement.id)[0]
            service.set_custom_price(item.id, Decimal("20"))
            self.assertEqual(repository.get_item(item.id).approved_price, Decimal("20"))

            service.recalculate_movement(movement.id)
            recalculated = repository.get_item(item.id)
            self.assertIsNone(recalculated.approved_price)
            self.assertEqual(recalculated.decision, "pending")

    def test_listagem_anterior_nao_exige_finalizacao(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            first = self._movement_with_item(repository, date="2026-07-10")
            service = self._service(repository)
            service.recalculate_movement(first.id)
            first_item = repository.list_items(first.id)[0]

            second = self._movement_with_item(repository, date="2026-07-24")
            service.recalculate_movement(second.id)
            second_item = repository.list_items(second.id)[0]
            self.assertIsNone(second_item.previous_price)


if __name__ == "__main__":
    raise SystemExit("Inicie a plataforma pelo Iniciar.cmd da pasta raiz.")
