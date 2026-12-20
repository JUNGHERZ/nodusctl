# nodectl-Konnektor (MCP)

Ein Konnektor für alle Knoten: jedes Werkzeug hat `node`. Der Server spricht die Knoten per SSH an und ruft dort nur
nodectl auf. Er bringt seine Regeln selbst mit (Server-Anweisungen, Ressourcen `nodectl://guide/<thema>`, Prompts
`health_check`, `deploy_github_app`, `plan_easypanel_migration`); dieser Skill ergänzt Abläufe und Erfahrungswissen.

## Varianten
| | A: lokal (stdio) | B: auf einem Server (HTTP) |
|---|---|---|
| Für | Claude Desktop, Claude Code auf deinem Rechner | claude.ai (Web, Handy), mehrere Geräte |
| Zugang zu Knoten | deine nctl-Knotenliste + dein SSH-Schlüssel | eigener Schlüssel, je Knoten als **Gateway-Schlüssel** eingetragen |
| Installation | `bash mcp/install-local.sh` → Konfig-Schnipsel | als root: `bash mcp/install-mcp.sh --domain mcp.<domain>` |
| Offener Port | keiner | nur über Traefik/HTTPS, Zugang per Token |

**B nativ** (Standard): systemd-Dienst `nodectl-mcp` als eigener Benutzer, Python-venv unter `/opt/nodectl-mcp`,
lauscht auf der docker0-Adresse, Traefik leitet die Domain über eine proxy-App weiter.
**B als Container** (`--docker`): eigene nodectl-App `nodectl-mcp` im Netz edge. Bewusst **ohne docker.sock**
(das wäre Root auf dem Host für einen Dienst im Internet): der Durchgriff auf den eigenen Host läuft genauso über einen
Gateway-Schlüssel per SSH (`host.docker.internal`), erlaubt nur aus dem edge-Netz.

## Installation B (Root-Schritt, nur mit OK des Menschen)
1. DNS: `mcp.<domain>` → Server.
2. Dateien auf den Server (nodectl-Repo, Ordner `mcp/` und `skill/`), dann
   `bash mcp/install-mcp.sh --domain mcp.<domain> [--docker] [--scope operate]`.
3. Konnektor-URL liest der Mensch selbst: `cat /etc/nodectl-mcp/connector-url` (enthält das Token – geheim).
   In Claude: Einstellungen → Konnektoren → eigenen Konnektor hinzufügen → URL.
4. Weitere Knoten: auf dem MCP-Server `install-mcp.sh --add-node <name> --host <host> [--port N]` → gibt den
   öffentlichen Schlüssel und den Befehl für deinen Rechner aus:
   `echo '<pubkey>' | nctl <name> gatewaykey add mcp-<server> --scope operate --from <server-ip>`.
5. Prüfen: `nodes_list(check=true)`.
Neues Token: `install-mcp.sh --rotate-token`. Entfernen: `install-mcp.sh --uninstall [--purge]`.

## Gateway-Schlüssel und Scopes
`nodectl gatewaykey add <name> --scope read|operate|full [--from IP/Netz]` (öffentlicher Schlüssel per stdin) trägt einen
Schlüssel mit forced command ein: nur `nodectl …`, keine Shell, kein env, keine Portweiterleitung, Audit-Log mit
`gateway:<name>`. `gatewaykey ls`, `gatewaykey rm <name> --confirm <name>`.
- `read`: nur Befehle, die nichts ändern – echte Grenze.
- `operate` (Standard): alles außer Klartext-Geheimnissen (`env get`, `backup password`) und Schlüsselverwaltung.
  Achtung: Wer Apps definieren darf, kann Container mit beliebigen Mounts starten (≈ Docker-Gruppe). Scopes sind
  Leitplanken für Agenten, keine Sandbox gegen einen gestohlenen Schlüssel.
- `full`: zusätzlich Klartext-Geheimnisse. Für den Konnektor nicht nötig.

