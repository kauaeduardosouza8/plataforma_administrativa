from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import json

from plataforma_admin.legado.precificador.history_repository import HistoryItem, PricingHistoryRepository
from plataforma_admin.legado.precificador.pricing_engine import CompanySettings, NcmRule, ProductPricingInput, TaxProfile, calculate_price, matching_rules


@dataclass(frozen=True)
class HistoryCalculationSummary:
    item_count: int
    valid_count: int
    conflict_count: int
    invalid_count: int


class HistoryPricingService:
    def __init__(
        self,
        repository: PricingHistoryRepository,
        settings: CompanySettings,
        profiles: list[TaxProfile],
        rules: list[NcmRule],
    ):
        self.repository = repository
        self.settings = settings
        self.profiles = profiles
        self.rules = rules
        self.profile_by_id = {profile.id: profile for profile in profiles}

    @staticmethod
    def _top_matches(matches: list[NcmRule]) -> list[NcmRule]:
        if not matches:
            return []
        length = len(matches[0].pattern)
        return [rule for rule in matches if len(rule.pattern) == length]

    def snapshot(self) -> str:
        return json.dumps(
            {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "settings": self.settings.to_dict(),
                "profiles": [profile.to_dict() for profile in self.profiles],
                "rules": [rule.to_dict() for rule in self.rules],
            },
            ensure_ascii=False,
            indent=2,
        )

    def _input_from_item(self, item: HistoryItem) -> ProductPricingInput:
        return ProductPricingInput(
            code=item.code,
            gtin=item.gtin,
            description=item.description,
            ncm=item.ncm,
            cest=item.cest,
            cfop=item.cfop,
            quantity=item.quantity,
            gross_unit_cost=item.gross_unit_cost,
            icms_credit_unit=item.icms_credit_unit,
            target_margin_pct=item.target_margin_pct,
            profile_id=item.profile_id,
        )

    def _calculate_item(
        self,
        item: HistoryItem,
        control_date: str,
        forced_profile_id: str = "",
    ) -> tuple[bool, bool]:
        pricing_input = self._input_from_item(item)
        matches = matching_rules(pricing_input.ncm, self.rules)
        top_matches = self._top_matches(matches)
        top_profile_ids = {rule.profile_id for rule in top_matches}
        selected_profile_id = forced_profile_id or item.profile_id
        conflict = len(top_profile_ids) > 1
        conflict_pending = conflict and selected_profile_id not in top_profile_ids

        selected_rule = None
        if selected_profile_id:
            selected_rule = next(
                (
                    rule
                    for rule in top_matches
                    if rule.profile_id == selected_profile_id
                ),
                None,
            )
        if selected_rule is None:
            selected_rule = top_matches[0] if top_matches else None

        profile_id = (
            selected_profile_id
            if selected_profile_id in self.profile_by_id
            else selected_rule.profile_id
            if selected_rule is not None
            else self.settings.default_profile_id
        )
        profile = self.profile_by_id.get(profile_id)
        if profile is None and self.profiles:
            profile = self.profiles[0]
            profile_id = profile.id

        warnings: list[str] = []
        if conflict_pending:
            warnings.append(
                "PENDÊNCIA: escolha explicitamente uma das classes fiscais conflitantes."
            )
        if profile is None:
            warnings.append("Nenhum perfil fiscal está disponível.")
            self.repository.update_calculation(
                item.id,
                profile_id="",
                previous_cost=None,
                previous_price=None,
                suggested_price=None,
                calculation_valid=False,
                conflict_pending=conflict_pending,
                warnings=" | ".join(warnings),
            )
            return False, conflict_pending

        try:
            result = calculate_price(
                pricing_input,
                profile,
                self.settings,
                selected_rule,
            )
        except ValueError as exc:
            warnings.append(f"Cálculo inválido: {exc}")
            self.repository.update_calculation(
                item.id,
                profile_id=profile_id,
                previous_cost=None,
                previous_price=None,
                suggested_price=None,
                calculation_valid=False,
                conflict_pending=conflict_pending,
                warnings=" | ".join(warnings),
            )
            return False, conflict_pending

        warnings.extend(result.warnings)
        self.repository.update_calculation(
            item.id,
            profile_id=profile_id if not conflict_pending else "",
            previous_cost=None,
            previous_price=None,
            suggested_price=result.suggested_price,
            calculation_valid=True,
            conflict_pending=conflict_pending,
            warnings=" | ".join(warnings),
        )
        return True, conflict_pending

    def recalculate_movement(self, movement_id: int) -> HistoryCalculationSummary:
        movement = self.repository.get_movement(movement_id)
        if movement is None:
            raise ValueError("Movimentação não encontrada.")
        if movement.status == "finalized":
            raise ValueError("Reabra a movimentação antes de recalcular.")
        items = self.repository.list_items(movement_id)
        valid = 0
        conflicts = 0
        for item in items:
            is_valid, has_conflict = self._calculate_item(
                item,
                movement.control_date,
            )
            valid += int(is_valid)
            conflicts += int(has_conflict)
        self.repository.save_calculation_snapshot(movement_id, self.snapshot())
        return HistoryCalculationSummary(
            item_count=len(items),
            valid_count=valid,
            conflict_count=conflicts,
            invalid_count=len(items) - valid,
        )

    def resolve_conflict(self, item_id: int, profile_id: str) -> None:
        item = self.repository.get_item(item_id)
        if item is None:
            raise ValueError("Item não encontrado.")
        movement = self.repository.get_movement(item.movement_id)
        if movement is None:
            raise ValueError("Movimentação não encontrada.")
        matches = self._top_matches(matching_rules(item.ncm, self.rules))
        allowed = {rule.profile_id for rule in matches}
        if len(allowed) <= 1 or profile_id not in allowed:
            raise ValueError("O perfil selecionado não é uma opção do conflito atual.")
        self._calculate_item(item, movement.control_date, profile_id)
        self.repository.save_calculation_snapshot(movement.id, self.snapshot())

    def approve_suggested(self, item_ids: list[int]) -> int:
        approved = 0
        for item_id in item_ids:
            item = self.repository.get_item(item_id)
            if (
                item is None
                or not item.calculation_valid
                or item.conflict_pending
                or item.suggested_price is None
            ):
                continue
            self.repository.decide_item(
                item.id,
                item.suggested_price,
                "suggested",
            )
            approved += 1
        return approved

    def set_custom_price(self, item_id: int, price: Decimal) -> None:
        self.repository.decide_item(item_id, price, "custom")
