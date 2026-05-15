from __future__ import annotations

from collections import defaultdict
import json
import re
from typing import Iterable, Mapping

from dota2_db.models import (
    AbilityEffectRecord,
    AbilityFlagRecord,
    AbilityLevelValueRecord,
    AbilityRecord,
    AbilityRelationshipRecord,
    AbilitySpecialValueRecord,
    AbilityUpgradeRecord,
    AuraRecord,
    DerivedRecords,
    EntityAliasRecord,
    HeroAbilityRecord,
    HeroCapabilityRecord,
    HeroKitRecord,
    HeroRecord,
    HeroRoleRecord,
    HeroScalingRuleRecord,
    ItemBuildClosureRecord,
    ItemCapabilityRecord,
    ItemComponentRecord,
    ItemEffectRecord,
    ItemLevelValueRecord,
    ItemOwnerStatRecord,
    ItemRecord,
    ItemSpecialValueRecord,
    SummonRecord,
)
from dota2_db.normalize import stable_json_dumps
from dota2_db.semantic import derive_semantic_documents

ALLYISH_SUBJECTS = {"ally", "area", "global_ally", "controlled_unit"}
ALLY_CAPABILITY_SUBJECTS = {"ally", "area", "global_ally"}
BENEFICIAL_DOMAINS = {
    "all_stats",
    "armor",
    "attack_damage",
    "attack_speed",
    "damage_block",
    "dispel",
    "evasion",
    "heal",
    "health_regen",
    "invisibility",
    "intelligence",
    "lifesteal",
    "magic_resistance",
    "mana",
    "mana_regen",
    "mana_restore",
    "max_health",
    "model_scale",
    "move_speed",
    "range",
    "shield",
    "spell_amp",
    "spell_immunity",
    "status_resistance",
    "strength",
    "summon",
    "teleport",
    "vision",
}
HARMFUL_DOMAINS = {
    "attack_speed",
    "damage",
    "forced_movement",
    "mana_burn",
    "move_speed",
    "root",
    "silence",
    "slow",
    "stun",
}
FLAG_FIELDS = (
    ("behavior", "behavior"),
    ("target_team", "target_team"),
    ("target_type", "target_type"),
    ("damage_type", "damage_type"),
    ("spell_immunity", "spell_immunity"),
    ("dispellable", "dispellable"),
)
ABILITY_FIELD_PATHS = {
    "cooldown": "AbilityCooldown",
    "mana_cost": "AbilityManaCost",
    "cast_range": "AbilityCastRange",
    "cast_point": "AbilityCastPoint",
}
ITEM_FIELD_PATHS = {
    "cooldown": "AbilityCooldown",
    "mana_cost": "AbilityManaCost",
    "cast_range": "AbilityCastRange",
}
DESC_EFFECT_PATTERNS = (
    (re.compile(r"\bstuns?\b", re.IGNORECASE), "stun", "debuff"),
    (re.compile(r"\broots?\b", re.IGNORECASE), "root", "debuff"),
    (re.compile(r"\bsilences?\b", re.IGNORECASE), "silence", "debuff"),
    (re.compile(r"\bslow(?:s|ed|ing)?\b", re.IGNORECASE), "move_speed", "debuff"),
    (re.compile(r"\bdispels?\b|\bbasic dispel\b|\bstrong dispel\b", re.IGNORECASE), "dispel", "utility"),
    (re.compile(r"\bheals?\b|\brestores? health\b", re.IGNORECASE), "heal", "heal"),
    (re.compile(r"\bteleports?\b|\bwarp\b|\bportal\b", re.IGNORECASE), "teleport", "utility"),
    (re.compile(r"\binvisib(?:ility|le)\b", re.IGNORECASE), "invisibility", "utility"),
    (re.compile(r"\bspell immunity\b", re.IGNORECASE), "spell_immunity", "utility"),
    (re.compile(r"\bpush(?:es|ed|ing)?\b|\bpulls?\b|\bknocks? back\b|\bfling\b", re.IGNORECASE), "forced_movement", "utility"),
    (re.compile(r"\bsummons?\b|\bspawns?\b|\bcreates?\b", re.IGNORECASE), "summon", "summon"),
)
ATTRIBUTE_SOURCE_PATTERNS = (
    ("strength", re.compile(r"(?:^|_)(?:strength|str)(?:_|$)")),
    ("agility", re.compile(r"(?:^|_)(?:agility|agi)(?:_|$)")),
    ("intelligence", re.compile(r"(?:^|_)(?:intelligence|int)(?:_|$)")),
    ("max_health", re.compile(r"(?:^|_)(?:max_health|health|hp)(?:_|$)")),
)
OWNER_STAT_KEY_RE = re.compile(
    r"(?:^bonus_|^hp_regen$|^health_regen$|^mana_regen$|^magic_resistance$|^status_resistance$|"
    r"^lifesteal$|^evasion$|^attack_range$|^cast_range$|^move_speed$|^movement_speed$|"
    r"^bonus_damage$|^bonus_armor$|^bonus_health$|^bonus_hp$|^bonus_strength$|^bonus_str$|"
    r"^bonus_agility$|^bonus_agi$|^bonus_intellect$|^bonus_intelligence$|^bonus_mana$|"
    r"^bonus_attack_speed$|^bonus_movement_speed$|^bonus_all_stats$|^unholy_bonus_strength$)"
)
OWNER_STAT_EXCLUDE_RE = re.compile(
    r"(?:^target_|^ally_|^enemy_|^aura_|^heal_|^replenish_|^restore_|^absorb_|^shield_|"
    r"duration|radius|interval|chance|cooldown|range_limit|slow|damage|pull|push|knockback)"
)
SCALING_TARGET_PATTERNS = (
    ("damage", re.compile(r"(?:^|_)(?:damage|dps)(?:_|$)")),
    ("move_speed", re.compile(r"(?:^|_)(?:move_speed|movement_speed|speed)(?:_|$)")),
    ("armor", re.compile(r"(?:^|_)(?:armor)(?:_|$)")),
    ("health_regen", re.compile(r"(?:^|_)(?:health_regen|hp_regen)(?:_|$)")),
    ("mana_regen", re.compile(r"(?:^|_)(?:mana_regen)(?:_|$)")),
    ("mana", re.compile(r"(?:^|_)(?:mana)(?:_|$)")),
    ("status_resistance", re.compile(r"(?:^|_)(?:status_resist|status_resistance|slow_resist)(?:_|$)")),
    ("magic_resistance", re.compile(r"(?:^|_)(?:magic_resistance|spell_resistance)(?:_|$)")),
    ("max_health", re.compile(r"(?:^|_)(?:max_health|health|hp)(?:_|$)")),
    ("strength", re.compile(r"(?:^|_)(?:strength|str)(?:_|$)")),
)


