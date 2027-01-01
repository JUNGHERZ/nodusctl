#!/usr/bin/env bash
# Install nodectl-mcp on a nodectl node (option B: remote connector). Run as root.
#
#   install-mcp.sh [--native | --docker] [--domain mcp.example.com] [--port 8765] [--scope read|operate|full]
#                  [--name <fleet>] [--node <node-name>] [--show-url] [--no-start] [--rebuild]
#   install-mcp.sh --add-node <name> --host <host> [--port 22] [--user nodectl]   connect another node
#   install-mcp.sh --rotate-token                                                 new access token (the old URL stops working)
#   install-mcp.sh --monitor on|off|rotate       status address for monitoring services (own read token, one-time link)
#   install-mcp.sh --uninstall [--purge]
#
# --native  (default) systemd service as user nodectl-mcp, Python venv in /opt/nodectl-mcp,
#           listens on the docker0 address; Traefik forwards through a proxy app.
# --docker  its own container as a nodectl app in the network edge. No docker.sock in the container: as with
#           --native it acts through a gateway key that may only run nodectl commands.
# Output: exactly one JSON object at the end (like nodectl).
set -euo pipefail

VERSION="1.1.2"
MODE=native DOMAIN="" PORT=8765 SCOPE=operate SHOW_URL=0 NO_START=0 PURGE=0 REBUILD=0 VERBUND="" NODE_NAME=""
ADD_NODE="" ADD_HOST="" ADD_PORT=22 ADD_USER=nodectl ACTION=install
while [[ $# -gt 0 ]]; do
  case "$1" in
    --native) MODE=native ;;
    --docker) MODE=docker ;;
    --domain) DOMAIN="$2"; shift ;;
    --port) PORT="$2"; ADD_PORT="$2"; shift ;;
    --scope) SCOPE="$2"; shift ;;
    --name) VERBUND="$2"; shift ;;
    --node) NODE_NAME="$2"; shift ;;
    --show-url) SHOW_URL=1 ;;
    --no-start) NO_START=1 ;;
    --rebuild) REBUILD=1 ;;
    --add-node) ACTION=add-node; ADD_NODE="$2"; shift ;;
    --host) ADD_HOST="$2"; shift ;;
    --user) ADD_USER="$2"; shift ;;
    --uninstall) ACTION=uninstall ;;
    --rotate-token) ACTION=rotate ;;
    --monitor) ACTION=monitor; MONITOR="$2"; shift ;;
    --purge) PURGE=1 ;;
    *) printf '{"ok": false, "command": "install-mcp", "error": {"code": "USAGE", "message": "Unknown option %s"}}\n' "$1"; exit 2 ;;
  esac
  shift
done

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ETC=/etc/nodectl-mcp OPT=/opt/nodectl-mcp SVC=nodectl-mcp APP=nodectl-mcp
LOG=/var/log/nodectl-mcp-install.log
: > "$LOG" 2>/dev/null || LOG=/dev/null

emit() { python3 -c 'import json,sys; print(json.dumps(json.loads(sys.argv[1]), ensure_ascii=False))' "$1"; }
fail() {
  python3 - "$1" "$2" "${3:-}" <<'PY'
import json, sys
e = {"code": sys.argv[1], "message": sys.argv[2]}
if sys.argv[3]: e["hint"] = sys.argv[3]
print(json.dumps({"ok": False, "command": "install-mcp", "error": e}, ensure_ascii=False))
PY
  exit 1
}
ndc() { runuser -u nodectl -- nodectl "$@"; }           # nodectl as its own user (cwd-independent)
ok_json() { python3 -c 'import json,sys; d=json.loads(sys.stdin.read().strip().splitlines()[-1]); sys.exit(0 if d.get("ok") else 1)'; }

