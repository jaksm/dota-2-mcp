from __future__ import annotations

from pathlib import Path
import unittest

from dota2_db.cli import extract_ability_ids
from dota2_db.derive import derive_all
from dota2_db.extractors.abilities import extract_abilities
from dota2_db.extractors.heroes import extract_heroes
from dota2_db.extractors.items import extract_items
from dota2_db.kv_parser import load_kv
from dota2_db.localization import build_localization_map


FIXTURES = Path(__file__).with_name("fixtures")


def load_fixture(name: str) -> dict[str, object]:
    return load_kv((FIXTURES / name).read_text(encoding="utf-8"), name)


class ExtractorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ability_ids = extract_ability_ids(load_fixture("npc_ability_ids.txt"))
        self.localization = build_localization_map(
            load_fixture("dota_english.txt"),
            load_fixture("abilities_english.txt"),
            load_fixture("items_english.txt"),
        )

    def test_extracts_heroes_and_filters_unreleased(self) -> None:
        heroes, hero_abilities, referenced, slots, warnings = extract_heroes(
            load_fixture("npc_heroes.txt"),
            self.ability_ids,
            self.localization,
        )
        self.assertEqual(len(heroes), 1)
        self.assertEqual(heroes[0].name, "Anti-Mage")
        self.assertEqual(len(hero_abilities), 5)
        self.assertEqual(referenced, {
            "antimage_mana_break",
            "antimage_blink",
            "antimage_counterspell",
            "antimage_persectur",
            "antimage_mana_void",
        })
        self.assertEqual(slots["antimage_persectur"], {5})
        self.assertEqual(warnings, [])

    def test_extracts_abilities_and_flags(self) -> None:
        heroes, hero_abilities, referenced, slots, _ = extract_heroes(
            load_fixture("npc_heroes.txt"),
            self.ability_ids,
            self.localization,
        )
        del heroes, hero_abilities
        abilities, special_values, warnings = extract_abilities(
            [("base", load_fixture("npc_base_abilities.txt")), ("antimage", load_fixture("npc_dota_hero_antimage.txt"))],
            referenced,
            self.ability_ids,
            self.localization,
            slots,
        )
        by_name = {ability.internal_name: ability for ability in abilities}
        self.assertEqual(by_name["antimage_persectur"].is_innate, 1)
        self.assertEqual(by_name["antimage_mana_void"].is_ultimate, 1)
        self.assertEqual(by_name["antimage_mana_break"].has_scepter, 1)
        self.assertEqual(by_name["antimage_counterspell"].has_shard, 1)
        self.assertEqual(by_name["antimage_blink"].cooldown, "10.5 9 7.5 6")
        self.assertTrue(any(row.key == "mana_per_hit_pct" and row.is_percentage == 1 for row in special_values))
        self.assertEqual(warnings, [])

    def test_extracts_items_and_components(self) -> None:
        items, item_values, item_components, item_recipes, warnings = extract_items(
            load_fixture("items.txt"),
            load_fixture("neutral_items.txt"),
            self.ability_ids,
            self.localization,
        )
        by_name = {item.internal_name: item for item in items}
        self.assertIn("item_force_boots", by_name)
        self.assertEqual(by_name["item_force_boots"].is_neutral, 1)
        self.assertNotIn("item_recipe_trident", by_name)
        self.assertEqual(by_name["item_trident"].id, 275)
        self.assertTrue(any(recipe.internal_name == "item_recipe_trident" for recipe in item_recipes))
        power_treads_components = [row for row in item_components if row.item_id == by_name["item_power_treads"].id]
        self.assertEqual(len(power_treads_components), 9)
        self.assertTrue(any(row.recipe_key == "01" for row in power_treads_components))
        self.assertTrue(any(row.key == "blink_range" for row in item_values))
        self.assertTrue(any("duplicate item ID 275" in warning for warning in warnings))

    def test_derives_secondary_tables(self) -> None:
        heroes, hero_abilities, referenced, slots, _ = extract_heroes(
            load_fixture("npc_heroes.txt"),
            self.ability_ids,
            self.localization,
        )
        abilities, ability_values, _ = extract_abilities(
            [("base", load_fixture("npc_base_abilities.txt")), ("antimage", load_fixture("npc_dota_hero_antimage.txt"))],
            referenced,
            self.ability_ids,
            self.localization,
            slots,
        )
        items, item_values, item_components, _, _ = extract_items(
            load_fixture("items.txt"),
            load_fixture("neutral_items.txt"),
            self.ability_ids,
            self.localization,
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

        self.assertTrue(any(row.flag_value == "DOTA_ABILITY_BEHAVIOR_POINT" for row in derived.ability_flags))
        self.assertTrue(
            any(
                row.ability_id == self.ability_ids["antimage_blink"]
                and row.value_key == "cooldown"
                and row.level == 4
                and row.value_text == "6"
                for row in derived.ability_level_values
            )
        )
        self.assertTrue(any(row.role == "Carry" for row in derived.hero_roles))
        self.assertTrue(
            any(
                row.ability_id == self.ability_ids["antimage_mana_break"]
                and row.upgrade_source == "scepter"
                and row.affected_key == "mana_per_hit_pct"
                and row.delta_text == "+1.5"
                for row in derived.ability_upgrades
            )
        )
        self.assertTrue(
            any(
                row.entity_type == "hero"
                and row.entity_id == 1
                and row.alias == "Anti Mage"
                for row in derived.entity_aliases
            )
        )
        self.assertTrue(any(row.hero_id == 1 and "Blink" in row.summary_text for row in derived.hero_kits))
        self.assertTrue(
            any(
                row.ability_id == self.ability_ids["antimage_persectur"]
                and row.subject == "enemy"
                and row.effect_domain == "move_speed"
                and row.direction == "debuff"
                for row in derived.ability_effects
            )
        )
        self.assertTrue(any(row.hero_id == 1 and row.capability == "mobility" for row in derived.hero_capabilities))
        self.assertTrue(
            any(
                row.item_id == self.ability_ids["item_force_boots"] and row.capability == "mobility"
                for row in derived.item_capabilities
            )
        )
        self.assertTrue(
            any(
                row.ability_id == self.ability_ids["antimage_persectur"] and row.relation_type == "debuffs"
                for row in derived.ability_relationships
            )
        )
        self.assertEqual(len(derived.semantic_documents), len(heroes) + len(abilities) + len(items))
        self.assertTrue(
            any(
                row.entity_type == "hero"
                and row.entity_id == 1
                and "Abilities:" in row.content_text
                and "Blink" in row.content_text
                for row in derived.semantic_documents
            )
        )
        self.assertTrue(
            any(
                row.entity_type == "ability"
                and row.entity_id == self.ability_ids["antimage_blink"]
                and "Hero owners: Anti-Mage" in row.content_text
                for row in derived.semantic_documents
            )
        )
        self.assertTrue(
            any(
                row.entity_type == "item"
                and row.entity_id == self.ability_ids["item_force_boots"]
                and "Capabilities: mobility" in row.content_text
                for row in derived.semantic_documents
            )
        )


if __name__ == "__main__":
    unittest.main()
