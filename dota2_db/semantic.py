from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Iterable, Mapping, Sequence

from dota2_db.models import (
    AbilityEffectRecord,
    AbilityRecord,
    AbilityRelationshipRecord,
    AbilitySpecialValueRecord,
    AbilityUpgradeRecord,
    AuraRecord,
    EntityAliasRecord,
    HeroAbilityRecord,
    HeroCapabilityRecord,
    HeroKitRecord,
    HeroRecord,
    HeroScalingRuleRecord,
    ItemCapabilityRecord,
    ItemComponentRecord,
    ItemEffectRecord,
    ItemOwnerStatRecord,
    ItemRecord,
    ItemSpecialValueRecord,
    SemanticDocumentRecord,
    SummonRecord,
)
from dota2_db.normalize import stable_json_dumps

SEMANTIC_ENTITY_TYPES = ("hero", "ability", "item")


def derive_semantic_documents(
    heroes: Sequence[HeroRecord],
    abilities: Sequence[AbilityRecord],
    ability_special_values: Sequence[AbilitySpecialValueRecord],
    hero_abilities: Sequence[HeroAbilityRecord],
    items: Sequence[ItemRecord],
    item_special_values: Sequence[ItemSpecialValueRecord],
    item_components: Sequence[ItemComponentRecord],
    entity_aliases: Sequence[EntityAliasRecord],
    hero_kits: Sequence[HeroKitRecord],
    ability_effects: Sequence[AbilityEffectRecord],
    item_effects: Sequence[ItemEffectRecord],
    hero_capabilities: Sequence[HeroCapabilityRecord],
    item_capabilities: Sequence[ItemCapabilityRecord],
    hero_scaling_rules: Sequence[HeroScalingRuleRecord],
    ability_relationships: Sequence[AbilityRelationshipRecord],
    ability_upgrades: Sequence[AbilityUpgradeRecord],
    item_owner_stats: Sequence[ItemOwnerStatRecord],
    auras: Sequence[AuraRecord],
    summons: Sequence[SummonRecord],
) -> list[SemanticDocumentRecord]:
    hero_by_id = {hero.id: hero for hero in heroes}
    ability_by_id = {ability.id: ability for ability in abilities}
    item_by_id = {item.id: item for item in items}

    ability_values_by_id: dict[int, list[AbilitySpecialValueRecord]] = defaultdict(list)
    item_values_by_id: dict[int, list[ItemSpecialValueRecord]] = defaultdict(list)
    hero_abilities_by_hero: dict[int, list[HeroAbilityRecord]] = defaultdict(list)
    hero_ids_by_ability: dict[int, list[int]] = defaultdict(list)
    item_components_by_item: dict[int, list[ItemComponentRecord]] = defaultdict(list)
    alias_map: dict[tuple[str, int], list[str]] = defaultdict(list)
    hero_kit_map = {row.hero_id: row for row in hero_kits}
    ability_effects_by_ability: dict[int, list[AbilityEffectRecord]] = defaultdict(list)
    item_effects_by_item: dict[int, list[ItemEffectRecord]] = defaultdict(list)
    hero_capabilities_by_hero: dict[int, list[HeroCapabilityRecord]] = defaultdict(list)
    item_capabilities_by_item: dict[int, list[ItemCapabilityRecord]] = defaultdict(list)
    hero_scaling_by_hero: dict[int, list[HeroScalingRuleRecord]] = defaultdict(list)
    ability_relationships_by_ability: dict[int, list[AbilityRelationshipRecord]] = defaultdict(list)
    ability_upgrades_by_ability: dict[int, list[AbilityUpgradeRecord]] = defaultdict(list)
    item_stats_by_item: dict[int, list[ItemOwnerStatRecord]] = defaultdict(list)
    auras_by_source: dict[tuple[str, int], list[AuraRecord]] = defaultdict(list)
    summons_by_ability: dict[int, list[SummonRecord]] = defaultdict(list)

    for row in ability_special_values:
        ability_values_by_id[row.ability_id].append(row)
    for row in item_special_values:
        item_values_by_id[row.item_id].append(row)
    for row in hero_abilities:
        hero_abilities_by_hero[row.hero_id].append(row)
        hero_ids_by_ability[row.ability_id].append(row.hero_id)
    for row in item_components:
        item_components_by_item[row.item_id].append(row)
    for row in entity_aliases:
        alias_map[(row.entity_type, row.entity_id)].append(row.alias)
    for row in ability_effects:
        ability_effects_by_ability[row.ability_id].append(row)
    for row in item_effects:
        item_effects_by_item[row.item_id].append(row)
    for row in hero_capabilities:
        hero_capabilities_by_hero[row.hero_id].append(row)
    for row in item_capabilities:
        item_capabilities_by_item[row.item_id].append(row)
    for row in hero_scaling_rules:
        hero_scaling_by_hero[row.hero_id].append(row)
    for row in ability_relationships:
        ability_relationships_by_ability[row.ability_id].append(row)
    for row in ability_upgrades:
        ability_upgrades_by_ability[row.ability_id].append(row)
    for row in item_owner_stats:
        item_stats_by_item[row.item_id].append(row)
    for row in auras:
        auras_by_source[(row.source_type, row.source_id)].append(row)
    for row in summons:
        summons_by_ability[row.ability_id].append(row)

    records: list[SemanticDocumentRecord] = []

    for hero in heroes:
        ordered_rows = sorted(hero_abilities_by_hero.get(hero.id, []), key=lambda row: (row.slot, row.ability_id))
        ordered_abilities: list[AbilityRecord] = []
        ability_lines: list[str] = []
        for row in ordered_rows:
            ability = ability_by_id.get(row.ability_id)
            if ability is None:
                continue
            ordered_abilities.append(ability)
            ability_lines.append(_format_hero_ability_line(row.slot, ability))
        aliases = _sorted_unique(alias_map.get(("hero", hero.id), []))
        capabilities = _sorted_unique(row.capability for row in hero_capabilities_by_hero.get(hero.id, []))
        scaling_rules = [
            _format_scaling_rule(row, ability_by_id.get(row.ability_id))
            for row in sorted(
                hero_scaling_by_hero.get(hero.id, []),
                key=lambda row: (row.ability_id, row.scaling_kind, row.source, row.target_stat),
            )
        ]
        summary_text = hero_kit_map.get(hero.id).summary_text if hero.id in hero_kit_map else _hero_summary(hero)
        content_lines = [
            "Entity type: hero",
            f"Name: {hero.name}",
            f"Internal name: {hero.internal_name}",
        ]
        if aliases:
            content_lines.append(f"Aliases: {', '.join(aliases)}")
        content_lines.append(f"Primary attribute: {hero.primary_attribute or 'unknown'}")
        content_lines.append(f"Attack type: {hero.attack_type or 'unknown'}")
        if hero.roles:
            content_lines.append(f"Roles: {hero.roles}")
        content_lines.append(
            "Attributes: "
            f"strength {hero.base_str or 0} (+{_format_number(hero.str_gain)}), "
            f"agility {hero.base_agi or 0} (+{_format_number(hero.agi_gain)}), "
            f"intelligence {hero.base_int or 0} (+{_format_number(hero.int_gain)})"
        )
        content_lines.append(
            "Base stats: "
            f"health {hero.base_health or 0}, mana {hero.base_mana or 0}, armor {_format_number(hero.base_armor)}, "
            f"move speed {hero.move_speed or 0}, attack range {hero.attack_range or 0}"
        )
        content_lines.append(f"Summary: {summary_text}")
        if ability_lines:
            content_lines.append(f"Abilities: {' | '.join(ability_lines)}")
        if capabilities:
            content_lines.append(f"Capabilities: {', '.join(_humanize(token) for token in capabilities)}")
            content_lines.append(f"Capability cues: {' | '.join(_capability_phrases(capabilities))}")
        if scaling_rules:
            content_lines.append(f"Scaling rules: {' | '.join(scaling_rules)}")
        metadata = {
            "internal_name": hero.internal_name,
            "aliases": aliases,
            "roles": _split_csv(hero.roles),
            "primary_attribute": hero.primary_attribute,
            "attack_type": hero.attack_type,
            "abilities": [ability.internal_name for ability in ordered_abilities],
            "capabilities": capabilities,
        }
        records.append(
            _semantic_document(
                entity_type="hero",
                entity_id=hero.id,
                document_kind="profile",
                title=hero.name,
                summary_text=summary_text,
                content_text="\n".join(content_lines),
                metadata=metadata,
            )
        )

    for ability in abilities:
        aliases = _sorted_unique(alias_map.get(("ability", ability.id), []))
        owner_heroes = [
            hero_by_id[hero_id].name
            for hero_id in sorted(set(hero_ids_by_ability.get(ability.id, [])))
            if hero_id in hero_by_id
        ]
        effects = [
            _format_effect(row.subject, row.effect_domain, row.direction, row.value_text, row.condition_text)
            for row in sorted(
                ability_effects_by_ability.get(ability.id, []),
                key=lambda row: (row.subject, row.effect_domain, row.direction, row.value_key or "", row.value_text or ""),
            )
        ]
        relations = [
            _format_relationship(row)
            for row in sorted(
                ability_relationships_by_ability.get(ability.id, []),
                key=lambda row: (row.relation_type, row.source_subject, row.target_subject),
            )
        ]
        upgrades = [
            _format_upgrade(row)
            for row in sorted(
                ability_upgrades_by_ability.get(ability.id, []),
                key=lambda row: (row.upgrade_source, row.affected_key or "", row.delta_text or ""),
            )
        ]
        value_lines = [
            _format_special_value(row.key, row.value_text, row.is_percentage)
            for row in sorted(ability_values_by_id.get(ability.id, []), key=lambda row: (row.key, row.value_text))
        ]
        summon_lines = [
            _format_summon(row)
            for row in sorted(summons_by_ability.get(ability.id, []), key=lambda row: (row.summoned_unit_name, row.raw_reference))
        ]
        aura_lines = [
            _format_aura(row)
            for row in sorted(
                auras_by_source.get(("ability", ability.id), []),
                key=lambda row: (row.affects, row.effect_domain, row.value_key or "", row.value_text or ""),
            )
        ]
        summary_text = ability.description or _ability_summary(ability, owner_heroes, effects)
        content_lines = [
            "Entity type: ability",
            f"Name: {ability.name}",
            f"Internal name: {ability.internal_name}",
        ]
        if aliases:
            content_lines.append(f"Aliases: {', '.join(aliases)}")
        if owner_heroes:
            content_lines.append(f"Hero owners: {', '.join(owner_heroes)}")
        if ability.description:
            content_lines.append(f"Description: {ability.description}")
        content_lines.append(
            "Flags: "
            f"behavior={ability.behavior or 'unknown'}; target_team={ability.target_team or 'unknown'}; "
            f"target_type={ability.target_type or 'unknown'}; damage_type={ability.damage_type or 'unknown'}"
        )
        content_lines.append(
            "Cast data: "
            f"cooldown={ability.cooldown or 'unknown'}; mana_cost={ability.mana_cost or 'unknown'}; "
            f"cast_range={ability.cast_range or 'unknown'}; cast_point={ability.cast_point or 'unknown'}"
        )
        targeting_summary = _describe_targeting(ability.behavior, ability.target_team, ability.target_type)
        if targeting_summary:
            content_lines.append(f"Targeting summary: {targeting_summary}")
        tags = [
            label
            for label, enabled in (
                ("innate", ability.is_innate),
                ("ultimate", ability.is_ultimate),
                ("shard_upgrade", ability.has_shard),
                ("scepter_upgrade", ability.has_scepter),
            )
            if enabled
        ]
        if tags:
            content_lines.append(f"Tags: {', '.join(tags)}")
        if value_lines:
            content_lines.append(f"Special values: {' | '.join(value_lines)}")
        if effects:
            content_lines.append(f"Semantic effects: {' | '.join(effects)}")
        if relations:
            content_lines.append(f"Relationships: {' | '.join(relations)}")
        if upgrades:
            content_lines.append(f"Upgrades: {' | '.join(upgrades)}")
        if aura_lines:
            content_lines.append(f"Auras: {' | '.join(aura_lines)}")
        if summon_lines:
            content_lines.append(f"Summons: {' | '.join(summon_lines)}")
        metadata = {
            "internal_name": ability.internal_name,
            "aliases": aliases,
            "hero_owners": owner_heroes,
            "effect_domains": _sorted_unique(row.effect_domain for row in ability_effects_by_ability.get(ability.id, [])),
            "target_team": ability.target_team,
            "target_type": ability.target_type,
            "tags": tags,
        }
        records.append(
            _semantic_document(
                entity_type="ability",
                entity_id=ability.id,
                document_kind="profile",
                title=ability.name,
                summary_text=summary_text,
                content_text="\n".join(content_lines),
                metadata=metadata,
            )
        )

    for item in items:
        aliases = _sorted_unique(alias_map.get(("item", item.id), []))
        components = _format_item_components(item_components_by_item.get(item.id, []), item_by_id)
        stats = [
            _format_item_stat(row)
            for row in sorted(item_stats_by_item.get(item.id, []), key=lambda row: (row.stat, row.value_key, row.value_text))
        ]
        effects = [
            _format_effect(row.subject, row.effect_domain, row.direction, row.value_text, row.condition_text)
            for row in sorted(
                item_effects_by_item.get(item.id, []),
                key=lambda row: (row.subject, row.effect_domain, row.direction, row.value_key or "", row.value_text or ""),
            )
        ]
        capabilities = _sorted_unique(row.capability for row in item_capabilities_by_item.get(item.id, []))
        value_lines = [
            _format_special_value(row.key, row.value_text, 0)
            for row in sorted(item_values_by_id.get(item.id, []), key=lambda row: (row.key, row.value_text))
        ]
        aura_lines = [
            _format_aura(row)
            for row in sorted(
                auras_by_source.get(("item", item.id), []),
                key=lambda row: (row.affects, row.effect_domain, row.value_key or "", row.value_text or ""),
            )
        ]
        summary_text = item.description or _item_summary(item, capabilities, stats)
        content_lines = [
            "Entity type: item",
            f"Name: {item.name}",
            f"Internal name: {item.internal_name}",
        ]
        if aliases:
            content_lines.append(f"Aliases: {', '.join(aliases)}")
        if item.description:
            content_lines.append(f"Description: {item.description}")
        content_lines.append(
            "Shop data: "
            f"cost={item.cost}; purchasable={bool(item.is_purchasable)}; recipe={bool(item.is_recipe)}; "
            f"neutral={bool(item.is_neutral)}; quality={item.quality or 'unknown'}; tier={item.tier or 'none'}"
        )
        content_lines.append(
            "Cast data: "
            f"behavior={item.behavior or 'unknown'}; target_team={item.target_team or 'unknown'}; "
            f"cooldown={item.cooldown or 'unknown'}; mana_cost={item.mana_cost or 'unknown'}; "
            f"cast_range={item.cast_range or 'unknown'}"
        )
        targeting_summary = _describe_targeting(item.behavior, item.target_team)
        if targeting_summary:
            content_lines.append(f"Targeting summary: {targeting_summary}")
        if components:
            content_lines.append(f"Components: {' | '.join(components)}")
        if stats:
            content_lines.append(f"Owner stats: {' | '.join(stats)}")
        if value_lines:
            content_lines.append(f"Special values: {' | '.join(value_lines)}")
        if capabilities:
            content_lines.append(f"Capabilities: {', '.join(_humanize(token) for token in capabilities)}")
            content_lines.append(f"Capability cues: {' | '.join(_capability_phrases(capabilities))}")
        if effects:
            content_lines.append(f"Semantic effects: {' | '.join(effects)}")
        if aura_lines:
            content_lines.append(f"Auras: {' | '.join(aura_lines)}")
        metadata = {
            "internal_name": item.internal_name,
            "aliases": aliases,
            "cost": item.cost,
            "quality": item.quality,
            "tier": item.tier,
            "is_neutral": item.is_neutral,
            "capabilities": capabilities,
            "component_internal_names": [
                item_by_id[row.component_id].internal_name
                for row in sorted(item_components_by_item.get(item.id, []), key=lambda row: (row.recipe_key or "", row.sort_order))
                if row.component_id in item_by_id
            ],
        }
        records.append(
            _semantic_document(
                entity_type="item",
                entity_id=item.id,
                document_kind="profile",
                title=item.name,
                summary_text=summary_text,
                content_text="\n".join(content_lines),
                metadata=metadata,
            )
        )

    records.sort(key=lambda row: (row.entity_type, row.entity_id, row.document_kind))
    return records


