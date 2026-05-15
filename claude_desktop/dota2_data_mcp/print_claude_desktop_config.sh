#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

PYTHON_BIN="${DOTA2_DATA_PYTHON_BIN:-/opt/homebrew/bin/python3.13}"
DB_PATH="${DOTA2_DATA_DB_PATH:-${REPO_ROOT}/dota2.db}"
MODEL_DIR="${DOTA2_DATA_MODEL_DIR:-${HOME}/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5}"
BATCH_SIZE="${DOTA2_DATA_BATCH_SIZE:-64}"

cat <<JSON
{
  "mcpServers": {
    "dota2-data-search": {
      "command": "${SCRIPT_DIR}/run_dota2_data_mcp.sh",
      "env": {
        "DOTA2_DATA_DB_PATH": "${DB_PATH}",
        "DOTA2_DATA_MODEL_DIR": "${MODEL_DIR}",
        "DOTA2_DATA_PYTHON_BIN": "${PYTHON_BIN}",
        "DOTA2_DATA_BATCH_SIZE": "${BATCH_SIZE}"
      }
    }
  }
}
JSON
