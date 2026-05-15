from __future__ import annotations

from typing import Mapping

from dota2_db.normalize import clean_description, fallback_title_from_internal_name


def build_localization_map(*raw_localizations: Mapping[str, object]) -> dict[str, str]:
    merged: dict[str, str] = {}
    for raw in raw_localizations:
        merged.update(extract_tokens(raw))
    return merged


def extract_tokens(raw_localization: Mapping[str, object]) -> dict[str, str]:
    root = _unwrap_single_root(raw_localization)
    tokens = root.get("Tokens")
    if not isinstance(tokens, Mapping):
        return {}
    return {str(key): str(value) for key, value in tokens.items() if isinstance(value, str)}


def get_hero_name(hero_internal_name: str, hero_data: Mapping[str, object], loc: Mapping[str, str]) -> str:
    for key in (
        hero_internal_name,
        f"#{hero_internal_name}",
        f"{hero_internal_name}__en",
        f"#{hero_internal_name}__en",
    ):
        if key in loc:
            return loc[key]
    workshop_name = hero_data.get("workshop_guide_name")
    if isinstance(workshop_name, str) and workshop_name.strip():
        return workshop_name.strip()
    return fallback_title_from_internal_name(hero_internal_name)


def get_ability_name(internal_name: str, loc: Mapping[str, str]) -> str:
    for key in (
        f"DOTA_Tooltip_ability_{internal_name}",
        f"DOTA_Tooltip_Ability_{internal_name}",
    ):
        if key in loc:
            return loc[key]
    return fallback_title_from_internal_name(internal_name)


def get_ability_description(internal_name: str, loc: Mapping[str, str]) -> str | None:
    for key in (
        f"DOTA_Tooltip_ability_{internal_name}_Description",
        f"DOTA_Tooltip_ability_{internal_name}_description",
        f"DOTA_Tooltip_Ability_{internal_name}_Description",
        f"DOTA_Tooltip_Ability_{internal_name}_description",
    ):
        if key in loc:
            return clean_description(loc[key])
    return None


def get_item_name(internal_name: str, loc: Mapping[str, str]) -> str:
    return get_ability_name(internal_name, loc)


def get_item_description(internal_name: str, loc: Mapping[str, str]) -> str | None:
    description = get_ability_description(internal_name, loc)
    if description:
        return description
    for key in (
        f"{internal_name}_npedesc",
        f"DOTA_NPEDesc_{internal_name}",
        f"DOTA_NPEDesc_{internal_name.removeprefix('item_')}",
    ):
        if key in loc:
            return clean_description(loc[key])
    return None


def collect_hero_loc(internal_name: str, loc: Mapping[str, str]) -> dict[str, str]:
    return {key: value for key, value in loc.items() if key.startswith(internal_name)}


def collect_ability_loc(internal_name: str, loc: Mapping[str, str]) -> dict[str, str]:
    prefixes = (
        f"DOTA_Tooltip_ability_{internal_name}",
        f"DOTA_Tooltip_Ability_{internal_name}",
        f"DOTA_SearchAlias_Ability_{internal_name}",
        f"DOTA_SearchAlias_ability_{internal_name}",
    )
    return {key: value for key, value in loc.items() if key.startswith(prefixes)}


def collect_item_loc(internal_name: str, loc: Mapping[str, str]) -> dict[str, str]:
    prefixes = (
        f"DOTA_Tooltip_ability_{internal_name}",
        f"DOTA_Tooltip_Ability_{internal_name}",
        f"DOTA_SearchAlias_Ability_{internal_name}",
        f"DOTA_SearchAlias_ability_{internal_name}",
        f"{internal_name}_npedesc",
        f"DOTA_NPEDesc_{internal_name}",
        f"DOTA_NPEDesc_{internal_name.removeprefix('item_')}",
    )
    payload: dict[str, str] = {}
    for key, value in loc.items():
        if key.startswith(prefixes):
            payload[key] = value
    return payload


def _unwrap_single_root(raw: Mapping[str, object]) -> Mapping[str, object]:
    if len(raw) == 1:
        only_value = next(iter(raw.values()))
        if isinstance(only_value, Mapping):
            return only_value
    return raw
