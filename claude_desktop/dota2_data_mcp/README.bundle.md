<p align="center">
  <img src="assets/dota2-data-mark.svg" alt="Dota 2 Data mark" width="132">
</p>

<h1 align="center">Dota 2 Data MCP Bundle</h1>

<p align="center">
  A self-contained Claude Desktop bundle for searching <code>dota2.db</code> with exact SQL and local semantic retrieval.
</p>

## What Is In This Bundle

- `dota2.db`
  - The extracted Dota 2 SQLite database, including the persisted semantic SQLite index.
- `manifest.json`
  - The Claude Desktop extension manifest used by the `.mcpb` install flow.
- `claude_desktop_config.json`
  - A ready-to-merge config snippet for manual config-based install.
- `claude_desktop/dota2_data_mcp/`
  - The MCP server, launchers, vendored runtime, examples, and packaging files.

## Fastest Install

1. Open Claude Desktop.
2. Go to `Settings > Extensions > Install Extension...`.
3. Select `dota2-data-search.mcpb`.
4. Fill in:
   - a Python 3.13 executable
   - your local ONNX embedding model directory
   - an optional embedding batch size

## What The Server Exposes

- `query_sqlite`
  - Exact read-only SQL over the Dota 2 SQLite dataset.
- `semantic_search_sqlite`
  - Local semantic search over heroes, abilities, and items using the bundled SQLite semantic index.

## Manual Config Install

If you prefer config-based install instead of the `.mcpb` bundle:

1. Open `~/Library/Application Support/Claude/claude_desktop_config.json`.
2. Merge in `claude_desktop_config.json` from this bundle.
3. Restart Claude Desktop.

To regenerate the config file from this unpacked directory:

```bash
./claude_desktop/dota2_data_mcp/print_claude_desktop_config.sh
```

## Runtime Expectations

- Python 3.13
- a local ONNX embedding model directory such as `fast-bge-small-en-v1.5`
- no live Postgres service required

Default values used during packaging:

- Python: `/opt/homebrew/bin/python3.13`
- Model dir: `~/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5`

## Important Files

- `claude_desktop/dota2_data_mcp/manifest.json`
- `claude_desktop/dota2_data_mcp/run_dota2_data_mcp.sh`
- `claude_desktop/dota2_data_mcp/run_dota2_data_mcp_sse.sh`
- `claude_desktop/dota2_data_mcp/sdk_server.py`
- `claude_desktop/dota2_data_mcp/backend.py`
- `claude_desktop/dota2_data_mcp/examples/openai-responses-mcp.example.json`
- `claude_desktop/dota2_data_mcp/examples/anthropic-messages-mcp.example.json`

## Remote MCP Option

This bundle is optimized for local Claude Desktop usage, but the same server also supports SSE transport for remote MCP clients.

Run it with:

```bash
PYTHONPATH="claude_desktop/dota2_data_mcp/vendor/site-packages:$PWD" \
/opt/homebrew/bin/python3.13 -m claude_desktop.dota2_data_mcp.sdk_server \
  --db ./dota2.db \
  --model-dir ~/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5 \
  --transport sse \
  --host 0.0.0.0 \
  --port 8000
```

The remote MCP endpoint is `/sse`.
