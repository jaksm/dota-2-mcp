from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path
import json
import sys
from typing import Any

from claude_desktop.dota2_data_mcp.backend import (
    DEFAULT_DB_PATH,
    DEFAULT_MAX_ROWS,
    DEFAULT_MODEL_DIR,
    MAX_SEMANTIC_HITS,
    MAX_SQL_ROWS,
    SearchBackend,
)


SERVER_NAME = "dota2-data-search"
SERVER_TITLE = "Dota 2 Data Search"
SERVER_VERSION = "0.1.0"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2024-11-05")

SERVER_INSTRUCTIONS = (
    "This server provides two complementary capabilities over a local Dota 2 SQLite database. "
    "Use `semantic_search_sqlite` first when the user asks a fuzzy, natural-language, or concept-driven question "
    "such as role discovery, capability matching, approximate synonyms, or partial names. "
    "Use `query_sqlite` when you need exact counts, joins, filters, rankings, numeric comparisons, or proof from specific columns. "
    "If you are unsure which tables exist, read `dota2://schema/overview` before writing SQL. "
    "After semantic search surfaces promising heroes, abilities, or items, validate exact facts with SQL before making strong claims. "
    "Keep SQL read-only, prefer explicit column lists, add stable ORDER BY clauses for list answers, and keep result sets tight with `max_rows`."
)


QUERY_SQLITE_TOOL = {
    "name": "query_sqlite",
    "title": "Read-Only SQLite Query",
    "description": (
        "Execute a single read-only SQLite SELECT or WITH...SELECT statement against the local Dota 2 database. "
        "Use this for exact answers, aggregations, joins, counts, filters, and evidence-backed rankings. "
        "Do not use this tool for fuzzy discovery when a natural-language semantic search would be simpler."
    ),
    "annotations": {
        "title": "Read-Only SQLite Query",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "inputSchema": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "sql": {
                "type": "string",
                "description": (
                    "A single read-only SQLite statement that starts with SELECT or WITH. "
                    "Use exact table and column names from the schema resources. "
                    "Prefer explicit column lists and stable ORDER BY clauses. "
                    "Do not send multiple statements, DDL, PRAGMA, or mutation commands."
                ),
            },
            "max_rows": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_SQL_ROWS,
                "default": DEFAULT_MAX_ROWS,
                "description": (
                    "Safety cap for returned rows. "
                    "The server will fetch at most this many rows plus one extra row internally to detect truncation."
                ),
            },
        },
        "required": ["sql"],
    },
    "outputSchema": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "sql": {
                "type": "string",
                "description": "The normalized SQL statement that was executed after basic read-only validation."
            },
            "column_names": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Column names in the same order as the result set."
            },
            "rows": {
                "type": "array",
                "description": "Query result rows serialized as JSON-friendly objects.",
                "items": {
                    "type": "object",
                    "additionalProperties": {
                        "oneOf": [
                            {"type": "string"},
                            {"type": "number"},
                            {"type": "integer"},
                            {"type": "boolean"},
                            {"type": "null"},
                        ]
                    },
                },
            },
            "row_count_returned": {
                "type": "integer",
                "description": "How many rows are included in `rows`."
            },
            "truncated": {
                "type": "boolean",
                "description": "True when more rows existed than were returned because `max_rows` was reached."
            },
            "resource_suggestions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Helpful resources to read next if the query needs schema context or examples."
            },
            "execution_notes": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Lightweight operational notes about server-side guardrails and next-step guidance."
            },
        },
        "required": [
            "sql",
            "column_names",
            "rows",
            "row_count_returned",
            "truncated",
            "resource_suggestions",
            "execution_notes",
        ],
    },
}