[[ $EUID -eq 0 ]] || fail NOT_ROOT "Run as root" "sudo bash install-mcp.sh …"
command -v nodectl >/dev/null && id nodectl >/dev/null 2>&1 || fail NODECTL_MISSING "nodectl is not set up here" "first: nodusctl node init <node>"
[[ "$SCOPE" =~ ^(read|operate|full)$ ]] || fail USAGE "--scope read|operate|full"
[[ "$PORT" =~ ^[0-9]{2,5}$ ]] || fail USAGE "--port expects a number"
[[ -z "$DOMAIN" || "$DOMAIN" =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || fail USAGE "Invalid domain $DOMAIN"
[[ -z "$VERBUND" || "$VERBUND" =~ ^[A-Za-z0-9\ ._-]{1,40}$ ]] || fail USAGE "--name: letters, digits, spaces, . _ - (max. 40)"

# when run again (--rebuild, update) keep the previous node name, else --node or the hostname
if [[ -z "$NODE_NAME" && -f "$ETC/config.json" ]]; then
  NODE_NAME="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("server_node",""))' "$ETC/config.json" 2>/dev/null || true)"
fi
HOSTNAME_S="${NODE_NAME:-$(hostname -s)}"
HOSTNAME_S="$(printf '%s' "$HOSTNAME_S" | tr 'A-Z_' 'a-z-' | tr -cd 'a-z0-9-' | cut -c1-30)"
KEYNAME="mcp-${HOSTNAME_S:-server}"
SSH_PORT="$( (sshd -T 2>/dev/null || true) | awk '/^port /{print $2; exit}')"; SSH_PORT="${SSH_PORT:-22}"
edge_if() {
  local n; n="$(docker network inspect -f '{{index .Options "com.docker.network.bridge.name"}}' edge 2>/dev/null || true)"
  [[ -n "$n" && "$n" != "<no value>" ]] && echo "$n" || echo "br-$(docker network inspect -f '{{.Id}}' edge | cut -c1-12)"
}
ufw_active() { command -v ufw >/dev/null && ufw status 2>/dev/null | grep "Status: active" >/dev/null; }

# --------------------------------------------------------------------------- uninstall
if [[ $ACTION == uninstall ]]; then
  removed=()
  if systemctl list-unit-files "$SVC.service" >/dev/null 2>&1 && [[ -f /etc/systemd/system/$SVC.service ]]; then
    systemctl disable --now "$SVC" >>"$LOG" 2>&1 || true; rm -f "/etc/systemd/system/$SVC.service"; systemctl daemon-reload >>"$LOG" 2>&1 || true; removed+=("systemd")
  fi
  if ndc app show "$APP" 2>/dev/null | ok_json; then ndc app remove "$APP" --confirm "$APP" >>"$LOG" 2>&1 && removed+=("app $APP"); fi
  if ndc gatewaykey ls 2>/dev/null | grep "\"$KEYNAME\"" >/dev/null; then ndc gatewaykey rm "$KEYNAME" --confirm "$KEYNAME" >>"$LOG" 2>&1 && removed+=("gatewaykey $KEYNAME"); fi
  if ufw_active; then ufw status numbered | grep nodectl-mcp >/dev/null && { ufw --force delete allow in on "$(edge_if)" to any port "$PORT" proto tcp >>"$LOG" 2>&1 || true; removed+=("ufw"); }; fi
  docker image rm "nodectl/mcp:$VERSION" >>"$LOG" 2>&1 && removed+=("image nodectl/mcp:$VERSION") || true
  rm -rf "$OPT"; removed+=("$OPT")
  [[ $PURGE -eq 1 ]] && { rm -rf "$ETC"; userdel nodectl-mcp >>"$LOG" 2>&1 || true; removed+=("$ETC" "user nodectl-mcp"); }
  emit "$(python3 -c 'import json,sys; print(json.dumps({"ok": True, "command": "install-mcp.uninstall", "data": {"removed": sys.argv[1:], "kept": [] if "'"$PURGE"'" == "1" else ["/etc/nodectl-mcp (keys, token) – delete with --purge"]}}))' "${removed[@]}")"
  exit 0
fi

[[ -f "$ETC/config.json" || $ACTION == install ]] || fail NOT_INSTALLED "nodectl-mcp is not installed here"

# --------------------------------------------------------------------------- rotate token
if [[ $ACTION == rotate ]]; then
  python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$ETC/token"; chown root:nodectl-mcp "$ETC/token"; chmod 640 "$ETC/token"
  dom="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("http",{}).get("public_host",""))' "$ETC/config.json")"
  [[ -n "$dom" ]] && { umask 077; echo "https://$dom/$(cat "$ETC/token")/mcp" > "$ETC/connector-url"; }
  if [[ -f /etc/systemd/system/$SVC.service ]]; then systemctl restart "$SVC"; else ndc apply "$APP" --force-recreate >>"$LOG" 2>&1 || true; fi
  emit '{"ok": true, "command": "install-mcp.rotate", "data": {"rotated": true, "connector_url": "in /etc/nodectl-mcp/connector-url (readable by root only)", "next": ["Reconnect the connector in Claude with the new URL"]}}'
  exit 0
fi

# --------------------------------------------------------------------------- monitoring endpoint
if [[ $ACTION == monitor ]]; then
  [[ "${MONITOR:-}" =~ ^(on|off|rotate)$ ]] || fail USAGE "--monitor on|off|rotate"
  f="$ETC/monitor-token"
  if [[ $MONITOR == off ]]; then
    rm -f "$f"
    emit '{"ok": true, "command": "install-mcp.monitor", "data": {"monitor": "off", "note": "The status address now answers with 404"}}'
    exit 0
  fi
  if [[ $MONITOR == rotate || ! -f "$f" ]]; then
    python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$f"
  fi
  chown root:nodectl-mcp "$f"; chmod 640 "$f"
  dom="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("http",{}).get("public_host",""))' "$ETC/config.json")"
  [[ -n "$dom" ]] || fail NOT_CONFIGURED "The MCP server has no domain" "install-mcp.sh --docker --domain … --rebuild"
  # the URL contains the token: only via one-time link to the human, never in this output
  link="$(printf 'JSON:  https://%s/status/%s\nPrometheus:  https://%s/status/%s/metrics\n' "$dom" "$(cat "$f")" "$dom" "$(cat "$f")" \
          | ndc link note --title "nodectl monitoring address" --ttl 30 2>/dev/null \
          | python3 -c 'import json,sys; d=json.loads(sys.stdin.read().strip().splitlines()[-1]); print(d["data"]["url"] if d.get("ok") else "")' || true)"
  fp="$(sha256sum "$f" | cut -c1-12)"
  python3 - "$dom" "$link" "$fp" "$MONITOR" <<'PY'
import json, sys
dom, link, fp, mode = sys.argv[1:5]
print(json.dumps({"ok": True, "command": "install-mcp.monitor", "data": {
    "monitor": "on", "rotated": mode == "rotate", "token_fingerprint": "sha256:" + fp,
    "url_pattern": f"https://{dom}/status/<monitor-token>  (Prometheus: …/metrics)",
    "reveal_link": link or None,
    "how": "HTTP 200 = all good, 503 = something needs attention; values cached for 30 s",
    "note": "The user does not see this output: write reveal_link into your reply to them, in full. It shows the address once (valid for 30 min); give it to nobody else and do not open it yourself"}}, ensure_ascii=False))
PY
  exit 0
fi

# --------------------------------------------------------------------------- add another node
if [[ $ACTION == add-node ]]; then
  srv="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("server_node",""))' "$ETC/config.json" 2>/dev/null || true)"
  [[ -n "$srv" ]] && KEYNAME="mcp-$srv"
  [[ "$ADD_NODE" =~ ^[a-z0-9][a-z0-9-]{0,40}$ && -n "$ADD_HOST" ]] || fail USAGE "--add-node <name> --host <host> [--port 22]"
  ks="$(ssh-keyscan -p "$ADD_PORT" -t ed25519 "$ADD_HOST" 2>/dev/null | grep -v '^#' || true)"
  [[ -n "$ks" ]] || fail SSH_FAILED "No SSH host key from $ADD_HOST:$ADD_PORT" "Check host and port"
  grep -qxF "$ks" "$ETC/known_hosts" 2>/dev/null || echo "$ks" >> "$ETC/known_hosts"
  python3 - "$ETC/config.json" "$ADD_NODE" "$ADD_HOST" "$ADD_PORT" "$ADD_USER" "$ETC" <<'PY'
import json, sys
p, name, host, port, user, etc = sys.argv[1:]
c = json.load(open(p))
c["nodes"][name] = {"host": host, "port": int(port), "user": user, "identity": f"{etc}/keys/id_ed25519",
                    "known_hosts": f"{etc}/known_hosts", "gateway": True}
json.dump(c, open(p, "w"), indent=2)
PY
  pub="$(cat "$ETC/keys/id_ed25519.pub")"
  myip="$(curl -s -4 --max-time 5 https://ifconfig.co 2>/dev/null || true)"
  emit "$(python3 - "$ADD_NODE" "$pub" "$KEYNAME" "$SCOPE" "$myip" <<'PY'
import json, sys
node, pub, key, scope, ip = sys.argv[1:]
frm = f" --from {ip}" if ip else ""
print(json.dumps({"ok": True, "command": "install-mcp.add-node", "data": {
  "node": node, "public_key": pub,
  "next": [f"On your computer: echo '{pub}' | nodusctl {node} gatewaykey add {key} --scope {scope}{frm}",
           "Then in the connector: nodes_list(check=true)"],
  "note": "Until the key is added there, the node reports SSH_FAILED."}}))
PY
)"
  exit 0
fi

# --------------------------------------------------------------------------- install
docker network inspect edge >/dev/null 2>&1 || fail EDGE_MISSING "Docker network edge is missing" "nodusctl node init <node> --existing-host"
[[ -f "$SRC/nodectl_mcp.py" ]] || fail FILES_MISSING "nodectl_mcp.py is not next to install-mcp.sh"
if [[ $MODE == docker && -z "$DOMAIN" ]]; then fail USAGE "--docker needs --domain (the container is reachable only through Traefik)"; fi

id nodectl-mcp >/dev/null 2>&1 || useradd --system --home-dir /var/lib/nodectl-mcp --create-home --shell /usr/sbin/nologin nodectl-mcp
MCP_UID="$(id -u nodectl-mcp)" MCP_GID="$(id -g nodectl-mcp)"

install -d -m 755 "$OPT"
install -m 644 "$SRC/nodectl_mcp.py" "$OPT/nodectl_mcp.py"
[[ -f "$SRC/Dockerfile" ]] && install -m 644 "$SRC/Dockerfile" "$OPT/Dockerfile"
for d in "$SRC/skill" "$SRC/../skills/nodus" "$SRC/../skill"; do [[ -f "$d/SKILL.md" ]] && { rm -rf "$OPT/skill"; cp -R "$d" "$OPT/skill"; break; }; done
mkdir -p "$OPT/skill"; printf 'venv\n' > "$OPT/.dockerignore"
chmod -R a+rX "$OPT/skill"; chmod 644 "$OPT/Dockerfile" 2>/dev/null || true   # sources may come with 600 (e.g. from a Mac folder)

install -d -m 750 -o root -g nodectl-mcp "$ETC"
install -d -m 700 -o nodectl-mcp -g nodectl-mcp "$ETC/keys"
if [[ ! -f "$ETC/keys/id_ed25519" ]]; then
  runuser -u nodectl-mcp -- ssh-keygen -q -t ed25519 -N "" -C "nodectl-mcp@$HOSTNAME_S" -f "$ETC/keys/id_ed25519"
fi
[[ -f "$ETC/token" ]] || { python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$ETC/token"; }
chown root:nodectl-mcp "$ETC/token"; chmod 640 "$ETC/token"

# the server reaches this node like any other: SSH with a gateway key that may only run nodectl commands
if [[ $MODE == native ]]; then
  SELF_HOST=127.0.0.1 FROM="127.0.0.1,::1"
else
  SELF_HOST=host.docker.internal
  FROM="$(docker network inspect -f '{{range .IPAM.Config}}{{.Subnet}},{{end}}' edge | sed 's/,$//')"
fi
ndc gatewaykey add "$KEYNAME" --scope "$SCOPE" --from "$FROM" < "$ETC/keys/id_ed25519.pub" >>"$LOG" 2>&1 \
  || fail GATEWAY_FAILED "Could not add the gateway key" "Details: $LOG"

ks="$(ssh-keyscan -p "$SSH_PORT" -t ed25519 127.0.0.1 2>/dev/null | grep -v '^#' | awk '{print $2, $3}' | head -1)"
[[ -n "$ks" ]] || fail SSH_FAILED "sshd on port $SSH_PORT does not answer locally"
hk() { [[ "$SSH_PORT" == 22 ]] && echo "$1" || echo "[$1]:$SSH_PORT"; }
touch "$ETC/known_hosts"
for h in 127.0.0.1 host.docker.internal; do
  line="$(hk "$h") $ks"; grep -qxF "$line" "$ETC/known_hosts" || echo "$line" >> "$ETC/known_hosts"
done
chown root:nodectl-mcp "$ETC/known_hosts"; chmod 640 "$ETC/known_hosts"

BIND="$( (ip -4 -o addr show docker0 2>/dev/null || true) | awk '{print $4}' | cut -d/ -f1 | head -1)"; BIND="${BIND:-172.17.0.1}"
[[ $MODE == docker ]] && BIND=0.0.0.0
python3 - "$ETC/config.json" "$HOSTNAME_S" "$SELF_HOST" "$SSH_PORT" "$ETC" "$BIND" "$PORT" "$DOMAIN" "$VERBUND" <<'PY'
import json, os, sys
p, name, host, sshport, etc, bind, port, domain, verbund = sys.argv[1:]
c = json.load(open(p)) if os.path.exists(p) else {}
if verbund:
    c["name"] = verbund
c["server_node"] = name
nodes = c.setdefault("nodes", {})
nodes[name] = {**nodes.get(name, {}), "host": host, "port": int(sshport), "user": "nodectl",
               "identity": f"{etc}/keys/id_ed25519", "known_hosts": f"{etc}/known_hosts", "gateway": True,
               "description": nodes.get(name, {}).get("description") or "this server"}
c["http"] = {**c.get("http", {}), "bind": bind, "port": int(port), "token_file": f"{etc}/token",
             **({"public_host": domain} if domain else {})}
json.dump(c, open(p, "w"), indent=2)
PY
chown root:nodectl-mcp "$ETC/config.json"; chmod 640 "$ETC/config.json"

started=false
if [[ $MODE == native ]]; then
  if [[ ! -x "$OPT/venv/bin/python" ]]; then
    python3 -m venv "$OPT/venv" >>"$LOG" 2>&1 || { apt-get update -qq >>"$LOG" 2>&1; DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1 apt-get install -y -qq --no-upgrade python3-venv >>"$LOG" 2>&1; python3 -m venv "$OPT/venv" >>"$LOG" 2>&1; } \
      || fail VENV_FAILED "Could not create the Python venv" "apt-get install python3-venv"
  fi
  "$OPT/venv/bin/pip" install -q --upgrade "mcp>=1.10,<3" >>"$LOG" 2>&1 || fail PIP_FAILED "Could not install the package mcp" "Details: $LOG"
  cat > "/etc/systemd/system/$SVC.service" <<EOF
[Unit]
Description=nodectl MCP server (remote connector)
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=nodectl-mcp
Group=nodectl-mcp
ExecStart=$OPT/venv/bin/python $OPT/nodectl_mcp.py --config $ETC/config.json serve --http
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadOnlyPaths=$ETC
ReadWritePaths=/var/lib/nodectl-mcp
Environment=HOME=/var/lib/nodectl-mcp

[Install]
WantedBy=multi-user.target
EOF
  if ufw_active; then
    ufw allow in on "$(edge_if)" to any port "$PORT" proto tcp comment nodectl-mcp >>"$LOG" 2>&1 || true
  fi
  if [[ $NO_START -eq 0 ]]; then
    systemctl daemon-reload && systemctl enable --now "$SVC" >>"$LOG" 2>&1 && systemctl restart "$SVC"
    for _ in $(seq 1 20); do curl -fsS "http://$BIND:$PORT/healthz" >/dev/null 2>&1 && { started=true; break; }; sleep 1; done
    $started || fail START_FAILED "The service does not answer on $BIND:$PORT" "journalctl -u $SVC -n 50"
  fi
  UPSTREAM="http://host.docker.internal:$PORT"
else
  if [[ $REBUILD -eq 1 ]] || ! docker image inspect "nodectl/mcp:$VERSION" >/dev/null 2>&1; then
    docker build -q --build-arg UID="$MCP_UID" --build-arg GID="$MCP_GID" -t "nodectl/mcp:$VERSION" "$OPT" >>"$LOG" 2>&1 || fail BUILD_FAILED "Could not build the image" "Details: $LOG"
  fi
  ndc app add "$APP" --stdin --force >>"$LOG" 2>&1 <<EOF || fail APP_FAILED "Could not create the app $APP" "Details: $LOG"
type = "image"
image = "nodectl/mcp:$VERSION"
user = "$MCP_UID:$MCP_GID"
extra_hosts = ["host.docker.internal:host-gateway"]
command = ["--config", "$ETC/config.json", "serve", "--http"]

[http]
domain = "$DOMAIN"
port = $PORT

[[volume]]
name = "config"
type = "bind"
source = "$ETC"
mount = "$ETC"
readonly = true
backup = false
EOF
  if [[ $NO_START -eq 0 ]]; then ndc apply "$APP" >>"$LOG" 2>&1 && started=true || fail START_FAILED "The app $APP does not start" "nodectl logs $APP"; fi
fi

if [[ -n "$DOMAIN" && $MODE == native ]]; then
  if ndc app show "$APP" 2>/dev/null | ok_json; then force=--force; else force=; fi
  ndc app add "$APP" --type proxy --domain "$DOMAIN" --url "$UPSTREAM" $force >>"$LOG" 2>&1 || fail APP_FAILED "Could not create the proxy app $APP" "Details: $LOG"
  [[ $NO_START -eq 1 ]] || ndc apply "$APP" >>"$LOG" 2>&1 || fail APP_FAILED "Could not apply the proxy app $APP" "Details: $LOG"
fi

URL=""
[[ -n "$DOMAIN" ]] && URL="https://$DOMAIN/$(cat "$ETC/token")/mcp"
[[ -n "$URL" ]] && { umask 077; echo "$URL" > "$ETC/connector-url"; chown root:root "$ETC/connector-url"; chmod 600 "$ETC/connector-url"; }

python3 - "$MODE" "$SCOPE" "$KEYNAME" "$DOMAIN" "$BIND" "$PORT" "$started" "$SHOW_URL" "$URL" "$ETC" "$HOSTNAME_S" "$(ssh-keygen -lf "$ETC/keys/id_ed25519.pub" | awk '{print $2}')" "$VERSION" <<'PY'
import json, sys
mode, scope, key, domain, bind, port, started, show, url, etc, node, fp, version = sys.argv[1:]
data = {"mode": mode, "version": version, "node_name": node, "gateway_key": key, "scope": scope, "key_fingerprint": fp,
        "listen": f"{bind}:{port}" if mode == "native" else f"container nodectl-mcp, port {port} in the network edge",
        "started": started == "true", "domain": domain or None,
        "connector_url": (url if show == "1" else ("in /etc/nodectl-mcp/connector-url (readable by root only)" if url else None)),
        "config": f"{etc}/config.json",
        "next": ([] if domain else ["Without --domain reachable only locally; for claude.ai run again with --domain mcp.<your-domain>"]) +
                (["DNS: point the domain's A record to this server; Traefik gets the certificate on the first request"] if domain else []) +
                (["In Claude: Settings → Connectors → Add custom connector → URL from connector-url"] if url else []) +
                ["More nodes: install-mcp.sh --add-node <name> --host <host> [--port N]"]}
warnings = [{"code": "URL_IS_SECRET", "message": "The connector URL contains the access token – do not share it; new token: install-mcp.sh --rotate-token"}] if url else []
if scope == "full":
    warnings.append({"code": "FULL_SCOPE", "message": "The gateway may read secrets in plain text"})
print(json.dumps({"ok": True, "command": "install-mcp", "data": data, "warnings": warnings}, ensure_ascii=False))
PY
