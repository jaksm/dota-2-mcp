# Dota 2 DB Extractor Implementation Plan

## Context

- The repo is currently greenfield. There is no existing extractor code, schema, or test harness.
- The PRD is strong enough to implement against directly, but a few details should be clarified before coding because they affect schema correctness and repeatability.
- The best shape for v1 is a thin `extract.py` entrypoint over a small internal package. That keeps the one-command UX from the PRD while making parsing and validation testable.

## Recommended Project Layout

```text
extract.py
requirements.txt
README.md

dota2_db/
  __init__.py
  cli.py
  vpk_reader.py
  kv_parser.py
  localization.py
  normalize.py
  schema.sql
  sqlite_writer.py
  extractors/
    __init__.py
    heroes.py
    abilities.py
    items.py
    metadata.py

tests/
  fixtures/
    npc_heroes.txt
    npc_abilities.txt
    items.txt
    dota_english.txt
  test_localization.py
  test_hero_extractor.py
  test_ability_extractor.py
  test_item_extractor.py
  test_sqlite_writer.py
```

## Architecture Decisions

### 1. Keep parsing and persistence separate

Normalize raw Valve KV data into typed Python records first, then write to SQLite in a dedicated step. This avoids mixing string parsing, filtering, and SQL concerns in one place.

### 2. Use SQL schema as a checked-in artifact

Store all `CREATE TABLE` and `CREATE INDEX` statements in `schema.sql`. It keeps the schema easy to inspect and makes the DB contract explicit for future AI tooling.

### 3. Scan hero ability slots dynamically

Do not hardcode only `Ability1` through `Ability9`. Scan every `AbilityN` field present and persist the numeric slot. Then exclude talents and templates at normalization time. This is safer for future patches and innate-slot changes.

### 4. Bulk insert after extraction

Load all parsed entities into memory, then insert them in a single transaction using `executemany`. Create indexes after inserts for speed.

### 5. Atomic output write

Write to a temporary SQLite file first, then replace the requested output path only after a successful run. This prevents partially written DBs when parsing fails.

## Implementation Phases

### Phase 1: Bootstrap the project skeleton

Scope:
- Create the file layout above
- Add `requirements.txt` with `vpk` and `vdf`
- Add a README with install and run instructions
- Create `extract.py` as the official entrypoint

Deliverables:
- Runnable CLI stub
- Documented local setup
- Empty test harness and fixture folder

Exit criteria:
- `python extract.py --help` works
- Dependencies can be installed with `pip install -r requirements.txt`

### Phase 2: Build VPK access and text decoding

Scope:
- Implement VPK path auto-detection in the PRD order
- Open `pak01_dir.vpk`
- Read the four required inner files
- Decode them as `utf-16-le`
- Raise file-specific errors when a source file is missing or unreadable

Recommended functions:
- `detect_vpk_path() -> Path`
- `open_vpk(path: Path) -> VPKHandle`
- `read_text(handle, inner_path: str) -> str`

Deliverables:
- `vpk_reader.py`
- Unit tests for path detection and decode logic

Exit criteria:
- Given a real VPK path, the reader returns decoded text for all four required files
- Error messages identify the failing inner path

### Phase 3: Parse KeyValues and localization

Scope:
- Wrap `vdf.loads()` behind a small parser helper
- Build a localization dictionary from `dota_english.txt`
- Implement helpers for hero, ability, and item name/description lookup
- Add predictable fallbacks when localization tokens are missing

Recommended functions:
- `load_kv(text: str, source_name: str) -> dict`
- `build_localization_map(raw_localization: dict) -> dict[str, str]`
- `get_hero_name(internal_name: str, loc: dict[str, str]) -> str | None`
- `get_ability_strings(internal_name: str, loc: dict[str, str]) -> tuple[str | None, str | None]`
- `get_item_strings(internal_name: str, loc: dict[str, str]) -> tuple[str | None, str | None]`

Deliverables:
- `kv_parser.py`
- `localization.py`
- Fixtures covering missing-token fallbacks

Exit criteria:
- Parsed localization can resolve representative hero, ability, and item strings
- Parser failures include source context

### Phase 4: Extract heroes and hero ability mappings

Scope:
- Parse `npc_heroes.txt`
- Filter out `npc_dota_hero_base`
- Exclude disabled or unreleased heroes according to the PRD rule
- Normalize hero stat fields into typed values
- Scan hero ability slots and collect hero-to-ability mappings
- Build the set of ability internal names referenced by included heroes