SEMANTIC_SEARCH_TOOL = {
    "name": "semantic_search_sqlite",
    "title": "Semantic Search Over Dota 2 Entities",
    "description": (
        "Run local embedding search over the SQLite-backed Dota 2 semantic document layer. "
        "Use this for natural-language retrieval, fuzzy names, approximate concepts, capability-oriented questions, "
        "and early-stage candidate discovery before exact SQL verification."
    ),
    "annotations": {
        "title": "Semantic Search Over Dota 2 Entities",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "inputSchema": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "query": {
                "type": "string",
                "description": (
                    "A natural-language search query, fuzzy name, or gameplay concept. "
                    "Examples: 'heroes that buff ally attack speed', 'items that help reposition teammates', 'pudge fat stacking'."
                ),
            },
            "entity_types": {
                "type": "array",
                "description": (
                    "Optional entity-type filter. "
                    "Omit this when you want the best candidates across heroes, abilities, and items."
                ),
                "items": {"type": "string", "enum": ["hero", "ability", "item"]},
                "uniqueItems": True,
            },
            "limit": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_SEMANTIC_HITS,
                "default": 8,
                "description": "Maximum number of ranked semantic matches to return."
            },
            "min_score": {
                "type": "number",
                "description": (
                    "Optional minimum final score threshold after semantic similarity and any lexical bonus are combined. "
                    "Leave unset unless you want to aggressively prune weaker matches."
                ),
            },
            "mode": {
                "type": "string",
                "enum": ["semantic", "hybrid"],
                "default": "hybrid",
                "description": (
                    "Search strategy. `semantic` uses embeddings only. "
                    "`hybrid` adds a small lexical FTS bonus that helps with exact hero/item/ability names and abbreviations."
                ),
            },
            "include_preview": {
                "type": "boolean",
                "default": True,
                "description": "Whether to include a short content preview for each hit."
            },
        },
        "required": ["query"],
    },
    "outputSchema": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "query": {"type": "string", "description": "The original natural-language query."},
            "entity_types": {
                "type": "array",
                "items": {"type": "string", "enum": ["hero", "ability", "item"]},
                "description": "The entity-type scope actually searched."
            },
            "model_key": {
                "type": "string",
                "description": "Identifier for the local embedding model and pooling strategy used by the index."
            },
            "mode": {
                "type": "string",
                "enum": ["semantic", "hybrid"],
                "description": "The ranking mode used for this search."
            },
            "query_instruction_applied": {
                "type": "boolean",
                "description": "Whether a retrieval-specific BGE query prefix was added before embedding the query."
            },
            "hits": {
                "type": "array",
                "description": "Ranked semantic matches ordered from strongest to weakest.",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "semantic_document_id": {"type": "integer", "description": "Primary key in `semantic_documents`."},
                        "entity_type": {"type": "string", "enum": ["hero", "ability", "item"]},
                        "entity_id": {"type": "integer", "description": "Primary key of the canonical hero, ability, or item row."},
                        "document_kind": {"type": "string", "description": "Kind of semantic document, currently `profile`."},
                        "title": {"type": "string", "description": "Human-readable entity title."},
                        "summary_text": {"type": "string", "description": "Compact summary text carried by the semantic document."},
                        "internal_name": {
                            "type": ["string", "null"],
                            "description": "Valve-style internal identifier when available, such as `antimage_blink` or `item_force_staff`."
                        },
                        "metadata": {
                            "type": "object",
                            "description": "Structured document metadata from SQLite, useful for follow-up SQL joins or filtering."
                        },
                        "preview_text": {
                            "type": "string",
                            "description": "Short preview of the indexed content that matched the query."
                        },
                        "lookup_sql": {
                            "type": "string",
                            "description": "A ready-to-run exact SQL lookup for this entity, suitable for verification or deeper joins."
                        },
                        "source_hash": {
                            "type": "string",
                            "description": "Hash of the canonical semantic document content used to build the embedding row."
                        },
                        "semantic_score": {
                            "type": "number",
                            "description": "Pure embedding similarity score before lexical adjustments."
                        },
                        "lexical_bonus": {
                            "type": "number",
                            "description": "Extra hybrid-search bonus from the SQLite FTS layer."
                        },
                        "score": {
                            "type": "number",
                            "description": "Final ranking score after combining semantic similarity and any lexical bonus."
                        },
                    },
                    "required": [
                        "semantic_document_id",
                        "entity_type",
                        "entity_id",
                        "document_kind",
                        "title",
                        "summary_text",
                        "internal_name",
                        "metadata",
                        "lookup_sql",
                        "source_hash",
                        "semantic_score",
                        "lexical_bonus",
                        "score",
                    ],
                },
            },
            "resource_suggestions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Helpful follow-up schema or recipe resources."
            },
        },
        "required": [
            "query",
            "entity_types",
            "model_key",
            "mode",
            "query_instruction_applied",
            "hits",
            "resource_suggestions",
        ],
    },
}