def derive_all(
    heroes: list[HeroRecord],
    abilities: list[AbilityRecord],
    ability_special_values: list[AbilitySpecialValueRecord],
    hero_abilities: list[HeroAbilityRecord],
    items: list[ItemRecord],
    item_special_values: list[ItemSpecialValueRecord],
    item_components: list[ItemComponentRecord],
) -> DerivedRecords:
    abilities_by_id = {ability.id: ability for ability in abilities}
    items_by_id = {item.id: item for item in items}
    ability_values_by_id: dict[int, list[AbilitySpecialValueRecord]] = defaultdict(list)
    item_values_by_id: dict[int, list[ItemSpecialValueRecord]] = defaultdict(list)
    hero_abilities_by_hero: dict[int, list[HeroAbilityRecord]] = defaultdict(list)
    ability_to_heroes: dict[int, set[int]] = defaultdict(set)

    for value in ability_special_values:
        ability_values_by_id[value.ability_id].append(value)
    for value in item_special_values:
        item_values_by_id[value.item_id].append(value)
    for row in hero_abilities:
        hero_abilities_by_hero[row.hero_id].append(row)
        ability_to_heroes[row.ability_id].add(row.hero_id)

    ability_flags = derive_ability_flags(abilities)
    ability_level_values = derive_ability_level_values(abilities, ability_special_values)
    item_level_values = derive_item_level_values(items, item_special_values)
    hero_roles = derive_hero_roles(heroes)
    ability_upgrades = derive_ability_upgrades(abilities)
    item_build_closure = derive_item_build_closure(items, item_components)
    item_owner_stats = derive_item_owner_stats(items, item_special_values)
    entity_aliases = derive_entity_aliases(heroes, abilities, items)
    hero_kits = derive_hero_kits(heroes, hero_abilities_by_hero, abilities_by_id, ability_values_by_id)
    ability_effects = derive_ability_effects(abilities, ability_values_by_id)
    item_effects = derive_item_effects(items, item_values_by_id)
    hero_capabilities = derive_hero_capabilities(ability_effects, ability_to_heroes)
    item_capabilities = derive_item_capabilities(item_effects)
    hero_scaling_rules = derive_hero_scaling_rules(abilities, ability_values_by_id, ability_to_heroes)
    ability_relationships = derive_ability_relationships(abilities_by_id, ability_effects)
    auras = derive_auras(abilities, items, ability_values_by_id, item_values_by_id, ability_effects, item_effects)
    summons = derive_summons(abilities, ability_values_by_id)
    semantic_documents = derive_semantic_documents(
        heroes=heroes,
        abilities=abilities,
        ability_special_values=ability_special_values,
        hero_abilities=hero_abilities,
        items=items,
        item_special_values=item_special_values,
        item_components=item_components,
        entity_aliases=entity_aliases,
        hero_kits=hero_kits,
        ability_effects=ability_effects,
        item_effects=item_effects,
        hero_capabilities=hero_capabilities,
        item_capabilities=item_capabilities,
        hero_scaling_rules=hero_scaling_rules,
        ability_relationships=ability_relationships,
        ability_upgrades=ability_upgrades,
        item_owner_stats=item_owner_stats,
        auras=auras,
        summons=summons,
    )

    return DerivedRecords(
        ability_flags=ability_flags,
        ability_level_values=ability_level_values,
        item_level_values=item_level_values,
        hero_roles=hero_roles,
        ability_upgrades=ability_upgrades,
        item_build_closure=item_build_closure,
        item_owner_stats=item_owner_stats,
        entity_aliases=entity_aliases,
        hero_kits=hero_kits,
        semantic_documents=semantic_documents,
        ability_effects=ability_effects,
        item_effects=item_effects,
        hero_capabilities=hero_capabilities,
        item_capabilities=item_capabilities,
        hero_scaling_rules=hero_scaling_rules,
        ability_relationships=ability_relationships,
        auras=auras,
        summons=summons,
    )


def derive_ability_flags(abilities: Iterable[AbilityRecord]) -> list[AbilityFlagRecord]:
    seen: set[tuple[int, str, str]] = set()
    records: list[AbilityFlagRecord] = []
    for ability in abilities:
        for flag_type, field_name in FLAG_FIELDS:
            value = getattr(ability, field_name)
            for flag in _split_flags(value):
                key = (ability.id, flag_type, flag)
                if key in seen:
                    continue
                seen.add(key)
                records.append(AbilityFlagRecord(ability_id=ability.id, flag_type=flag_type, flag_value=flag))
    records.sort(key=lambda row: (row.ability_id, row.flag_type, row.flag_value))
    return records


def derive_ability_level_values(
    abilities: Iterable[AbilityRecord],
    ability_special_values: Iterable[AbilitySpecialValueRecord],
) -> list[AbilityLevelValueRecord]:
    records: list[AbilityLevelValueRecord] = []
    for value in ability_special_values:
        for level, token in enumerate(_split_levels(value.value_text), start=1):
            records.append(
                AbilityLevelValueRecord(
                    ability_id=value.ability_id,
                    value_key=value.key,
                    level=level,
                    value_numeric=_to_numeric(token),
                    value_text=token,
                    source_kind="special_value",
                    raw_path=f"AbilityValues.{value.key}",
                )
            )
    for ability in abilities:
        for value_key, raw_path in ABILITY_FIELD_PATHS.items():
            value_text = getattr(ability, value_key)
            if value_text is None:
                continue
            for level, token in enumerate(_split_levels(value_text), start=1):
                records.append(
                    AbilityLevelValueRecord(
                        ability_id=ability.id,
                        value_key=value_key,
                        level=level,
                        value_numeric=_to_numeric(token),
                        value_text=token,
                        source_kind="ability_field",
                        raw_path=raw_path,
                    )
                )
    records.sort(key=lambda row: (row.ability_id, row.value_key, row.level, row.raw_path))
    return records


def derive_item_level_values(
    items: Iterable[ItemRecord],
    item_special_values: Iterable[ItemSpecialValueRecord],
) -> list[ItemLevelValueRecord]:
    records: list[ItemLevelValueRecord] = []
    for value in item_special_values:
        for level, token in enumerate(_split_levels(value.value_text), start=1):
            records.append(
                ItemLevelValueRecord(
                    item_id=value.item_id,
                    value_key=value.key,
                    level=level,
                    value_numeric=_to_numeric(token),
                    value_text=token,
                    source_kind="special_value",
                    raw_path=f"AbilityValues.{value.key}",
                )
            )
    for item in items:
        for value_key, raw_path in ITEM_FIELD_PATHS.items():
            value_text = getattr(item, value_key)
            if value_text is None:
                continue
            for level, token in enumerate(_split_levels(value_text), start=1):
                records.append(
                    ItemLevelValueRecord(
                        item_id=item.id,
                        value_key=value_key,
                        level=level,
                        value_numeric=_to_numeric(token),
                        value_text=token,
                        source_kind="item_field",
                        raw_path=raw_path,
                    )
                )
    records.sort(key=lambda row: (row.item_id, row.value_key, row.level, row.raw_path))
    return records


def derive_hero_roles(heroes: Iterable[HeroRecord]) -> list[HeroRoleRecord]:
    records: list[HeroRoleRecord] = []
    for hero in heroes:
        if hero.roles is None:
            continue
        for role in (part.strip() for part in hero.roles.split(",")):
            if not role:
                continue
            records.append(HeroRoleRecord(hero_id=hero.id, role=role))
    records.sort(key=lambda row: (row.hero_id, row.role))
    return records


