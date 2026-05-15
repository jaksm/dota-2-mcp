<p align="center">
  <img src="assets/dota2-data-mark.svg" alt="Dota 2 Data mark" width="132">
</p>

<h1 align="center">Dota 2 Data MCP</h1>

<p align="center">
  A packaged MCP server for exploring <code>dota2.db</code> with exact SQL and local semantic search, ready for Claude Desktop, remote ChatGPT or Claude MCP clients, and Codex.
</p>

## What You Install

This MCP package exposes two complementary tools over the local SQLite dataset:

- `query_sqlite`
  - For exact counts, joins, filters, rankings, and verification queries.
- `semantic_search_sqlite`
  - For concept-driven search over heroes, abilities, and items using a local ONNX embedding model.

The runtime keeps everything self-contained inside `dota2.db`. It does not require a live Postgres or `pgvector` service after packaging.

## Quick Install Matrix

| Target | Install shape | Best when |
| --- | --- | --- |
| Claude Desktop | `.mcpb` bundle | You want the cleanest one-click local install |
| ChatGPT or remote Claude | SSE server | You need a remote HTTP MCP endpoint |
| Codex | `.codex-plugin/plugin.json` or `.mcp.json` | You want the same local server inside Codex |

## Runtime Requirements

- Python 3.13
- `dota2.db` with the semantic SQLite index already built
- a local ONNX embedding model directory such as `fast-bge-small-en-v1.5`
- vendored runtime dependencies under `vendor/site-packages`

Default paths in this repo:

- Python: `/opt/homebrew/bin/python3.13`
- Model dir: `~/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5`

## Claude Desktop Setup

### One-click bundle install

Build the artifacts:

```bash
./claude_desktop/dota2_data_mcp/package_for_claude.sh
```

This creates:

- `dist/dota2-data-search.mcpb`
- `dist/dota2-data-claude-mcp.zip`

Install flow:

1. Open Claude Desktop.
2. Go to `Settings > Extensions > Install Extension...`.
3. Select `dist/dota2-data-search.mcpb`.
4. Fill in:
   - a Python 3.13 executable
   - your local embedding model directory
   - an optional embedding batch size

The bundle manifest is [manifest.json](manifest.json).

### Repo checkout install

If you want a plain config-based setup instead of a bundle:

1. Open `~/Library/Application Support/Claude/claude_desktop_config.json`.
2. Merge in [claude_desktop_config.example.json](claude_desktop_config.example.json).
3. Restart Claude Desktop.

To generate a config snippet with absolute paths for the current checkout:

```bash
./claude_desktop/dota2_data_mcp/print_claude_desktop_config.sh
```

## ChatGPT and Remote Claude Setup

The shared SDK server also supports an SSE transport for remote MCP deployment.

Run it locally:

```bash
PYTHONPATH="claude_desktop/dota2_data_mcp/vendor/site-packages:$PWD" \
/opt/homebrew/bin/python3.13 -m claude_desktop.dota2_data_mcp.sdk_server \
  --db ./dota2.db \
  --model-dir ~/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5 \
  --transport sse \
  --host 0.0.0.0 \
  --port 8000
```

Remote MCP URL:

- `/sse`

Container build:

```bash
docker build -f claude_desktop/dota2_data_mcp/Dockerfile.remote -t dota2-data-search-mcp .
```

Reference files:

- [Dockerfile.remote](Dockerfile.remote)
- [requirements-mcp-runtime.txt](requirements-mcp-runtime.txt)
- [examples/openai-responses-mcp.example.json](examples/openai-responses-mcp.example.json)
- [examples/anthropic-messages-mcp.example.json](examples/anthropic-messages-mcp.example.json)

## Codex Setup

The repo root includes:

- [../../.codex-plugin/plugin.json](../../.codex-plugin/plugin.json)
- [../../.mcp.json](../../.mcp.json)

Both point at the same local stdio launcher used by Claude Desktop.

## Server Entry Points

- [run_dota2_data_mcp.sh](run_dota2_data_mcp.sh)
- [run_dota2_data_mcp_sse.sh](run_dota2_data_mcp_sse.sh)
- [sdk_server.py](sdk_server.py)
- [backend.py](backend.py)

## Resources Exposed to MCP Clients

- `dota2-data://schema/overview`
- `dota2-data://recipes/query-examples`
- `dota2-data://schema/table/<table_name>`

## Packaging Details

The bundle packager stages:

- `claude_desktop/` with the server, launchers, runtime, and docs
- `dota2.db` including the persisted local semantic index
- `manifest.json` for `.mcpb` install
- `claude_desktop_config.json` for manual config-based install
- `assets/` so the packaged README keeps its logo and relative links
