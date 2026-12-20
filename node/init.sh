#!/usr/bin/env bash
# nodectl bootstrap for Ubuntu 22.04/24.04. Idempotent: safe to run again.
# Usage (as root): bash init.sh --email you@example.de [--nodectl /tmp/nodectl] [--skill /tmp/nodectl-skill.tgz]
#                 bash init.sh --update [--nodectl …] [--skill …] [--ssh-banner]   nur nodectl + Leitfaden + Hinweise
# Prints one JSON object at the end; human-readable progress goes to stderr.
set -euo pipefail

EMAIL=""; NODECTL_SRC="/tmp/nodectl"; ROOT="/opt/nodectl"; BACKUP_TIME="03:15"
EXISTING=0; NO_FIREWALL=0; NO_SSH=0; NO_UPDATES=0; ALLOW_PORTS=""
SKILL_SRC="/tmp/nodectl-skill.tgz"; UPDATE=0; SSH_BANNER=""; BANNER_REMOVE=0; NODE_DOMAIN=""; PREPARE=0; DURING_MIG=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --email) EMAIL="$2"; shift 2;;
    --nodectl) NODECTL_SRC="$2"; shift 2;;
    --backup-time) BACKUP_TIME="$2"; shift 2;;
    --existing-host) EXISTING=1; NO_FIREWALL=1; NO_SSH=1; NO_UPDATES=1; shift;;
    --prepare) PREPARE=1; shift;;               # Schnellweg: alles vorbereiten, Traefik nur laden (Easypanel läuft weiter)
    --during-migration) DURING_MIG=1; shift;;   # Schnellweg: Easypanel ist pausiert (Traefik aus), noch nicht abgebaut
    --no-firewall) NO_FIREWALL=1; shift;;
    --no-ssh-hardening) NO_SSH=1; shift;;
    --no-auto-updates) NO_UPDATES=1; shift;;
    --allow-port) ALLOW_PORTS="$ALLOW_PORTS $2"; shift 2;;   # Dienst außerhalb Docker, den ufw offen lassen soll
    --skill) SKILL_SRC="$2"; shift 2;;
    --update) UPDATE=1; shift;;          # nur nodectl, Leitfaden und Hinweise aktualisieren
    --domain) NODE_DOMAIN="$2"; shift 2;;  # Name, unter dem nctl den Knoten erreicht (Kandidat für Einmal-Links)
    --ssh-banner) SSH_BANNER=1; shift;;
    --no-ssh-banner) SSH_BANNER=0; BANNER_REMOVE=1; shift;;
    *) echo "{\"ok\":false,\"command\":\"node.init\",\"error\":{\"code\":\"USAGE\",\"message\":\"unknown arg $1\"}}"; exit 2;;
  esac
done

STEPS=()
step() { echo "==> $1" >&2; STEPS+=("$1"); }
fail() { echo "{\"ok\":false,\"command\":\"node.init\",\"error\":{\"code\":\"$1\",\"message\":\"$2\"},\"steps_done\":$(printf '%s\n' "${STEPS[@]:-}" | python3 -c 'import json,sys;print(json.dumps([l for l in sys.stdin.read().splitlines() if l]))')}"; exit 1; }
trap 'fail INTERNAL "Abbruch in Zeile $LINENO"' ERR

[[ $EUID -eq 0 ]] || fail USAGE "init.sh muss als root laufen"
# SSH-Banner: bei neuen Knoten an, bei --existing-host nur auf ausdrücklichen Wunsch (greift in die sshd-Konfiguration ein)
[[ -n "$SSH_BANNER" ]] || { [[ $EXISTING -eq 1 || $NO_SSH -eq 1 || $UPDATE -eq 1 ]] && SSH_BANNER=0 || SSH_BANNER=1; }