class McpServer:
    def __init__(self, backend: SearchBackend) -> None:
        self.backend = backend
        self.initialized = False

    def run(self) -> int:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as error:
                self._write_error(None, -32700, f"Invalid JSON: {error}")
                continue

            if isinstance(message, list):
                responses = [self._handle_message(item) for item in message]
                payload = [response for response in responses if response is not None]
                if payload:
                    self._write(payload)
                continue

            response = self._handle_message(message)
            if response is not None:
                self._write(response)
        return 0

    def _handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        request_id = message.get("id")
        params = message.get("params") or {}

        if method == "initialize":
            client_version = params.get("protocolVersion")
            protocol_version = client_version if client_version in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
            return self._response(
                request_id,
                {
                    "protocolVersion": protocol_version,
                    "serverInfo": {
                        "name": SERVER_NAME,
                        "title": SERVER_TITLE,
                        "version": SERVER_VERSION,
                    },
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "instructions": SERVER_INSTRUCTIONS,
                },
            )

        if method == "notifications/initialized":
            self.initialized = True
            return None

        if method == "ping":
            return self._response(request_id, {})

        if method == "tools/list":
            return self._response(request_id, {"tools": [QUERY_SQLITE_TOOL, SEMANTIC_SEARCH_TOOL]})

        if method == "tools/call":
            return self._response(request_id, self._call_tool(params))

        if method == "resources/list":
            return self._response(request_id, {"resources": self.backend.list_resources()})

        if method == "resources/read":
            uri = params.get("uri")
            if not isinstance(uri, str):
                return self._tool_like_error_response(
                    request_id,
                    -32602,
                    "resources/read requires a string `uri` parameter.",
                )
            resource = self.backend.read_resource(uri)
            return self._response(request_id, {"contents": [resource]})

        if method == "notifications/cancelled":
            return None

        return self._error(request_id, -32601, f"Method not found: {method}")

    def _call_tool(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str):
            return _tool_error("Tool call requires string field `name`.")
        if not isinstance(arguments, dict):
            return _tool_error("Tool call requires object field `arguments`.")

        try:
            if name == "query_sqlite":
                sql = arguments.get("sql")
                max_rows = arguments.get("max_rows", DEFAULT_MAX_ROWS)
                if not isinstance(sql, str):
                    return _tool_error("`sql` must be a string.")
                if not isinstance(max_rows, int):
                    return _tool_error("`max_rows` must be an integer.")
                payload = self.backend.query_sqlite(sql=sql, max_rows=max_rows)
                return _tool_success(
                    payload,
                    f"Returned {payload['row_count_returned']} row(s) from read-only SQLite query."
                    + (" Results were truncated." if payload["truncated"] else ""),
                )

            if name == "semantic_search_sqlite":
                query = arguments.get("query")
                entity_types = arguments.get("entity_types")
                limit = arguments.get("limit", 8)
                min_score = arguments.get("min_score")
                mode = arguments.get("mode", "hybrid")
                include_preview = arguments.get("include_preview", True)

                if not isinstance(query, str):
                    return _tool_error("`query` must be a string.")
                if entity_types is not None and (
                    not isinstance(entity_types, list) or not all(isinstance(item, str) for item in entity_types)
                ):
                    return _tool_error("`entity_types` must be an array of strings when provided.")
                if not isinstance(limit, int):
                    return _tool_error("`limit` must be an integer.")
                if min_score is not None and not isinstance(min_score, (int, float)):
                    return _tool_error("`min_score` must be numeric when provided.")
                if not isinstance(mode, str):
                    return _tool_error("`mode` must be a string.")
                if not isinstance(include_preview, bool):
                    return _tool_error("`include_preview` must be a boolean.")

                payload = self.backend.semantic_search(
                    query=query,
                    entity_types=entity_types,
                    limit=limit,
                    min_score=float(min_score) if min_score is not None else None,
                    mode=mode,
                    include_preview=include_preview,
                )
                return _tool_success(
                    payload,
                    f"Semantic search returned {len(payload['hits'])} hit(s) for query `{payload['query']}`.",
                )

            return _tool_error(f"Unknown tool: {name}")
        except Exception as error:  # noqa: BLE001
            return _tool_error(str(error))

    def _response(self, request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": result,
        }

    def _error(self, request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": code,
                "message": message,
            },
        }

    def _tool_like_error_response(self, request_id: Any, code: int, message: str) -> dict[str, Any]:
        return self._error(request_id, code, message)

    def _write(self, payload: dict[str, Any] | list[dict[str, Any]]) -> None:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
        sys.stdout.flush()

    def _write_error(self, request_id: Any, code: int, message: str) -> None:
        self._write(self._error(request_id, code, message))


def _tool_success(structured: dict[str, Any], text_summary: str) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": text_summary}],
        "structuredContent": structured,
        "isError": False,
    }


def _tool_error(message: str) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": message}],
        "isError": True,
    }


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Run the local Dota 2 data MCP server for Claude Desktop.")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to the SQLite database.")
    parser.add_argument(
        "--model-dir",
        default=str(DEFAULT_MODEL_DIR),
        help="Path to the local BGE ONNX model directory.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=64,
        help="Batch size to use when building or refreshing semantic embeddings in SQLite.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    backend = SearchBackend(
        db_path=Path(args.db).expanduser().resolve(),
        model_dir=Path(args.model_dir).expanduser().resolve(),
        batch_size=args.batch_size,
    )
    server = McpServer(backend)
    return server.run()


if __name__ == "__main__":
    raise SystemExit(main())