def derive_ability_upgrades(abilities: Iterable[AbilityRecord]) -> list[AbilityUpgradeRecord]:
    records: list[AbilityUpgradeRecord] = []
    seen: set[tuple[int, str, str | None, str | None, str, str]] = set()
    for ability in abilities:
        raw = _load_json_object(ability.raw_kv_json)
        for key in ("HasShardUpgrade", "IsGrantedByShard", "HasScepterUpgrade", "IsGrantedByScepter"):
            if key not in raw:
                continue
            source = "shard" if "shard" in key.lower() else "scepter"
            record_key = (ability.id, source, None, str(raw[key]), key, key)
            if record_key in seen:
                continue
            seen.add(record_key)
            records.append(
                AbilityUpgradeRecord(
                    ability_id=ability.id,
                    upgrade_source=source,
                    affected_key=None,
                    delta_text=str(raw[key]),
                    raw_reference=key,
                    source_path=key,
                )
            )

        for path, leaf_key, leaf_value in _walk_scalar_leaves(raw):
            source = _upgrade_source_from_marker(leaf_key, leaf_value)
            if source is None:
                continue
            affected_key = _affected_special_key_from_path(path)
            delta_text = None if leaf_value is None else str(leaf_value)
            record_key = (ability.id, source, affected_key, delta_text, leaf_key, path)
            if record_key in seen:
                continue
            seen.add(record_key)
            records.append(
                AbilityUpgradeRecord(
                    ability_id=ability.id,
                    upgrade_source=source,
                    affected_key=affected_key,
                    delta_text=delta_text,
                    raw_reference=leaf_key,
                    source_path=path,
                )
            )
    records.sort(key=lambda row: (row.ability_id, row.upgrade_source, row.source_path, row.raw_reference))
    return records


def derive_item_build_closure(
    items: Iterable[ItemRecord],
    item_components: Iterable[ItemComponentRecord],
) -> list[ItemBuildClosureRecord]:
    adjacency: dict[int, list[ItemComponentRecord]] = defaultdict(list)
    for row in item_components:
        adjacency[row.item_id].append(row)
    for rows in adjacency.values():
        rows.sort(key=lambda row: (row.recipe_key or "", row.sort_order, row.component_id))

    seen_rows: set[tuple[int, int, int, str | None]] = set()
    records: list[ItemBuildClosureRecord] = []

    def walk(root_id: int, current_id: int, depth: int, root_recipe: str | None, trail: set[tuple[int, str | None]]) -> None:
        for edge in adjacency.get(current_id, []):
            branch = root_recipe if root_recipe is not None else edge.recipe_key
            cycle_key = (edge.component_id, branch)
            if cycle_key in trail:
                continue
            row_key = (root_id, edge.component_id, depth, branch)
            if row_key not in seen_rows:
                seen_rows.add(row_key)
                records.append(
                    ItemBuildClosureRecord(
                        item_id=root_id,
                        component_id=edge.component_id,
                        depth=depth,
                        recipe_key=branch,
                    )
                )
            walk(root_id, edge.component_id, depth + 1, branch, trail | {cycle_key})

    for item in items:
        walk(item.id, item.id, 1, None, set())

    records.sort(key=lambda row: (row.item_id, row.recipe_key or "", row.depth, row.component_id))
    return records


def derive_item_owner_stats(
    items: Iterable[ItemRecord],
    item_special_values: Iterable[ItemSpecialValueRecord],
) -> list[ItemOwnerStatRecord]:
    records: list[ItemOwnerStatRecord] = []
    seen: set[tuple[int, str, str, str]] = set()
    del items
    for value in item_special_values:
        domain = _owner_stat_domain_from_key(value.key)
        if domain is None:
            continue
        is_percentage = 1 if "%" in value.value_text or "pct" in value.key.lower() or "percent" in value.key.lower() else 0
        key = (value.item_id, domain, value.key, value.value_text)
        if key in seen:
            continue
        seen.add(key)
        records.append(
            ItemOwnerStatRecord(
                item_id=value.item_id,
                stat=domain,
                value_key=value.key,
                value_text=value.value_text,
                value_numeric=_to_numeric(value.value_text),
                is_percentage=is_percentage,
                derivation_rule=f"owner_stat:{value.key}",
            )
        )
    records.sort(key=lambda row: (row.item_id, row.stat, row.value_key, row.value_text))
    return records


def derive_entity_aliases(
    heroes: Iterable[HeroRecord],
    abilities: Iterable[AbilityRecord],
    items: Iterable[ItemRecord],
) -> list[EntityAliasRecord]:
    records: list[EntityAliasRecord] = []
    seen: set[tuple[str, int, str]] = set()

    def add_alias(entity_type: str, entity_id: int, alias: str, source: str) -> None:
        normalized = _clean_alias(alias)
        if not normalized:
            return
        key = (entity_type, entity_id, normalized.casefold())
        if key in seen:
            return
        seen.add(key)
        records.append(EntityAliasRecord(entity_type=entity_type, entity_id=entity_id, alias=normalized, source=source))

    for hero in heroes:
        add_alias("hero", hero.id, hero.name, "display_name")
        for alias in _display_name_variants(hero.name):
            add_alias("hero", hero.id, alias, "normalized_display_name")
        for alias in _entity_name_variants(hero.internal_name):
            add_alias("hero", hero.id, alias, "internal_name")
        raw = _load_json_object(hero.raw_kv_json)
        for alias in _split_alias_values(raw.get("NameAliases")):
            add_alias("hero", hero.id, alias, "name_aliases")

    for ability in abilities:
        add_alias("ability", ability.id, ability.name, "display_name")
        for alias in _display_name_variants(ability.name):
            add_alias("ability", ability.id, alias, "normalized_display_name")
        for alias in _entity_name_variants(ability.internal_name):
            add_alias("ability", ability.id, alias, "internal_name")
        loc = _load_json_object(ability.raw_loc_json)
        for key, value in loc.items():
            if "SearchAlias" not in key:
                continue
            for alias in _split_alias_values(value):
                add_alias("ability", ability.id, alias, "search_alias")

    for item in items:
        add_alias("item", item.id, item.name, "display_name")
        for alias in _display_name_variants(item.name):
            add_alias("item", item.id, alias, "normalized_display_name")
        for alias in _entity_name_variants(item.internal_name):
            add_alias("item", item.id, alias, "internal_name")
        loc = _load_json_object(item.raw_loc_json)
        for key, value in loc.items():
            if "SearchAlias" not in key:
                continue
            for alias in _split_alias_values(value):
                add_alias("item", item.id, alias, "search_alias")

    records.sort(key=lambda row: (row.entity_type, row.entity_id, row.alias.casefold(), row.source))
    return records


