<p align="center">
  <img src="claude_desktop/dota2_data_mcp/assets/dota2-data-mark.svg" alt="Dota 2 Data mark" width="132">
</p>

<h1 align="center">Dota 2 Data Search</h1>

<p align="center">
  Extract Dota 2 heroes, abilities, items, and derived gameplay signals into SQLite, then query them with SQL, <code>pgvector</code>, or a packaged local MCP server for Claude, ChatGPT, and Codex.
</p>

## What This Repo Gives You

- A repeatable extractor that builds `dota2.db` directly from local Dota 2 VPK data.
- A deterministic semantic document layer derived from heroes, abilities, and items.
- Two search modes:
  - Postgres + `pgvector` for an external vector index.
  - SQLite-native semantic search for local MCP clients.
- A packaged MCP server with:
  - one-click Claude Desktop install via `.mcpb`
  - remote SSE deployment shape for ChatGPT and Claude remote MCP
  - local Codex plugin and `.mcp.json` config

## Quick Start

### Run the hosted Next.js app locally

The repo includes a Vercel-ready Next.js app written in TypeScript. It searches a static JSON export generated from `dota2.db`, so Vercel does not need native SQLite dependencies at request time.

```bash
npm install
npm run export:data
npm run dev
```

Production build:

```bash
npm run build
```

Deploy on Vercel by importing this repo as a Next.js project. The included [vercel.json](vercel.json) uses `npm run build`, which refreshes `data/dota-data.json` when `dota2.db` is available. If Vercel builds from source without the ignored local database file, commit the generated `data/dota-data.json` artifact or provide `DOTA2_DB_PATH` to a database artifact available during build.

The app also exposes a stateless Streamable HTTP MCP endpoint at `/mcp` for MCP clients that support remote HTTP servers. It provides:

- `search_dota_data`
- `get_dota_entity`
- `get_dota_stats`

Example MCP JSON-RPC call:

```bash
curl -s http://localhost:3000/mcp \
  -H 'content-type: application/json' \
  -H 'accept: application/json, text/event-stream' \
  -H 'mcp-protocol-version: 2025-06-18' \
  -H 'mcp-method: tools/call' \
  -H 'mcp-name: search_dota_data' \
  --data '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search_dota_data","arguments":{"query":"how to make Pudge fat","limit":5}}}'
```

The Dota logo asset in [public/dota2-official-logo.png](public/dota2-official-logo.png) is copied from Valve's Dota site CDN path: `https://cdn.steamstatic.com/apps/dota2/images/dota_react/logo.png`.

### 1. Create the database

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python extract.py --verbose
```

That builds `dota2.db` from your local Dota install.

If your VPK is not in the default Steam location:

```bash
.venv/bin/python extract.py \
  --vpk "/path/to/pak01_dir.vpk" \
  --output ./dota2.db \
  --verbose
```

### 2. Choose how you want to search it

| Use case | Path | Notes |
| --- | --- | --- |
| Exact joins, counts, filters | SQLite SQL | Best for deterministic answers and auditing semantic hits |
| External vector search stack | Postgres + `pgvector` | Keeps SQLite as source of truth and rebuilds vectors from `semantic_documents` |
| Local assistant workflow | MCP server over SQLite | Self-contained runtime with read-only SQL and local semantic search |

## Semantic Search Options

### Option A: Postgres + `pgvector`

Install the optional dependencies:

```bash
.venv/bin/pip install -r requirements-semantic.txt
```

Build the vector index:

```bash
.venv/bin/python extract.py semantic-index \
  --sqlite ./dota2.db \
  --pg-dsn "postgresql://localhost/dota2_semantic" \
  --embedding-model "/absolute/path/to/local-embedding-model"
```

Query it:

```bash
.venv/bin/python extract.py semantic-search \
  --pg-dsn "postgresql://localhost/dota2_semantic" \
  --embedding-model "/absolute/path/to/local-embedding-model" \
  --query "items that help allies move faster"
