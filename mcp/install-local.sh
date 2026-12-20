#!/usr/bin/env bash
# Option A: the Nodus MCP server locally (Mac/Linux) for Claude Desktop, Claude Code or Codex – uses your nodusctl node list
# (~/.config/nodectl/nodes.json) and your SSH access. No server, no open port.
#   bash mcp/install-local.sh            create the venv, install mcp, print the config snippets
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${NODECTL_MCP_VENV:-$HOME/.nodectl-mcp}"
[[ -x "$VENV/bin/python" ]] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade "mcp>=1.10,<3"
CONF="${NCTL_CONFIG:-$HOME/.config/nodectl/nodes.json}"
"$VENV/bin/python" "$HERE/nodectl_mcp.py" --config "$CONF" check >/dev/null 2>&1 && reach=true || reach=false
python3 - "$VENV/bin/python" "$HERE/nodectl_mcp.py" "$CONF" "$reach" <<'PY'
import json, sys
py, server, conf, reach = sys.argv[1:]
desktop = {"mcpServers": {"nodus": {"command": py, "args": [server, "--config", conf]}}}
codex = "\n".join(["[mcp_servers.nodus]", f"command = {json.dumps(py)}",
                   f"args = {json.dumps([server, '--config', conf])}"])
print(json.dumps({"ok": True, "command": "install-local", "data": {
    "python": py, "server": server, "nodes_config": conf, "all_nodes_reachable": reach == "true",
    "claude_desktop": {"file": "~/Library/Application Support/Claude/claude_desktop_config.json (macOS)",
                       "merge": desktop},
    "claude_code": f"claude mcp add nodus -- {py} {server} --config {conf}",
    "codex": {"file": "~/.codex/config.toml", "add": codex},
    "check": f"{py} {server} --config {conf} check"}}, ensure_ascii=False, indent=2))
PY