def load_semantic_documents_from_sqlite(
    db_path: Path,
    entity_types: Sequence[str] | None = None,
) -> list[dict[str, object]]:
    query = """
        SELECT entity_type, entity_id, document_kind, title, summary_text, content_text, metadata_json, source_hash
        FROM semantic_documents
    """
    params: list[object] = []
    if entity_types:
        placeholders = ", ".join("?" for _ in entity_types)
        query += f" WHERE entity_type IN ({placeholders})"
        params.extend(entity_types)
    query += " ORDER BY entity_type, entity_id, document_kind"
    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(query, params).fetchall()
    documents: list[dict[str, object]] = []
    for row in rows:
        documents.append(
            {
                "entity_type": row["entity_type"],
                "entity_id": row["entity_id"],
                "document_kind": row["document_kind"],
                "title": row["title"],
                "summary_text": row["summary_text"],
                "content_text": row["content_text"],
                "metadata": json.loads(row["metadata_json"]),
                "source_hash": row["source_hash"],
            }
        )
    return documents


class LocalEmbeddingModel:
    def __init__(self, model_ref: str, batch_size: int = 64, device: str | None = None) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as error:
            raise RuntimeError(
                "sentence-transformers is required for semantic indexing. Install requirements-semantic.txt first."
            ) from error
        kwargs: dict[str, object] = {}
        if device:
            kwargs["device"] = device
        self._model = SentenceTransformer(model_ref, **kwargs)
        self.model_ref = model_ref
        self.batch_size = batch_size

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        embeddings = self._model.encode(
            list(texts),
            batch_size=self.batch_size,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [list(map(float, row)) for row in embeddings]

    def embed_query(self, text: str) -> list[float]:
        embeddings = self.embed_texts([text])
        if not embeddings:
            raise ValueError("Expected at least one embedding for the query text.")
        return embeddings[0]


class PgvectorSemanticIndex:
    def __init__(self, dsn: str) -> None:
        try:
            import psycopg
            from pgvector import Vector
            from pgvector.psycopg import register_vector
            from psycopg.rows import dict_row
            from psycopg.types.json import Json
        except ImportError as error:
            raise RuntimeError(
                "psycopg and pgvector are required for semantic indexing. Install requirements-semantic.txt first."
            ) from error
        self._psycopg = psycopg
        self._Vector = Vector
        self._register_vector = register_vector
        self._dict_row = dict_row
        self._Json = Json
        self._dsn = dsn

    def _connect(self, row_factory: object | None = None) -> object:
        kwargs: dict[str, object] = {}
        if row_factory is not None:
            kwargs["row_factory"] = row_factory
        connection = self._psycopg.connect(self._dsn, **kwargs)
        self._register_vector(connection)
        return connection

    def ensure_schema(self, embedding_model: str, embedding_dimensions: int, recreate: bool = False) -> None:
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
                if recreate:
                    cursor.execute("DROP TABLE IF EXISTS semantic_documents")
                    cursor.execute("DROP TABLE IF EXISTS semantic_index_metadata")
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS semantic_index_metadata (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        embedding_model TEXT NOT NULL,
                        embedding_dimensions INTEGER NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
                metadata = cursor.execute(
                    """
                    SELECT embedding_model, embedding_dimensions
                    FROM semantic_index_metadata
                    WHERE id = 1
                    """
                ).fetchone()
                if metadata is not None:
                    existing_model, existing_dimensions = metadata
                    if existing_dimensions != embedding_dimensions:
                        raise ValueError(
                            "Existing pgvector index dimensions do not match the requested embedding model. "
                            "Re-run with --recreate to rebuild the semantic index."
                        )
                    if existing_model != embedding_model:
                        raise ValueError(
                            "Existing pgvector index model does not match the requested embedding model. "
                            "Re-run with --recreate to rebuild the semantic index."
                        )
                cursor.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS semantic_documents (
                        id BIGSERIAL PRIMARY KEY,
                        entity_type TEXT NOT NULL,
                        entity_id BIGINT NOT NULL,
                        document_kind TEXT NOT NULL,
                        title TEXT NOT NULL,
                        summary_text TEXT NOT NULL,
                        content_text TEXT NOT NULL,
                        metadata_json JSONB NOT NULL,
                        source_hash TEXT NOT NULL,
                        embedding vector({embedding_dimensions}) NOT NULL,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        UNIQUE (entity_type, entity_id, document_kind)
                    )
                    """
                )
                cursor.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_semantic_documents_entity
                    ON semantic_documents(entity_type, entity_id)
                    """
                )
                if metadata is None:
                    cursor.execute(
                        """
                        INSERT INTO semantic_index_metadata (id, embedding_model, embedding_dimensions)
                        VALUES (1, %s, %s)
                        """,
                        (embedding_model, embedding_dimensions),
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE semantic_index_metadata
                        SET updated_at = NOW()
                        WHERE id = 1
                        """
                    )
            connection.commit()

    def metadata(self) -> dict[str, object] | None:
        with self._connect(row_factory=self._dict_row) as connection:
            with connection.cursor() as cursor:
                row = cursor.execute(
                    """
                    SELECT embedding_model, embedding_dimensions, created_at, updated_at
                    FROM semantic_index_metadata
                    WHERE id = 1
                    """
                ).fetchone()
                if row is None:
                    return None
                return dict(row)

    def upsert_documents(self, documents: Sequence[Mapping[str, object]], embeddings: Sequence[Sequence[float]]) -> None:
        if len(documents) != len(embeddings):
            raise ValueError("Semantic document count does not match embedding count.")
        payloads = [
            (
                document["entity_type"],
                int(document["entity_id"]),
                document["document_kind"],
                document["title"],
                document["summary_text"],
                document["content_text"],
                self._Json(document["metadata"]),
                document["source_hash"],
                self._Vector(list(embedding)),
            )
            for document, embedding in zip(documents, embeddings, strict=False)
        ]
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.executemany(
                    """
                    INSERT INTO semantic_documents (
                        entity_type,
                        entity_id,
                        document_kind,
                        title,
                        summary_text,
                        content_text,
                        metadata_json,
                        source_hash,
                        embedding
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (entity_type, entity_id, document_kind)
                    DO UPDATE SET
                        title = EXCLUDED.title,
                        summary_text = EXCLUDED.summary_text,
                        content_text = EXCLUDED.content_text,
                        metadata_json = EXCLUDED.metadata_json,
                        source_hash = EXCLUDED.source_hash,
                        embedding = EXCLUDED.embedding,
                        updated_at = NOW()
                    """,
                    payloads,
                )
            connection.commit()

    def search(
        self,
        query_embedding: Sequence[float],
        limit: int = 5,
        entity_type: str | None = None,
    ) -> list[dict[str, object]]:
        vector_value = self._Vector(list(query_embedding))
        sql = """
            SELECT
                entity_type,
                entity_id,
                document_kind,
                title,
                summary_text,
                metadata_json,
                source_hash,
                1 - (embedding <=> %s) AS score
            FROM semantic_documents
        """
        params: list[object] = [vector_value]
        if entity_type:
            sql += " WHERE entity_type = %s"
            params.append(entity_type)
        sql += " ORDER BY embedding <=> %s LIMIT %s"
        params.extend([vector_value, limit])
        with self._connect(row_factory=self._dict_row) as connection:
            with connection.cursor() as cursor:
                rows = cursor.execute(sql, params).fetchall()
        results: list[dict[str, object]] = []
        for row in rows:
            hit = dict(row)
            metadata = hit.get("metadata_json")
            if isinstance(metadata, str):
                hit["metadata_json"] = json.loads(metadata)
            results.append(hit)
        return results


def index_sqlite_semantic_documents(
    sqlite_path: Path,
    pg_dsn: str,
    embedding_model: str,
    batch_size: int = 64,
    device: str | None = None,
    entity_types: Sequence[str] | None = None,
    recreate: bool = False,
) -> dict[str, object]:
    documents = load_semantic_documents_from_sqlite(sqlite_path, entity_types=entity_types)
    if not documents:
        raise ValueError("No semantic_documents rows found in the SQLite database.")
    embedder = LocalEmbeddingModel(embedding_model, batch_size=batch_size, device=device)
    embeddings = embedder.embed_texts([str(document["content_text"]) for document in documents])
    dimensions = len(embeddings[0]) if embeddings else 0
    if dimensions <= 0:
        raise ValueError("Embedding model returned an empty vector size.")
    index = PgvectorSemanticIndex(pg_dsn)
    index.ensure_schema(embedding_model=embedding_model, embedding_dimensions=dimensions, recreate=recreate)
    index.upsert_documents(documents, embeddings)
    return {
        "documents_indexed": len(documents),
        "entity_types": _sorted_unique(str(document["entity_type"]) for document in documents),
        "embedding_dimensions": dimensions,
        "embedding_model": embedding_model,
    }


def search_pgvector_semantic_documents(
    pg_dsn: str,
    embedding_model: str,
    query_text: str,
    limit: int = 5,
    entity_type: str | None = None,
    batch_size: int = 64,
    device: str | None = None,
) -> list[dict[str, object]]:
    embedder = LocalEmbeddingModel(embedding_model, batch_size=batch_size, device=device)
    query_embedding = embedder.embed_query(query_text)
    index = PgvectorSemanticIndex(pg_dsn)
    metadata = index.metadata()
    if metadata is None:
        raise ValueError("The pgvector semantic index has not been initialized yet.")
    if metadata["embedding_model"] != embedding_model:
        raise ValueError(
            f"Requested embedding model '{embedding_model}' does not match the indexed model "
            f"'{metadata['embedding_model']}'."
        )
    if int(metadata["embedding_dimensions"]) != len(query_embedding):
        raise ValueError(
            "Query embedding dimensions do not match the pgvector index dimensions."
        )
    return index.search(query_embedding=query_embedding, limit=limit, entity_type=entity_type)


def _semantic_document(
    entity_type: str,
    entity_id: int,
    document_kind: str,
    title: str,
    summary_text: str,
    content_text: str,
    metadata: Mapping[str, object],
) -> SemanticDocumentRecord:
    metadata_json = stable_json_dumps(dict(metadata))
    source_hash = hashlib.sha256(
        stable_json_dumps(
            {
                "entity_type": entity_type,
                "entity_id": entity_id,
                "document_kind": document_kind,
                "title": title,
                "summary_text": summary_text,
                "content_text": content_text,
                "metadata": json.loads(metadata_json),
            }
        ).encode("utf-8")
    ).hexdigest()
    return SemanticDocumentRecord(
        entity_type=entity_type,
        entity_id=entity_id,
        document_kind=document_kind,
        title=title,
        summary_text=summary_text,
        content_text=content_text,
        metadata_json=metadata_json,
        source_hash=source_hash,
    )


def _format_hero_ability_line(slot: int, ability: AbilityRecord) -> str:
    tags = []
    if ability.is_innate:
        tags.append("innate")
    if ability.is_ultimate:
        tags.append("ultimate")
    suffix = f" ({', '.join(tags)})" if tags else ""
    return f"slot {slot}: {ability.name}{suffix}"


def _format_effect(
    subject: str,
    effect_domain: str,
    direction: str,
    value_text: str | None,
    condition_text: str | None,
) -> str:
    parts = [f"{_effect_subject_phrase(subject)}: {_humanize(effect_domain)} {_humanize(direction)}".strip()]
    if value_text:
        parts.append(f"value {value_text}")
    if condition_text:
        parts.append(condition_text)
    return "; ".join(parts)


def _format_relationship(row: AbilityRelationshipRecord) -> str:
    return (
        f"{_humanize(row.relation_type)}: "
        f"{_humanize(row.source_subject)} -> {_humanize(row.target_subject)}"
    )


def _format_upgrade(row: AbilityUpgradeRecord) -> str:
    details = [row.upgrade_source]
    if row.affected_key:
        details.append(_humanize(row.affected_key))
    if row.delta_text:
        details.append(row.delta_text)
    return ", ".join(details)


def _format_aura(row: AuraRecord) -> str:
    details = [f"affects {_humanize(row.affects)}", _humanize(row.effect_domain)]
    if row.value_text:
        details.append(f"value {row.value_text}")
    if row.radius_value_text:
        details.append(f"radius {row.radius_value_text}")
    return ", ".join(details)


def _format_summon(row: SummonRecord) -> str:
    details = [row.summoned_unit_name]
    if row.count_text:
        details.append(f"count {row.count_text}")
    if row.duration_text:
        details.append(f"duration {row.duration_text}")
    if row.controllable is not None:
        details.append("controllable" if row.controllable else "not controllable")
    return ", ".join(details)


def _format_special_value(key: str, value_text: str, is_percentage: int) -> str:
    suffix = "%" if is_percentage and not value_text.endswith("%") else ""
    return f"{_humanize(key)}={value_text}{suffix}"


def _format_scaling_rule(row: HeroScalingRuleRecord, ability: AbilityRecord | None) -> str:
    parts = []
    if ability is not None:
        parts.append(ability.name)
    parts.append(_humanize(row.scaling_kind))
    parts.append(f"from {_humanize(row.source)}")
    parts.append(f"to {_humanize(row.target_stat)}")
    if row.coefficient_text:
        parts.append(f"value {row.coefficient_text}")
    if row.condition_text:
        parts.append(row.condition_text)
    if row.is_permanent:
        parts.append("permanent")
    return ", ".join(parts)


def _format_item_stat(row: ItemOwnerStatRecord) -> str:
    suffix = "%" if row.is_percentage and not row.value_text.endswith("%") else ""
    return f"{_humanize(row.stat)} {row.value_text}{suffix}"


def _format_item_components(
    rows: Sequence[ItemComponentRecord],
    item_by_id: Mapping[int, ItemRecord],
) -> list[str]:
    grouped: dict[str | None, list[str]] = defaultdict(list)
    for row in sorted(rows, key=lambda row: (row.recipe_key or "", row.sort_order, row.component_id)):
        component = item_by_id.get(row.component_id)
        grouped[row.recipe_key].append(component.name if component is not None else str(row.component_id))
    formatted: list[str] = []
    for recipe_key, names in sorted(grouped.items(), key=lambda entry: entry[0] or ""):
        label = f"recipe {recipe_key}" if recipe_key else "base"
        formatted.append(f"{label}: {', '.join(names)}")
    return formatted


def _hero_summary(hero: HeroRecord) -> str:
    parts = [hero.name, hero.primary_attribute or "unknown", hero.attack_type or "unknown"]
    if hero.roles:
        parts.append(hero.roles)
    return " | ".join(parts)


def _ability_summary(ability: AbilityRecord, owner_heroes: Sequence[str], effects: Sequence[str]) -> str:
    parts = [ability.name]
    if owner_heroes:
        parts.append(f"owned by {', '.join(owner_heroes)}")
    if effects:
        parts.append(f"effects: {effects[0]}")
    return " | ".join(parts)


def _item_summary(item: ItemRecord, capabilities: Sequence[str], stats: Sequence[str]) -> str:
    parts = [item.name, f"cost {item.cost}"]
    if item.quality:
        parts.append(item.quality)
    if item.tier is not None:
        parts.append(f"tier {item.tier}")
    if capabilities:
        parts.append(f"capabilities: {', '.join(_humanize(token) for token in capabilities[:3])}")
    elif stats:
        parts.append(f"stats: {stats[0]}")
    return " | ".join(parts)


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _sorted_unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in sorted(str(value).strip() for value in values if str(value).strip()):
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(value)
    return ordered


def _humanize(value: str) -> str:
    return value.replace("_", " ").strip()


def _effect_subject_phrase(subject: str) -> str:
    return {
        "ally": "affects allies",
        "enemy": "affects enemies",
        "self": "affects self",
        "owner": "affects the owner",
        "target": "affects the target",
        "area": "area effect",
        "aura": "aura effect",
        "summon": "affects summons",
    }.get(subject, _humanize(subject))


def _capability_phrases(capabilities: Sequence[str]) -> list[str]:
    phrases: list[str] = []
    for capability in capabilities:
        phrases.append(_capability_phrase(capability))
    return phrases


def _capability_phrase(capability: str) -> str:
    if capability == "mobility":
        return "improves movement and repositioning"
    if capability == "save":
        return "can save allies from danger"
    if capability == "hard_disable":
        return "can fully disable enemies"
    if capability == "summons_units":
        return "summons units"
    if capability.startswith("ally_") and capability.endswith("_buff"):
        return f"buffs allies with {_humanize(capability[5:-5])}"
    if capability.startswith("ally_"):
        return f"helps allies with {_humanize(capability[5:])}"
    if capability.startswith("enemy_") and capability.endswith("_debuff"):
        return f"debuffs enemies with {_humanize(capability[6:-7])}"
    if capability.startswith("enemy_"):
        return f"affects enemies with {_humanize(capability[6:])}"
    return _humanize(capability)


def _describe_targeting(
    behavior: str | None,
    target_team: str | None,
    target_type: str | None = None,
) -> str | None:
    details: list[str] = []
    behavior_tokens = set(_enum_tokens(behavior, "DOTA_ABILITY_BEHAVIOR_"))
    team_tokens = set(_enum_tokens(target_team, "DOTA_UNIT_TARGET_TEAM_"))
    type_tokens = set(_enum_tokens(target_type, "DOTA_UNIT_TARGET_"))

    if "UNIT_TARGET" in behavior_tokens:
        details.append("unit-targeted")
    elif "POINT" in behavior_tokens:
        details.append("point-targeted")
    elif "NO_TARGET" in behavior_tokens:
        details.append("no-target")
    elif "PASSIVE" in behavior_tokens:
        details.append("passive")
    elif "TOGGLE" in behavior_tokens:
        details.append("toggle")

    if "AOE" in behavior_tokens:
        details.append("area-of-effect")
    if "CHANNELLED" in behavior_tokens:
        details.append("channeling")

    if "BOTH" in team_tokens:
        details.append("can target allies and enemies")
    else:
        if "FRIENDLY" in team_tokens:
            details.append("can target allies")
        if "ENEMY" in team_tokens:
            details.append("can target enemies")
    if "CUSTOM" in team_tokens:
        details.append("has custom target rules")

    if "HERO" in type_tokens and "BASIC" in type_tokens:
        details.append("works on heroes and creeps")
    elif "HERO" in type_tokens:
        details.append("works on heroes")
    elif "BASIC" in type_tokens:
        details.append("works on creeps")

    unique_details: list[str] = []
    seen: set[str] = set()
    for detail in details:
        if detail in seen:
            continue
        seen.add(detail)
        unique_details.append(detail)
    return "; ".join(unique_details) if unique_details else None


def _enum_tokens(value: str | None, prefix: str) -> list[str]:
    if not value:
        return []
    tokens: list[str] = []
    for raw_token in value.split("|"):
        token = raw_token.strip()
        if token.startswith(prefix):
            token = token[len(prefix) :]
        if token:
            tokens.append(token)
    return tokens


def _format_number(value: float | int | None) -> str:
    if value is None:
        return "0"
    if isinstance(value, int):
        return str(value)
    if float(value).is_integer():
        return str(int(value))
    return f"{value:g}"
