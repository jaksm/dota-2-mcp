#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

PYTHON_BIN="${DOTA2_DATA_PYTHON_BIN:-/opt/homebrew/bin/python3.13}"
DB_PATH="${DOTA2_DATA_DB_PATH:-${REPO_ROOT}/dota2.db}"
MODEL_DIR="${DOTA2_DATA_MODEL_DIR:-${HOME}/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5}"
BATCH_SIZE="${DOTA2_DATA_BATCH_SIZE:-64}"
HOST="${DOTA2_DATA_MCP_HOST:-0.0.0.0}"
PORT="${DOTA2_DATA_MCP_PORT:-8000}"

export PYTHONPATH="${SCRIPT_DIR}/vendor/site-packages:${REPO_ROOT}:${PYTHONPATH:-}"

exec "${PYTHON_BIN}" -m claude_desktop.dota2_data_mcp.sdk_server \
  --db "${DB_PATH}" \
  --model-dir "${MODEL_DIR}" \
  --batch-size "${BATCH_SIZE}" \
  --transport sse \
  --host "${HOST}" \
  --port "${PORT}"