## Werkzeuge ↔ nctl
| Werkzeug | entspricht |
|---|---|
| `nodes_list` | `nctl node ls` (+ Erreichbarkeit) |
| `node_status`, `node_doctor`, `node_metrics` | `status`, `doctor`, `metrics` / `metrics history` |
| `apps_list`, `app_get`, `app_logs` | `app ls`, `app show` + `plan`, `logs` |
| `app_define` | `app add --stdin [--force]` + `plan` |
| `app_run` | `deploy`, `apply`, `apply --force-recreate`, `app start/stop`, `rollback`, `app update` (als Job) |
| `app_remove`, `app_adopt`, `app_move` | `app remove`, `app adopt`, `nctl app move` – jeweils Vorschau + `confirm_token` |
| `app_files` | `file ls/get/put/rm` |
| `app_exec` | `app exec` – Vorschau + `confirm_token`, optional `grant_minutes` (max. 60) für weitere Befehle derselben App |
| `app_rename` | `app rename` – Vorschau + `confirm_token` |
| `node_rules` | `rules show` / `rules set` |
| `node_settings` | `config show` / `config set` (link_domain, metrics_retention_days, watchdog, alerts.<name>) |
| `app_webhook` | `hook show/enable/disable/link/rotate` (rotate mit `confirm_token`) |
| `app_repo_approve` | `app approve` – Vorschau + `confirm_token`, startet den Deploy |
| `app_env` | `env ls/check/generate/link/set/rm/copy` (link view/edit mit `confirm_token`; copy auch zwischen Knoten) |
| `backups` | `backup status/ls/target show/run/restore` (restore mit `confirm_token`; `from_node` = älterer Stand vom Knoten vor dem Umzug) |
| `backup_target` | Backup-Ziel: `garage_connect` (Garage-S3 im Verbund), `link` (anderes S3, Einmal-Link), `set` (sftp/local/rsync), `test`, `password_link`, `garage_info` |
| `job_get` | `job status` / `job wait` (Umzüge `move-…` laufen auf dem MCP-Server) |
| `updates_check`, `github_deploy` | `app outdated`; `repokey` + `deploykey ls` |
| `nodectl_read` | jeder lesende Befehl, z. B. `certs ls`, `volume ls`, `port ls`, `audit`, `describe`, `guide` |

Nicht über den Konnektor: `nctl node init/migrate`, `nctl github-key`, `env get --reveal`,
`backup password --reveal` (dafür `backup_target(op="password_link")`), `gatewaykey …`, MCP-Installation.

## Monitoring ohne MCP (Statusadresse)
Für Uptime-Dienste (Uptime Kuma, UptimeRobot, Better Stack, Prometheus) gibt es eine schlanke Statusadresse auf dem
MCP-Server, mit eigenem Lese-Token (getrennt vom Konnektor-Token):
- Einschalten (Root-Schritt auf dem MCP-Server): `install-mcp.sh --monitor on` → `reveal_link` dem Menschen geben, der
  Link zeigt die Adresse einmal. Neues Token: `--monitor rotate`, ausschalten: `--monitor off`.
- `GET https://<mcp-domain>/status/<monitor-token>` → JSON je Knoten (erreichbar, Version, CPU/RAM/Platte, Apps
  laufend/gestoppt/ausgefallen, Zertifikate < 14 Tage, Probleme/Hinweise). **HTTP 200 = alles gut, 503 = Problem** –
  der Monitor prüft nur den Statuscode. `…/metrics` liefert das Prometheus-Format. Alternativ `Authorization: Bearer`.
- Probleme (machen 503): App ausgefallen, Docker/Traefik aus, Platte/RAM/Inodes über der Alarmgrenze, Zertifikat < 7 Tage,
  Knoten nicht erreichbar. Hinweise (bleiben 200): fehlendes Backup-Ziel, tote Container-Reste usw.
- Werte werden 30 s zwischengespeichert (Zertifikate 10 Min.), häufiges Abfragen belastet die Knoten also nicht.

## Zwei getrennte Verbünde in einem Chat
Geht: zwei Konnektoren mit eigenem Namen und eigener URL (claude.ai: zwei eigene Konnektoren; Claude Desktop: zwei
Einträge unter `mcpServers` mit je eigener `--config`). Claude unterscheidet sie über den Konnektornamen.
Damit nichts verwechselt wird: in jeder Konfiguration `"name": "<Verbund>"` setzen (bei B `install-mcp.sh --name …`) –
dann meldet sich der Server als `nodectl-<verbund>`, nennt den Verbund in seinen Anweisungen und in `nodes_list`.
Knotennamen über beide Verbünde eindeutig halten; vor Änderungen den Verbund im Satz nennen („auf Kunde-X/web-1“).

## Sicherheit
- Konnektor-URL = Zugang. Nicht in Chats, Tickets oder Repos; bei Verdacht `--rotate-token`.
- Token im Pfad, weil claude.ai-Konnektoren nur eine URL kennen; Header `Authorization: Bearer <token>` geht auch.
  OAuth ist geplant (Roadmap).
- Server-Logs enthalten keine Werte; Traefik-Access-Logs (falls eingeschaltet) würden den Pfad mit Token zeigen.
