from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path
import re
import sqlite3
import sys
import time

from dota2_db.derive import derive_all
from dota2_db.extractors.abilities import extract_abilities
from dota2_db.extractors.heroes import extract_heroes
from dota2_db.extractors.items import extract_items
from dota2_db.kv_parser import KVParseError, load_kv
from dota2_db.localization import build_localization_map
from dota2_db.semantic import index_sqlite_semantic_documents, search_pgvector_semantic_documents
from dota2_db.sqlite_writer import write_database

SEMANTIC_ENTITY_CHOICES = ("hero", "ability", "item")
CLI_COMMANDS = {"extract", "semantic-index", "semantic-search"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract Dota 2 game data into SQLite and build an optional semantic search layer."
    )
    subparsers = parser.add_subparsers(dest="command")

    extract_parser = subparsers.add_parser("extract", help="Build the canonical SQLite database from the local VPK.")
    extract_parser.add_argument("--vpk", help="Path to pak01_dir.vpk")
    extract_parser.add_argument("--output", help="Output SQLite file path", default="./dota2.db")
    extract_parser.add_argument("--verbose", action="store_true", help="Print progress while extracting")

    semantic_index = subparsers.add_parser(
        "semantic-index",
        help="Read semantic documents from the SQLite database and index them into Postgres pgvector.",
    )
    semantic_index.add_argument("--sqlite", default="./dota2.db", help="Path to the source SQLite database")
    semantic_index.add_argument("--pg-dsn", required=True, help="Postgres DSN for the pgvector index")
    semantic_index.add_argument(
        "--embedding-model",
        required=True,
        help="Local sentence-transformers model path or model identifier",
    )
    semantic_index.add_argument(
        "--entity-type",
        action="append",
        choices=SEMANTIC_ENTITY_CHOICES,
        help="Limit indexing to one or more entity types",
    )
    semantic_index.add_argument("--batch-size", type=int, default=64, help="Embedding batch size")
    semantic_index.add_argument("--device", help="Embedding device override, for example cpu, mps, or cuda")
    semantic_index.add_argument("--recreate", action="store_true", help="Drop and rebuild the pgvector index")

    semantic_search = subparsers.add_parser(
        "semantic-search",
        help="Query the pgvector semantic index with a locally embedded natural-language query.",
    )
    semantic_search.add_argument("--pg-dsn", required=True, help="Postgres DSN for the pgvector index")
    semantic_search.add_argument(
        "--embedding-model",
        required=True,
        help="Local sentence-transformers model path or model identifier",
    )
    semantic_search.add_argument("--query", required=True, help="Natural-language search query")
    semantic_search.add_argument("--entity-type", choices=SEMANTIC_ENTITY_CHOICES, help="Filter results to one entity type")
    semantic_search.add_argument("--limit", type=int, default=5, help="Maximum results to return")
    semantic_search.add_argument("--batch-size", type=int, default=64, help="Embedding batch size")
    semantic_search.add_argument("--device", help="Embedding device override, for example cpu, mps, or cuda")

    return parser


def main(argv: list[str] | None = None) -> int:
    raw_args = _coerce_command(argv)
    parser = build_parser()
    args = parser.parse_args(raw_args)

    try:
        if args.command == "semantic-index":
            return run_semantic_index(args)
        if args.command == "semantic-search":
            return run_semantic_search(args)
        return run_extract(args)
    except (FileNotFoundError, KVParseError, RuntimeError, sqlite3.DatabaseError, ValueError) as error:
        print(f"Error: {error}")
        return 1


def run_extract(args: argparse.Namespace) -> int:
    from dota2_db.vpk_reader import (
        CORE_INNER_PATHS,
        detect_vpk_path,
        hero_ability_file_path,
        open_archive,
        read_core_files,
        read_text,
        safe_output_path,
    )

    started = time.perf_counter()
    vpk_path = detect_vpk_path(args.vpk)
    output_path = safe_output_path(args.output)
    archive = open_archive(vpk_path)
    patch_version = detect_patch_version(archive)
    core_files = {
        name: load_kv(text, CORE_INNER_PATHS[name])
        for name, text in read_core_files(archive).items()
    }

    if args.verbose:
        print("Loaded core VPK files")

    ability_ids = extract_ability_ids(core_files["ability_ids"])
    localization = build_localization_map(
        core_files["loc_dota"],
        core_files["loc_abilities"],
        core_files["loc_items"],
    )
    heroes, hero_abilities, referenced_names, ability_slots_by_name, hero_warnings = extract_heroes(
        core_files["heroes"],
        ability_ids,
        localization,
    )
    if args.verbose:
        print(f"Extracted {len(heroes)} heroes and {len(referenced_names)} referenced abilities")

    ability_sources = [("base", core_files["base_abilities"])]
    for hero in heroes:
        inner_path = hero_ability_file_path(hero.internal_name)
        try:
            hero_raw = load_kv(read_text(archive, inner_path), inner_path)
        except FileNotFoundError:
            continue
        ability_sources.append((inner_path, hero_raw))

    abilities, ability_values, ability_warnings = extract_abilities(
        ability_sources,
        referenced_names,
        ability_ids,
        localization,
        ability_slots_by_name,
    )
    extracted_ability_ids = {ability.id for ability in abilities}
    hero_abilities = [row for row in hero_abilities if row.ability_id in extracted_ability_ids]
    items, item_values, item_components, item_recipes, item_warnings = extract_items(
        core_files["items"],
        core_files["neutral_items"],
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

    warnings = hero_warnings + ability_warnings + item_warnings
    if args.verbose and warnings:
        for warning in warnings:
            print(f"warning: {warning}")

    written_path, counts = write_database(
        output_path=output_path,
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
            "dota_patch": patch_version,
            "vpk_path": str(vpk_path),
        },
    )
    validate_database(written_path)

    elapsed = time.perf_counter() - started
    print_summary(vpk_path, patch_version, written_path, counts, elapsed)
    return 0


