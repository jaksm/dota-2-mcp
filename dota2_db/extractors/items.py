from __future__ import annotations

from typing import Mapping

from dota2_db.localization import collect_item_loc, get_item_description, get_item_name
from dota2_db.models import ItemComponentRecord, ItemRecipeRecord, ItemRecord, ItemSpecialValueRecord
from dota2_db.normalize import (
    as_int,
    bool_to_int,
    normalize_flags,
    scalar_from_value_entry,
    stable_json_dumps,
)


def extract_items(
    raw_items: Mapping[str, object],
    raw_neutral_items: Mapping[str, object],
    ability_ids: Mapping[str, int],
    loc: Mapping[str, str],
) -> tuple[list[ItemRecord], list[ItemSpecialValueRecord], list[ItemComponentRecord], list[ItemRecipeRecord], list[str]]:
    item_root = _unwrap_single_root(raw_items)
    neutral_tiers = build_neutral_tier_lookup(raw_neutral_items)
    items_by_id: dict[int, ItemRecord] = {}
    item_special_values: list[ItemSpecialValueRecord] = []
    item_components: list[ItemComponentRecord] = []
    item_recipes: list[ItemRecipeRecord] = []
    warnings: list[str] = []
    recipe_entries: list[tuple[str, Mapping[str, object]]] = []

    for internal_name, raw in item_root.items():
        if not internal_name.startswith("item_") or not isinstance(raw, Mapping):
            continue
        is_recipe = bool_to_int(raw.get("ItemRecipe"))
        is_neutral = 1 if (
            internal_name in neutral_tiers
            or bool_to_int(raw.get("ItemIsNeutralActiveDrop"))
            or bool_to_int(raw.get("ItemIsNeutralDrop"))
        ) else 0
        is_obsolete = bool_to_int(raw.get("IsObsolete"))
        cost = as_int(raw.get("ItemCost"), 0) or 0
        is_purchasable = 1 if raw.get("ItemPurchasable") is None else bool_to_int(raw.get("ItemPurchasable"))

        if is_obsolete:
            continue
        if not _should_include_item(is_recipe, is_neutral, cost, is_purchasable):
            continue

        item_id = ability_ids.get(internal_name)
        if item_id is None:
            warnings.append(f"Missing item ID mapping: {internal_name}")
            continue

        values_block = _extract_values_block(raw)
        candidate = ItemRecord(
            id=item_id,
            internal_name=internal_name,
            name=get_item_name(internal_name, loc),
            description=get_item_description(internal_name, loc),
            cost=cost,
            is_purchasable=is_purchasable,
            is_recipe=is_recipe,
            is_neutral=is_neutral,
            quality=_nullable_str(raw.get("ItemQuality")),
            tier=neutral_tiers.get(internal_name),
            behavior=normalize_flags(raw.get("AbilityBehavior")),
            target_team=normalize_flags(raw.get("AbilityUnitTargetTeam")),
            damage_type=normalize_flags(raw.get("AbilityUnitDamageType") or raw.get("AbilityDamageType")),
            cooldown=_resolve_scalar_field(raw, values_block, "AbilityCooldown"),
            mana_cost=_resolve_scalar_field(raw, values_block, "AbilityManaCost"),
            cast_range=_resolve_scalar_field(raw, values_block, "AbilityCastRange"),
            raw_kv_json=stable_json_dumps(raw),
            raw_loc_json=stable_json_dumps(collect_item_loc(internal_name, loc)),
        )

        existing = items_by_id.get(item_id)
        keep_candidate = True
        if existing is not None:
            if existing.is_recipe and not candidate.is_recipe:
                warnings.append(
                    f"Replacing duplicate item ID {item_id} recipe row {existing.internal_name} with {candidate.internal_name}"
                )
                item_special_values = [row for row in item_special_values if row.item_id != item_id]
                items_by_id[item_id] = candidate
            else:
                warnings.append(
                    f"Skipping duplicate item ID {item_id}: {candidate.internal_name} (kept {existing.internal_name})"
                )
                keep_candidate = False
        else:
            items_by_id[item_id] = candidate

        if keep_candidate:
            for key, raw_value in values_block.items():
                value_text = scalar_from_value_entry(raw_value)
                if value_text is None:
                    continue
                item_special_values.append(
                    ItemSpecialValueRecord(item_id=item_id, key=key, value_text=value_text)
                )

        if is_recipe:
            recipe_entries.append((internal_name, raw))
            item_recipes.append(
                ItemRecipeRecord(
                    valve_id=item_id,
                    internal_name=internal_name,
                    name=get_item_name(internal_name, loc),
                    description=get_item_description(internal_name, loc),
                    result_internal_name=_nullable_str(raw.get("ItemResult")),
                    raw_kv_json=stable_json_dumps(raw),
                    raw_loc_json=stable_json_dumps(collect_item_loc(internal_name, loc)),
                )
            )

    items = list(items_by_id.values())
    item_lookup = {item.internal_name: item.id for item in items}
    for recipe_name, raw in recipe_entries:
        result_name = _nullable_str(raw.get("ItemResult"))
        if not result_name or result_name not in item_lookup:
            continue
        item_id = item_lookup[result_name]
        for recipe_key, branch in _iter_recipe_branches(raw.get("ItemRequirements")):
            for sort_order, component_name in enumerate(_parse_components(branch), start=1):
                lookup_name = component_name.rstrip("*")
                component_id = item_lookup.get(lookup_name)
                if component_id is None:
                    warnings.append(
                        f"Missing component mapping: {recipe_name} -> {component_name} (resolved as {lookup_name})"
                    )
                    continue
                item_components.append(
                    ItemComponentRecord(
                        item_id=item_id,
                        component_id=component_id,
                        sort_order=sort_order,
                        recipe_key=recipe_key,
                    )
                )

    items.sort(key=lambda item: item.id)
    item_special_values.sort(key=lambda row: (row.item_id, row.key, row.value_text))
    item_components.sort(key=lambda row: (row.item_id, row.recipe_key or "", row.sort_order, row.component_id))
    item_recipes.sort(key=lambda row: row.internal_name)
    return items, item_special_values, item_components, item_recipes, warnings


