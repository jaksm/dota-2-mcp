#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../../.." && pwd)"

export DOTA2_DATA_DB_PATH="${DOTA2_DATA_DB_PATH:-${REPO_ROOT}/dota2.db}"
export DOTA2_DATA_MODEL_DIR="${DOTA2_DATA_MODEL_DIR:-${HOME}/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5}"
export DOTA2_DATA_PYTHON_BIN="${DOTA2_DATA_PYTHON_BIN:-/opt/homebrew/bin/python3.13}"
export DOTA2_DATA_BATCH_SIZE="${DOTA2_DATA_BATCH_SIZE:-64}"

exec "${REPO_ROOT}/claude_desktop/dota2_data_mcp/run_dota2_data_mcp.sh"
