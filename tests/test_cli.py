from __future__ import annotations

import unittest

from dota2_db.cli import _coerce_command, _format_patch_version, _patch_sort_key, _split_patch_token, build_parser


class CLITests(unittest.TestCase):
    def test_patch_token_parsing_handles_suffix_styles(self) -> None:
        self.assertEqual(_split_patch_token("7_06d"), ("7", "06", "d"))
        self.assertEqual(_split_patch_token("7_41_z"), ("7", "41", "z"))
        self.assertEqual(_format_patch_version("7_06d"), "7.06d")
        self.assertEqual(_format_patch_version("7_41_z"), "7.41z")

    def test_patch_sort_key_prefers_newer_minor_and_suffix(self) -> None:
        versions = ["7_41_w", "7_41_z", "7_40e", "7_41"]
        self.assertEqual(max(versions, key=_patch_sort_key), "7_41_z")

    def test_parser_supports_semantic_subcommands(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "semantic-index",
                "--sqlite",
                "./dota2.db",
                "--pg-dsn",
                "postgresql://localhost/dota",
                "--embedding-model",
                "/models/bge-small",
                "--entity-type",
                "hero",
            ]
        )
        self.assertEqual(args.command, "semantic-index")
        self.assertEqual(args.sqlite, "./dota2.db")
        self.assertEqual(args.entity_type, ["hero"])

        search_args = parser.parse_args(
            [
                "semantic-search",
                "--pg-dsn",
                "postgresql://localhost/dota",
                "--embedding-model",
                "/models/bge-small",
                "--query",
                "blink mobility heroes",
                "--limit",
                "3",
            ]
        )
        self.assertEqual(search_args.command, "semantic-search")
        self.assertEqual(search_args.limit, 3)

    def test_coerce_command_preserves_legacy_extract_usage(self) -> None:
        self.assertEqual(_coerce_command([]), ["extract"])
        self.assertEqual(_coerce_command(["--output", "foo.db"]), ["extract", "--output", "foo.db"])
        self.assertEqual(_coerce_command(["semantic-search", "--query", "blink"]), ["semantic-search", "--query", "blink"])


if __name__ == "__main__":
    unittest.main()