def derive_hero_kits(
    heroes: Iterable[HeroRecord],
    hero_abilities_by_hero: Mapping[int, list[HeroAbilityRecord]],
    abilities_by_id: Mapping[int, AbilityRecord],
    ability_values_by_id: Mapping[int, list[AbilitySpecialValueRecord]],
) -> list[HeroKitRecord]:
    records: list[HeroKitRecord] = []
    for hero in heroes:
        hero_abilities = sorted(hero_abilities_by_hero.get(hero.id, []), key=lambda row: (row.slot, row.ability_id))
        kit_entries: list[dict[str, object]] = []
        ordered_internal_names: list[str] = []
        for row in hero_abilities:
            ability = abilities_by_id.get(row.ability_id)
            if ability is None:
                continue
            ordered_internal_names.append(ability.internal_name)
            special_values = [
                {
                    "key": value.key,
                    "value_text": value.value_text,
                    "is_percentage": value.is_percentage,
                }
                for value in sorted(ability_values_by_id.get(ability.id, []), key=lambda value: (value.key, value.value_text))
            ]
            kit_entries.append(
                {
                    "slot": row.slot,
                    "internal_name": ability.internal_name,
                    "name": ability.name,
                    "description": ability.description,
                    "cooldown": ability.cooldown,
                    "mana_cost": ability.mana_cost,
                    "cast_range": ability.cast_range,
                    "is_innate": ability.is_innate,
                    "is_ultimate": ability.is_ultimate,
                    "special_values": special_values,
                }
            )
        ability_summary = "; ".join(
            _summarize_ability(entry["slot"], entry["name"], entry["is_innate"], entry["is_ultimate"])
            for entry in kit_entries
        )
        hero_summary = [
            hero.name,
            hero.primary_attribute or "unknown-attr",
            hero.attack_type or "unknown-attack",
        ]
        if hero.roles:
            hero_summary.append(hero.roles)
        summary_text = " | ".join(hero_summary)
        if ability_summary:
            summary_text = f"{summary_text} | abilities: {ability_summary}"
        records.append(
            HeroKitRecord(
                hero_id=hero.id,
                ability_order_json=stable_json_dumps(ordered_internal_names),
                kit_json=stable_json_dumps(kit_entries),
                summary_text=summary_text,
            )
        )
    records.sort(key=lambda row: row.hero_id)
    return records


def derive_ability_effects(
    abilities: Iterable[AbilityRecord],
    ability_values_by_id: Mapping[int, list[AbilitySpecialValueRecord]],
) -> list[AbilityEffectRecord]:
    records: list[AbilityEffectRecord] = []
    seen: set[tuple[int, str, str, str, str | None, str | None, str | None, str]] = set()
    for ability in abilities:
        description = ability.description or ""
        description_lower = description.lower()
        values = ability_values_by_id.get(ability.id, [])

        for value in values:
            domain = _domain_from_key(value.key, description_lower)
            if domain is None:
                continue
            subjects = _infer_subjects(
                target_team=ability.target_team,
                behavior=ability.behavior,
                description=description_lower,
                domain=domain,
                entity_kind="ability",
            )
            direction = _infer_direction(domain, subjects, description_lower, value.key)
            confidence = _confidence_for_key(value.key, ability.target_team, description_lower)
            condition = _condition_text(ability.behavior, description_lower)
            for subject in subjects:
                _append_effect(
                    records,
                    seen,
                    AbilityEffectRecord(
                        ability_id=ability.id,
                        subject=subject,
                        effect_domain=domain,
                        direction=direction,
                        value_key=value.key,
                        value_text=value.value_text,
                        condition_text=condition,
                        derivation_rule=f"special_value:{value.key}",
                        confidence=confidence,
                    ),
                )

        for pattern, domain, fallback_direction in DESC_EFFECT_PATTERNS:
            if not pattern.search(description):
                continue
            subjects = _infer_subjects(
                target_team=ability.target_team,
                behavior=ability.behavior,
                description=description_lower,
                domain=domain,
                entity_kind="ability",
            )
            direction = fallback_direction
            if direction == "utility":
                direction = _infer_direction(domain, subjects, description_lower, None)
            condition = _condition_text(ability.behavior, description_lower)
            value = _best_matching_value(values, domain)
            for subject in subjects:
                _append_effect(
                    records,
                    seen,
                    AbilityEffectRecord(
                        ability_id=ability.id,
                        subject=subject,
                        effect_domain=domain,
                        direction=direction,
                        value_key=None if value is None else value.key,
                        value_text=None if value is None else value.value_text,
                        condition_text=condition,
                        derivation_rule=f"description:{pattern.pattern}",
                        confidence=0.7,
                    ),
                )

    records.sort(
        key=lambda row: (
            row.ability_id,
            row.subject,
            row.effect_domain,
            row.direction,
            row.value_key or "",
            row.derivation_rule,
        )
    )
    return records


def derive_item_effects(
    items: Iterable[ItemRecord],
    item_values_by_id: Mapping[int, list[ItemSpecialValueRecord]],
) -> list[ItemEffectRecord]:
    records: list[ItemEffectRecord] = []
    seen: set[tuple[int, str, str, str, str | None, str | None, str | None, str]] = set()
    for item in items:
        description = item.description or ""
        description_lower = description.lower()
        values = item_values_by_id.get(item.id, [])

        for value in values:
            domain = _domain_from_key(value.key, description_lower)
            if domain is None:
                continue
            subjects = _item_effect_subjects(item, value.key, domain, description_lower)
            direction = _infer_direction(domain, subjects, description_lower, value.key)
            confidence = _confidence_for_key(value.key, item.target_team, description_lower)
            condition = _condition_text(item.behavior, description_lower)
            for subject in subjects:
                _append_effect(
                    records,
                    seen,
                    ItemEffectRecord(
                        item_id=item.id,
                        subject=subject,
                        effect_domain=domain,
                        direction=direction,
                        value_key=value.key,
                        value_text=value.value_text,
                        condition_text=condition,
                        derivation_rule=f"special_value:{value.key}",
                        confidence=confidence,
                    ),
                )

        for pattern, domain, fallback_direction in DESC_EFFECT_PATTERNS:
            if not pattern.search(description):
                continue
            subjects = _infer_subjects(
                target_team=item.target_team,
                behavior=item.behavior,
                description=description_lower,
                domain=domain,
                entity_kind="item",
            )
            direction = fallback_direction
            if direction == "utility":
                direction = _infer_direction(domain, subjects, description_lower, None)
            condition = _condition_text(item.behavior, description_lower)
            value = _best_matching_value(values, domain)
            for subject in subjects:
                _append_effect(
                    records,
                    seen,
                    ItemEffectRecord(
                        item_id=item.id,
                        subject=subject,
                        effect_domain=domain,
                        direction=direction,
                        value_key=None if value is None else value.key,
                        value_text=None if value is None else value.value_text,
                        condition_text=condition,
                        derivation_rule=f"description:{pattern.pattern}",
                        confidence=0.7,
                    ),
                )

    records.sort(
        key=lambda row: (
            row.item_id,
            row.subject,
            row.effect_domain,
            row.direction,
            row.value_key or "",
            row.derivation_rule,
        )
    )
    return records


def derive_hero_capabilities(
    ability_effects: Iterable[AbilityEffectRecord],
    ability_to_heroes: Mapping[int, set[int]],
) -> list[HeroCapabilityRecord]:
    records: list[HeroCapabilityRecord] = []
    seen: set[tuple[int, str, int]] = set()
    for effect in ability_effects:
        capability = _capability_from_effect_subject(effect.subject, effect.effect_domain, effect.direction)
        if capability is None:
            continue
        for hero_id in sorted(ability_to_heroes.get(effect.ability_id, set())):
            key = (hero_id, capability, effect.ability_id)
            if key in seen:
                continue
            seen.add(key)
            records.append(
                HeroCapabilityRecord(
                    hero_id=hero_id,
                    capability=capability,
                    source_ability_id=effect.ability_id,
                    confidence=effect.confidence,
                    derivation_rule=effect.derivation_rule,
                )
            )
    records.sort(key=lambda row: (row.hero_id, row.capability, row.source_ability_id))
    return records


