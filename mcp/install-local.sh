#!/usr/bin/env bash
# Variante A: nodectl-mcp lokal (Mac/Linux) für Claude Desktop oder Claude Code – nutzt deine nctl-Knotenliste
# (~/.config/nodectl/nodes.json) und deinen SSH-Zugang. Kein Server, kein offener Port.
#   bash mcp/install-local.sh            venv anlegen, mcp installieren, Konfig-Schnipsel ausgeben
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
desktop = {"mcpServers": {"nodectl": {"command": py, "args": [server, "--config", conf]}}}
print(json.dumps({"ok": True, "command": "install-local", "data": {
    "python": py, "server": server, "nodes_config": conf, "all_nodes_reachable": reach == "true",
    "claude_desktop": {"file": "~/Library/Application Support/Claude/claude_desktop_config.json (macOS)",
                       "merge": desktop},
    "claude_code": f"claude mcp add nodectl -- {py} {server} --config {conf}",
    "check": f"{py} {server} --config {conf} check"}}, ensure_ascii=False, indent=2))
PY
