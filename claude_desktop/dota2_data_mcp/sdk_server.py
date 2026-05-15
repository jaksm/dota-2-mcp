from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from mcp.server.fastmcp import FastMCP

from claude_desktop.dota2_data_mcp.backend import (
    DEFAULT_DB_PATH,
    DEFAULT_MAX_ROWS,
    DEFAULT_MODEL_DIR,
    MAX_SEMANTIC_HITS,
    MAX_SQL_ROWS,
    SearchBackend,
)


SERVER_INSTRUCTIONS = (
    "This server exposes a local Dota 2 knowledge base through two complementary tools. "
    "Use `semantic_search_sqlite` first for fuzzy, natural-language, capability-driven, or alias-heavy discovery. "
    "Use `query_sqlite` for exact counts, joins, filters, rankings, and fact verification grounded in explicit columns. "
    "When answering precise gameplay questions, use semantic search to recall likely candidates and then verify them with SQL before making strong claims. "
    "Keep SQL read-only, prefer explicit column lists, add stable ORDER BY clauses, and keep result sets narrow. "
    "If a query asks for exact maxima, minima, counts, or comparisons, do not rely on embeddings alone."
)

EntityType = Literal["hero", "ability", "item"]
TransportType = Literal["stdio", "sse"]


def create_app(backend: SearchBackend, host: str, port: int) -> FastMCP:
    app = FastMCP(
        name="dota2-data-search",
        instructions=SERVER_INSTRUCTIONS,
        host=host,
        port=port,
    )

    @app.tool(
        name="query_sqlite",
        description=(
            "Execute one read-only SQLite SELECT or WITH...SELECT statement against the local Dota 2 database. "
            "Use this for exact answers, aggregations, filters, joins, counts, numeric comparisons, and evidence-backed rankings. "
            "Do not use this tool as a first resort for fuzzy discovery when semantic search would be simpler."
        ),
    )
    def query_sqlite(
        sql: Annotated[
            str,
            Field(
                description=(
                    "A single read-only SQLite statement that starts with SELECT or WITH. "
                    "Use exact table and column names. Prefer explicit column lists and stable ORDER BY clauses. "
                    "Do not send multiple statements, PRAGMA, DDL, or mutation commands."
                )
            ),
        ],
        max_rows: Annotated[
            int,
            Field(
                description=(
                    "Maximum number of result rows to return. "
                    "Use a small value unless you truly need a wider sample."
                ),
                ge=1,
                le=MAX_SQL_ROWS,
            ),
        ] = DEFAULT_MAX_ROWS,
    ) -> dict[str, object]:
        """Run an exact read-only SQL query against the local SQLite database.

        Best for:
        - exact counts and rankings
        - explicit joins across semantic and gameplay tables
        - verifying claims surfaced by semantic search
        - deterministic outputs where every row matters
        """

        return backend.query_sqlite(sql=sql, max_rows=max_rows)

    @app.tool(
        name="semantic_search_sqlite",
        description=(
            "Run local embedding search over heroes, abilities, and items stored in SQLite. "
            "Use this for natural-language retrieval, fuzzy names, approximate concepts, role discovery, and early-stage candidate recall before exact SQL verification."
        ),
    )
    def semantic_search_sqlite(
        query: Annotated[
            str,
            Field(
                description=(
                    "A natural-language search query, fuzzy name, gameplay concept, or intent. "
                    "Examples: 'heroes that buff ally attack speed', 'items that help reposition teammates', 'pudge fat stacking'."
                ),
                min_length=1,
            ),
        ],
        entity_types: Annotated[
            list[EntityType] | None,
            Field(
                description=(
                    "Optional entity-type filter. "
                    "Leave unset to search across heroes, abilities, and items together."
                )
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(
                description="Maximum number of ranked semantic matches to return.",
                ge=1,
                le=MAX_SEMANTIC_HITS,
            ),
        ] = 8,
        min_score: Annotated[
            float | None,
            Field(
                description=(
                    "Optional minimum final score threshold after semantic similarity and lexical bonus are combined. "
                    "Leave unset unless you want to prune weak matches aggressively."
                )
            ),
        ] = None,
        mode: Annotated[
            Literal["semantic", "hybrid"],
            Field(
                description=(
                    "`semantic` uses embeddings only. "
                    "`hybrid` adds a lexical FTS bonus that helps with exact names, abbreviations, and short aliases."
                )
            ),
        ] = "hybrid",
        include_preview: Annotated[
            bool,
            Field(
                description=(
                    "Whether to include a short preview of the indexed text for each hit."
                )
            ),
        ] = True,
    ) -> dict[str, object]:
        """Run semantic retrieval over the local Dota 2 knowledge base.

        Best for:
        - fuzzy gameplay questions
        - concept and capability lookup
        - name variants and abbreviations
        - candidate generation before exact SQL verification
        """

        return backend.semantic_search(
            query=query,
            entity_types=entity_types,
            limit=limit,
            min_score=min_score,
            mode=mode,
            include_preview=include_preview,
        )

    @app.resource(
        "dota2-data://schema/overview",
        name="Schema Overview",
        description=(
            "High-level schema guide, table counts, and advice on when to use exact SQL versus semantic search."
        ),
        mime_type="text/markdown",
    )
    def schema_overview() -> str:
        return backend.schema_overview_text()

    @app.resource(
        "dota2-data://recipes/query-examples",
        name="Query Recipes",
        description=(
            "Practical SQL patterns and hybrid retrieval guidance for the Dota 2 SQLite model."
        ),
        mime_type="text/markdown",
    )
    def query_examples() -> str:
        return backend.query_examples_text()

    @app.resource(
        "dota2-data://schema/table/{table_name}",
        name="Table Schema",
        description=(
            "Column, foreign-key, index, and sample-row details for one SQLite table."
        ),
        mime_type="text/markdown",
    )
    def table_schema(
        table_name: Annotated[
            str,
            Field(
                description="Exact SQLite table name to inspect."
            ),
        ],
    ) -> str:
        return backend.table_schema_text(table_name)

    return app


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Run the Dota 2 data MCP server over stdio or SSE.")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to the SQLite database.")
    parser.add_argument(
        "--model-dir",
        default=str(DEFAULT_MODEL_DIR),
        help="Path to the local embedding model directory.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=64,
        help="Batch size to use when building or refreshing semantic embeddings in SQLite.",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "sse"),
        default="stdio",
        help="Transport to run: stdio for local clients, sse for remote HTTP clients.",
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind host for SSE mode.")
    parser.add_argument("--port", type=int, default=8000, help="Bind port for SSE mode.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    backend = SearchBackend(
        db_path=Path(args.db).expanduser().resolve(),
        model_dir=Path(args.model_dir).expanduser().resolve(),
        batch_size=args.batch_size,
    )
    app = create_app(backend, host=args.host, port=args.port)
    app.run(transport=args.transport)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
