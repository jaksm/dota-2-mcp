from __future__ import annotations

from pathlib import Path
import unittest

from dota2_db.kv_parser import load_kv


FIXTURES = Path(__file__).with_name("fixtures")


class KVParserTests(unittest.TestCase):
    def test_parses_split_key_value_lines(self) -> None:
        text = (FIXTURES / "npc_base_abilities.txt").read_text(encoding="utf-8")
        parsed = load_kv(text, "npc_base_abilities.txt")
        self.assertEqual(parsed["DOTAAbilities"]["default_attack"], "")

    def test_preserves_duplicate_keys_as_list(self) -> None:
        text = """
        "Root"
        {
            "dup" { "value" "1" }
            "dup" { "value" "2" }
        }
        """
        parsed = load_kv(text, "inline")
        self.assertIsInstance(parsed["Root"]["dup"], list)
        self.assertEqual(parsed["Root"]["dup"][-1]["value"], "2")


if __name__ == "__main__":
    unittest.main()
