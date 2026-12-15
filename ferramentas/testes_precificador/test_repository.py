from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from plataforma_admin.legado.precificador.pricing_engine import CompanySettings, NcmGroup, NcmRule, TaxProfile
from plataforma_admin.legado.precificador.repository import PricingRepository
from plataforma_admin.legado.precificador.nfe_importer import is_medicine_ncm


class RepositoryTest(unittest.TestCase):
    def test_grupos_classificam_ncms_e_controlam_margem_real(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingRepository(Path(temporary))
            groups = repository.load_groups()
            self.assertEqual(len(groups), 8)
            rules = repository.load_rules()
            nutrition = next(rule for rule in rules if rule.pattern == "1806")
            tea = next(rule for rule in rules if rule.pattern == "0902")
            diaper = next(rule for rule in rules if rule.pattern == "9619")
            self.assertEqual((nutrition.group_id, nutrition.target_margin_pct), ("nutricao", Decimal("20.00")))
            self.assertEqual((tea.group_id, tea.target_margin_pct), ("chas", Decimal("15.00")))
            self.assertEqual((diaper.group_id, diaper.target_margin_pct), ("perfumaria_fralda", Decimal("18.00")))

            updated = [
                NcmGroup(
                    group.id,
                    group.name,
                    Decimal("25") if group.id == "nutricao" else group.target_margin_pct,
                    group.reference_markup_pct,
                    group.description,
                )
                for group in groups
            ]
            repository.save_groups(updated)
            nutrition = next(
                rule for rule in repository.load_rules() if rule.pattern == "1806"
            )
            self.assertEqual(nutrition.target_margin_pct, Decimal("25.00"))

    def test_remocao_manual_de_grupo_nao_e_desfeita_na_reabertura(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingRepository(Path(temporary))
            rules = repository.load_rules()
            tea_index = next(
                index for index, rule in enumerate(rules) if rule.pattern == "0902"
            )
            rules[tea_index] = NcmRule.from_dict(
                {**rules[tea_index].to_dict(), "group_id": ""}
            )
            repository.save_rules(rules)
            reopened = PricingRepository(Path(temporary))
            tea = next(rule for rule in reopened.load_rules() if rule.pattern == "0902")
            self.assertEqual(tea.group_id, "")

    def test_remove_e_bloqueia_regras_de_medicamentos(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingRepository(Path(temporary))
            self.assertFalse(
                any(
                    is_medicine_ncm(rule.pattern)
                    for rule in repository.load_rules()
                )
            )

            medicine = NcmRule(
                "3004",
                "Medicamento",
                "sem_tributacao_saida",
            )
            regular = NcmRule(
                "3304",
                "Perfumaria",
                "sem_tributacao_saida",
            )
            repository._write_json(
                repository.rules_path,
                [medicine.to_dict(), regular.to_dict()],
            )

            loaded = repository.load_rules()
            self.assertEqual([rule.pattern for rule in loaded], ["3304"])
            persisted = repository._read_json(repository.rules_path, [])
            self.assertEqual(
                [item["pattern"] for item in persisted],
                ["3304"],
            )

            repository.save_rules([medicine, regular])
            self.assertEqual(
                [rule.pattern for rule in repository.load_rules()],
                ["3304"],
            )

    def test_persiste_parametros_perfis_e_regras(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = PricingRepository(Path(temporary))
            settings = CompanySettings(default_margin_pct=Decimal("22"))
            profiles = repository.load_profiles()
            profiles.append(TaxProfile("custom", "Customizado", "#123456"))
            rules = [NcmRule("1234", "Regra teste", "custom", review_required=False)]

            repository.save_settings(settings)
            repository.save_profiles(profiles)
            repository.save_rules(rules)
            repository.save_resolution("39241000|mamadeira", "custom")

            reopened = PricingRepository(Path(temporary))
            self.assertEqual(reopened.load_settings().default_margin_pct, Decimal("22.00"))
            self.assertEqual(reopened.load_profiles()[-1].id, "custom")
            self.assertEqual(reopened.load_rules()[0].pattern, "1234")
            self.assertEqual(
                reopened.load_resolutions()["39241000|mamadeira"],
                "custom",
            )


if __name__ == "__main__":
    raise SystemExit("Inicie a plataforma pelo Iniciar.cmd da pasta raiz.")
