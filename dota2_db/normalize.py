from __future__ import annotations

from html import unescape
import json
import re

GENERIC_ABILITY_NAMES = {
    "",
    "attribute_bonus",
    "default_attack",
    "dota_empty_ability",
    "generic_dead",
    "generic_hidden",
    "special_bonus_attributes",
}

TALENT_PREFIX = "special_bonus_"
TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"[ \t]+")
NEWLINE_RE = re.compile(r"\n{3,}")


def as_int(value: object, default: int | None = None) -> int | None:
    if value in (None, ""):
        return default
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return default


def as_float(value: object, default: float | None = None) -> float | None:
    if value in (None, ""):
        return default
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return default


def bool_to_int(value: object, default: int = 0) -> int:
    if value is None:
        return default
    return 1 if str(value).strip().lower() in {"1", "true", "yes"} else 0


def normalize_flags(value: object) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    if not text:
        return None
    return re.sub(r"\s*\|\s*", "|", text)


def normalize_roles(value: object) -> str | None:
    if value in (None, ""):
        return None
    roles = [part.strip() for part in str(value).split(",") if part.strip()]
    return ",".join(roles) if roles else None


def map_primary_attribute(value: object) -> str | None:
    mapping = {
        "DOTA_ATTRIBUTE_STRENGTH": "strength",
        "DOTA_ATTRIBUTE_AGILITY": "agility",
        "DOTA_ATTRIBUTE_INTELLECT": "intelligence",
        "DOTA_ATTRIBUTE_INTELLIGENCE": "intelligence",
        "DOTA_ATTRIBUTE_ALL": "universal",
        "DOTA_ATTRIBUTE_UNIVERSAL": "universal",
    }
    if value in (None, ""):
        return None
    return mapping.get(str(value).strip(), str(value).strip().lower())


def map_attack_type(value: object) -> str | None:
    mapping = {
        "DOTA_UNIT_CAP_MELEE_ATTACK": "melee",
        "DOTA_UNIT_CAP_RANGED_ATTACK": "ranged",
    }
    if value in (None, ""):
        return None
    return mapping.get(str(value).strip(), None)


def clean_description(value: object) -> str | None:
    if value in (None, ""):
        return None
    text = str(value)
    text = re.sub(r"</h\d>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<h\d[^>]*>", "", text, flags=re.IGNORECASE)
    text = text.replace("<br><br>", "\n\n")
    text = text.replace("<br />", "\n")
    text = text.replace("<br/>", "\n")
    text = text.replace("<br>", "\n")
    text = text.replace("\\n", "\n")
    text = TAG_RE.sub("", text)
    text = unescape(text)
    text = WHITESPACE_RE.sub(" ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = NEWLINE_RE.sub("\n\n", text)
    text = text.strip()
    return text or None


def should_skip_talent_or_generic(ability_name: str) -> bool:
    return ability_name in GENERIC_ABILITY_NAMES or ability_name.startswith(TALENT_PREFIX)


def fallback_title_from_internal_name(internal_name: str) -> str:
    text = internal_name.removeprefix("npc_dota_hero_").removeprefix("item_")
    parts = [part for part in text.split("_") if part]
    return " ".join(part.capitalize() for part in parts) if parts else internal_name


def scalar_from_value_entry(value: object) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, dict):
        raw = value.get("value")
        if raw in (None, ""):
            return None
        return str(raw).strip() or None
    return str(value).strip() or None


def stable_json_dumps(value: object) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def infer_percentage(key: str, raw_value: object) -> int:
    key_lower = key.lower()
    if any(marker in key_lower for marker in ("percent", "percentage", "_pct", "pct_", "chance")):
        return 1
    if isinstance(raw_value, dict):
        display_type = str(raw_value.get("display_type", "")).lower()
        if "percentage" in display_type or display_type.endswith("percent"):
            return 1
    return 0


def has_special_bonus(raw_value: object, bonus_key: str) -> bool:
    return isinstance(raw_value, dict) and bonus_key in raw_value
