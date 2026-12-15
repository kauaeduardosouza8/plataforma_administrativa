from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Iterable

from plataforma_admin.legado.precificador.defaults import DEFAULT_NCM_GROUPS, DEFAULT_PROFILES, default_group_for_rule, default_rules
from plataforma_admin.legado.precificador.nfe_importer import is_medicine_ncm
from plataforma_admin.legado.precificador.pricing_engine import CompanySettings, NcmGroup, NcmRule, TaxProfile


class PricingRepository:
    def __init__(self, base_dir: Path | None = None, *, data_dir: Path | None = None):
        self.base_dir = data_dir or (base_dir or Path(__file__).resolve().parent) / "dados"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.base_dir / "configuracoes.json"
        self.profiles_path = self.base_dir / "perfis_fiscais.json"
        self.rules_path = self.base_dir / "regras_ncm.json"
        self.groups_path = self.base_dir / "grupos_ncm.json"
        self.resolutions_path = self.base_dir / "resolucoes_fiscais.json"
        self.ensure_defaults()

    @staticmethod
    def _write_json(path: Path, data: object) -> None:
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(path)

    @staticmethod
    def _read_json(path: Path, fallback: object) -> object:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError):
            return fallback

    def ensure_defaults(self) -> None:
        if not self.settings_path.exists():
            self._write_json(self.settings_path, CompanySettings().to_dict())
        if not self.profiles_path.exists():
            self._write_json(self.profiles_path, DEFAULT_PROFILES)
        if not self.rules_path.exists():
            self._write_json(self.rules_path, default_rules())
        if not self.groups_path.exists():
            self._write_json(self.groups_path, DEFAULT_NCM_GROUPS)
        if not self.resolutions_path.exists():
            self._write_json(self.resolutions_path, {})

    def load_settings(self) -> CompanySettings:
        data = self._read_json(self.settings_path, {})
        return CompanySettings.from_dict(data if isinstance(data, dict) else {})

    def save_settings(self, settings: CompanySettings) -> None:
        self._write_json(self.settings_path, settings.to_dict())

    def load_profiles(self) -> list[TaxProfile]:
        data = self._read_json(self.profiles_path, DEFAULT_PROFILES)
        if not isinstance(data, list):
            data = DEFAULT_PROFILES
        return [TaxProfile.from_dict(item) for item in data if isinstance(item, dict)]

    def save_profiles(self, profiles: Iterable[TaxProfile]) -> None:
        self._write_json(self.profiles_path, [profile.to_dict() for profile in profiles])

    def load_rules(self) -> list[NcmRule]:
        data = self._read_json(self.rules_path, default_rules())
        if not isinstance(data, list):
            data = default_rules()
        valid_items = [item for item in data if isinstance(item, dict)]
        filtered_items = [
            {
                **item,
                "group_id": (
                    item.get("group_id", "")
                    if "group_id" in item
                    else default_group_for_rule(
                        str(item.get("pattern", "")),
                        str(item.get("description", "")),
                    )
                ),
            }
            for item in valid_items
            if not is_medicine_ncm(item.get("pattern", ""))
        ]
        if filtered_items != valid_items:
            self._write_json(self.rules_path, filtered_items)
        group_margins = {
            group.id: group.target_margin_pct for group in self.load_groups()
        }
        rules = [NcmRule.from_dict(item) for item in filtered_items]
        return [
            replace(rule, target_margin_pct=group_margins[rule.group_id])
            if rule.group_id in group_margins
            else rule
            for rule in rules
        ]

    def load_groups(self) -> list[NcmGroup]:
        data = self._read_json(self.groups_path, DEFAULT_NCM_GROUPS)
        if not isinstance(data, list):
            data = DEFAULT_NCM_GROUPS
        return [NcmGroup.from_dict(item) for item in data if isinstance(item, dict)]

    def save_groups(self, groups: Iterable[NcmGroup]) -> None:
        self._write_json(self.groups_path, [group.to_dict() for group in groups])

    def save_rules(self, rules: Iterable[NcmRule]) -> None:
        ordered = sorted(
            (
                rule
                for rule in rules
                if not is_medicine_ncm(rule.pattern)
            ),
            key=lambda rule: (-len(rule.pattern), rule.pattern),
        )
        self._write_json(self.rules_path, [rule.to_dict() for rule in ordered])

    def reset_rules_from_spreadsheet_base(self) -> None:
        self._write_json(self.rules_path, default_rules())

    def load_resolutions(self) -> dict[str, str]:
        data = self._read_json(self.resolutions_path, {})
        if not isinstance(data, dict):
            return {}
        return {
            str(key): str(value)
            for key, value in data.items()
            if str(key).strip() and str(value).strip()
        }

    def save_resolution(self, product_key: str, profile_id: str) -> None:
        resolutions = self.load_resolutions()
        resolutions[str(product_key)] = str(profile_id)
        self._write_json(self.resolutions_path, resolutions)