def build_neutral_tier_lookup(raw_neutral_items: Mapping[str, object]) -> dict[str, int]:
    root = _unwrap_single_root(raw_neutral_items)
    neutral_tiers_root = root.get("neutral_tiers")
    if not isinstance(neutral_tiers_root, Mapping):
        return {}

    tiers: dict[str, int] = {}
    for tier_key, tier_value in neutral_tiers_root.items():
        if not isinstance(tier_value, Mapping):
            continue
        tier = as_int(tier_key)
        if tier is None:
            continue
        items = tier_value.get("items")
        if isinstance(items, Mapping):
            for item_name in items:
                tiers.setdefault(item_name, tier)
        enhancements = tier_value.get("enhancements")
        if isinstance(enhancements, Mapping):
            for branch in enhancements.values():
                if not isinstance(branch, Mapping):
                    continue
                for item_name in branch:
                    tiers.setdefault(item_name, tier)
    return tiers


def _should_include_item(is_recipe: int, is_neutral: int, cost: int, is_purchasable: int) -> bool:
    if is_recipe or is_neutral:
        return True
    if cost > 0:
        return True
    return bool(is_purchasable)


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


def _iter_recipe_branches(value: object) -> list[tuple[str | None, str]]:
    if isinstance(value, str):
        return [(None, value)] if value.strip() else []
    if isinstance(value, Mapping):
        branches: list[tuple[str | None, str]] = []
        for key in sorted(value):
            branch = value[key]
            if isinstance(branch, str) and branch.strip():
                branches.append((key, branch))
        return branches
    return []


def _parse_components(branch: str) -> list[str]:
    return [component.strip() for component in branch.split(";") if component.strip()]


def _nullable_str(value: object) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    return text or None


def _unwrap_single_root(raw: Mapping[str, object]) -> Mapping[str, object]:
    if len(raw) == 1:
        only_value = next(iter(raw.values()))
        if isinstance(only_value, Mapping):
            return only_value
    return raw