def derive_item_capabilities(item_effects: Iterable[ItemEffectRecord]) -> list[ItemCapabilityRecord]:
    records: list[ItemCapabilityRecord] = []
    seen: set[tuple[int, str]] = set()
    for effect in item_effects:
        capability = _item_capability_from_effect(effect)
        if capability is None:
            continue
        key = (effect.item_id, capability)
        if key in seen:
            continue
        seen.add(key)
        records.append(
            ItemCapabilityRecord(
                item_id=effect.item_id,
                capability=capability,
                confidence=effect.confidence,
                derivation_rule=effect.derivation_rule,
            )
        )
    records.sort(key=lambda row: (row.item_id, row.capability))
    return records


def derive_hero_scaling_rules(
    abilities: Iterable[AbilityRecord],
    ability_values_by_id: Mapping[int, list[AbilitySpecialValueRecord]],
    ability_to_heroes: Mapping[int, set[int]],
) -> list[HeroScalingRuleRecord]:
    records: list[HeroScalingRuleRecord] = []
    seen: set[tuple[int, int, str, str, str, str | None, str | None, int, str]] = set()
    for ability in abilities:
        description = ability.description or ""
        description_lower = description.lower()
        values = ability_values_by_id.get(ability.id, [])
        hero_ids = sorted(ability_to_heroes.get(ability.id, set()))
        if not hero_ids:
            continue

        for value in values:
            scaling = _scaling_rule_from_value(value.key, description_lower)
            if scaling is None:
                continue
            scaling_kind, source, target_stat, is_permanent = scaling
            condition_text = _scaling_condition_text(description_lower, scaling_kind)
            for hero_id in hero_ids:
                record = HeroScalingRuleRecord(
                    hero_id=hero_id,
                    ability_id=ability.id,
                    scaling_kind=scaling_kind,
                    source=source,
                    target_stat=target_stat,
                    value_key=value.key,
                    coefficient_text=value.value_text,
                    condition_text=condition_text,
                    is_permanent=is_permanent,
                    derivation_rule=f"special_value:{value.key}",
                    confidence=0.9 if source in {"strength", "agility", "intelligence", "max_health"} else 0.8,
                )
                key = (
                    record.hero_id,
                    record.ability_id,
                    record.scaling_kind,
                    record.source,
                    record.target_stat,
                    record.value_key,
                    record.coefficient_text,
                    record.is_permanent,
                    record.derivation_rule,
                )
                if key in seen:
                    continue
                seen.add(key)
                records.append(record)

        if "every time" in description_lower and "bonus strength" in description_lower and "for each stack" in description_lower:
            source = "hero_kill" if "enemy hero" in description_lower else "stack"
            coefficient_text = _best_matching_value_by_patterns(values, ("strength_buff_amount", "bonus_strength", "strength_bonus"))
            for hero_id in hero_ids:
                record = HeroScalingRuleRecord(
                    hero_id=hero_id,
                    ability_id=ability.id,
                    scaling_kind="event_to_stat_stack",
                    source=source,
                    target_stat="strength",
                    value_key=None,
                    coefficient_text=None if coefficient_text is None else coefficient_text.value_text,
                    condition_text="per enemy hero kill" if source == "hero_kill" else "per stack",
                    is_permanent=1 if "permanently" in description_lower or "permanent" in description_lower else 0,
                    derivation_rule="description:stack_strength",
                    confidence=0.95,
                )
                key = (
                    record.hero_id,
                    record.ability_id,
                    record.scaling_kind,
                    record.source,
                    record.target_stat,
                    record.value_key,
                    record.coefficient_text,
                    record.is_permanent,
                    record.derivation_rule,
                )
                if key in seen:
                    continue
                seen.add(key)
                records.append(record)

    records.sort(
        key=lambda row: (
            row.hero_id,
            row.ability_id,
            row.scaling_kind,
            row.source,
            row.target_stat,
            row.value_key or "",
        )
    )
    return records


def derive_ability_relationships(
    abilities_by_id: Mapping[int, AbilityRecord],
    ability_effects: Iterable[AbilityEffectRecord],
) -> list[AbilityRelationshipRecord]:
    records: list[AbilityRelationshipRecord] = []
    seen: set[tuple[int, str, str, str, str]] = set()
    effects_by_ability: dict[int, list[AbilityEffectRecord]] = defaultdict(list)
    for effect in ability_effects:
        effects_by_ability[effect.ability_id].append(effect)

    for ability_id, effects in effects_by_ability.items():
        ability = abilities_by_id[ability_id]
        description = (ability.description or "").lower()
        for effect in effects:
            relation_type = _relationship_type_from_effect(effect)
            if relation_type is None:
                continue
            key = (ability_id, relation_type, "self", effect.subject, effect.derivation_rule)
            if key not in seen:
                seen.add(key)
                records.append(
                    AbilityRelationshipRecord(
                        ability_id=ability_id,
                        relation_type=relation_type,
                        source_subject="self",
                        target_subject=effect.subject,
                        derivation_rule=effect.derivation_rule,
                        confidence=effect.confidence,
                    )
                )
        if "allies attacking" in description or "allied units attacking" in description:
            key = (ability_id, "benefits_allies_attacking_target", "ally", "enemy", "description:allies_attacking")
            if key not in seen:
                seen.add(key)
                records.append(
                    AbilityRelationshipRecord(
                        ability_id=ability_id,
                        relation_type="benefits_allies_attacking_target",
                        source_subject="ally",
                        target_subject="enemy",
                        derivation_rule="description:allies_attacking",
                        confidence=0.75,
                    )
                )
    records.sort(key=lambda row: (row.ability_id, row.relation_type, row.target_subject, row.derivation_rule))
    return records


def derive_auras(
    abilities: Iterable[AbilityRecord],
    items: Iterable[ItemRecord],
    ability_values_by_id: Mapping[int, list[AbilitySpecialValueRecord]],
    item_values_by_id: Mapping[int, list[ItemSpecialValueRecord]],
    ability_effects: Iterable[AbilityEffectRecord],
    item_effects: Iterable[ItemEffectRecord],
) -> list[AuraRecord]:
    records: list[AuraRecord] = []
    seen: set[tuple[str, int, str, str, str | None, str | None, str]] = set()
    ability_effects_by_id: dict[int, list[AbilityEffectRecord]] = defaultdict(list)
    item_effects_by_id: dict[int, list[ItemEffectRecord]] = defaultdict(list)
    for effect in ability_effects:
        ability_effects_by_id[effect.ability_id].append(effect)
    for effect in item_effects:
        item_effects_by_id[effect.item_id].append(effect)

    for ability in abilities:
        description = (ability.description or "").lower()
        if not _looks_like_aura(ability.behavior, description):
            continue
        radius = _find_radius_value(ability_values_by_id.get(ability.id, []))
        for effect in ability_effects_by_id.get(ability.id, []):
            if effect.subject not in ALLYISH_SUBJECTS and effect.subject != "enemy":
                continue
            affects = _aura_affects(effect.subject)
            key = ("ability", ability.id, affects, effect.effect_domain, effect.value_key, effect.value_text, effect.derivation_rule)
            if key in seen:
                continue
            seen.add(key)
            records.append(
                AuraRecord(
                    source_type="ability",
                    source_id=ability.id,
                    affects=affects,
                    radius_value_text=radius,
                    effect_domain=effect.effect_domain,
                    value_key=effect.value_key,
                    value_text=effect.value_text,
                    derivation_rule=effect.derivation_rule,
                    confidence=effect.confidence,
                )
            )

    for item in items:
        description = (item.description or "").lower()
        if not _looks_like_aura(item.behavior, description):
            continue
        radius = _find_radius_value(item_values_by_id.get(item.id, []))
        for effect in item_effects_by_id.get(item.id, []):
            if effect.subject not in ALLYISH_SUBJECTS and effect.subject != "enemy":
                continue
            affects = _aura_affects(effect.subject)
            key = ("item", item.id, affects, effect.effect_domain, effect.value_key, effect.value_text, effect.derivation_rule)
            if key in seen:
                continue
            seen.add(key)
            records.append(
                AuraRecord(
                    source_type="item",
                    source_id=item.id,
                    affects=affects,
                    radius_value_text=radius,
                    effect_domain=effect.effect_domain,
                    value_key=effect.value_key,
                    value_text=effect.value_text,
                    derivation_rule=effect.derivation_rule,
                    confidence=effect.confidence,
                )
            )

    records.sort(key=lambda row: (row.source_type, row.source_id, row.affects, row.effect_domain, row.value_key or ""))
    return records


