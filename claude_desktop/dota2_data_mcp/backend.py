from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import json
import re
import sqlite3
import sys
from typing import Any, Iterable


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = REPO_ROOT / "dota2.db"
DEFAULT_MODEL_DIR = Path.home() / ".cache" / "mastra" / "fastembed-models" / "fast-bge-small-en-v1.5"
DEFAULT_MODEL_KEY = "baai/bge-small-en-v1.5::onnx::cls::l2"
DEFAULT_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
DEFAULT_BATCH_SIZE = 64
DEFAULT_MAX_ROWS = 50
MAX_SQL_ROWS = 200
MAX_SEMANTIC_HITS = 50
MAX_QUERY_LENGTH = 2000
ALLOWED_ENTITY_TYPES = {"hero", "ability", "item"}
FTS_STOPWORDS = {
    "a",
    "an",
    "and",
    "abilities",
    "ability",
    "for",
    "help",
    "hero",
    "heroes",
    "how",
    "i",
    "item",
    "items",
    "me",
    "of",
    "that",
    "the",
    "their",
    "them",
    "what",
    "which",
    "who",
    "with",
}
FTS_QUERY_EXPANSIONS = {
    "ally": ["ally", "allies", "teammate", "teammates", "friendly"],
    "allies": ["ally", "allies", "teammate", "teammates", "friendly"],
    "teammate": ["ally", "allies", "teammate", "teammates", "friendly"],
    "teammates": ["ally", "allies", "teammate", "teammates", "friendly"],
    "reposition": ["reposition", "repositioning", "mobility", "movement", "forced", "push"],
    "repositioning": ["reposition", "repositioning", "mobility", "movement", "forced", "push"],
    "stun": ["stun", "stuns", "disable", "disables", "hard"],
    "stuns": ["stun", "stuns", "disable", "disables", "hard"],
}

READ_ONLY_SQL_RE = re.compile(r"^\s*(select|with)\b", re.IGNORECASE | re.DOTALL)
FORBIDDEN_SQL_RE = re.compile(
    r"\b(insert|update|delete|alter|drop|create|replace|attach|detach|pragma|vacuum|reindex|analyze)\b",
    re.IGNORECASE,
)
TABLE_URI_RE = re.compile(r"^dota2-data://schema/table/([A-Za-z0-9_]+)$")