Recommended outputs:
- `heroes: list[HeroRecord]`
- `hero_abilities: list[HeroAbilityRecord]`
- `referenced_ability_names: set[str]`

Important rules:
- Treat numeric coercion consistently: integers as `int`, gains and armor/turn rate as `float`
- Keep `roles` as the comma-separated string from source unless data cleanup is required
- Skip talent abilities from `hero_abilities` if the final schema keeps talents out of `abilities`

Deliverables:
- `extractors/heroes.py`
- Tests for filtering, stat coercion, and slot extraction

Exit criteria:
- Every included hero has a stable `id`, localized `name`, and parsed ability slots
- The extractor produces a deterministic referenced-ability set

### Phase 5: Extract hero abilities and special values

Scope:
- Parse `npc_abilities.txt`
- Exclude `ability_base`
- Exclude `special_bonus_*`
- Keep only abilities referenced by included heroes
- Normalize core fields into the `abilities` table shape
- Flatten `AbilitySpecial` into `ability_special_values`
- Derive `is_innate`, `is_ultimate`, `has_shard`, and `has_scepter`

Recommended outputs:
- `abilities: list[AbilityRecord]`
- `ability_special_values: list[AbilitySpecialValueRecord]`

Implementation note:
- `is_ultimate` should prefer explicit ability type data when present, with hero slot as a fallback.
- `is_innate` should be derived from current source semantics, not from any facet-era assumptions.
- Preserve raw space-separated values for cooldown, mana cost, cast range, and special values exactly as strings; that matches the PRD and avoids lossy parsing.

Deliverables:
- `extractors/abilities.py`
- Tests for talent filtering, special value flattening, and upgrade flags

Exit criteria:
- All included abilities resolve to a localized name
- `AbilitySpecial` rows are queryable by `ability_id`, `key`, and raw `values`

### Phase 6: Extract items, item stats, and build components

Scope:
- Parse `items.txt`
- Apply the PRD item filters
- Normalize item fields into the `items` table shape
- Flatten item `AbilitySpecial` into `item_special_values`
- Parse recipe/components into `item_components`

Recommended outputs:
- `items: list[ItemRecord]`
- `item_special_values: list[ItemSpecialValueRecord]`
- `item_components: list[ItemComponentRecord]`

Implementation note:
- Parse components from `ItemRequirements` rather than inferring them from cost fields.
- Preserve listed order in `sort_order`.
- If live data exposes multiple numbered recipe variants for one item, decide before coding whether v1 stores only the canonical/default path or extends the schema to represent alternate paths.

Deliverables:
- `extractors/items.py`
- Tests for item filters, component parsing, and neutral item handling

Exit criteria:
- Purchasable items and valid neutrals are present
- Known recipes such as Power Treads resolve to the expected component count

### Phase 7: Build the SQLite writer

Scope:
- Implement schema creation from `schema.sql`
- Drop and recreate all tables on every run
- Insert rows in FK-safe order
- Create indexes from the PRD
- Write a single-row `metadata` table

Insert order:
1. `heroes`
2. `abilities`
3. `items`
4. `ability_special_values`
5. `hero_abilities`
6. `item_special_values`
7. `item_components`
8. `metadata`

Performance notes:
- Use one transaction for all writes
- Create indexes after bulk inserts
- Optionally use temporary PRAGMAs during build if needed, but keep the final DB standard SQLite

Deliverables:
- `schema.sql`
- `sqlite_writer.py`
- Integration test that creates a real SQLite file and validates counts + indexes

Exit criteria:
- Re-running the extractor replaces the DB cleanly
- All tables and indexes match the PRD

### Phase 8: Finish CLI, summary output, and failure handling

Scope:
- Wire the full pipeline into `extract.py`
- Support `--vpk`, `--output`, and `--verbose`
- Detect patch version when available
- Print the final summary block from the PRD
- Return non-zero exit codes on failures

Deliverables:
- Finished CLI flow
- Human-readable summary and error messages

Exit criteria:
- The extractor runs end-to-end with a real VPK path
- Summary includes VPK path, patch, output path, and extracted counts

### Phase 9: Validation and acceptance checks

Scope:
- Add post-write validation queries
- Add fixture-based tests that do not require a local Dota install
- Add an optional real-VPK smoke test for local use

