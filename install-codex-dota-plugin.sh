#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${SCRIPT_DIR}"
MARKETPLACE_ROOT="${REPO_ROOT}/local-marketplace"
MCP_COMMAND="${REPO_ROOT}/claude_desktop/dota2_data_mcp/run_dota2_data_mcp.sh"
DB_PATH="${DOTA2_DATA_DB_PATH:-${REPO_ROOT}/dota2.db}"
MODEL_DIR="${DOTA2_DATA_MODEL_DIR:-${HOME}/.cache/mastra/fastembed-models/fast-bge-small-en-v1.5}"
PYTHON_BIN="${DOTA2_DATA_PYTHON_BIN:-/opt/homebrew/bin/python3.13}"
BATCH_SIZE="${DOTA2_DATA_BATCH_SIZE:-64}"

codex plugin marketplace remove dota2-local >/dev/null 2>&1 || true
codex plugin marketplace add "${MARKETPLACE_ROOT}"

codex mcp remove dota2-data-search >/dev/null 2>&1 || true
codex mcp add dota2-data-search \
  --env "DOTA2_DATA_DB_PATH=${DB_PATH}" \
  --env "DOTA2_DATA_MODEL_DIR=${MODEL_DIR}" \
  --env "DOTA2_DATA_PYTHON_BIN=${PYTHON_BIN}" \
  --env "DOTA2_DATA_BATCH_SIZE=${BATCH_SIZE}" \
  -- "${MCP_COMMAND}"

printf 'Installed Codex marketplace: %s\n' "${MARKETPLACE_ROOT}"
printf 'Installed Codex MCP server: dota2-data-search\n'
printf 'Restart Codex to pick up the changes.\n'