def derive_summons(
    abilities: Iterable[AbilityRecord],
    ability_values_by_id: Mapping[int, list[AbilitySpecialValueRecord]],
) -> list[SummonRecord]:
    records: list[SummonRecord] = []
    seen: set[tuple[int, str, str]] = set()
    for ability in abilities:
        description = ability.description or ""
        description_lower = description.lower()
        if not any(marker in description_lower for marker in ("summon", "spawn", "create")):
            continue
        summoned_name = _extract_summoned_name(description) or ability.name
        values = ability_values_by_id.get(ability.id, [])
        count_text = _first_value_by_patterns(values, ("count", "charges", "zealots", "wolves", "skeleton", "spirits", "wards"))
        duration_text = _first_value_by_patterns(values, ("duration", "lifetime", "lifespan"))
        controllable = _controllable_from_description(description_lower)
        derivation_rule = "description:summon_phrase"
        key = (ability.id, summoned_name, derivation_rule)
        if key in seen:
            continue
        seen.add(key)
        records.append(
            SummonRecord(
                ability_id=ability.id,
                summoned_unit_name=summoned_name,
                count_text=count_text,
                duration_text=duration_text,
                controllable=controllable,
                raw_reference=derivation_rule,
                confidence=0.8,
            )
        )
    records.sort(key=lambda row: (row.ability_id, row.summoned_unit_name))
    return records


def _split_flags(value: str | None) -> list[str]:
    if value is None:
        return []
    return [part.strip() for part in value.split("|") if part.strip()]


def _split_levels(value_text: str) -> list[str]:
    return [part for part in re.split(r"\s+", value_text.strip()) if part]


def _to_numeric(value_text: str) -> float | None:
    cleaned = value_text.strip().replace("%", "").lstrip("=+")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _load_json_object(value: str) -> dict[str, object]:
    loaded = json.loads(value)
    return loaded if isinstance(loaded, dict) else {}


def _walk_scalar_leaves(node: object, path: str = "") -> list[tuple[str, str, object]]:
    leaves: list[tuple[str, str, object]] = []
    if isinstance(node, Mapping):
        for key, value in node.items():
            next_path = f"{path}.{key}" if path else str(key)
            leaves.extend(_walk_scalar_leaves(value, next_path))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            next_path = f"{path}[{index}]"
            leaves.extend(_walk_scalar_leaves(value, next_path))
    else:
        leaf_key = path.rsplit(".", maxsplit=1)[-1]
        leaves.append((path, leaf_key, node))
    return leaves


def _upgrade_source_from_marker(key: str, value: object) -> str | None:
    marker = f"{key} {value}".lower()
    if "special_bonus_scepter" in marker or "scepter" in marker:
        return "scepter"
    if "special_bonus_shard" in marker or "shard" in marker:
        return "shard"
    if "special_bonus_" in marker or "talent" in marker:
        return "talent"
    return None


def _affected_special_key_from_path(path: str) -> str | None:
    match = re.search(r"AbilityValues\.([^.]+)\.", path)
    if match:
        return match.group(1)
    match = re.search(r"AbilitySpecial\.([^.]+)\.", path)
    if match:
        return match.group(1)
    return None


def _entity_name_variants(internal_name: str) -> list[str]:
    base = internal_name.removeprefix("npc_dota_hero_").removeprefix("item_")
    spaced = base.replace("_", " ").strip()
    compact = spaced.replace(" ", "")
    variants = [spaced]
    simplified = _clean_alias(spaced.replace("-", " "))
    if simplified and simplified not in variants:
        variants.append(simplified)
    if compact and compact not in variants:
        variants.append(compact)
    return [variant for variant in variants if variant]


def _display_name_variants(name: str) -> list[str]:
    simplified = _clean_alias(re.sub(r"[^A-Za-z0-9]+", " ", name))
    if not simplified or simplified == name:
        return []
    compact = simplified.replace(" ", "")
    variants = [simplified]
    if compact and compact != simplified:
        variants.append(compact)
    return variants


def _split_alias_values(value: object) -> list[str]:
    if not isinstance(value, str):
        return []
    return [part.strip() for part in re.split(r"[;,|/]", value) if part.strip()]


def _clean_alias(value: str) -> str | None:
    cleaned = re.sub(r"\s+", " ", value.replace("_", " ").strip())
    return cleaned or None


def _summarize_ability(slot: object, name: object, is_innate: object, is_ultimate: object) -> str:
    suffixes: list[str] = []
    if is_innate:
        suffixes.append("innate")
    if is_ultimate:
        suffixes.append("ultimate")
    suffix = f" [{' / '.join(suffixes)}]" if suffixes else ""
    return f"{slot}:{name}{suffix}"