Validation queries:
- Every included hero exists in `heroes`
- Every hero has at least 4 mapped non-talent abilities
- Every `hero_abilities.ability_id` exists in `abilities`
- Every `item_components.component_id` exists in `items`
- Counts written to `metadata` match actual row counts

Deliverables:
- Validation helpers
- Repeatable local smoke-test instructions in README

Exit criteria:
- Fixture tests pass without Dota installed
- Real-VPK smoke test passes on a machine with Dota 2 installed

## Proposed Module Contracts

These are enough to start implementation without overdesigning the package:

```python
# extract.py
def main() -> int: ...

# dota2_db/vpk_reader.py
def detect_vpk_path(user_path: str | None) -> Path: ...
def read_required_files(vpk_path: Path) -> dict[str, str]: ...

# dota2_db/localization.py
def build_localization_map(raw_localization: dict) -> dict[str, str]: ...

# dota2_db/extractors/heroes.py
def extract_heroes(raw_heroes: dict, loc: dict[str, str]) -> tuple[list, list, set[str]]: ...

# dota2_db/extractors/abilities.py
def extract_abilities(raw_abilities: dict, referenced_names: set[str], loc: dict[str, str], hero_slots: list) -> tuple[list, list]: ...

# dota2_db/extractors/items.py
def extract_items(raw_items: dict, loc: dict[str, str]) -> tuple[list, list, list]: ...

# dota2_db/sqlite_writer.py
def write_database(output_path: Path, payload: dict, metadata: dict) -> None: ...
```

## Test Strategy

### Unit tests

- VPK path detection order
- UTF-16 LE decode behavior
- Missing localization fallback behavior
- Hero filter rules
- Ability filter rules
- `AbilitySpecial` flattening
- Item component parsing

### Integration tests

- Build a DB from small KV fixtures and assert table row counts
- Verify indexes exist
- Verify joins used in the PRD example queries work as expected

### Local smoke test

- Run extractor against a real Dota install
- Confirm the DB opens in `sqlite3`
- Run the five example SQL queries from the PRD

## Risks and Required Clarifications

### 1. Idempotence is currently underspecified

The acceptance criterion says re-running the script should produce identical output, but `metadata.extracted_at` changes on every run. If "identical" means byte-for-byte identical DB files, that will fail by design.

Recommended resolution:
- Define idempotence as identical schema and row content except for extraction timestamp, or
- Add a test-only mode that freezes metadata timestamps

### 2. Hero count will drift after future patches

The acceptance criterion hardcodes 124 heroes for patch 7.41, but the stated goal is to stay current with future patches. That count should be treated as a 7.41 baseline smoke check, not a permanent invariant.

Recommended resolution:
- Keep `124` only in a baseline test tied to patch 7.41 fixtures
- Use relational sanity checks for future-proof runtime validation

### 3. `item_components` may need recipe-variant support

If `items.txt` exposes multiple valid component branches for the same item, the current schema cannot represent which branch a component belongs to.

Recommended resolution:
- Check live `ItemRequirements` format before implementation
- If multiple branches exist, add `recipe_key` to `item_components` before coding

### 4. Innate ability detection must be verified against live 7.41 data

The PRD correctly rejects facet-era assumptions, but it does not specify the exact KV field or slot pattern that marks innate abilities post-7.41.

Recommended resolution:
- Verify current source data on a real VPK before finalizing the detection rule
- Prefer explicit KV markers over inferred slot-only logic

### 5. Patch detection may be optional in practice

The PRD suggests reading `patch.txt` if available. That file path and format should be verified before implementation.

Recommended resolution:
- Implement patch detection as best-effort
- Store `NULL` or `"unknown"` when the source is absent

## Suggested Delivery Order

1. Bootstrap package, CLI, and schema file
2. Implement VPK reading and KV parsing
3. Implement localization helpers
4. Implement hero extraction first
5. Implement ability extraction second
6. Implement item extraction third
7. Implement SQLite writing and indexes
8. Add validation queries and tests
9. Run against a real VPK and adjust filters based on live data

## Definition of Done for v1

The implementation is complete when all of the following are true:

- `python extract.py` can find a default Dota install or accept `--vpk`
- The run produces one portable SQLite DB
- The DB includes the eight PRD tables and required indexes
- Hero, ability, and item rows are localized in English
- Hero-to-ability mappings are populated and queryable
- Ability and item special values are flattened into separate tables
- The extractor can be re-run safely after a patch with no migration step
- Fixture tests pass without a local Dota install
- A real-VPK smoke test passes within the performance budget
