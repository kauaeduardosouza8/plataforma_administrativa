from decimal import Decimal
from datetime import date
import unittest

from plataforma_admin.legado.precificador.pricing_engine import CompanySettings, NcmRule, ProductPricingInput, TaxProfile, calculate_price, calculate_judicial_medicine_suggestions, find_rule, matching_rules, normalize_ncm, product_resolution_key, round_up_to_endings


class PricingEngineTest(unittest.TestCase):
    def setUp(self):
        self.profile = TaxProfile(
            id="integral",
            name="Integral",
            color="#70AD47",
            icms_pct=Decimal("17"),
            pis_cofins_pct=Decimal("3.65"),
        )
        self.settings = CompanySettings()

    def test_arredondamento_comercial_solicitado(self):
        self.assertEqual(round_up_to_endings("22.37"), Decimal("22.50"))
        self.assertEqual(round_up_to_endings("22.68"), Decimal("22.99"))
        self.assertEqual(round_up_to_endings("22.99"), Decimal("22.99"))
        self.assertEqual(round_up_to_endings("23.08"), Decimal("23.50"))

    def test_preco_nunca_fica_abaixo_do_minimo(self):
        item = ProductPricingInput(
            description="Produto",
            ncm="04090000",
            gross_unit_cost=Decimal("38"),
            icms_credit_unit=Decimal("0"),
        )
        result = calculate_price(item, self.profile, self.settings)
        self.assertGreaterEqual(result.suggested_price, result.calculated_price)
        self.assertGreaterEqual(result.actual_margin_pct, Decimal("15"))
        self.assertEqual(
            result.markup_factor,
            (Decimal("1") / result.pricing_divisor).quantize(Decimal("0.01")),
        )
        self.assertEqual(
            result.markup_pct,
            (
                (Decimal("1") / result.pricing_divisor - Decimal("1"))
                * Decimal("100")
            ).quantize(Decimal("0.01")),
        )

    def test_reproduz_bloco_vermelho_sem_comissao(self):
        red_profile = TaxProfile(
            id="red",
            name="Sem tributação na saída",
            color="#FF0000",
        )
        item = ProductPricingInput(
            gross_unit_cost="7.60",
            target_margin_pct="15",
        )
        result = calculate_price(item, red_profile, self.settings)

        self.assertEqual(result.calculated_price, Decimal("10.0000"))
        self.assertEqual(result.suggested_price, Decimal("10.50"))
        self.assertEqual(result.markup_factor, Decimal("1.32"))
        self.assertEqual(result.markup_pct, Decimal("31.58"))
        self.assertEqual(result.actual_margin_pct, Decimal("18.62"))

    def test_credito_reduz_custo_e_preco(self):
        without_credit = ProductPricingInput(gross_unit_cost="38", icms_credit_unit="0")
        with_credit = ProductPricingInput(gross_unit_cost="38", icms_credit_unit="4.56")
        first = calculate_price(without_credit, self.profile, self.settings)
        second = calculate_price(with_credit, self.profile, self.settings)
        self.assertLess(second.net_unit_cost, first.net_unit_cost)
        self.assertLess(second.suggested_price, first.suggested_price)

    def test_margem_real_no_preco_informado_inclui_tributos_e_encargos(self):
        item = ProductPricingInput(gross_unit_cost="80", sale_price="100,00")
        result = calculate_price(item, self.profile, self.settings)

        self.assertEqual(result.suggested_price, Decimal("100.00"))
        self.assertIsNone(result.target_margin_pct)
        self.assertEqual(result.actual_margin_pct, Decimal("-9.65"))
        self.assertEqual(result.unit_profit, Decimal("-9.65"))
        self.assertEqual(result.markup_pct, Decimal("25.00"))
        for invalid_price in ("", "0", "-1", "NaN", "0,001"):
            with self.subTest(price=invalid_price), self.assertRaises(ValueError):
                ProductPricingInput(gross_unit_cost="80", sale_price=invalid_price)

    def test_regra_mais_especifica_tem_prioridade(self):
        rules = [
            NcmRule("30", "Capítulo", "geral"),
            NcmRule("30049099", "Exato", "especial"),
        ]
        self.assertEqual(find_rule("3004.90.99", rules).profile_id, "especial")

    def test_retorna_empate_para_alertar_regra_conflitante(self):
        rules = [
            NcmRule("39241000", "Genérico", "verde"),
            NcmRule("39241000", "Mamadeira", "ciano"),
        ]
        matches = matching_rules("39241000", rules)
        self.assertEqual([rule.profile_id for rule in matches], ["verde", "ciano"])

    def test_respeita_vigencia_da_regra(self):
        rules = [
            NcmRule(
                "3004",
                "Regra encerrada",
                "antiga",
                effective_from="2023-01-01",
                effective_to="2024-12-31",
            ),
            NcmRule(
                "3004",
                "Regra vigente",
                "atual",
                effective_from="2025-01-01",
            ),
        ]
        selected = find_rule("30049099", rules, date(2026, 7, 24))
        self.assertEqual(selected.profile_id, "atual")

    def test_ncm_preserva_zero_inicial(self):
        self.assertEqual(normalize_ncm("0409.00.00"), "04090000")
        self.assertEqual(normalize_ncm("0801"), "0801")
        self.assertEqual(
            product_resolution_key("3924.10.00", "  Mamadeira ÁGUA  "),
            "39241000|mamadeira agua",
        )

    def test_bloqueia_percentuais_impossiveis(self):
        settings = CompanySettings(
            irpj_pct=Decimal("30"),
            csll_pct=Decimal("30"),
            card_pct=Decimal("20"),
            delivery_pct=Decimal("20"),
        )
        item = ProductPricingInput(gross_unit_cost="10", target_margin_pct="15")
        with self.assertRaises(ValueError):
            calculate_price(item, self.profile, settings)

    def test_orcamento_judicial_calcula_lucro_real_sobre_custo_com_st(self):
        suggestions = calculate_judicial_medicine_suggestions("100,00")

        self.assertEqual(
            [suggestion.margin_pct for suggestion in suggestions],
            [Decimal("10.00"), Decimal("15.00"), Decimal("20.00")],
        )
        self.assertEqual(
            [suggestion.suggested_price for suggestion in suggestions],
            [Decimal("123.46"), Decimal("131.58"), Decimal("140.85")],
        )
        self.assertEqual(
            [suggestion.profit_amount for suggestion in suggestions],
            [Decimal("12.35"), Decimal("19.74"), Decimal("28.17")],
        )
        self.assertEqual(
            [suggestion.markup_pct for suggestion in suggestions],
            [Decimal("23.46"), Decimal("31.58"), Decimal("40.85")],
        )

        no_burden = CompanySettings(
            irpj_pct=Decimal("0"),
            irpj_additional_pct=Decimal("0"),
            csll_pct=Decimal("0"),
            card_pct=Decimal("0"),
            delivery_pct=Decimal("0"),
            other_variable_pct=Decimal("0"),
        )
        self.assertEqual(
            calculate_judicial_medicine_suggestions("100", no_burden)[0].suggested_price,
            Decimal("111.11"),
        )

    def test_orcamento_judicial_exige_custo_com_st_positivo(self):
        for invalid_cost in ("0", "-0.01"):
            with self.subTest(invalid_cost=invalid_cost):
                with self.assertRaisesRegex(ValueError, "maior que zero"):
                    calculate_judicial_medicine_suggestions(invalid_cost)

        impossible = CompanySettings(irpj_pct=Decimal("95"))
        with self.assertRaisesRegex(ValueError, "menor que 100%"):
            calculate_judicial_medicine_suggestions("100", impossible)


if __name__ == "__main__":
    raise SystemExit("Inicie a plataforma pelo Iniciar.cmd da pasta raiz.")