# Alles, was nodectl unter $ROOT schreibt ($ROOT selbst gehört root): Ordner und node.toml gehören nodectl
ensure_dirs() {
  install -d -m 755 "$ROOT"
  for d in apps state src files run backup traefik links; do install -d -o nodectl -g nodectl -m 750 "$ROOT/$d"; done
  install -d -o nodectl -g nodectl -m 700 "$ROOT/env" "$ROOT/keys"
  install -d -o nodectl -g nodectl -m 750 "$ROOT/hooks"
  install -d -o nodectl -g nodectl -m 700 "$ROOT/hooks/conf" "$ROOT/hooks/spool" "$ROOT/hooks/spool/inbox" "$ROOT/hooks/spool/tmp" "$ROOT/hooks/pending"
  [[ -f "$ROOT/node.toml" ]] || install -o nodectl -g nodectl -m 640 /dev/null "$ROOT/node.toml"
  chown nodectl:nodectl "$ROOT/node.toml"
}

# Hinweise für Agenten und Menschen: Leitfaden, /AGENTS.md, Login-Meldung, optional SSH-Banner
install_notices() {
  step "Leitfaden (Skill)"
  if [[ -f "$SKILL_SRC" ]]; then
    rm -rf "$ROOT/skill.new" && mkdir -p "$ROOT/skill.new"
    tar xzf "$SKILL_SRC" -C "$ROOT/skill.new" --no-same-owner
    [[ -f "$ROOT/skill.new/SKILL.md" ]] || { d=$(dirname "$(find "$ROOT/skill.new" -name SKILL.md | head -1)"); [[ -n "$d" && "$d" != "." ]] && mv "$d"/*.md "$ROOT/skill.new/"; }
    rm -rf "$ROOT/skill" && mv "$ROOT/skill.new" "$ROOT/skill"
    find "$ROOT/skill" -mindepth 1 -type d -empty -delete
    chmod -R a+rX "$ROOT/skill"
  fi
  step "Hinweise für Agenten (AGENTS.md, Login-Meldung)"
  N="$ROOT/notice"   # gehört nodectl, für alle lesbar (/opt/nodectl selbst gehört root)
  install -d -o nodectl -g nodectl -m 755 "$N"
  runuser -u nodectl -- nodectl notice >/dev/null || fail INTERNAL "nodectl notice fehlgeschlagen"
  for link in /AGENTS.md /root/AGENTS.md /home/nodectl/AGENTS.md; do
    target="$(readlink "$link" 2>/dev/null || true)"
    if [[ ! -e "$link" || "$target" == "$N/AGENTS.md" || "$target" == "$ROOT/AGENTS.md" ]]; then ln -sfn "$N/AGENTS.md" "$link"; fi
  done
  if [[ -d /etc/update-motd.d ]]; then
    printf '#!/bin/sh\n[ -r %s/notice.txt ] && cat %s/notice.txt\n' "$N" "$N" > /etc/update-motd.d/60-nodectl
    chmod 755 /etc/update-motd.d/60-nodectl
  fi
  if [[ $SSH_BANNER -eq 1 ]]; then
    step "SSH-Banner"
    if grep -qiE '^[[:space:]]*Include[[:space:]]+/etc/ssh/sshd_config.d/' /etc/ssh/sshd_config 2>/dev/null; then
      printf 'Banner %s/banner.txt\n' "$N" > /etc/ssh/sshd_config.d/60-nodectl-banner.conf
      if sshd -t 2>/dev/null; then systemctl reload ssh 2>/dev/null || systemctl reload sshd 2>/dev/null || true
      else rm -f /etc/ssh/sshd_config.d/60-nodectl-banner.conf; fail CONFLICT "sshd-Konfiguration mit Banner ungültig – Banner nicht gesetzt"; fi
    fi
  elif [[ $BANNER_REMOVE -eq 1 && -f /etc/ssh/sshd_config.d/60-nodectl-banner.conf ]]; then
    rm -f /etc/ssh/sshd_config.d/60-nodectl-banner.conf; systemctl reload ssh 2>/dev/null || true
  fi
}

# Webhooks: der Empfänger-Container legt Aufträge in hooks/spool/inbox ab; systemd startet sofort `nodectl hook run`
install_hook_units() {
  step "Webhook-Abholung (systemd)"
  cat > /etc/systemd/system/nodectl-hooks.service <<EOF
[Unit]
Description=nodectl: eingegangene Webhooks abholen und deployen

[Service]
Type=oneshot
User=nodectl
Environment=NODECTL_ACTOR=webhook
ExecStart=/usr/local/bin/nodectl hook run
# gestartete Deploy-Jobs laufen weiter, wenn dieser kurze Dienst endet
KillMode=process
EOF
  # dasselbe für den Watchdog (startet Deploys beim Nachschauen)
  install -d /etc/systemd/system/nodectl-watchdog.service.d
  printf '[Service]\nKillMode=process\n' > /etc/systemd/system/nodectl-watchdog.service.d/10-jobs.conf
  cat > /etc/systemd/system/nodectl-hooks.path <<EOF
[Unit]
Description=nodectl: auf Webhook-Auftraege warten

[Path]
DirectoryNotEmpty=$ROOT/hooks/spool/inbox
TriggerLimitIntervalSec=60
TriggerLimitBurst=60

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable --now nodectl-hooks.path >/dev/null 2>&1 || true
}

# Absender-Listen (allow_from): nodectl schreibt run/firewall.json, root setzt die iptables-Regeln (DOCKER-USER)
install_firewall_units() {
  step "Absender-Listen (systemd)"
  cat > /etc/systemd/system/nodectl-firewall.service <<EOF
[Unit]
Description=nodectl: Absender-Listen der Ports (iptables DOCKER-USER)
After=docker.service
Wants=docker.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/nodectl firewall sync

[Install]
WantedBy=multi-user.target
EOF
  cat > /etc/systemd/system/nodectl-firewall.path <<EOF
[Unit]
Description=nodectl: auf geaenderte Absender-Listen warten

[Path]
PathChanged=$ROOT/run/firewall.json

[Install]
WantedBy=multi-user.target
EOF
  cat > /etc/systemd/system/nodectl-firewall.timer <<EOF
[Unit]
Description=nodectl: Absender-Listen regelmaessig pruefen

[Timer]
OnBootSec=20s
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
EOF
  systemctl daemon-reload
  systemctl enable nodectl-firewall.service >/dev/null 2>&1 || true
  systemctl enable --now nodectl-firewall.path nodectl-firewall.timer >/dev/null 2>&1 || true
  systemctl start nodectl-firewall.service >/dev/null 2>&1 || true
}

# Domain für Einmal-Links: vorhandene behalten, sonst den Knotennamen, wenn sein DNS auf diesen Server zeigt
LINK_DOMAIN=""
ensure_link_domain() {
  step "Domain für Einmal-Links"
  if [[ -n "$NODE_DOMAIN" ]]; then runuser -u nodectl -- nodectl config set node_domain "$NODE_DOMAIN" >/dev/null 2>&1 || true; fi
  LINK_DOMAIN=$(runuser -u nodectl -- nodectl config show 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"].get("link_domain") or "")' 2>/dev/null || true)
  if [[ -z "$LINK_DOMAIN" ]]; then
    LINK_DOMAIN=$(runuser -u nodectl -- nodectl config set link_domain auto 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"].get("link_domain") or "")' 2>/dev/null || true)
  else
    runuser -u nodectl -- nodectl config set link_domain "$LINK_DOMAIN" >/dev/null 2>&1 || true   # Router anlegen → Zertifikat sofort
  fi
  export LINK_DOMAIN
}

if [[ $UPDATE -eq 1 ]]; then
  id nodectl >/dev/null 2>&1 && [[ -d "$ROOT" ]] || fail USAGE "nodectl ist hier noch nicht eingerichtet – erst init ohne --update"
  step "Verzeichnisse"
  ensure_dirs
  step "nodectl installieren"
  [[ -f "$NODECTL_SRC" ]] || fail USAGE "nodectl nicht gefunden unter $NODECTL_SRC"
  cp -p /usr/local/bin/nodectl /usr/local/bin/nodectl.prev 2>/dev/null || true
  install -m 755 "$NODECTL_SRC" /usr/local/bin/nodectl
  install_notices
  ensure_link_domain
  install_hook_units
  install_firewall_units
  trap - ERR
  python3 - "$SSH_BANNER" "${STEPS[@]}" <<'PY'
import json, os, socket, subprocess, sys
v = subprocess.run(["nodectl", "version"], capture_output=True, text=True).stdout
try:
    ver = json.loads(v)["data"]["version"]
except Exception:
    ver = None
print(json.dumps({"ok": True, "command": "node.update", "node": socket.gethostname(),
                  "data": {"steps_done": sys.argv[2:], "version": ver, "ssh_banner": sys.argv[1] == "1",
                           "previous": "/usr/local/bin/nodectl.prev",
                           "link_domain": os.environ.get("LINK_DOMAIN") or None,
                           "agent_notice": ["/AGENTS.md", "Login-Meldung (/etc/update-motd.d/60-nodectl)"] + (["SSH-Banner"] if sys.argv[1] == "1" else []),
                           "next": ["nctl <knoten> rules set < regeln.md", "nctl <knoten> status"]}, "warnings": []}))
PY
  exit 0
fi
[[ -n "$EMAIL" ]] || fail USAGE "--email fehlt (für Let's Encrypt)"
. /etc/os-release
[[ "$ID" == "ubuntu" ]] || fail USAGE "Nur Ubuntu wird unterstützt (gefunden: $ID)"

# Easypanel belegt 80/443 und betreibt Swarm – vor jeder Änderung abbrechen und den Weg zeigen
if [[ $PREPARE -eq 1 || $DURING_MIG -eq 1 ]] && [[ $EXISTING -eq 0 ]]; then
  echo '{"ok":false,"command":"node.init","error":{"code":"USAGE","message":"--prepare/--during-migration nur zusammen mit --existing-host"}}'
  exit 2
fi
if [[ $PREPARE -eq 0 && $DURING_MIG -eq 0 ]] && { [[ -d /etc/easypanel ]] || { command -v docker >/dev/null && docker service inspect easypanel >/dev/null 2>&1; }; }; then
  echo '{"ok":false,"command":"node.init","error":{"code":"EASYPANEL_DETECTED","message":"Auf diesem Server läuft Easypanel. init würde mit dessen Traefik um Port 80/443 konkurrieren; es wurde nichts verändert.","hint":"Erst migrieren: nctl node migrate <knoten> inventory → export → uninstall, dann init, dann import --apply"}}'
  exit 1
fi
# Fremde Container auf dem Host? Dann nur mit --existing-host (Firewall, SSH und Updates bleiben unangetastet)
if command -v docker >/dev/null && [[ $EXISTING -eq 0 ]]; then
  FOREIGN=$(docker ps -a --format '{{.Names}} {{.Label "nodectl.app"}} {{.Label "nodectl.system"}}' 2>/dev/null | awk 'NF==1{print $1}' | tr '\n' ' ')
  if [[ -n "$FOREIGN" ]]; then
    echo "{\"ok\":false,\"command\":\"node.init\",\"error\":{\"code\":\"EXISTING_WORKLOAD\",\"message\":\"Auf dem Host laufen Container, die nodectl nicht verwaltet: ${FOREIGN}– es wurde nichts verändert.\",\"hint\":\"init mit --existing-host: lässt Firewall, SSH-Konfiguration und Update-Einstellungen unverändert; fremde Container werden nicht angefasst\"}}"
    exit 1
  fi
fi
if command -v docker >/dev/null && docker ps -a --format '{{.Names}} {{.Label "nodectl.system"}}' 2>/dev/null | grep -qx "traefik"; then
  echo '{"ok":false,"command":"node.init","error":{"code":"NAME_CONFLICT","message":"Es gibt bereits einen fremden Container namens traefik – es wurde nichts verändert.","hint":"Container umbenennen oder entfernen"}}'
  exit 1
fi

port_busy() {  # works without ss/netstat: try to bind the port
  python3 -c "import socket,sys; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('0.0.0.0', int(sys.argv[1])))" "$1" 2>/dev/null && return 1 || return 0
}
OWN_TRAEFIK=0
if command -v docker >/dev/null && docker ps --format '{{.Names}} {{.Label "nodectl.system"}}' 2>/dev/null | grep -qx "traefik traefik"; then OWN_TRAEFIK=1; fi
for p in 80 443; do
  if [[ $PREPARE -eq 0 && $OWN_TRAEFIK -eq 0 ]] && port_busy "$p"; then
    echo "{\"ok\":false,\"command\":\"node.init\",\"error\":{\"code\":\"PORT_IN_USE\",\"message\":\"Port $p ist schon belegt (anderer Webserver?) – es wurde nichts verändert.\",\"hint\":\"sudo ss -ltnp zeigt den Prozess\"}}"
    exit 1
  fi
done
# Dienste außerhalb Docker, die ufw gleich sperren würde (z. B. pm2/Node, NFS, Datenbanken)? Vorher abbrechen.
if [[ $NO_FIREWALL -eq 0 ]] && ! { command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; }; then
  PRE_SSH=$( (sshd -T 2>/dev/null || true) | awk '/^port /{print $2}' | sort -u | tr '\n' ' ')
  EXPOSED=$( (ss -tlnpH 2>/dev/null || true) | python3 -c '
import sys
allowed = set(sys.argv[1].split())
out = set()
for line in sys.stdin:
    f = line.split()
    if len(f) < 4:
        continue
    host, _, port = f[3].rpartition(":")
    proc = f[5] if len(f) > 5 else ""
    if host.startswith(("127.", "[::1]", "::1")) or "%lo" in host or "docker-proxy" in proc or "dockerd" in proc:
        continue
    if port not in allowed:
        out.add(port + (" (" + proc.split(chr(34))[1] + ")" if chr(34) in proc else ""))
print(", ".join(sorted(out)))' "80 443 22 ${PRE_SSH} ${ALLOW_PORTS}")
  if [[ -n "$EXPOSED" ]]; then
    echo "{\"ok\":false,\"command\":\"node.init\",\"error\":{\"code\":\"HOST_SERVICES_EXPOSED\",\"message\":\"Auf dem Host lauschen Dienste außerhalb Docker, die ufw sperren würde: ${EXPOSED} – es wurde nichts verändert.\",\"hint\":\"--allow-port <port> je Dienst, der erreichbar bleiben soll, oder --existing-host / --no-firewall\"}}"
    exit 1
  fi
fi
export DEBIAN_FRONTEND=noninteractive

step "Pakete"
# Nur fehlende Pakete installieren – nie vorhandene aktualisieren – und Ubuntus needrestart abschalten:
# sonst startet apt laufende Dienste neu (z. B. eine produktive Datenbank auf einem bestehenden Server).
export NEEDRESTART_SUSPEND=1 NEEDRESTART_MODE=l
missing_pkgs() { for p in "$@"; do dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "ok installed" || printf '%s ' "$p"; done; }
PKGS="ca-certificates curl gnupg git openssh-client python3"
[[ $NO_FIREWALL -eq 1 ]] || PKGS="$PKGS ufw"
[[ $NO_UPDATES -eq 1 ]] || PKGS="$PKGS unattended-upgrades"
# shellcheck disable=SC2086
MISSING=$(missing_pkgs $PKGS)
if [[ -n "$MISSING" ]]; then
  apt-get update -qq
  # shellcheck disable=SC2086
  apt-get install -y -qq --no-upgrade $MISSING >/dev/null
fi
if ! python3 -c 'import tomllib' 2>/dev/null; then apt-get install -y -qq --no-upgrade python3-tomli >/dev/null; fi  # Ubuntu 22.04

step "Docker"
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -qq
  apt-get install -y -qq --no-upgrade docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin >/dev/null
fi
systemctl enable --now docker >/dev/null

step "User nodectl"
id nodectl >/dev/null 2>&1 || useradd --create-home --shell /bin/bash nodectl
usermod -aG docker nodectl
install -d -m 700 -o nodectl -g nodectl /home/nodectl/.ssh
if [[ -f /root/.ssh/authorized_keys ]]; then
  touch /home/nodectl/.ssh/authorized_keys
  # übernimmt die Admin-Keys von root, ohne bestehende Einträge (z. B. Deploy-Keys) zu verlieren
  sort -u /root/.ssh/authorized_keys /home/nodectl/.ssh/authorized_keys -o /home/nodectl/.ssh/authorized_keys
  chown nodectl:nodectl /home/nodectl/.ssh/authorized_keys; chmod 600 /home/nodectl/.ssh/authorized_keys
fi

step "Verzeichnisse"
ensure_dirs
chmod 700 "$ROOT/env"
touch "$ROOT/audit.log"; chown nodectl:nodectl "$ROOT/audit.log"; chmod 640 "$ROOT/audit.log"

step "nodectl installieren"
[[ -f "$NODECTL_SRC" ]] || fail USAGE "nodectl nicht gefunden unter $NODECTL_SRC"
install -m 755 "$NODECTL_SRC" /usr/local/bin/nodectl

if [[ $NO_SSH -eq 0 ]]; then
step "SSH härten"
cat > /etc/ssh/sshd_config.d/10-nodectl.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
EOF
sshd -t || fail CONFLICT "sshd-Konfiguration ungültig, SSH wurde nicht neu geladen"
systemctl reload ssh 2>/dev/null || systemctl reload sshd
fi

if [[ $NO_FIREWALL -eq 0 ]]; then
step "Firewall"
# SSH-Ports aus der laufenden Konfiguration lesen – sonst sperrt ufw bei Nicht-22-Ports aus
SSH_PORTS=$(sshd -T 2>/dev/null | awk '/^port /{print $2}' | sort -u)
[[ -n "$SSH_PORTS" ]] || SSH_PORTS=22
for p in $SSH_PORTS; do ufw allow "$p"/tcp >/dev/null; done
ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
for p in $ALLOW_PORTS; do ufw allow "$p" >/dev/null; done
ufw --force enable >/dev/null
fi

if [[ $NO_UPDATES -eq 0 ]]; then
step "Automatische Sicherheitsupdates"
echo 'APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";' > /etc/apt/apt.conf.d/20auto-upgrades
fi

step "Traefik"
if docker network inspect edge >/dev/null 2>&1; then
  [[ "$(docker network inspect edge --format '{{index .Labels "nodectl.system"}}')" == "edge" ]] || echo "Hinweis: Netz 'edge' existierte schon (nicht von nodectl) – wird mitbenutzt" >&2
else
  docker network create --label nodectl.system=edge edge >/dev/null
fi
touch "$ROOT/traefik/acme.json"; chmod 600 "$ROOT/traefik/acme.json"
install -d -o nodectl -g nodectl -m 755 "$ROOT/traefik/dynamic"
cat > "$ROOT/traefik/compose.yml" <<EOF
services:
  traefik:
    image: traefik:v3.6
    container_name: traefik
    restart: unless-stopped
    command:
      - --providers.docker=true
      - --providers.docker.exposedbydefault=false
      - --providers.docker.network=edge
      - --entrypoints.web.address=:80
      - --entrypoints.web.http.redirections.entrypoint.to=websecure
      - --entrypoints.web.http.redirections.entrypoint.scheme=https
      - --entrypoints.websecure.address=:443
      - --certificatesresolvers.le.acme.email=${EMAIL}
      - --certificatesresolvers.le.acme.storage=/acme.json
      - --certificatesresolvers.le.acme.httpchallenge.entrypoint=web
      - --providers.file.directory=/dynamic
      - --providers.file.watch=true
    ports: ["80:80", "443:443"]
    extra_hosts:
      - host.docker.internal:host-gateway
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - ./acme.json:/acme.json
      - ./dynamic:/dynamic:ro
    networks: [edge]
    labels:
      nodectl.system: "traefik"
networks:
  edge:
    external: true
EOF
chown -R nodectl:nodectl "$ROOT/traefik"
if [[ $PREPARE -eq 1 ]]; then   # Ports gehören noch Easypanel: nur das Image laden
  docker compose -f "$ROOT/traefik/compose.yml" pull --quiet >/dev/null 2>&1
else
  docker compose -f "$ROOT/traefik/compose.yml" up -d --quiet-pull >/dev/null 2>&1
fi

step "Helper-Image (Backup, Einmal-Links)"
runuser -u nodectl -- /usr/local/bin/nodectl helper build >/dev/null 2>&1 || echo "Helper-Image wird beim ersten Backup gebaut" >&2

step "Backup-Timer"
cat > /etc/systemd/system/nodectl-backup.service <<'EOF'
[Unit]
Description=nodectl backup (alle Apps)
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=nodectl
Environment=NODECTL_ACTOR=timer
ExecStart=/usr/local/bin/nodectl backup run --all --scheduled
EOF
cat > /etc/systemd/system/nodectl-backup.timer <<EOF
[Unit]
Description=nodectl backup täglich

[Timer]
OnCalendar=*-*-* ${BACKUP_TIME}:00
RandomizedDelaySec=20m
Persistent=true

[Install]
WantedBy=timers.target
EOF
step "Messwert-Timer (alle 5 Minuten)"
cat > /etc/systemd/system/nodectl-metrics.service <<'EOF'
[Unit]
Description=nodectl metrics record
After=docker.service

[Service]
Type=oneshot
User=nodectl
Environment=NODECTL_ACTOR=timer
ExecStart=/usr/local/bin/nodectl metrics record
EOF
cat > /etc/systemd/system/nodectl-metrics.timer <<'EOF'
[Unit]
Description=nodectl metrics alle 5 Minuten

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
AccuracySec=30s

[Install]
WantedBy=timers.target
EOF

step "Watchdog (alle 2 Minuten)"
cat > /etc/systemd/system/nodectl-watchdog.service <<'EOF'
[Unit]
Description=nodectl watchdog (kranke Container neu starten)
After=docker.service

[Service]
Type=oneshot
User=nodectl
Environment=NODECTL_ACTOR=watchdog
ExecStart=/usr/local/bin/nodectl watchdog
EOF
cat > /etc/systemd/system/nodectl-watchdog.timer <<'EOF'
[Unit]
Description=nodectl watchdog alle 2 Minuten

[Timer]
OnBootSec=3min
OnUnitActiveSec=2min
AccuracySec=20s

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now nodectl-backup.timer >/dev/null 2>&1
systemctl enable --now nodectl-metrics.timer >/dev/null 2>&1
systemctl enable --now nodectl-watchdog.timer >/dev/null 2>&1

install_notices
ensure_link_domain
install_hook_units
install_firewall_units

trap - ERR
export PREPARE
python3 - "$EMAIL" "$EXISTING" "${STEPS[@]}" <<'PY'
import json, os, socket, subprocess, sys
email, steps = sys.argv[1], sys.argv[3:]
dv = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True).stdout.strip()
print(json.dumps({"ok": True, "command": "node.init", "node": socket.gethostname(),
                  "data": {"steps_done": steps, "docker_version": dv, "acme_email": email,
                           "ssh_user": "nodectl", "existing_host": sys.argv[2] == "1",
                           "link_domain": os.environ.get("LINK_DOMAIN") or "keine – nodectl config set link_domain <domain>", "backup_timer": "täglich, ohne Ziel inaktiv", "metrics_timer": "alle 5 min, 7 Tage Verlauf", "watchdog_timer": "alle 2 min",
                           **({"prepared": True, "traefik": "nur geladen, nicht gestartet (Ports gehören noch Easypanel)"}
                              if os.environ.get("PREPARE") == "1" else {}),
                           "next": (["Umstellung: migrate export --move-data → init --existing-host --during-migration → import --apply → uninstall"]
                                    if os.environ.get("PREPARE") == "1" else ["nctl <knoten> status", "nctl <knoten> backup target set …"])},
                  "warnings": []}))
PY
