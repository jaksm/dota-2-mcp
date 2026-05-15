from __future__ import annotations

from collections import defaultdict
import re
from typing import Mapping

from dota2_db.localization import collect_hero_loc, get_hero_name
from dota2_db.models import HeroAbilityRecord, HeroRecord
from dota2_db.normalize import (
    as_float,
    as_int,
    bool_to_int,
    map_attack_type,
    map_primary_attribute,
    normalize_roles,
    should_skip_talent_or_generic,
    stable_json_dumps,
)

ABILITY_SLOT_RE = re.compile(r"^Ability(\d+)$")


def extract_heroes(
    raw_heroes: Mapping[str, object],
    ability_ids: Mapping[str, int],
    loc: Mapping[str, str],
) -> tuple[list[HeroRecord], list[HeroAbilityRecord], set[str], dict[str, set[int]], list[str]]:
    root = _unwrap_single_root(raw_heroes)
    heroes: list[HeroRecord] = []
    hero_abilities: list[HeroAbilityRecord] = []
    referenced_ability_names: set[str] = set()
    ability_slots_by_name: dict[str, set[int]] = defaultdict(set)
    warnings: list[str] = []

    for internal_name, value in root.items():
        if not internal_name.startswith("npc_dota_hero_") or internal_name == "npc_dota_hero_base":
            continue
        if not isinstance(value, Mapping):
            continue

        slots = _collect_ability_slots(value)
        has_any_slotted_ability = any(name for _, name in slots)
        if str(value.get("Enabled", "1")) == "0" and not has_any_slotted_ability:
            continue

        hero_id = as_int(value.get("HeroID"))
        if hero_id is None:
            warnings.append(f"Skipping hero without HeroID: {internal_name}")
            continue

        hero_record = HeroRecord(
            id=hero_id,
            internal_name=internal_name,
            name=get_hero_name(internal_name, value, loc),
            primary_attribute=map_primary_attribute(value.get("AttributePrimary")),
            attack_type=map_attack_type(value.get("AttackCapabilities")),
            roles=normalize_roles(value.get("Role")),
            base_str=as_int(value.get("AttributeBaseStrength")),
            str_gain=as_float(value.get("AttributeStrengthGain")),
            base_agi=as_int(value.get("AttributeBaseAgility")),
            agi_gain=as_float(value.get("AttributeAgilityGain")),
            base_int=as_int(value.get("AttributeBaseIntelligence")),
            int_gain=as_float(value.get("AttributeIntelligenceGain")),
            base_health=as_int(value.get("StatusHealth")),
            base_mana=as_int(value.get("StatusMana")),
            base_armor=as_float(value.get("ArmorPhysical")),
            base_attack_min=as_int(value.get("AttackDamageMin")),
            base_attack_max=as_int(value.get("AttackDamageMax")),
            attack_range=as_int(value.get("AttackRange")),
            base_attack_speed=as_int(value.get("BaseAttackSpeed")),
            move_speed=as_int(value.get("MovementSpeed")),
            turn_rate=as_float(value.get("MovementTurnRate")),
            vision_day=as_int(value.get("VisionDaytimeRange")),
            vision_night=as_int(value.get("VisionNighttimeRange")),
            cm_enabled=bool_to_int(value.get("CMEnabled"), default=0),
            legs=as_int(value.get("Legs")),
            raw_kv_json=stable_json_dumps(value),
            raw_loc_json=stable_json_dumps(collect_hero_loc(internal_name, loc)),
        )
        heroes.append(hero_record)

        for slot, ability_name in slots:
            if should_skip_talent_or_generic(ability_name):
                continue
            ability_id = ability_ids.get(ability_name)
            if ability_id is None:
                warnings.append(f"Hero ability missing ID mapping: {internal_name} -> {ability_name}")
                continue
            hero_abilities.append(HeroAbilityRecord(hero_id=hero_id, ability_id=ability_id, slot=slot))
            referenced_ability_names.add(ability_name)
            ability_slots_by_name[ability_name].add(slot)

    heroes.sort(key=lambda hero: hero.id)
    hero_abilities.sort(key=lambda row: (row.hero_id, row.slot, row.ability_id))
    return heroes, hero_abilities, referenced_ability_names, dict(ability_slots_by_name), warnings


def _collect_ability_slots(hero_data: Mapping[str, object]) -> list[tuple[int, str]]:
    slots: list[tuple[int, str]] = []
    for key, value in hero_data.items():
        match = ABILITY_SLOT_RE.match(key)
        if not match or not isinstance(value, str):
            continue
        ability_name = value.strip()
        if not ability_name:
            continue
        slots.append((int(match.group(1)), ability_name))
    slots.sort(key=lambda item: item[0])
    return slots


def _unwrap_single_root(raw: Mapping[str, object]) -> Mapping[str, object]:
    if len(raw) == 1:
        only_value = next(iter(raw.values()))
        if isinstance(only_value, Mapping):
            return only_value
    return raw
