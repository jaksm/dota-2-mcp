from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
import sqlite3
import tempfile
import unittest

from dota2_db.cli import extract_ability_ids, validate_database
from dota2_db.derive import derive_all
from dota2_db.extractors.abilities import extract_abilities
from dota2_db.extractors.heroes import extract_heroes
from dota2_db.extractors.items import extract_items
from dota2_db.kv_parser import load_kv
from dota2_db.localization import build_localization_map
from dota2_db.sqlite_writer import write_database


FIXTURES = Path(__file__).with_name("fixtures")


def load_fixture(name: str) -> dict[str, object]:
    return load_kv((FIXTURES / name).read_text(encoding="utf-8"), name)


class SQLiteWriterTests(unittest.TestCase):
    def test_writes_database_with_queryable_rows(self) -> None:
        ability_ids = extract_ability_ids(load_fixture("npc_ability_ids.txt"))
        localization = build_localization_map(
            load_fixture("dota_english.txt"),
            load_fixture("abilities_english.txt"),
            load_fixture("items_english.txt"),
        )
        heroes, hero_abilities, referenced, slots, _ = extract_heroes(
            load_fixture("npc_heroes.txt"),
            ability_ids,
            localization,
        )
        abilities, ability_values, _ = extract_abilities(
            [("base", load_fixture("npc_base_abilities.txt")), ("antimage", load_fixture("npc_dota_hero_antimage.txt"))],
            referenced,
            ability_ids,
            localization,
            slots,
        )
        items, item_values, item_components, item_recipes, _ = extract_items(
            load_fixture("items.txt"),
            load_fixture("neutral_items.txt"),
            ability_ids,
            localization,
        )
        derived = derive_all(
            heroes=heroes,
            abilities=abilities,
            ability_special_values=ability_values,
            hero_abilities=hero_abilities,
            items=items,
            item_special_values=item_values,
            item_components=item_components,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir, "test.db")
            write_database(
                output_path=db_path,
                heroes=heroes,
                abilities=abilities,
                ability_special_values=ability_values,
                hero_abilities=hero_abilities,
                items=items,
                item_special_values=item_values,
                item_components=item_components,
                item_recipes=item_recipes,
                derived=derived,
                metadata={
                    "extracted_at": datetime.now(UTC).isoformat(),
                    "dota_patch": "test",
                    "vpk_path": "/tmp/fake.vpk",
                },
            )
            validate_database(db_path)

            with sqlite3.connect(db_path) as connection:
                rows = connection.execute(
                    """
                    SELECT h.name, a.name, a.is_innate, a.is_ultimate
                    FROM heroes h
                    JOIN hero_abilities ha ON ha.hero_id = h.id
                    JOIN abilities a ON a.id = ha.ability_id
                    WHERE h.internal_name = 'npc_dota_hero_antimage'
                    ORDER BY ha.slot
                    """
                ).fetchall()
                self.assertEqual(len(rows), 5)
                self.assertEqual(rows[3][1], "Persecutor")
                self.assertEqual(rows[3][2], 1)

                component_rows = connection.execute(
                    """
                    SELECT ic.recipe_key, COUNT(*)
                    FROM item_components ic
                    JOIN items i ON i.id = ic.item_id
                    WHERE i.internal_name = 'item_power_treads'
                    GROUP BY ic.recipe_key
                    ORDER BY ic.recipe_key
                    """
                ).fetchall()
                self.assertEqual(component_rows, [("01", 3), ("04", 3), ("06", 3)])

                hero_capabilities = connection.execute(
                    """
                    SELECT capability
                    FROM hero_capabilities
                    WHERE hero_id = 1
                    ORDER BY capability
                    """
                ).fetchall()
                self.assertIn(("mobility",), hero_capabilities)

                build_closure = connection.execute(
                    """
                    SELECT COUNT(*)
                    FROM item_build_closure ibc
                    JOIN items i ON i.id = ibc.item_id
                    WHERE i.internal_name = 'item_power_treads'
                      AND ibc.depth = 1
                    """
                ).fetchone()[0]
                self.assertEqual(build_closure, 9)

                semantic_doc_count = connection.execute(
                    "SELECT COUNT(*) FROM semantic_documents"
                ).fetchone()[0]
                self.assertEqual(semantic_doc_count, len(heroes) + len(abilities) + len(items))

                hero_doc = connection.execute(
                    """
                    SELECT title, summary_text, content_text
                    FROM semantic_documents
                    WHERE entity_type = 'hero' AND entity_id = 1
                    """
                ).fetchone()
                self.assertEqual(hero_doc[0], "Anti-Mage")
                self.assertIn("Blink", hero_doc[1])
                self.assertIn("Abilities:", hero_doc[2])


if __name__ == "__main__":
    unittest.main()
