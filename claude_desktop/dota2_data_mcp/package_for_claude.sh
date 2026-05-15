#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
DIST_DIR="${REPO_ROOT}/dist"
PACKAGE_ROOT="${DIST_DIR}/dota2-data-claude-mcp"
ARCHIVE_PATH="${DIST_DIR}/dota2-data-claude-mcp.zip"
MCPB_PATH="${DIST_DIR}/dota2-data-search.mcpb"

mkdir -p "${DIST_DIR}"
rm -rf "${PACKAGE_ROOT}"
mkdir -p "${PACKAGE_ROOT}"

cp -R "${REPO_ROOT}/claude_desktop" "${PACKAGE_ROOT}/claude_desktop"
cp "${REPO_ROOT}/dota2.db" "${PACKAGE_ROOT}/dota2.db"
cp "${SCRIPT_DIR}/README.bundle.md" "${PACKAGE_ROOT}/README.md"
cp -R "${SCRIPT_DIR}/assets" "${PACKAGE_ROOT}/assets"
cp "${SCRIPT_DIR}/manifest.json" "${PACKAGE_ROOT}/manifest.json"
find "${PACKAGE_ROOT}" -type d -name "__pycache__" -exec rm -rf {} +
find "${PACKAGE_ROOT}" -type d \( -name "tests" -o -name "test" -o -name "testing" \) -exec rm -rf {} +
find "${PACKAGE_ROOT}" -type d -path "*/vendor/site-packages/*/_examples" -exec rm -rf {} +

"${PACKAGE_ROOT}/claude_desktop/dota2_data_mcp/print_claude_desktop_config.sh" \
  > "${PACKAGE_ROOT}/claude_desktop_config.json"

(
  cd "${PACKAGE_ROOT}"
  rm -f "${MCPB_PATH}"
  zip -qr "${MCPB_PATH}" .
  zip -qr "${ARCHIVE_PATH}" .
)

echo "Created ${MCPB_PATH}"
echo "Created ${ARCHIVE_PATH}"
