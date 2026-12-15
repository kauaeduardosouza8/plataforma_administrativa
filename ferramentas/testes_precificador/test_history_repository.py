from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from plataforma_admin.legado.precificador.history_repository import PricingHistoryRepository, document_hash, document_key, product_history_key
from plataforma_admin.legado.precificador.pricing_engine import ProductPricingInput


class HistoryRepositoryTest(unittest.TestCase):
    def test_historico_persistente_de_pesquisas_manuais(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            saved = repository.save_manual_search(
                description="Chá teste",
                ncm="09020000",
                gross_unit_cost=Decimal("10"),
                icms_credit_unit=Decimal("1"),
                group_name="Chás",
                profile_name="Perfil teste",
                target_margin_pct=Decimal("12"),
                custom_margin=True,
                variable_burden_pct=Decimal("20"),
                suggested_price=Decimal("14.99"),
                actual_margin_pct=Decimal("13"),
                markup_pct=Decimal("49.90"),
                warnings="",
            )
            reopened = PricingHistoryRepository(Path(temporary))
            searches = reopened.list_manual_searches()
            self.assertEqual(len(searches), 1)
            self.assertEqual(searches[0].ncm, "09020000")
            self.assertTrue(searches[0].custom_margin)
            reopened.delete_manual_search(saved.id)
            self.assertEqual(reopened.list_manual_searches(), [])

    def test_usuario_controla_data_e_xml_nao_define_movimentacao(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            movement = repository.save_movement(
                "2026-07-24",
                "Reajuste escolhido",
                "Data informada pelo operador",
            )
            content = b"<xml>documento</xml>"
            item = ProductPricingInput(
                code="ABC",
                description="Produto",
                ncm="21069090",
                gtin="7891234567890",
                supplier_tax_id="12345678000199",
                gross_unit_cost="10",
            )
            repository.add_document(
                movement.id,
                document_key_value=document_key("", document_hash(content)),
                access_key="",
                file_hash=document_hash(content),
                source_name="nota.xml",
                source_path="C:/notas/nota.xml",
                invoice_number="10",
                emitter="Fornecedor",
                emitter_tax_id="12345678000199",
                issue_date="2026-06-01",
                skipped_medicine_count=0,
                items=[item],
            )

            reopened = repository.get_movement_by_date("2026-07-24")
            self.assertIsNotNone(reopened)
            self.assertEqual(reopened.control_date, "2026-07-24")
            self.assertEqual(repository.list_documents(reopened.id)[0].issue_date, "2026-06-01")

    def test_impede_xml_duplicado_em_datas_diferentes(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            first = repository.save_movement("2026-07-10")
            second = repository.save_movement("2026-07-24")
            kwargs = {
                "document_key_value": "nfe:" + "1" * 44,
                "access_key": "1" * 44,
                "file_hash": "abc",
                "source_name": "nota.xml",
                "source_path": "",
                "invoice_number": "1",
                "emitter": "Fornecedor",
                "emitter_tax_id": "",
                "issue_date": "",
                "skipped_medicine_count": 0,
                "items": [ProductPricingInput(description="Produto", ncm="21069090")],
            }
            repository.add_document(first.id, **kwargs)
            with self.assertRaisesRegex(ValueError, "já está vinculado"):
                repository.add_document(second.id, **kwargs)

    def test_finalizacao_exige_calculo_e_decisao_explicita(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            movement = repository.save_movement("2026-07-24")
            document = repository.add_document(
                movement.id,
                document_key_value="sha256:abc",
                access_key="",
                file_hash="abc",
                source_name="nota.xml",
                source_path="",
                invoice_number="1",
                emitter="Fornecedor",
                emitter_tax_id="",
                issue_date="",
                skipped_medicine_count=0,
                items=[
                    ProductPricingInput(
                        code="1",
                        description="Produto",
                        ncm="21069090",
                        gross_unit_cost="10",
                    )
                ],
            )
            self.assertEqual(document.product_count, 1)
            item = repository.list_items(movement.id)[0]
            with self.assertRaisesRegex(ValueError, "cálculos inválidos"):
                repository.finalize(movement.id)

            repository.update_calculation(
                item.id,
                profile_id="perfil",
                previous_cost=None,
                previous_price=None,
                suggested_price=Decimal("15.50"),
                calculation_valid=True,
                conflict_pending=False,
                warnings="",
            )
            repository.save_calculation_snapshot(movement.id, '{"versao": 1}')
            with self.assertRaisesRegex(ValueError, "aguardando decisão"):
                repository.finalize(movement.id)

            repository.decide_item(item.id, Decimal("15.50"), "suggested")
            finalized = repository.finalize(movement.id)
            self.assertEqual(finalized.status, "finalized")
            self.assertEqual(repository.readiness(movement.id)["pending_count"], 0)

    def test_historico_anterior_usa_data_de_controle_finalizada(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            first = repository.save_movement("2026-07-10")
            item = ProductPricingInput(
                code="A",
                description="Produto",
                ncm="21069090",
                gtin="7891234567890",
                gross_unit_cost="10",
            )
            repository.add_document(
                first.id,
                document_key_value="sha256:first",
                access_key="",
                file_hash="first",
                source_name="primeira.xml",
                source_path="",
                invoice_number="1",
                emitter="Fornecedor",
                emitter_tax_id="",
                issue_date="2025-01-01",
                skipped_medicine_count=0,
                items=[item],
            )
            stored = repository.list_items(first.id)[0]
            repository.update_calculation(
                stored.id,
                profile_id="perfil",
                previous_cost=None,
                previous_price=None,
                suggested_price=Decimal("15.50"),
                calculation_valid=True,
                conflict_pending=False,
                warnings="",
            )
            repository.decide_item(stored.id, Decimal("16.00"), "custom")
            repository.save_calculation_snapshot(first.id, "{}")
            repository.finalize(first.id)

            key, basis = product_history_key(item)
            self.assertEqual(basis, "GTIN")
            previous_cost, previous_price = repository.previous_reference(
                key,
                "2026-07-24",
            )
            self.assertEqual(previous_cost, Decimal("10.0000"))
            self.assertEqual(previous_price, Decimal("16.00"))

    def test_reabertura_e_registrada_com_nova_revisao(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            movement = repository.save_movement("2026-07-24")
            repository.add_document(
                movement.id,
                document_key_value="sha256:one",
                access_key="",
                file_hash="one",
                source_name="nota.xml",
                source_path="",
                invoice_number="1",
                emitter="Fornecedor",
                emitter_tax_id="",
                issue_date="",
                skipped_medicine_count=0,
                items=[ProductPricingInput(description="P", ncm="21069090")],
            )
            item = repository.list_items(movement.id)[0]
            repository.update_calculation(
                item.id,
                profile_id="perfil",
                previous_cost=None,
                previous_price=None,
                suggested_price=Decimal("1"),
                calculation_valid=True,
                conflict_pending=False,
                warnings="",
            )
            repository.decide_item(item.id, Decimal("1"), "suggested")
            repository.save_calculation_snapshot(movement.id, "{}")
            repository.finalize(movement.id)

            reopened = repository.reopen(movement.id)
            self.assertEqual(reopened.status, "review")
            self.assertEqual(reopened.revision, 2)
            self.assertEqual(repository.events(movement.id)[-1]["action"], "movement_reopened")
            snapshots = repository.revision_snapshots(movement.id)
            self.assertEqual(len(snapshots), 1)
            self.assertEqual(snapshots[0]["revision"], 1)
            self.assertIn('"approved_price": "1.00"', snapshots[0]["snapshot_json"])

    def test_mesmo_produto_nao_pode_ter_precos_finais_divergentes(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingHistoryRepository(Path(temporary))
            movement = repository.save_movement("2026-07-24")
            for index in (1, 2):
                repository.add_document(
                    movement.id,
                    document_key_value=f"sha256:duplicate-{index}",
                    access_key="",
                    file_hash=f"duplicate-{index}",
                    source_name=f"nota-{index}.xml",
                    source_path="",
                    invoice_number=str(index),
                    emitter="Fornecedor",
                    emitter_tax_id="",
                    issue_date="",
                    skipped_medicine_count=0,
                    items=[
                        ProductPricingInput(
                            gtin="7891234567890",
                            description="Mesmo produto",
                            ncm="21069090",
                            gross_unit_cost=str(10 + index),
                        )
                    ],
                )
            for index, item in enumerate(repository.list_items(movement.id), 1):
                repository.update_calculation(
                    item.id,
                    profile_id="perfil",
                    previous_cost=None,
                    previous_price=None,
                    suggested_price=Decimal("15"),
                    calculation_valid=True,
                    conflict_pending=False,
                    warnings="",
                )
                repository.decide_item(
                    item.id,
                    Decimal(str(15 + index)),
                    "custom",
                )
            repository.save_calculation_snapshot(movement.id, "{}")

            self.assertEqual(repository.readiness(movement.id)["inconsistent_count"], 1)
            with self.assertRaisesRegex(ValueError, "preços definidos diferentes"):
                repository.finalize(movement.id)


if __name__ == "__main__":
    raise SystemExit("Inicie a plataforma pelo Iniciar.cmd da pasta raiz.")
