from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, UTC
from pathlib import Path
import os
import sqlite3
import tempfile
from typing import Iterable

from dota2_db.models import (
    AbilityRecord,
    AbilitySpecialValueRecord,
    DerivedRecords,
    HeroAbilityRecord,
    HeroRecord,
    ItemComponentRecord,
    ItemRecipeRecord,
    ItemRecord,
    ItemSpecialValueRecord,
)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def write_database(
    output_path: Path,
    heroes: list[HeroRecord],
    abilities: list[AbilityRecord],
    ability_special_values: list[AbilitySpecialValueRecord],
    hero_abilities: list[HeroAbilityRecord],
    items: list[ItemRecord],
    item_special_values: list[ItemSpecialValueRecord],
    item_components: list[ItemComponentRecord],
    item_recipes: list[ItemRecipeRecord],
    derived: DerivedRecords,
    metadata: dict[str, object],
) -> tuple[Path, dict[str, int]]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=f"{output_path.stem}.",
        suffix=".tmp.db",
        dir=output_path.parent,
        delete=False,
    ) as handle:
        temp_path = Path(handle.name)

    try:
        with sqlite3.connect(temp_path) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA journal_mode = DELETE")
            connection.execute("PRAGMA synchronous = NORMAL")
            connection.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

            _bulk_insert(connection, "heroes", heroes)
            _bulk_insert(connection, "abilities", abilities)
            _bulk_insert(connection, "items", items)
            _bulk_insert(connection, "ability_special_values", ability_special_values)
            _bulk_insert(connection, "hero_abilities", hero_abilities)
            _bulk_insert(connection, "item_special_values", item_special_values)
            _bulk_insert(connection, "item_components", item_components)
            _bulk_insert(connection, "item_recipes", item_recipes)
            _bulk_insert(connection, "ability_flags", derived.ability_flags)
            _bulk_insert(connection, "ability_level_values", derived.ability_level_values)
            _bulk_insert(connection, "item_level_values", derived.item_level_values)
            _bulk_insert(connection, "hero_roles", derived.hero_roles)
            _bulk_insert(connection, "ability_upgrades", derived.ability_upgrades)
            _bulk_insert(connection, "item_build_closure", derived.item_build_closure)
            _bulk_insert(connection, "item_owner_stats", derived.item_owner_stats)
            _bulk_insert(connection, "entity_aliases", derived.entity_aliases)
            _bulk_insert(connection, "hero_kits", derived.hero_kits)
            _bulk_insert(connection, "semantic_documents", derived.semantic_documents)
            _bulk_insert(connection, "ability_effects", derived.ability_effects)
            _bulk_insert(connection, "item_effects", derived.item_effects)
            _bulk_insert(connection, "hero_capabilities", derived.hero_capabilities)
            _bulk_insert(connection, "item_capabilities", derived.item_capabilities)
            _bulk_insert(connection, "hero_scaling_rules", derived.hero_scaling_rules)
            _bulk_insert(connection, "ability_relationships", derived.ability_relationships)
            _bulk_insert(connection, "auras", derived.auras)
            _bulk_insert(connection, "summons", derived.summons)

            metadata_row = {
                "id": 1,
                "extracted_at": metadata.get("extracted_at") or datetime.now(UTC).isoformat(),
                "dota_patch": metadata.get("dota_patch"),
                "vpk_path": metadata.get("vpk_path"),
                "hero_count": len(heroes),
                "ability_count": len(abilities),
                "item_count": len(items),
            }
            connection.execute(
                """
                INSERT INTO metadata (
                    id, extracted_at, dota_patch, vpk_path, hero_count, ability_count, item_count
                ) VALUES (
                    :id, :extracted_at, :dota_patch, :vpk_path, :hero_count, :ability_count, :item_count
                )
                """,
                metadata_row,
            )
            connection.commit()

        counts = {
            "heroes": len(heroes),
            "abilities": len(abilities),
            "ability_values": len(ability_special_values),
            "items": len(items),
            "item_values": len(item_special_values),
            "item_components": len(item_components),
            "item_recipes": len(item_recipes),
            "ability_flags": len(derived.ability_flags),
            "ability_level_values": len(derived.ability_level_values),
            "item_level_values": len(derived.item_level_values),
            "hero_roles": len(derived.hero_roles),
            "ability_upgrades": len(derived.ability_upgrades),
            "item_build_closure": len(derived.item_build_closure),
            "item_owner_stats": len(derived.item_owner_stats),
            "entity_aliases": len(derived.entity_aliases),
            "hero_kits": len(derived.hero_kits),
            "semantic_documents": len(derived.semantic_documents),
            "ability_effects": len(derived.ability_effects),
            "item_effects": len(derived.item_effects),
            "hero_capabilities": len(derived.hero_capabilities),
            "item_capabilities": len(derived.item_capabilities),
            "hero_scaling_rules": len(derived.hero_scaling_rules),
            "ability_relationships": len(derived.ability_relationships),
            "auras": len(derived.auras),
            "summons": len(derived.summons),
        }
        os.replace(temp_path, output_path)
        return output_path, counts
    except Exception:
        if temp_path.exists():
            temp_path.unlink()
        raise


def _bulk_insert(connection: sqlite3.Connection, table: str, rows: Iterable[object]) -> None:
    row_dicts = [asdict(row) for row in rows]
    if not row_dicts:
        return
    columns = list(row_dicts[0].keys())
    placeholders = ", ".join(f":{column}" for column in columns)
    column_sql = ", ".join(f'"{column}"' for column in columns)
    connection.executemany(
        f"INSERT INTO {table} ({column_sql}) VALUES ({placeholders})",
        row_dicts,
    )