@dataclass(slots=True)
class SearchBackend:
    db_path: Path
    model_dir: Path
    model_key: str = DEFAULT_MODEL_KEY
    query_prefix: str = DEFAULT_QUERY_PREFIX
    batch_size: int = DEFAULT_BATCH_SIZE

    _embedder: Any | None = None
    _embedding_cache: tuple[str, list[tuple[int, bytes]]] | None = None

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def schema_overview_text(self) -> str:
        with self.connect() as connection:
            metadata = connection.execute(
                """
                SELECT extracted_at, dota_patch, hero_count, ability_count, item_count
                FROM metadata
                WHERE id = 1
                """
            ).fetchone()
            tables = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                  AND name NOT LIKE 'sqlite_%'
                  AND name != 'semantic_documents_fts'
                  AND name NOT LIKE 'semantic_documents_fts_%'
                ORDER BY name
                """
            ).fetchall()
            lines = [
                "# Dota 2 SQLite Schema Overview",
                "",
                f"Database path: `{self.db_path}`",
                f"Semantic model key: `{self.model_key}`",
            ]
            if metadata is not None:
                lines.extend(
                    [
                        f"Patch: `{metadata['dota_patch'] or 'unknown'}`",
                        f"Extracted at: `{metadata['extracted_at']}`",
                        (
                            "Core entity counts: "
                            f"heroes={metadata['hero_count']}, "
                            f"abilities={metadata['ability_count']}, "
                            f"items={metadata['item_count']}"
                        ),
                        "",
                    ]
                )
            lines.append("## Tables")
            lines.append("")
            for table_row in tables:
                table_name = table_row["name"]
                count = connection.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
                columns = connection.execute(f'PRAGMA table_info("{table_name}")').fetchall()
                column_bits = [f"{column['name']}:{column['type'] or 'TEXT'}" for column in columns[:8]]
                suffix = " ..." if len(columns) > 8 else ""
                lines.append(f"- `{table_name}`: {count} rows. Columns: {', '.join(column_bits)}{suffix}")
            lines.extend(
                [
                    "",
                    "## Search Guidance",
                    "",
                    "- Use `query_sqlite` for exact counts, joins, filters, and ranked outputs that depend on explicit columns.",
                    "- Use `semantic_search_sqlite` for fuzzy discovery, natural-language intent, rough capability matching, and name variants.",
                    "- When you need precise evidence after semantic recall, run semantic search first and then validate the winning candidates with SQL.",
                    "- Stable tables for exact gameplay semantics include `hero_capabilities`, `item_capabilities`, `ability_effects`, `item_effects`, `hero_scaling_rules`, and `semantic_documents`.",
                ]
            )
            return "\n".join(lines)

    def table_schema_text(self, table_name: str) -> str:
        with self.connect() as connection:
            known_tables = {
                row["name"]
                for row in connection.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                      AND name NOT LIKE 'sqlite_%'
                      AND name != 'semantic_documents_fts'
                      AND name NOT LIKE 'semantic_documents_fts_%'
                    """
                )
            }
            if table_name not in known_tables:
                raise ValueError(f"Unknown table: {table_name}")
            columns = connection.execute(f'PRAGMA table_info("{table_name}")').fetchall()
            indexes = connection.execute(f'PRAGMA index_list("{table_name}")').fetchall()
            foreign_keys = connection.execute(f'PRAGMA foreign_key_list("{table_name}")').fetchall()
            row_count = connection.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
            sample_rows = connection.execute(f'SELECT * FROM "{table_name}" LIMIT 3').fetchall()

        lines = [
            f"# Table `{table_name}`",
            "",
            f"Row count: {row_count}",
            "",
            "## Columns",
            "",
        ]
        for column in columns:
            nullability = "required" if column["notnull"] else "nullable"
            pk = " primary-key" if column["pk"] else ""
            lines.append(
                f"- `{column['name']}` `{column['type'] or 'TEXT'}`: {nullability}{pk}. "
                f"Default={column['dflt_value']!r}"
            )
        if foreign_keys:
            lines.extend(["", "## Foreign Keys", ""])
            for fk in foreign_keys:
                lines.append(
                    f"- `{fk['from']}` -> `{fk['table']}.{fk['to']}` "
                    f"(on_update={fk['on_update']}, on_delete={fk['on_delete']})"
                )
        if indexes:
            lines.extend(["", "## Indexes", ""])
            for index in indexes:
                lines.append(
                    f"- `{index['name']}` unique={bool(index['unique'])} origin={index['origin']} partial={bool(index['partial'])}"
                )
        if sample_rows:
            lines.extend(["", "## Sample Rows", ""])
            for row in sample_rows:
                serializable = {key: _serialize_sql_value(row[key]) for key in row.keys()}
                lines.append(f"- `{json.dumps(serializable, ensure_ascii=False, sort_keys=True)}`")
        return "\n".join(lines)

    def query_examples_text(self) -> str:
        return "\n".join(
            [
                "# Dota 2 Query Examples",
                "",
                "## Exact SQL patterns",
                "",
                "- Find heroes with a capability label:",
                "  `SELECT h.name, hc.capability, a.name AS source_ability FROM hero_capabilities hc JOIN heroes h ON h.id = hc.hero_id JOIN abilities a ON a.id = hc.source_ability_id WHERE hc.capability = 'ally_attack_speed_buff' ORDER BY h.name;`",
                "- Find items that grant mobility:",
                "  `SELECT i.name, ic.capability FROM item_capabilities ic JOIN items i ON i.id = ic.item_id WHERE ic.capability = 'mobility' ORDER BY i.cost DESC, i.name;`",
                "- Inspect semantic documents for one entity type:",
                "  `SELECT entity_type, entity_id, title, summary_text FROM semantic_documents WHERE entity_type = 'hero' ORDER BY title LIMIT 20;`",
                "- Join effect tables for richer semantics:",
                "  `SELECT a.name, ae.subject, ae.effect_domain, ae.direction, ae.value_text FROM ability_effects ae JOIN abilities a ON a.id = ae.ability_id WHERE ae.effect_domain = 'heal' ORDER BY a.name;`",
                "",
                "## Semantic search workflow",
                "",
                "- For fuzzy questions like 'who makes allies tankier', start with `semantic_search_sqlite`.",
                "- Use the returned `lookup_sql` for exact verification or deeper joins.",
                "- If the query asks for counts, maxima, minima, or strict comparisons, verify with SQL before answering.",
            ]
        )

    def list_resources(self) -> list[dict[str, Any]]:
        resources = [
            {
                "uri": "dota2-data://schema/overview",
                "name": "Schema Overview",
                "description": "High-level map of the SQLite schema, row counts, and guidance on when to use SQL versus semantic search.",
                "mimeType": "text/markdown",
            },
            {
                "uri": "dota2-data://recipes/query-examples",
                "name": "Query Recipes",
                "description": "Practical SQL patterns and hybrid search advice for the Dota 2 data model.",
                "mimeType": "text/markdown",
            },
        ]
        with self.connect() as connection:
            tables = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                  AND name NOT LIKE 'sqlite_%'
                  AND name != 'semantic_documents_fts'
                  AND name NOT LIKE 'semantic_documents_fts_%'
                ORDER BY name
                """
            ).fetchall()
        for table in tables:
            name = table["name"]
            resources.append(
                {
                    "uri": f"dota2-data://schema/table/{name}",
                    "name": f"Table: {name}",
                    "description": f"Column, foreign-key, index, and sample-row details for `{name}`.",
                    "mimeType": "text/markdown",
                }
            )
        return resources

    def read_resource(self, uri: str) -> dict[str, Any]:
        if uri == "dota2-data://schema/overview":
            text = self.schema_overview_text()
        elif uri == "dota2-data://recipes/query-examples":
            text = self.query_examples_text()
        else:
            match = TABLE_URI_RE.match(uri)
            if match is None:
                raise ValueError(f"Unknown resource URI: {uri}")
            text = self.table_schema_text(match.group(1))
        return {
            "uri": uri,
            "mimeType": "text/markdown",
            "text": text,
        }

    def query_sqlite(self, sql: str, max_rows: int = DEFAULT_MAX_ROWS) -> dict[str, Any]:
        safe_sql = _normalize_read_only_sql(sql)
        max_rows = max(1, min(max_rows, MAX_SQL_ROWS))
        with self.connect() as connection:
            connection.execute("PRAGMA query_only = ON")
            _install_progress_guard(connection)
            cursor = connection.execute(safe_sql)
            fetched = cursor.fetchmany(max_rows + 1)
            column_names = [column[0] for column in cursor.description or []]
        truncated = len(fetched) > max_rows
        rows = fetched[:max_rows]
        result_rows = [{name: _serialize_sql_value(row[name]) for name in row.keys()} for row in rows]
        return {
            "sql": safe_sql,
            "column_names": column_names,
            "rows": result_rows,
            "row_count_returned": len(result_rows),
            "truncated": truncated,
            "resource_suggestions": ["dota2-data://schema/overview"],
            "execution_notes": [
                "Only read-only SELECT and WITH...SELECT statements are allowed.",
                "If you need a schema reminder, read the schema overview resource before composing another SQL query.",
            ],
        }

    def ensure_semantic_index(self, force_rebuild: bool = False) -> dict[str, Any]:
        embedder = self._get_embedder()
        with self.connect() as connection:
            _create_semantic_support_tables(connection)
            docs = connection.execute(
                """
                SELECT id, source_hash, title, summary_text, content_text
                FROM semantic_documents
                ORDER BY id
                """
            ).fetchall()
            if not docs:
                raise ValueError("semantic_documents is empty. Re-run the extractor first.")

            if force_rebuild:
                connection.execute("DELETE FROM semantic_embeddings WHERE model_key = ?", (self.model_key,))
                connection.execute("DELETE FROM semantic_embedding_models WHERE model_key = ?", (self.model_key,))

            pending = connection.execute(
                """
                SELECT sd.id, sd.source_hash, sd.content_text
                FROM semantic_documents sd
                LEFT JOIN semantic_embeddings se
                    ON se.semantic_document_id = sd.id
                   AND se.model_key = ?
                WHERE se.semantic_document_id IS NULL
                   OR se.content_hash <> sd.source_hash
                ORDER BY sd.id
                """,
                (self.model_key,),
            ).fetchall()

            connection.execute(
                """
                INSERT INTO semantic_embedding_models (
                    model_key,
                    model_path,
                    query_prefix,
                    pooling,
                    dimension,
                    indexed_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(model_key) DO UPDATE SET
                    model_path = excluded.model_path,
                    query_prefix = excluded.query_prefix,
                    pooling = excluded.pooling,
                    dimension = excluded.dimension,
                    indexed_at = excluded.indexed_at
                """,
                (
                    self.model_key,
                    str(self.model_dir),
                    self.query_prefix,
                    "cls",
                    embedder.dimension,
                    _utc_now(),
                ),
            )

            connection.execute(
                """
                DELETE FROM semantic_embeddings
                WHERE model_key = ?
                  AND semantic_document_id NOT IN (SELECT id FROM semantic_documents)
                """,
                (self.model_key,),
            )

            indexed_now = 0
            if pending:
                self._log(
                    f"Indexing {len(pending)} semantic documents into SQLite with model `{self.model_key}`."
                )
                for batch_start in range(0, len(pending), self.batch_size):
                    batch = pending[batch_start : batch_start + self.batch_size]
                    texts = [row["content_text"] for row in batch]
                    embeddings = embedder.embed_corpus(texts)
                    payload = [
                        (
                            int(row["id"]),
                            self.model_key,
                            memoryview(embedding.tobytes()),
                            row["source_hash"],
                            _utc_now(),
                        )
                        for row, embedding in zip(batch, embeddings, strict=False)
                    ]
                    connection.executemany(
                        """
                        INSERT INTO semantic_embeddings (
                            semantic_document_id,
                            model_key,
                            embedding_blob,
                            content_hash,
                            indexed_at
                        ) VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(semantic_document_id, model_key) DO UPDATE SET
                            embedding_blob = excluded.embedding_blob,
                            content_hash = excluded.content_hash,
                            indexed_at = excluded.indexed_at
                        """,
                        payload,
                    )
                    indexed_now += len(payload)

            connection.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS semantic_documents_fts
                USING fts5(
                    title,
                    summary_text,
                    content_text,
                    content = 'semantic_documents',
                    content_rowid = 'id'
                )
                """
            )
            connection.execute("INSERT INTO semantic_documents_fts(semantic_documents_fts) VALUES('rebuild')")
            connection.commit()

            indexed_total = connection.execute(
                "SELECT COUNT(*) FROM semantic_embeddings WHERE model_key = ?",
                (self.model_key,),
            ).fetchone()[0]
        self._embedding_cache = None
        return {
            "model_key": self.model_key,
            "model_path": str(self.model_dir),
            "dimension": embedder.dimension,
            "semantic_documents": len(docs),
            "indexed_total": indexed_total,
            "indexed_now": indexed_now,
            "force_rebuild": force_rebuild,
        }

    def semantic_search(
        self,
        query: str,
        entity_types: list[str] | None = None,
        limit: int = 8,
        min_score: float | None = None,
        mode: str = "hybrid",
        include_preview: bool = True,
    ) -> dict[str, Any]:
        clean_query = query.strip()
        if not clean_query:
            raise ValueError("Query text must not be empty.")
        if len(clean_query) > MAX_QUERY_LENGTH:
            raise ValueError(f"Query text is too long. Maximum length is {MAX_QUERY_LENGTH} characters.")
        if mode not in {"semantic", "hybrid"}:
            raise ValueError("`mode` must be either `semantic` or `hybrid`.")
        if entity_types:
            invalid_entity_types = sorted(set(entity_types) - ALLOWED_ENTITY_TYPES)
            if invalid_entity_types:
                raise ValueError(
                    "Unsupported entity types: " + ", ".join(invalid_entity_types) + ". "
                    "Allowed values are: hero, ability, item."
                )
            entity_types = sorted(set(entity_types))
        limit = max(1, min(limit, MAX_SEMANTIC_HITS))
        self.ensure_semantic_index(force_rebuild=False)
        embedder = self._get_embedder()
        query_vector = embedder.embed_query(clean_query)

        with self.connect() as connection:
            rows = self._load_embedding_rows(connection, entity_types)
            if not rows:
                return {
                    "query": clean_query,
                    "entity_types": entity_types or ["hero", "ability", "item"],
                    "model_key": self.model_key,
                    "mode": mode,
                    "query_instruction_applied": bool(self.query_prefix),
                    "hits": [],
                    "resource_suggestions": ["dota2-data://schema/overview", "dota2-data://recipes/query-examples"],
                }

            np = _lazy_numpy()
            document_ids = np.array([row[0] for row in rows], dtype=np.int64)
            matrix = np.vstack([np.frombuffer(row[1], dtype=np.float32) for row in rows])
            semantic_scores = matrix @ query_vector

            lexical_bonus_by_id: dict[int, float] = {}
            if mode == "hybrid":
                lexical_bonus_by_id = self._compute_lexical_bonus(connection, clean_query, entity_types)

            combined_scores = semantic_scores.copy()
            bonuses = np.array([lexical_bonus_by_id.get(int(doc_id), 0.0) for doc_id in document_ids], dtype=np.float32)
            combined_scores += bonuses

            ranked_indices = combined_scores.argsort()[::-1]
            hits: list[dict[str, Any]] = []
            for index in ranked_indices:
                doc_id = int(document_ids[index])
                semantic_score = float(semantic_scores[index])
                lexical_bonus = float(bonuses[index])
                final_score = float(combined_scores[index])
                if min_score is not None and final_score < min_score:
                    continue
                hit = self._hydrate_document_hit(connection, doc_id)
                hit["semantic_score"] = round(semantic_score, 6)
                hit["lexical_bonus"] = round(lexical_bonus, 6)
                hit["score"] = round(final_score, 6)
                if not include_preview:
                    hit.pop("preview_text", None)
                hits.append(hit)
                if len(hits) >= limit:
                    break

        return {
            "query": clean_query,
            "entity_types": entity_types or ["hero", "ability", "item"],
            "model_key": self.model_key,
            "mode": mode,
            "query_instruction_applied": bool(self.query_prefix),
            "hits": hits,
            "resource_suggestions": ["dota2-data://schema/overview", "dota2-data://recipes/query-examples"],
        }

    def _get_embedder(self) -> Any:
        if self._embedder is None:
            self._embedder = LocalBgeOnnxEmbedder(self.model_dir, self.query_prefix)
        return self._embedder

    def _load_embedding_rows(
        self,
        connection: sqlite3.Connection,
        entity_types: list[str] | None,
    ) -> list[tuple[int, bytes]]:
        filter_key = ",".join(sorted(entity_types or []))
        cache_key = f"{self.model_key}|{filter_key}"
        if self._embedding_cache is not None and self._embedding_cache[0] == cache_key:
            return self._embedding_cache[1]

        params: list[Any] = [self.model_key]
        sql = """
            SELECT sd.id, se.embedding_blob
            FROM semantic_embeddings se
            JOIN semantic_documents sd ON sd.id = se.semantic_document_id
            WHERE se.model_key = ?
        """
        if entity_types:
            placeholders = ", ".join("?" for _ in entity_types)
            sql += f" AND sd.entity_type IN ({placeholders})"
            params.extend(entity_types)
        sql += " ORDER BY sd.id"
        rows = [(int(row["id"]), bytes(row["embedding_blob"])) for row in connection.execute(sql, params)]
        self._embedding_cache = (cache_key, rows)
        return rows

    def _compute_lexical_bonus(
        self,
        connection: sqlite3.Connection,
        query: str,
        entity_types: list[str] | None,
    ) -> dict[int, float]:
        tokens = _fts_tokens(query)
        if not tokens:
            return {}
        match_expression = " OR ".join(tokens)
        params: list[Any] = [match_expression]
        sql = """
            SELECT sd.id, bm25(semantic_documents_fts, 2.0, 1.5, 1.0) AS lexical_rank
            FROM semantic_documents_fts fts
            JOIN semantic_documents sd ON sd.id = fts.rowid
            WHERE semantic_documents_fts MATCH ?
        """
        if entity_types:
            placeholders = ", ".join("?" for _ in entity_types)
            sql += f" AND sd.entity_type IN ({placeholders})"
            params.extend(entity_types)
        sql += " ORDER BY lexical_rank LIMIT 25"
        rows = connection.execute(sql, params).fetchall()
        bonuses: dict[int, float] = {}
        for rank, row in enumerate(rows):
            bonuses[int(row["id"])] = max(0.0, 0.24 - (rank * 0.01))
        return bonuses

    def _hydrate_document_hit(self, connection: sqlite3.Connection, doc_id: int) -> dict[str, Any]:
        row = connection.execute(
            """
            SELECT
                id,
                entity_type,
                entity_id,
                document_kind,
                title,
                summary_text,
                content_text,
                metadata_json,
                source_hash
            FROM semantic_documents
            WHERE id = ?
            """,
            (doc_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Missing semantic document with id {doc_id}")
        metadata = json.loads(row["metadata_json"])
        table_name = {
            "hero": "heroes",
            "ability": "abilities",
            "item": "items",
        }.get(row["entity_type"], "semantic_documents")
        lookup_sql = (
            f"SELECT * FROM {table_name} WHERE id = {int(row['entity_id'])}"
            if table_name != "semantic_documents"
            else f"SELECT * FROM semantic_documents WHERE id = {doc_id}"
        )
        return {
            "semantic_document_id": int(row["id"]),
            "entity_type": row["entity_type"],
            "entity_id": int(row["entity_id"]),
            "document_kind": row["document_kind"],
            "title": row["title"],
            "summary_text": row["summary_text"],
            "internal_name": metadata.get("internal_name"),
            "metadata": metadata,
            "preview_text": _preview_text(row["content_text"]),
            "lookup_sql": lookup_sql,
            "source_hash": row["source_hash"],
        }

    def _log(self, message: str) -> None:
        print(f"[dota2-data-mcp] {message}", file=sys.stderr, flush=True)


class LocalBgeOnnxEmbedder:
    def __init__(self, model_dir: Path, query_prefix: str) -> None:
        self.model_dir = model_dir
        self.query_prefix = query_prefix
        if not self.model_dir.is_dir():
            raise FileNotFoundError(
                f"Embedding model directory not found: {self.model_dir}. "
                "Point DOTA2_DATA_MODEL_DIR at a local BGE ONNX model."
            )
        np = _lazy_numpy()
        ort = _lazy_onnxruntime()
        tokenizer_mod = _lazy_tokenizers()
        self._np = np
        self._tokenizer = tokenizer_mod.Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
        self._session = ort.InferenceSession(
            str(self.model_dir / "model_optimized.onnx"),
            providers=["CPUExecutionProvider"],
        )
        output = self._session.get_outputs()[0]
        shape = output.shape
        self.dimension = int(shape[-1] if shape and shape[-1] else 384)
        self.max_length = _load_max_length(self.model_dir)
        self._input_names = {entry.name for entry in self._session.get_inputs()}

    def embed_query(self, query: str) -> Any:
        text = f"{self.query_prefix}{query}" if self.query_prefix else query
        return self.embed_texts([text])[0]

    def embed_corpus(self, texts: list[str]) -> Any:
        return self.embed_texts(texts)

    def embed_texts(self, texts: list[str]) -> Any:
        if not texts:
            return self._np.zeros((0, self.dimension), dtype=self._np.float32)
        encoded = self._tokenizer.encode_batch(texts)
        max_tokens = min(self.max_length, max(len(item.ids) for item in encoded))
        input_ids = self._np.zeros((len(encoded), max_tokens), dtype=self._np.int64)
        attention_mask = self._np.zeros((len(encoded), max_tokens), dtype=self._np.int64)
        token_type_ids = self._np.zeros((len(encoded), max_tokens), dtype=self._np.int64)

        for row_index, item in enumerate(encoded):
            ids = item.ids[:max_tokens]
            length = len(ids)
            input_ids[row_index, :length] = ids
            attention_mask[row_index, :length] = 1

        feeds: dict[str, Any] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        if "token_type_ids" in self._input_names:
            feeds["token_type_ids"] = token_type_ids
        last_hidden_state = self._session.run(None, feeds)[0]
        cls_vectors = last_hidden_state[:, 0, :]
        norms = self._np.linalg.norm(cls_vectors, axis=1, keepdims=True)
        norms = self._np.maximum(norms, 1e-12)
        return (cls_vectors / norms).astype(self._np.float32)


def _normalize_read_only_sql(sql: str) -> str:
    cleaned = sql.strip()
    if not cleaned:
        raise ValueError("SQL must not be empty.")
    if cleaned.count(";") > 1:
        raise ValueError("Only a single SQL statement is allowed.")
    if ";" in cleaned[:-1]:
        raise ValueError("Embedded semicolons are not allowed.")
    cleaned = cleaned.removesuffix(";").strip()
    if not READ_ONLY_SQL_RE.match(cleaned):
        raise ValueError("Only read-only SELECT or WITH...SELECT statements are allowed.")
    if FORBIDDEN_SQL_RE.search(cleaned):
        raise ValueError("Mutating SQL keywords are not allowed in this tool.")
    return cleaned


def _serialize_sql_value(value: Any) -> Any:
    if value is None or isinstance(value, (int, float, str)):
        return value
    if isinstance(value, bytes):
        preview = value.hex()
        return f"<bytes:{preview[:64]}{'…' if len(preview) > 64 else ''}>"
    if isinstance(value, memoryview):
        return _serialize_sql_value(value.tobytes())
    if isinstance(value, bool):
        return value
    return str(value)


def _preview_text(text: str, length: int = 220) -> str:
    compact = " ".join(text.split())
    if len(compact) <= length:
        return compact
    return compact[: length - 1].rstrip() + "…"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _load_max_length(model_dir: Path) -> int:
    config_path = model_dir / "config.json"
    if not config_path.is_file():
        return 512
    try:
        payload = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return 512
    raw = payload.get("max_position_embeddings")
    if isinstance(raw, int) and raw > 0:
        return raw
    return 512


def _fts_tokens(text: str) -> list[str]:
    tokens = re.findall(r"[A-Za-z0-9_]{2,}", text.lower())
    deduped: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        expanded_tokens = FTS_QUERY_EXPANSIONS.get(token, [token])
        for expanded_token in expanded_tokens:
            if expanded_token in FTS_STOPWORDS or expanded_token in seen:
                continue
            seen.add(expanded_token)
            deduped.append(expanded_token)
            if len(deduped) >= 12:
                return deduped
    return deduped


def _install_progress_guard(connection: sqlite3.Connection, max_callbacks: int = 20000) -> None:
    counter = {"callbacks": 0}

    def guard() -> int:
        counter["callbacks"] += 1
        return 1 if counter["callbacks"] > max_callbacks else 0

    connection.set_progress_handler(guard, 1000)


def _create_semantic_support_tables(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS semantic_embedding_models (
            model_key TEXT PRIMARY KEY,
            model_path TEXT NOT NULL,
            query_prefix TEXT NOT NULL,
            pooling TEXT NOT NULL,
            dimension INTEGER NOT NULL,
            indexed_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS semantic_embeddings (
            semantic_document_id INTEGER NOT NULL,
            model_key TEXT NOT NULL,
            embedding_blob BLOB NOT NULL,
            content_hash TEXT NOT NULL,
            indexed_at TEXT NOT NULL,
            PRIMARY KEY (semantic_document_id, model_key),
            FOREIGN KEY (semantic_document_id) REFERENCES semantic_documents(id) ON DELETE CASCADE,
            FOREIGN KEY (model_key) REFERENCES semantic_embedding_models(model_key) ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_semantic_embeddings_model
        ON semantic_embeddings(model_key)
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_semantic_embeddings_hash
        ON semantic_embeddings(model_key, content_hash)
        """
    )


def _lazy_numpy() -> Any:
    try:
        import numpy
    except ImportError as error:
        raise RuntimeError(
            "numpy is required for local semantic search. "
            "Run the packaged launcher so the vendored Python 3.13 runtime paths are active."
        ) from error
    return numpy


def _lazy_onnxruntime() -> Any:
    try:
        import onnxruntime
    except ImportError as error:
        raise RuntimeError(
            "onnxruntime is required for local semantic search. "
            "Run the packaged launcher so the vendored Python 3.13 runtime paths are active."
        ) from error
    return onnxruntime


def _lazy_tokenizers() -> Any:
    try:
        import tokenizers
    except ImportError as error:
        raise RuntimeError(
            "tokenizers is required for local semantic search. "
            "Run the packaged launcher so the vendored Python 3.13 runtime paths are active."
        ) from error
    return tokenizers
