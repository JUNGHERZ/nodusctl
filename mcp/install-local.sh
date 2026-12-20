#!/usr/bin/env bash
# Option A: the Nodus MCP server locally (Mac/Linux) for Claude Desktop, Claude Code or Codex – uses your nodusctl node list
# (~/.config/nodectl/nodes.json) and your SSH access. No server, no open port. The same as `nodusctl mcp setup`.
#   bash mcp/install-local.sh            create the Python environment, install mcp, print the client settings
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/../nodusctl" mcp setup