```

Why this path exists:

- `pgvector` is a Postgres extension, not a SQLite extension.
- SQLite remains the canonical extracted database.
- The vector index is rebuildable from `semantic_documents` at any time.

### Option B: Local SQLite semantic search through MCP

The MCP server keeps semantic search inside `dota2.db` by storing:

- `semantic_documents`
- `semantic_embedding_models`
- `semantic_embeddings`

This runtime uses a local ONNX embedding model and exposes:

- `query_sqlite` for exact read-only SQL
- `semantic_search_sqlite` for fuzzy concept-driven retrieval

## Assistant Setup

### Claude Desktop

Build the bundle:

```bash
./claude_desktop/dota2_data_mcp/package_for_claude.sh
```

Artifacts:

- `dist/dota2-data-search.mcpb`
- `dist/dota2-data-claude-mcp.zip`

Install path:

1. Open Claude Desktop.
2. Go to `Settings > Extensions > Install Extension...`.
3. Pick `dist/dota2-data-search.mcpb`.
4. Point the bundle at:
   - a Python 3.13 binary
   - your local ONNX embedding model directory

The detailed integration guide lives in [claude_desktop/dota2_data_mcp/README.md](claude_desktop/dota2_data_mcp/README.md).

### Codex

This repo already includes:

- [.codex-plugin/plugin.json](.codex-plugin/plugin.json)
- [.mcp.json](.mcp.json)
- [local-marketplace/.agents/plugins/marketplace.json](local-marketplace/.agents/plugins/marketplace.json)
- [install-codex-dota-plugin.sh](install-codex-dota-plugin.sh)

Use the packaged stdio server directly, point Codex at `.mcp.json`, or launch Codex through [codex-dota](codex-dota) to start Codex with the Dota MCP server pre-registered for this repo:

```bash
./codex-dota
```

To install it into your global Codex config and plugin marketplace outside this repo session:

```bash
./install-codex-dota-plugin.sh
```

### ChatGPT and Remote Claude MCP

Run the SSE server locally or containerize it:

```bash
PYTHONPATH="claude_desktop/dota2_data_mcp/vendor/site-packages:$PWD" \
/opt/homebrew/bin/python3.13 -m claude_desktop.dota2_data_mcp.sdk_server \
  --db ./dota2.db \
  --model-dir ~/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5 \
  --transport sse \
  --host 0.0.0.0 \
  --port 8000
```

Or build the remote image:

```bash
docker build -f claude_desktop/dota2_data_mcp/Dockerfile.remote -t dota2-data-search-mcp .
```

## Query Examples

Exact SQL:

```sql
SELECT h.name, a.name
FROM heroes h
JOIN hero_capabilities hc ON hc.hero_id = h.id
JOIN abilities a ON a.id = hc.source_ability_id
WHERE hc.capability = 'ally_attack_speed_buff'
ORDER BY h.name;
```

Semantic search prompts:

- `items that help reposition teammates`
- `heroes that buff ally attack speed`
- `abilities that stun enemies`

## Data Model Notes

- The extractor is read-only against the Dota install. It does not modify game files.
- Output is written atomically: a temporary SQLite file is built first and only replaces the target after validation succeeds.
- Every run rebuilds both exact helper tables and semantic helper tables from canonical rows plus preserved raw KV/localization JSON.
- The live VPK layout differs from the original PRD in a few places:
  - source text files are UTF-8, not UTF-16 LE
  - hero abilities live in per-hero files under `scripts/npc/heroes/`
  - neutral item tier data lives in `scripts/npc/neutral_items.txt`
  - English ability and item localization lives in `resource/localization/abilities_english.txt`

## Repo Layout

- `extract.py`: CLI entrypoint
- `dota2_db/`: extraction, derivation, schema, SQLite writer, semantic tooling
- `claude_desktop/dota2_data_mcp/`: MCP runtime, bundle manifest, launchers, remote deployment files
- `tests/`: unit and fixture tests

## Verify

```bash
.venv/bin/python -m unittest discover -s tests -v
```
