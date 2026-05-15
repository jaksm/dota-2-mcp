from __future__ import annotations

from typing import Mapping

from dota2_db.localization import collect_ability_loc, get_ability_description, get_ability_name
from dota2_db.models import AbilityRecord, AbilitySpecialValueRecord
from dota2_db.normalize import (
    bool_to_int,
    has_special_bonus,
    infer_percentage,
    normalize_flags,
    scalar_from_value_entry,
    stable_json_dumps,
)


def extract_abilities(
    raw_sources: list[tuple[str, Mapping[str, object]]],
    referenced_ability_names: set[str],
    ability_ids: Mapping[str, int],
    loc: Mapping[str, str],
    ability_slots_by_name: Mapping[str, set[int]],
) -> tuple[list[AbilityRecord], list[AbilitySpecialValueRecord], list[str]]:
    merged = _merge_ability_sources(raw_sources)
    abilities: list[AbilityRecord] = []
    special_values: list[AbilitySpecialValueRecord] = []
    warnings: list[str] = []

    for internal_name in sorted(referenced_ability_names):
        raw = merged.get(internal_name)
        if not isinstance(raw, Mapping):
            warnings.append(f"Missing ability definition: {internal_name}")
            continue

        ability_id = ability_ids.get(internal_name)
        if ability_id is None:
            warnings.append(f"Missing ability ID mapping: {internal_name}")
            continue

        values_block = _extract_values_block(raw)
        behavior = normalize_flags(raw.get("AbilityBehavior"))
        slots = ability_slots_by_name.get(internal_name, set())
        is_innate = (
            bool_to_int(raw.get("Innate"))
            or (1 if behavior and "DOTA_ABILITY_BEHAVIOR_INNATE_UI" in behavior else 0)
            or (1 if 5 in slots and behavior and "DOTA_ABILITY_BEHAVIOR_NOT_LEARNABLE" in behavior else 0)
        )
        ability_type = str(raw.get("AbilityType", "")).strip()
        is_ultimate = 1 if ability_type in {"ABILITY_TYPE_ULTIMATE", "DOTA_ABILITY_TYPE_ULTIMATE"} else 0
        if not is_ultimate and 6 in slots and not is_innate:
            is_ultimate = 1

        has_shard = bool_to_int(raw.get("HasShardUpgrade") or raw.get("IsGrantedByShard"))
        has_scepter = bool_to_int(raw.get("HasScepterUpgrade") or raw.get("IsGrantedByScepter"))
        if not has_shard or not has_scepter:
            for raw_value in values_block.values():
                if not has_shard and has_special_bonus(raw_value, "special_bonus_shard"):
                    has_shard = 1
                if not has_scepter and has_special_bonus(raw_value, "special_bonus_scepter"):
                    has_scepter = 1

        ability_record = AbilityRecord(
            id=ability_id,
            internal_name=internal_name,
            name=get_ability_name(internal_name, loc),
            description=get_ability_description(internal_name, loc),
            behavior=behavior,
            target_team=normalize_flags(raw.get("AbilityUnitTargetTeam")),
            target_type=normalize_flags(raw.get("AbilityUnitTargetType")),
            damage_type=normalize_flags(raw.get("AbilityUnitDamageType") or raw.get("AbilityDamageType")),
            spell_immunity=normalize_flags(raw.get("SpellImmunityType")),
            dispellable=normalize_flags(raw.get("SpellDispellableType")),
            cast_range=_resolve_scalar_field(raw, values_block, "AbilityCastRange"),
            cast_point=_resolve_scalar_field(raw, values_block, "AbilityCastPoint"),
            cooldown=_resolve_scalar_field(raw, values_block, "AbilityCooldown"),
            mana_cost=_resolve_scalar_field(raw, values_block, "AbilityManaCost"),
            is_innate=is_innate,
            is_ultimate=is_ultimate,
            has_shard=has_shard,
            has_scepter=has_scepter,
            raw_kv_json=stable_json_dumps(raw),
            raw_loc_json=stable_json_dumps(collect_ability_loc(internal_name, loc)),
        )
        abilities.append(ability_record)

        for key, raw_value in values_block.items():
            value_text = scalar_from_value_entry(raw_value)
            if value_text is None:
                continue
            special_values.append(
                AbilitySpecialValueRecord(
                    ability_id=ability_id,
                    key=key,
                    value_text=value_text,
                    is_percentage=infer_percentage(key, raw_value),
                )
            )

    return abilities, special_values, warnings


def _merge_ability_sources(raw_sources: list[tuple[str, Mapping[str, object]]]) -> dict[str, Mapping[str, object]]:
    merged: dict[str, Mapping[str, object]] = {}
    for _, raw in raw_sources:
        root = _unwrap_single_root(raw)
        for key, value in root.items():
            if isinstance(value, Mapping):
                merged[key] = value
            elif isinstance(value, list):
                last_mapping = _last_mapping(value)
                if last_mapping is not None:
                    merged[key] = last_mapping
    return merged


def _unwrap_single_root(raw: Mapping[str, object]) -> Mapping[str, object]:
    if len(raw) == 1:
        only_value = next(iter(raw.values()))
        if isinstance(only_value, Mapping):
            return only_value
    return raw


def _extract_values_block(raw: Mapping[str, object]) -> Mapping[str, object]:
    for key in ("AbilityValues", "AbilitySpecial"):
        value = raw.get(key)
        if isinstance(value, Mapping):
            return value
    return {}


def _resolve_scalar_field(raw: Mapping[str, object], values_block: Mapping[str, object], key: str) -> str | None:
    direct = scalar_from_value_entry(raw.get(key))
    if direct is not None:
        return direct
    return scalar_from_value_entry(values_block.get(key))


def _last_mapping(values: list[object]) -> Mapping[str, object] | None:
    for value in reversed(values):
        if isinstance(value, Mapping):
            return value
    return None