def _domain_from_key(key: str, description_lower: str) -> str | None:
    key_lower = key.lower()
    exact_patterns = (
        ("all_stats", ("all_stats",)),
        ("attack_speed", ("attack_speed", "attackspeed")),
        ("damage_block", ("damage_block", "block_damage")),
        ("move_speed", ("move_speed", "movement_speed", "movespeed", "bonus_speed", "speed_bonus")),
        ("health_regen", ("health_regen", "hp_regen", "healthregen")),
        ("mana_regen", ("mana_regen", "manaregen")),
        ("mana_restore", ("mana_restore", "restore_mana", "mana_restore", "mana_per_hit", "mana_gain")),
        ("mana_burn", ("mana_burn",)),
        ("status_resistance", ("status_resistance",)),
        ("magic_resistance", ("magic_resistance", "spell_resistance")),
        ("spell_amp", ("spell_amp", "spell_amplification")),
        ("evasion", ("evasion", "miss_chance")),
        ("lifesteal", ("lifesteal",)),
        ("vision", ("vision", "truesight")),
        ("range", ("attack_range", "cast_range", "range_bonus")),
        ("silence", ("silence",)),
        ("root", ("root",)),
        ("stun", ("stun",)),
        ("dispel", ("dispel",)),
        ("teleport", ("teleport", "warp", "portal")),
        ("forced_movement", ("knockback", "push", "pull", "fling")),
        ("invisibility", ("invis",)),
        ("shield", ("shield", "barrier", "absorb")),
        ("spell_immunity", ("spell_immunity",)),
        ("strength", ("bonus_strength", "bonus_str", "unholy_bonus_strength", "strength_bonus", "strength_buff")),
    )
    for domain, markers in exact_patterns:
        if any(marker in key_lower for marker in markers):
            return domain
    if _attribute_source_from_key(key_lower) in {"strength", "agility", "intelligence"}:
        attribute_source = _attribute_source_from_key(key_lower)
        if attribute_source is not None and _scaling_target_from_key(key_lower) == attribute_source:
            return attribute_source
    if "armor" in key_lower:
        return "armor"
    if key_lower.startswith("bonus_health") or key_lower.startswith("bonus_hp") or key_lower in {"health", "max_health"} or "health_min" in key_lower:
        return "max_health"
    if "health_restore" in key_lower or "replenish_health" in key_lower or key_lower.startswith("heal_") or key_lower.endswith("_heal"):
        return "heal"
    if "mana" in key_lower and "cost" not in key_lower:
        return "mana"
    if "bonus_damage" in key_lower or "attack_damage" in key_lower or "damage_bonus" in key_lower:
        return "attack_damage"
    if key_lower == "damage" or key_lower.endswith("_damage") or key_lower.endswith("_dps"):
        if "bonus damage" in description_lower or "increasing their damage" in description_lower:
            return "attack_damage"
        return "damage"
    if "strength" in key_lower or re.search(r"(?:^|_)str(?:_|$)", key_lower):
        return "strength"
    if "agility" in key_lower or re.search(r"(?:^|_)agi(?:_|$)", key_lower):
        return "agility"
    if "intelligence" in key_lower or re.search(r"(?:^|_)int(?:_|$)", key_lower):
        return "intelligence"
    if "slow" in key_lower:
        return "move_speed"
    if "heal" in key_lower or "healing" in key_lower:
        return "heal"
    if "summon" in key_lower or "spawn" in key_lower:
        return "summon"
    return None


def _owner_stat_domain_from_key(key: str) -> str | None:
    key_lower = key.lower()
    if OWNER_STAT_EXCLUDE_RE.search(key_lower):
        return None
    if not OWNER_STAT_KEY_RE.search(key_lower):
        return None
    return _domain_from_key(key, "")


def _attribute_source_from_key(key: str) -> str | None:
    for source, pattern in ATTRIBUTE_SOURCE_PATTERNS:
        if pattern.search(key):
            return source
    return None


def _scaling_target_from_key(key: str) -> str | None:
    for target, pattern in SCALING_TARGET_PATTERNS:
        if pattern.search(key):
            return target
    return None


def _scaling_rule_from_value(key: str, description_lower: str) -> tuple[str, str, str, int] | None:
    key_lower = key.lower()
    source = _attribute_source_from_key(key_lower)
    target = _scaling_target_from_key(key_lower)
    if source is None or target is None:
        return None
    is_permanent = 1 if "permanent" in description_lower or "permanently" in description_lower else 0
    return ("stat_to_stat", source, target, is_permanent)


def _scaling_condition_text(description_lower: str, scaling_kind: str) -> str | None:
    del scaling_kind
    if "for each stack" in description_lower:
        return "per stack"
    if "for every" in description_lower:
        return "for every trigger"
    if "based on" in description_lower:
        return "based on source stat"
    if "equal to" in description_lower:
        return "equal to source stat"
    return None


def _infer_subjects(
    target_team: str | None,
    behavior: str | None,
    description: str,
    domain: str,
    entity_kind: str,
) -> list[str]:
    subjects: list[str] = []
    explicit_area = any(marker in description for marker in ("nearby allied", "nearby allies", "allied units within", "within it", "within the field", "within the area"))
    explicit_ally = any(marker in description for marker in ("ally", "allied", "friendly unit", "friendly hero", "friendly target"))
    explicit_enemy = any(marker in description for marker in ("enemy", "enemies", "target enemy"))
    passive_behavior = bool(behavior and "PASSIVE" in behavior)
    if "units he controls" in description or "controlled units" in description:
        subjects.append("controlled_unit")
    if "all allied" in description and not any(marker in description for marker in ("nearby", "within", "area", "field")):
        subjects.append("global_ally")
    if explicit_area:
        subjects.append("area")
    if explicit_ally:
        subjects.append("ally")
    if explicit_enemy:
        subjects.append("enemy")

    team = (target_team or "").upper()
    if "FRIENDLY" in team:
        if explicit_ally or explicit_area or not passive_behavior:
            subjects.append("ally")
        elif not subjects:
            subjects.append("self")
    elif "ENEMY" in team:
        subjects.append("enemy")
    elif "BOTH" in team:
        subjects.append("area")

    if entity_kind == "item" and not subjects:
        if behavior and "PASSIVE" in behavior:
            subjects.append("self")
        elif behavior and "NO_TARGET" in behavior:
            subjects.append("self")

    if not subjects:
        behavior_text = behavior or ""
        if "PASSIVE" in behavior_text or "NO_TARGET" in behavior_text or "TOGGLE" in behavior_text:
            if domain in HARMFUL_DOMAINS and "enemy" in description:
                subjects.append("enemy")
            else:
                subjects.append("self")
        elif domain in BENEFICIAL_DOMAINS:
            subjects.append("self")
        else:
            subjects.append("enemy")

    if "controlled_unit" in subjects and "self" not in subjects and domain in BENEFICIAL_DOMAINS:
        subjects.insert(0, "self")
    return _unique(subjects)


def _item_effect_subjects(
    item: ItemRecord,
    value_key: str,
    domain: str,
    description_lower: str,
) -> list[str]:
    key_lower = value_key.lower()
    if key_lower.startswith("enemy_"):
        return ["enemy"]
    if key_lower.startswith("ally_"):
        return ["ally"]
    if key_lower.startswith("aura_"):
        return ["area"]
    if key_lower.startswith("target_") and item.target_team and "FRIENDLY" in item.target_team.upper():
        return ["ally"]
    return _infer_subjects(
        target_team=item.target_team,
        behavior=item.behavior,
        description=description_lower,
        domain=domain,
        entity_kind="item",
    )


def _infer_direction(domain: str, subjects: Iterable[str], description: str, value_key: str | None) -> str:
    if domain == "damage":
        return "damage"
    if domain == "heal":
        return "heal"
    if domain == "summon":
        return "summon"
    if domain in {"teleport", "dispel", "spell_immunity", "invisibility"}:
        return "utility"
    if domain == "forced_movement":
        if "enemy" in subjects or any(marker in description for marker in ("pushes enemies", "pulls enemies", "knocks back enemies")):
            return "debuff"
        return "utility"
    if domain in {"stun", "root", "silence"}:
        return "debuff"
    if any(subject == "enemy" for subject in subjects):
        if domain in HARMFUL_DOMAINS or any(marker in description for marker in ("reduce", "reduces", "slows", "decrease", "debuff")):
            return "debuff"
        if domain == "damage":
            return "damage"
    if value_key and "slow" in value_key.lower():
        return "debuff"
    return "buff"


def _confidence_for_key(key: str, target_team: str | None, description: str) -> float:
    score = 0.8
    if target_team:
        score += 0.1
    if any(marker in description for marker in ("ally", "allied", "enemy", "enemies", "nearby")):
        score += 0.05
    if "tooltip" in key.lower():
        score -= 0.05
    return max(0.5, min(0.99, score))