def run_semantic_index(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    sqlite_path = Path(args.sqlite).expanduser().resolve()
    if not sqlite_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {sqlite_path}")
    stats = index_sqlite_semantic_documents(
        sqlite_path=sqlite_path,
        pg_dsn=args.pg_dsn,
        embedding_model=args.embedding_model,
        batch_size=args.batch_size,
        device=args.device,
        entity_types=args.entity_type,
        recreate=args.recreate,
    )
    elapsed = time.perf_counter() - started
    print("Dota 2 Semantic Index")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"SQLite   : {sqlite_path}")
    print(f"Model    : {stats['embedding_model']}")
    print(f"Entities : {', '.join(stats['entity_types'])}")
    print(f"Docs     : {stats['documents_indexed']}")
    print(f"Vector d : {stats['embedding_dimensions']}")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"Done in {elapsed:.1f}s")
    return 0


def run_semantic_search(args: argparse.Namespace) -> int:
    started = time.perf_counter()
    results = search_pgvector_semantic_documents(
        pg_dsn=args.pg_dsn,
        embedding_model=args.embedding_model,
        query_text=args.query,
        limit=args.limit,
        entity_type=args.entity_type,
        batch_size=args.batch_size,
        device=args.device,
    )
    elapsed = time.perf_counter() - started
    print("Dota 2 Semantic Search")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"Query    : {args.query}")
    print(f"Filter   : {args.entity_type or 'all'}")
    print(f"Results  : {len(results)}")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    if not results:
        print("No semantic matches found.")
        return 0
    for index, row in enumerate(results, start=1):
        metadata = row["metadata_json"]
        internal_name = metadata.get("internal_name") if isinstance(metadata, dict) else None
        print(
            f"{index}. [{row['entity_type']}] {row['title']} "
            f"(score {float(row['score']):.4f}{f', {internal_name}' if internal_name else ''})"
        )
        print(f"   {row['summary_text']}")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"Done in {elapsed:.1f}s")
    return 0


def extract_ability_ids(raw_ability_ids: dict[str, object]) -> dict[str, int]:
    ids: dict[str, int] = {}

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, str) and value.isdigit():
                    ids.setdefault(key, int(value))
                else:
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(raw_ability_ids)
    return ids


PATCH_VERSION_RE = re.compile(r'DOTA_Patch_([0-9]+_[0-9]+(?:_[a-z]|[a-z])?)(?=_|")')


def detect_patch_version(archive: object) -> str | None:
    from dota2_db.vpk_reader import read_text

    try:
        patchnotes = read_text(archive, "resource/localization/patchnotes/patchnotes_english.txt")
    except FileNotFoundError:
        return None

    versions = set(PATCH_VERSION_RE.findall(patchnotes))
    if not versions:
        return None
    latest = max(versions, key=_patch_sort_key)
    return _format_patch_version(latest)


def _patch_sort_key(raw_version: str) -> tuple[int, int, tuple[int, ...]]:
    major_text, minor_text, suffix = _split_patch_token(raw_version)
    return (int(major_text), int(minor_text), tuple(ord(char) for char in suffix))


def _format_patch_version(raw_version: str) -> str:
    major_text, minor_text, suffix = _split_patch_token(raw_version)
    return f"{major_text}.{minor_text}{suffix}"


def _split_patch_token(raw_version: str) -> tuple[str, str, str]:
    parts = raw_version.split("_")
    if len(parts) == 3:
        return parts[0], parts[1], parts[2]
    if len(parts) == 2:
        match = re.fullmatch(r"(\d+)([a-z]+)?", parts[1])
        if match is None:
            return parts[0], parts[1], ""
        return parts[0], match.group(1), match.group(2) or ""
    return raw_version, "0", ""