def _condition_text(behavior: str | None, description: str) -> str | None:
    conditions: list[str] = []
    if behavior and "PASSIVE" in behavior:
        conditions.append("passive")
    if behavior and "AOE" in behavior:
        conditions.append("aoe")
    if "nearby" in description or "within" in description or "aura" in description:
        conditions.append("area")
    if "toggle" in description:
        conditions.append("toggle")
    if not conditions:
        return None
    return ",".join(_unique(conditions))


def _append_effect(
    records: list[AbilityEffectRecord] | list[ItemEffectRecord],
    seen: set[tuple[int, str, str, str, str | None, str | None, str | None, str]],
    record: AbilityEffectRecord | ItemEffectRecord,
) -> None:
    entity_id = record.ability_id if isinstance(record, AbilityEffectRecord) else record.item_id
    key = (
        entity_id,
        record.subject,
        record.effect_domain,
        record.direction,
        record.value_key,
        record.value_text,
        record.condition_text,
        record.derivation_rule,
    )
    if key in seen:
        return
    seen.add(key)
    records.append(record)


def _best_matching_value(values: Iterable[AbilitySpecialValueRecord] | Iterable[ItemSpecialValueRecord], domain: str) -> AbilitySpecialValueRecord | ItemSpecialValueRecord | None:
    for value in values:
        if _domain_from_key(value.key, "") == domain:
            return value
    return None


def _capability_from_effect_subject(subject: str, domain: str, direction: str) -> str | None:
    if subject in ALLY_CAPABILITY_SUBJECTS and domain == "attack_speed" and direction == "buff":
        return "ally_attack_speed_buff"
    if subject in ALLY_CAPABILITY_SUBJECTS and domain == "move_speed" and direction == "buff":
        return "ally_move_speed_buff"
    if subject in ALLY_CAPABILITY_SUBJECTS and domain == "max_health" and direction == "buff":
        return "ally_max_health_buff"
    if subject in ALLY_CAPABILITY_SUBJECTS and domain == "strength" and direction == "buff":
        return "ally_strength_buff"
    if subject in ALLY_CAPABILITY_SUBJECTS and domain in {"heal", "health_regen"} and direction in {"heal", "buff"}:
        return "ally_heal"
    if subject in ALLY_CAPABILITY_SUBJECTS and domain == "dispel":
        return "ally_dispel"
    if subject in ALLY_CAPABILITY_SUBJECTS and domain == "attack_damage" and direction == "buff":
        return "ally_damage_buff"
    if subject in ALLY_CAPABILITY_SUBJECTS and domain == "armor" and direction == "buff":
        return "ally_armor_buff"
    if subject in ALLY_CAPABILITY_SUBJECTS and domain in {"spell_immunity", "invisibility"}:
        return "ally_save"
    if domain == "summon":
        return "summons_units"
    if domain in {"teleport", "forced_movement"} and subject in {"self", "ally"}:
        return "mobility"
    if subject == "self" and domain == "max_health" and direction == "buff":
        return "max_health_buff"
    if subject == "self" and domain == "strength" and direction == "buff":
        return "strength_buff"
    if subject == "enemy" and domain in {"stun", "root"}:
        return "hard_disable"
    if subject == "enemy" and domain == "silence":
        return "silence"
    if subject == "enemy" and domain == "vision":
        return "vision_control"
    return None


def _item_capability_from_effect(effect: ItemEffectRecord) -> str | None:
    if effect.subject in ALLYISH_SUBJECTS and effect.effect_domain == "attack_speed" and effect.direction == "buff":
        return "ally_attack_speed_buff"
    if effect.subject in ALLY_CAPABILITY_SUBJECTS and effect.effect_domain == "max_health" and effect.direction == "buff":
        return "ally_max_health_buff"
    if effect.subject in ALLY_CAPABILITY_SUBJECTS and effect.effect_domain == "strength" and effect.direction == "buff":
        return "ally_strength_buff"
    if effect.subject in {"self", "ally", "area"} and effect.effect_domain in {"teleport", "forced_movement", "move_speed"}:
        return "mobility"
    if effect.subject == "self" and effect.effect_domain == "max_health" and effect.direction == "buff":
        return "max_health_buff"
    if effect.subject == "self" and effect.effect_domain == "strength" and effect.direction == "buff":
        return "strength_buff"
    if effect.subject in {"self", "ally"} and effect.effect_domain == "dispel":
        return "dispel"
    if effect.subject in {"self", "ally"} and effect.effect_domain in {"spell_immunity", "invisibility"}:
        return "save"
    if effect.subject == "self" and effect.effect_domain == "attack_speed" and effect.direction == "buff":
        return "attack_speed_buff"
    return None


def _relationship_type_from_effect(effect: AbilityEffectRecord) -> str | None:
    if effect.direction == "buff" and effect.subject in ALLYISH_SUBJECTS:
        return "buffs"
    if effect.direction == "buff" and effect.subject == "self":
        return "self_buffs"
    if effect.direction == "heal":
        return "heals"
    if effect.direction == "damage":
        return "damages"
    if effect.direction == "debuff":
        return "debuffs"
    if effect.direction == "utility" and effect.effect_domain == "dispel":
        return "dispels"
    if effect.direction == "summon":
        return "summons"
    return None


def _looks_like_aura(behavior: str | None, description: str) -> bool:
    if "aura" in description:
        return True
    if any(marker in description for marker in ("nearby allied", "nearby allies", "within it", "within the field", "within the area")):
        return True
    return bool(behavior and "PASSIVE" in behavior and any(marker in description for marker in ("nearby", "within", "passively increasing")))


def _find_radius_value(values: Iterable[AbilitySpecialValueRecord] | Iterable[ItemSpecialValueRecord]) -> str | None:
    for value in values:
        if "radius" in value.key.lower():
            return value.value_text
    for value in values:
        if "range" in value.key.lower():
            return value.value_text
    return None


def _extract_summoned_name(description: str) -> str | None:
    match = re.search(r"\b(?:summons?|spawns?|creates?)\s+(?:an?|the|its)?\s*([^.,\n]+)", description, re.IGNORECASE)
    if not match:
        return None
    phrase = match.group(1).strip()
    phrase = re.split(r"\b(?:that|which|to|for|who|around|within|after|and)\b", phrase, maxsplit=1, flags=re.IGNORECASE)[0]
    phrase = phrase.strip(" .")
    return phrase or None


def _first_value_by_patterns(
    values: Iterable[AbilitySpecialValueRecord],
    patterns: tuple[str, ...],
) -> str | None:
    for value in values:
        if any(pattern in value.key.lower() for pattern in patterns):
            return value.value_text
    return None


def _best_matching_value_by_patterns(
    values: Iterable[AbilitySpecialValueRecord],
    patterns: tuple[str, ...],
) -> AbilitySpecialValueRecord | None:
    for value in values:
        if any(pattern in value.key.lower() for pattern in patterns):
            return value
    return None


def _controllable_from_description(description_lower: str) -> int | None:
    if "can equip items" in description_lower or "controllable" in description_lower:
        return 1
    if "automatically seek out" in description_lower:
        return 0
    return None


def _unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered


def _aura_affects(subject: str) -> str:
    if subject == "controlled_unit":
        return "controlled_unit"
    if subject in ALLYISH_SUBJECTS:
        return "ally"
    return subject