def validate_database(db_path: Path) -> None:
    with sqlite3.connect(db_path) as connection:
        checks = [
            (
                "hero ability coverage",
                """
                SELECT COUNT(*)
                FROM (
                    SELECT hero_id, COUNT(*) AS ability_count
                    FROM hero_abilities
                    GROUP BY hero_id
                    HAVING ability_count < 4
                )
                """,
                0,
            ),
            (
                "orphan hero_abilities ability_id",
                """
                SELECT COUNT(*)
                FROM hero_abilities ha
                LEFT JOIN abilities a ON a.id = ha.ability_id
                WHERE a.id IS NULL
                """,
                0,
            ),
            (
                "orphan item_components component_id",
                """
                SELECT COUNT(*)
                FROM item_components ic
                LEFT JOIN items i ON i.id = ic.component_id
                WHERE i.id IS NULL
                """,
                0,
            ),
            (
                "metadata hero_count mismatch",
                "SELECT ABS((SELECT hero_count FROM metadata WHERE id = 1) - (SELECT COUNT(*) FROM heroes))",
                0,
            ),
            (
                "metadata ability_count mismatch",
                "SELECT ABS((SELECT ability_count FROM metadata WHERE id = 1) - (SELECT COUNT(*) FROM abilities))",
                0,
            ),
            (
                "metadata item_count mismatch",
                "SELECT ABS((SELECT item_count FROM metadata WHERE id = 1) - (SELECT COUNT(*) FROM items))",
                0,
            ),
            (
                "hero kit coverage",
                "SELECT ABS((SELECT COUNT(*) FROM hero_kits) - (SELECT COUNT(*) FROM heroes))",
                0,
            ),
            (
                "semantic document coverage",
                """
                SELECT ABS(
                    (SELECT COUNT(*) FROM semantic_documents)
                    - ((SELECT COUNT(*) FROM heroes) + (SELECT COUNT(*) FROM abilities) + (SELECT COUNT(*) FROM items))
                )
                """,
                0,
            ),
            (
                "item build closure direct coverage",
                """
                SELECT COUNT(*)
                FROM item_components ic
                LEFT JOIN item_build_closure ibc
                    ON ibc.item_id = ic.item_id
                   AND ibc.component_id = ic.component_id
                   AND ibc.depth = 1
                   AND COALESCE(ibc.recipe_key, '') = COALESCE(ic.recipe_key, '')
                WHERE ibc.id IS NULL
                """,
                0,
            ),
        ]
        for label, sql, expected in checks:
            actual = connection.execute(sql).fetchone()[0]
            if actual != expected:
                raise ValueError(f"Validation failed for {label}: expected {expected}, got {actual}")
        non_empty_checks = [
            ("semantic_documents", "SELECT COUNT(*) FROM semantic_documents"),
            ("ability_flags", "SELECT COUNT(*) FROM ability_flags"),
            ("ability_effects", "SELECT COUNT(*) FROM ability_effects"),
            ("item_effects", "SELECT COUNT(*) FROM item_effects"),
            ("hero_capabilities", "SELECT COUNT(*) FROM hero_capabilities"),
        ]
        for label, sql in non_empty_checks:
            actual = connection.execute(sql).fetchone()[0]
            if actual <= 0:
                raise ValueError(f"Validation failed for {label}: expected at least 1 row, got {actual}")


def print_summary(
    vpk_path: Path,
    patch: str | None,
    output_path: Path,
    counts: dict[str, int],
    elapsed: float,
) -> None:
    print("Dota 2 DB Extractor")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"VPK Path : {vpk_path}")
    print(f"Patch    : {patch or 'unknown'}")
    print(f"Output   : {output_path}")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"✓ Heroes           : {counts['heroes']}")
    print(f"✓ Abilities        : {counts['abilities']}")
    print(f"✓ Ability values   : {counts['ability_values']}")
    print(f"✓ Items            : {counts['items']}")
    print(f"✓ Item values      : {counts['item_values']}")
    print(f"✓ Item components  : {counts['item_components']}")
    print(f"✓ Item recipes     : {counts['item_recipes']}")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"✓ Ability flags    : {counts['ability_flags']}")
    print(f"✓ Ability levels   : {counts['ability_level_values']}")
    print(f"✓ Item levels      : {counts['item_level_values']}")
    print(f"✓ Hero roles       : {counts['hero_roles']}")
    print(f"✓ Ability upgrades : {counts['ability_upgrades']}")
    print(f"✓ Build closure    : {counts['item_build_closure']}")
    print(f"✓ Entity aliases   : {counts['entity_aliases']}")
    print(f"✓ Hero kits        : {counts['hero_kits']}")
    print(f"✓ Semantic docs    : {counts['semantic_documents']}")
    print(f"✓ Ability effects  : {counts['ability_effects']}")
    print(f"✓ Item effects     : {counts['item_effects']}")
    print(f"✓ Hero caps        : {counts['hero_capabilities']}")
    print(f"✓ Item caps        : {counts['item_capabilities']}")
    print(f"✓ Relationships    : {counts['ability_relationships']}")
    print(f"✓ Auras            : {counts['auras']}")
    print(f"✓ Summons          : {counts['summons']}")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"Done in {elapsed:.1f}s → {output_path.name}")


def _coerce_command(argv: list[str] | None) -> list[str]:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if not raw_args:
        return ["extract"]
    if raw_args[0] in CLI_COMMANDS or raw_args[0] in {"-h", "--help"}:
        return raw_args
    return ["extract", *raw_args]
