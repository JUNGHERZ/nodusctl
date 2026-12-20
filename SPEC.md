# nodectl – Spezifikation (v0.7)

Leichtgewichtiges Werkzeug, um Ubuntu-Knoten mit Docker zu betreiben – gebaut für die
Bedienung durch KI-Agenten (und Menschen über einen Agenten), nicht für Menschen am Terminal.

## 1. Designprinzipien

| Prinzip | Umsetzung |
|---|---|
| JSON-Vertrag | Jede Ausgabe ist genau ein JSON-Objekt auf stdout. Keine Farben, keine Rückfragen, kein Fortschrittsbalken. |
| Deklarativ | Jede App ist eine Datei `apps/<name>.toml` (Soll-Zustand). `plan` zeigt die Abweichung, `apply` stellt sie her. |
| Idempotent | Jeder Befehl darf beliebig oft wiederholt werden. |
| Selbstbeschreibend | `nodectl describe` liefert alle Befehle mit Argumenten als JSON. Skill und MCP-Server bleiben dünn. |
| Leitplanken | Destruktive Befehle verlangen `--confirm <app>`. Jede Änderung landet im Audit-Log. |
| Secrets nie im Klartext | Werte nur über stdin, Ausgaben nur als Fingerabdruck (siehe Abschnitt 6). |

## 2. Architektur

```
Mensch/Agent ──► Skill ──► nctl (lokal) ─────────SSH──────────────► nodectl (Knoten) ──► Docker / Traefik
Mensch/Agent ──► MCP-Konnektor ──► nodectl-mcp ──SSH (Gateway-Key)──►┤
GitHub Action ─────────────────────────────SSH (forced command)──────►┘
```

- **nctl** (lokal): Knotenliste, `node init`, reicht alle anderen Befehle per SSH an `nodectl` durch.
- **nodectl-mcp** (lokal per stdio oder auf einem Server per HTTP): ein Konnektor für alle Knoten, siehe Abschnitt 14.
- **nodectl** (Knoten): ein einzelnes Python-Programm, nur Standardbibliothek (Python ≥ 3.11, Ubuntu 24.04).

## 3. Layout auf dem Knoten

```
/opt/nodectl/
  apps/<app>.toml        Soll-Zustand je App (git-versionierbar)
  env/<app>.env          Secrets je App, Modus 600, gehört User nodectl
  state/<app>.json       Ist-Zustand: deployte Ref, Neustart nötig, letzte Fehler
  src/<app>/             Git-Checkout (Build-Kontext) bzw. Compose-Projekt
  run/<app>/             generierte compose.json / override.json, applied.json (für plan)
  keys/                  Lese-Keys für private Repos (nur öffentlicher Teil wird ausgegeben)
  files/<app>/           Dateien für Bind-Mounts (file put: Startskripte, Konfigs; Easypanel-Migration)
  links/                 offene Einmal-Links (Token, App, Modus, Ablauf)
  backup/                secrets.env (restic-Passwort, S3-Keys), ssh/ (Backup-Key), cache/, work/
  node.toml              Knoten-Einstellungen: link_domain, [backup]
  traefik/               compose.yml, acme.json
  backups/               lokale Staging-Dumps
  audit.log              JSON-Lines: wer, wann, was (nie Werte)
```

Systemuser `nodectl` (Gruppe `docker`), Login nur per SSH-Key. Docker-Netz `edge` für alles, was Traefik erreicht.

## 4. App-Datei

```toml
name   = "shop"
type   = "dockerfile"          # dockerfile | image | compose | database | proxy
aliases = ["shop_web"]         # zusätzliche Hostnamen im Netz edge (Standard: nc-<app>)
restart = "unless-stopped"     # Standard; Autostart nach Reboot
command = ["npm", "start"]     # optional, ebenso entrypoint, user, working_dir

[source]                        # type = dockerfile | compose
repo   = "git@github.com:acme/shop.git"
branch = "main"
path   = "."                    # Build-Kontext / Compose-Ordner im Repo
dockerfile = "Dockerfile"
# compose_file = "docker-compose.yml"     # type = compose
# compose_project = "alt_name"            # type = compose: alter Projektname, damit Volumes passen

# image  = "ghcr.io/acme/shop:latest"   # type = image
# engine = "postgres:16"                  # type = database (Volume "data" + Pflicht-Env automatisch)

[http]
domains = ["shop.example.de", "www.shop.example.de"]   # oder domain = "…"
port    = 3000                  # Port im Container
# path  = "/api"                # optional PathPrefix
# service = "web"               # type = compose: Dienst, der die Domain bekommt

[env]
required = ["DATABASE_URL", "STRIPE_KEY"]   # zusätzlich zu .env.example im Repo

[[volume]]
name   = "uploads"
mount  = "/app/uploads"
backup = true
# type = "bind", source = "/srv/daten"     # Bind-Mount statt Docker-Volume
# docker_name = "alter_name", external = true

[[port]]                        # direkt veröffentlichter Port (nicht HTTP – dafür [http])
published = 5432
target    = 5432
protocol  = "tcp"
host_ip   = "127.0.0.1"         # Standard 0.0.0.0 = öffentlich (Docker umgeht ufw!)

[resources]
memory = "512m"
cpus   = 1.5

[healthcheck]
test = ["CMD", "wget", "-qO-", "http://localhost:3000/health"]
interval = "30s"

[deploy]
keep_images = 5                 # für rollback

# Docker-Optionen (durchgereicht an Compose; v. a. für übernommene Container wie Home Assistant/Z-Wave)
# container_name = "homeassistant"        # Standard nc-<app>; bei adopt der alte Name
# network_mode = "host"                   # host | none | bridge | container:<name>  (dann kein edge-Netz, [[port]] ignoriert;
#                                         #  eine Domain wird über host.docker.internal:<http.port> geroutet)
# networks = ["mein-netz"]                # zusätzliche externe Docker-Netze
# devices = ["/dev/ttyUSB0:/dev/zwave"]   # Geräte durchreichen
# privileged = true
# cap_add = ["NET_ADMIN"]; cap_drop = […]; security_opt = […]; extra_hosts = ["x:1.2.3.4"]
# shm_size = "256m"; sysctls = {…}; tmpfs = ["/run"]; group_add = […]; hostname = "…"; init = true; dns = […]
# [environment]  TZ = "Europe/Berlin"     # nicht geheime Variablen; Geheimes gehört in .env
# [extra_labels] "com.example.x" = "y"
# [watchdog]     enabled = false          # Watchdog für diese App aus

[hooks]                         # laufen nur bei neuer Version (deploy/apply mit neuem Image/Commit)
pre_deploy  = ["npm run migrate"]   # einmaliger Container mit dem NEUEN Image; Fehler → alte Version bleibt online
post_deploy = "php artisan cache:clear"   # im frisch gestarteten Container; Fehler → Warnung
# service = "web"               # type = compose: Dienst, in dem die Hooks laufen
# timeout = 900

[[file]]                        # angelegt über `file put`; schreibgeschützt eingebunden
name  = "start.sh"
mount = "/nodectl/start.sh"
mode  = "755"
# + entrypoint = ["/nodectl/start.sh"] → eigenes Startskript; das CMD des Images wird automatisch erhalten
```

**Umleitungen:** `[http] redirect_www = true` und `[[redirect]] from = [..], to = "https://ziel[/pfad]", permanent = true,
keep_path = true` in jeder App; `type = "redirect"` für Apps nur aus Umleitungen. Umsetzung als Traefik-Router je
Umleitung (`redirectRegex` `^https?://[^/]+(.*)` → `ziel${1}`, Dienst `noop@internal`, Resolver `le`) über den
Dateiprovider: Container-Apps in `nc-<app>-redirects.yaml` (Änderung ohne Neustart, `plan`: `update_redirects`),
proxy/redirect-Apps in `nc-<app>.yaml`. Quelldomains zählen für DNS-Prüfung und Zertifikatsübernahme mit.

**Proxy-Apps** leiten eine Domain an ein Ziel außerhalb von Docker weiter (Gerät im LAN, Dienst auf dem Host, anderer Server):

```toml
name = "home"
type = "proxy"
[http]
domains = ["home.example.com"]
url = "http://192.168.1.10:8123"     # oder http://host.docker.internal:8123 für Dienste auf diesem Host
# tls_skip_verify = true                # bei https-Zielen mit selbstsigniertem Zertifikat
```
Umsetzung über Traefiks Dateiprovider (`traefik/dynamic/nc-<app>.yaml`), Zertifikat per Let's Encrypt wie bei Container-Apps.
`status` prüft, ob das Ziel antwortet (`PROXY_TARGET_UNREACHABLE`). Anlegen auch per `app add <name> --type proxy --domain … --url …`.

Daraus erzeugt nodectl pro App ein Compose-Projekt `nc-<app>` (`run/<app>/compose.json`), Container `nc-<app>`,
Labels `nodectl.app`, `nodectl.ref` und die Traefik-Labels. Bei `type = compose` bleibt die eigene Datei unverändert;
nodectl legt ein Override darüber (Labels, Netz `edge`, Traefik, Autostart für Dienste ohne eigene `restart`-Regel).

`$` in `command`, `entrypoint`, `healthcheck` wird für Compose maskiert – die Shell im Container sieht `$VAR`.
Regeln: Ports 80/443 gehören Traefik. Ein veröffentlichter Port darf auf dem Knoten nur einmal vergeben sein.
Alle Apps hängen im Netz `edge` und erreichen sich über `nc-<app>` und ihre `aliases`.

## 5. JSON-Vertrag

Erfolg:
```json
{"ok": true, "command": "env.ls", "node": "web-1", "data": { ... }, "warnings": []}
```
Fehler (Exit-Code ≠ 0):
```json
{"ok": false, "command": "env.rm", "error": {"code": "CONFIRM_REQUIRED", "message": "…", "hint": "--confirm shop"}}
```
Exit-Codes: `0` ok, `1` Fehler, `2` falsche Benutzung, `3` Bestätigung fehlt.

Feste Fehlercodes: `USAGE`, `NOT_FOUND`, `CONFIRM_REQUIRED`, `INVALID_KEY`, `DOCKER_UNAVAILABLE`, `CONFLICT`, `INTERNAL`.

## 6. Secrets (.env)

| Befehl | Zweck | Ausgabe |
|---|---|---|
| `env ls <app>` | Schlüssel anzeigen | Name, Länge, Fingerabdruck, geändert am – **keine Werte** |
| `env set <app> [KEY]` | Wert(e) setzen, **nur über stdin** | Fingerabdrücke |
| `env import <app> [--replace] [--dry-run]` | ganze `.env` per stdin: zusammenführen (Standard) oder ersetzen | added / changed / removed / still_missing |
| `env generate <app> KEY [--bytes 32]` | Zufallswert erzeugen, ohne ihn auszugeben | Fingerabdruck |
| `env check <app>` | Abgleich mit `.env.example`, `[env].required`, Datenbank-Engine | `missing`, `extra` |
| `env rm <app> KEY --confirm <app>` | Schlüssel löschen | – |
| `env get <app> KEY --reveal --confirm <app>` | Klartext (Notfall, auditiert) | Wert |
| `env link <app> …` | Einmal-Link, siehe unten | URL |

**Einmal-Links** über `link_domain`: automatisch der Knotenname (`node_domain`, von nctl gesetzt), wenn sein DNS auf
eine eigene Adresse zeigt oder auf dieselbe wie eine Domain mit Zertifikat auf dem Knoten (NAT); sonst
`config set link_domain <domain>|auto|off`. Ein fester Router `nodectl-links` (`/l/`, noop) lässt Traefik das Zertifikat
sofort holen, nicht erst beim ersten Link.

| Aufruf | Formular | verbraucht |
|---|---|---|
| `env link <app> KEY` | ein Wert (Passwortfeld) | beim Absenden |
| `env link <app> [--replace]` | ganze `.env` einfügen: neue Schlüssel ergänzen, angegebene überschreiben (mit `--replace`: ersetzen) | beim Absenden |
| `env link <app> --view --confirm <app>` | zeigt alle Werte einmal an | beim ersten Öffnen |
| `env link <app> --edit --confirm <app>` | Textfeld mit aktueller `.env`: ändern, ergänzen, löschen | beim Absenden (max. 5× öffnen) |

Technik: kurzlebiger Container (`nodectl/helper`, read-only, ohne Capabilities) hinter Traefik unter
`https://<link_domain>/l/<token>` (192 Bit), Ablauf `--ttl` 1–60 min (Standard 15), danach beendet er sich selbst.
Werte gehen direkt auf den Knoten, nie durch Chat oder Modell. Audit-Log mit `via: link`.

Fingerabdruck = `sha256:` + erste 12 Hex-Zeichen. Jede Änderung setzt `restart_required`; `apply` übernimmt sie.

## 7. Befehlsreferenz

`nodectl describe` ist maßgeblich. Stand v0.2:

| Gruppe | Befehle | Stand |
|---|---|---|
| Meta | `describe`, `version`, `audit` | ✅ |
| Knoten | `nctl node add / ls / rm / init`, `nctl all …`, `status` | ✅ · `doctor` geplant |
| Apps | `app ls / show / add / remove`, `plan`, `apply` | ✅ |
| Deploy | `deploy [--ref] [--skip-hooks]`, `rollback [--to]`, `logs [--tail --since]`, Hooks | ✅ |
| Konfiguration | `env ls / set / import / generate / check / rm / get / link`, `config show / set` | ✅ |
| Dateien | `file put / ls / get / rm` | ✅ |
| Volumes | `volume ls / add / rm [--purge]` | ✅ |
| Ports | `port ls / add / rm` | ✅ |
| Schlüssel | `repokey`, `deploykey add / ls / rm`, `nctl github-key` | ✅ |
| Migration | `nctl node migrate <knoten> inventory / export / resume / uninstall / import` | ✅ |
| Backup | `backup target set / link / show / test`, `backup password`, `backup password-link`, `backup run / ls / status / restore`, `backup origin`, `backup export --stream`, `garage info / grant / revoke` | ✅ |
| Metriken | `metrics [app] [--volumes]`, `metrics history [app] --since 6h`, `metrics record` (Timer) | ✅ |
| Übernahme | `app adopt <container> [--name] [--dry-run] --confirm <app>`, `app adopt-cleanup <app>` | ✅ |
| Updates | `app outdated [app]`, `app update <app> [--tag] [--no-backup] [--force]` | ✅ |
| Zertifikate | `certs ls`, `certs import` (stdin) | ✅ |
| Umzug | `nctl app move <app> --from <a> --to <b> [--force] [--keep-source-running] [--no-presync]`; intern `app sync-plan/-send/-recv`, `app export --stream`, `app import --stream` | ✅ |
| Diagnose | `doctor`, `watchdog` (Timer) | ✅ |
| Gateway | `gatewaykey add <name> --scope read\|operate\|full [--from …] / ls / rm`; intern `ssh-gateway` | ✅ |
| Umbenennen | `app rename <alt> <neu> --confirm <alt>` (Volumes per `docker_name` weiterverwendet, Alias `nc-<alt>`, Rückfall bei Fehler) | ✅ |
| Container | `app exec <app> --confirm <app> [--service] [--user] [--workdir] [--oneoff] [--timeout] [--stdin] [--async] -- <befehl>` | ✅ |
| Hinweise | `rules show / set / clear`, `guide [thema] [--install DIR]`, intern `notice`; `nctl node update <k> [--ssh-banner]` | ✅ |
| Jobs | `--async` bei `deploy, apply, rollback, backup run/restore, app adopt, app update, doctor` → `job status / wait / ls`; Root-Schritte: `nctl node init/migrate … --async` → `nctl node job <k> <id>` | ✅ |

`plan` ändert nichts und zeigt `actions` (build/create/recreate), `changes` (Feld für Feld) und Warnungen
(z. B. `PORT_PUBLIC`, `ENV_INCOMPLETE`). `apply` stellt den Soll-Zustand her und baut nur, wenn noch kein Image existiert;
`deploy` holt immer den neuesten Stand. Parallele Vorgänge pro App verhindert eine Sperre (`CONFLICT`).

## 8. Auto-Deploy über GitHub

1. `nctl github-key <knoten> <app> --repo owner/name` erzeugt lokal ein Schlüsselpaar, trägt den öffentlichen Teil
   auf dem Knoten ein und legt – mit `gh` – die Secrets `NODECTL_SSH_KEY`, `NODECTL_HOST`, `NODECTL_KNOWN_HOSTS` an.
   Der private Schlüssel verlässt den Rechner nur in Richtung GitHub.
2. Auf dem Knoten steht der Key mit
   `command="nodectl ssh-deploy <app>",no-pty,no-port-forwarding,…` in `authorized_keys`.
3. Workflow-Vorlage: `github/deploy.yml`. Die Action schickt nur den Commit-SHA; alles andere wird abgewiesen.
4. Private Repos: `nodectl repokey <app>` liefert einen öffentlichen Schlüssel für GitHub „Deploy keys“ (nur lesen).

## 9. Backups

Ziel einmal pro Knoten (`node.toml [backup]`, Zugangsdaten in `backup/secrets.env` – per `--stdin`, per Einmal-Link
`backup target link` oder per Pipe von einer Garage, `garage grant`):

| Typ | Beispiel | Versionen | verschlüsselt |
|---|---|---|---|
| `s3` | `--repository s3:https://s3.eu-central-1.amazonaws.com/bucket/knoten1` + `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` | ✅ restic | ✅ |
| `sftp` | `--repository sftp:u123@u123.your-storagebox.de:/backups/knoten1 --port 23` | ✅ restic | ✅ |
| `local` | `--repository local:/mnt/backup/restic` | ✅ restic | ✅ |
| `rsync` | `--target u123@host:/backups --port 23` | ❌ nur letzter Stand | ❌ (.env nur mit `--include-env`) |

Ablauf: `backup target set …` → bei SFTP/rsync den ausgegebenen öffentlichen Schlüssel beim Ziel eintragen →
`backup target test` (legt das restic-Repository an) → **Passwort im Passwortmanager ablegen** (`backup password-link`
= Einmal-Link, oder `backup password --reveal --confirm backup` im Terminal).

**Garage als Ziel:** Garage (S3, Image `dxflrs/garage`) läuft als App auf einem Knoten, Admin-Token als
`GARAGE_ADMIN_TOKEN` in ihrer `.env`. `garage info` (Endpunkt, Region, Buckets) und `garage grant <knoten> --stream`
(legt über die Admin-API v2 Bucket `nodectl-<knoten>` und einen Schlüssel nur für diesen Bucket an – read/write, kein
owner – und gibt `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION` als KEY=VALUE auf stdout aus;
wiederholbar). `nctl garage-connect <k> --garage <g>` bzw. MCP `backup_target(op="garage_connect")` leitet das per Pipe
in `backup target set --stdin` auf `<k>`, ruft `backup target test` und liefert bei neuem Passwort einen Einmal-Link.
Ein Knoten wird nicht an die Garage auf sich selbst gebunden (`--allow-self` nur bewusst). `--bucket` wählt einen
vorhandenen Bucket; `garage revoke <knoten> --confirm <knoten> [--delete-bucket]` löscht den Schlüssel (und den leeren Bucket).

**Backups folgen der App:** `state/backup.json` hält je App `origins` (Knoten, Rechnername, bis wann) – nach
`app move` von nctl/MCP geschrieben (`backup origin <app> --stdin`, Kette wird weitergereicht); danach sofort
`backup run <app> --async` auf dem Ziel. `backup ls <app>` liefert `origins`; nctl/MCP fragen dort
`backup ls <app> --host <h> --until <t>` ab (`data.older`). Wiederherstellen von dort: `backup export <app> --stream
--host <h> --until <t> [--snapshot <id>]` (alter Knoten, Tar auf stdout) → `backup restore <app> --stream --confirm <app>`
(neuer Knoten) über nctl/MCP-Server. Abgang einer App (Umzug mit `--stop`, `app remove`) setzt `departed_at`; die
gestoppte Umzugskopie wird nicht mehr gesichert; nach der Aufbewahrungszeit (max. aus keep-daily Tagen, keep-weekly
Wochen, keep-monthly·31 Tagen) vergisst `backup run --all` ihre Snapshots (`expired`). Kommt die App zurück, entfällt das.
Gestoppte Datenbank: kein Dump, Volume-Dateien roh (konsistent).

**Datenbank im App-Container:** `[backup] dump = "mongo"|"postgres"|"mysql"|"mariadb"` (+ `data_dir`, `port`, `user`,
`password_env`, `uri_env`, `tools_image`, `service`, `keep_raw`). Unabhängig davon `[backup] exclude = ["/pfad", …]`:
Ordner in Volumes, die nie gesichert und beim Restore nicht angefasst werden. `backup run` startet einen Werkzeug-Container mit
`--network container:<app-container>` (Zugang über 127.0.0.1, Zugangsdaten aus der .env per Umgebungsvariable),
legt den Dump unter `meta/dump/` ab und schließt `data_dir` aus (restic `--exclude`, rsync `--exclude`).
Restore: Volume ohne `data_dir` zurück → App startet → warten bis beschreibbar → Dump einspielen. Ohne Dump im
Restore (`--only`) bleibt `data_dir` erhalten. Nicht mit `network_mode = "host"`. `doctor`: Hinweis `app.<x>.backup`.

`backup run [app…|--all]` sichert je App einen eigenen Snapshot (Tags `nodectl`, `app:<app>`, Host = Knoten):
App-Datei, `.env`, Dateien, Status; Volumes mit `backup = true`; Datenbanken als Dump (`pg_dumpall`, `mysqldump`/`mariadb-dump`,
`mongodump`; Redis nach `SAVE` roh) statt Rohdateien (mit `backup_raw = true` zusätzlich roh). Bei rsync werden
Eigentümer/Rechte in einer Liste mitgesichert und beim Restore gesetzt. Danach Retention (`--keep-daily 7 --keep-weekly 4 --keep-monthly 6`).
Systemd-Timer `nodectl-backup.timer` täglich (`init.sh --backup-time 03:15`); ohne Ziel tut er nichts.
`status` warnt bei `BACKUP_NOT_CONFIGURED`, `BACKUP_NEVER`, `BACKUP_STALE` (> 26 h), `BACKUP_FAILED`.

`backup restore <app> --confirm <app> [--snapshot <id>] [--only uploads,dump]`: App stoppen, Volumes leeren und füllen,
Datenbank frisch initialisieren und Dump einspielen, App starten (ohne Hooks).
Alles läuft im Helper-Container (`alpine` + restic, rsync, openssh, python3), damit der User `nodectl` keine Root-Rechte braucht.

## 10. Migration von Easypanel

Skript `node/migrate-easypanel` (als root, ein JSON pro Aufruf). Ablauf in place:

| Schritt | Befehl | Wirkung |
|---|---|---|
| 1 | `inventory` | nur lesen: Dienste, Domains, Ports, Volumes, Env-Schlüssel, Datenmenge |
| 2 | `export --out DIR --confirm easypanel` | DB-Dumps, Dienste stoppen (Ausfall beginnt), Daten + Konfig sichern, App-Dateien schreiben |
| ↺ | `resume --bundle DIR` | Abbruch: Easypanel-Dienste wieder starten |
| 3 | `uninstall --bundle DIR --confirm easypanel` | prüft Prüfsummen, entfernt Dienste, verlässt Swarm, löscht `/etc/easypanel` – **kein** prune |
| 4 | `init.sh` / `nctl node init` | Traefik + nodectl |
| 5 | `import --bundle DIR --apply` | Volumes zurückspielen, Apps starten (Datenbanken zuerst) |

Easypanels Traefik heißt je nach Version `traefik` oder `easypanel-traefik`; beide gelten als Easypanel-Systemdienste.
Eigene Weiterleitungen aus Easypanel („Custom“-Routen auf eine URL) werden zu `type = "proxy"`-Apps. Domains gestoppter
Dienste (Router zeigt dann auf Easypanels Fehlerseite) werden über den Routernamen zugeordnet; der Port steht dann als
Kommentar in der App-Datei, weil er nur in Easypanels Datenbank liegt.

Abbildung: Swarm-Dienst `projekt_dienst` → App `projekt-dienst` mit Alias `projekt_dienst` (alte Hostnamen in
`DATABASE_URL` usw. funktionieren weiter). Images, Env, Command, Mounts, veröffentlichte Ports, Speicher-/CPU-Limits,
Healthchecks und Domains (aus `/etc/easypanel/traefik/config`) werden übernommen. Postgres/MySQL/MariaDB → `type = database`,
Compose-Dienste → `type = compose` mit altem Projektnamen. Von Easypanel gebaute Images laufen als `type = image` weiter;
mit `--api-url … --api-key-stdin` schreibt der Export die GitHub-Quelle als Kommentar-Vorschlag in die App-Datei.
Easypanel-Volumes vom Typ local/bind (Daten unter `/etc/easypanel/projects/…/volumes`) werden über ihren Ordner
kopiert; der Export bricht mit `DATA_VANISHED` ab (und startet die Dienste wieder), wenn die Datenmenge nach dem Stoppen
nicht mehr zur Bestandsaufnahme passt; `uninstall` verschiebt `/etc/easypanel` nach `/root/easypanel-etc.removed-<zeit>`.
Domain-Umleitungen aus `custom.yaml` (`redirectRegex` + `noop@internal`) werden zu `[[redirect]]` an der App der
Zieldomain bzw. zu `type = redirect`-Apps; sonstige eigene Regeln meldet `CUSTOM_ROUTES_UNMAPPED`. Router-Regeln werden
mit Backticks und mit Anführungszeichen gelesen (neuere Easypanel-Versionen); Compose-Dienste als `<projekt>_<dienst>`.
Easypanels eigener GitHub-Zugang (Token/GitHub-App) wird bewusst nicht übernommen (Warnung `EASYPANEL_GIT_BUILDS`):
Auto-Deploy danach über `type = dockerfile` + `repokey` + `nctl github-key`; Easypanels Webhook/App bei GitHub entfernen.
Auf einen neuen Knoten: Export mit `--save-images`, Ordner kopieren, dort `import`.
Nicht übernommen: Docker-Secrets/Configs, Replikas > 1, Easypanel-Backups und -Cronjobs.

**Server mit fremden Containern:** Die Migration fasst nur Swarm-Dienste an, deren Projektordner unter
`/etc/easypanel/projects/` liegt. Alles andere steht in `inventory.untouched` (fremde Swarm-Dienste, normale Container,
fremde Domains über Easypanels Traefik) mit Warnungen `FOREIGN_SWARM_SERVICES`, `FOREIGN_ROUTES`, `FOREIGN_ON_EASYPANEL_NETWORK`.
`uninstall` verweigert sich bei fremden Swarm-Diensten (sonst entfernt `swarm leave` sie) – mit `--keep-swarm` entfernt es nur
Easypanel und lässt den Swarm stehen; danach prüft es, ob alle vorher laufenden fremden Container noch laufen.
`init.sh` bricht bei fremden Containern mit `EXISTING_WORKLOAD` ab, bei öffentlich lauschenden Diensten außerhalb Docker,
die ufw sperren würde, mit `HOST_SERVICES_EXPOSED` (`--allow-port <port>` hält sie offen); `--existing-host` lässt Firewall, SSH-Konfiguration
und Update-Einstellungen unverändert (einzeln: `--no-firewall`, `--no-ssh-hardening`, `--no-auto-updates`).

**Erkennung bei `init`:** Läuft Easypanel (`/etc/easypanel` oder Swarm-Dienst `easypanel`) oder ist Port 80/443
anderweitig belegt, bricht `init.sh` ab, **bevor** es etwas ändert (`EASYPANEL_DETECTED`, `PORT_IN_USE`).
Parallelbetrieb ist (noch) nicht vorgesehen – siehe Roadmap „Koexistenz-Modus“.

## 11. Warum kein Swarm

Ein Compose-Projekt pro App statt Swarm-Dienste: Images lassen sich direkt bauen, alle Compose-Funktionen sind verfügbar,
es gibt weniger bewegliche Teile (kein Raft, Overlay, Ingress-Mesh), und Apps sind unabhängig voneinander.
Was Swarm besser kann, kommt als eigene Funktion:
- **Deploy ohne Ausfall** (Swarm `start-first`): Blue-Green über Traefik, neuer Container startet, Healthcheck, dann Umschalten. *(geplant)*
- **Neustart bei „unhealthy“**: Watchdog-Timer über `doctor`. *(geplant)*
- Automatisches Verschieben bei Knotenausfall braucht gemeinsamen Speicher und wird bewusst nicht nachgebaut; dafür `app move`.

## 12. Metriken (Monitoring-Vertrag)

`nodectl metrics` liefert einen Schnappschuss im versionierten Schema **`nodectl.metrics/v1`**. Feldnamen und Einheiten
sind stabil: Neue Felder dürfen dazukommen, bestehende ändern sich nur mit `v2`. Größen immer in Bytes, Anteile in Prozent (0–100),
Zeiten ISO 8601 UTC. Dauer ca. 3–5 s (CPU-Messfenster `--interval 1`, `docker stats`).

```
data.schema / timestamp / node / uptime_seconds
data.host.cpu        cores, percent, user_percent, system_percent, iowait_percent, steal_percent, load[1,5,15], load_per_core
data.host.memory     total_bytes, available_bytes, used_bytes, percent, swap_total_bytes, swap_used_bytes, swap_percent
data.host.disks[]    mount, total_bytes, used_bytes, free_bytes, percent, inodes_percent   (/, Docker-Root, /opt/nodectl; ohne read-only)
data.host.network    rx_bytes_total, tx_bytes_total, interfaces{}    (Zähler seit Boot → Rate = Differenz zweier Abfragen)
data.docker.containers[]  name, app, state, cpu_percent (je Kern, Docker-Konvention), cpu_percent_of_host,
                          memory_bytes, memory_limit_bytes, memory_percent_of_limit, memory_percent_of_host,
                          net_rx/tx_bytes, block_read/write_bytes, pids, restart_count, restart_policy, oom_killed, exit_code, health, started_at
data.docker.apps[]   app, containers, cpu_percent, cpu_percent_of_host, memory_bytes, restart_count [, volume_bytes{} mit --volumes]
data.docker.disk     images / containers / volumes / build_cache: bytes, reclaimable_bytes, count
data.thresholds      aktive Schwellwerte
warnings[]           code, message, value, threshold [, mount | container, app, hint]
```

Warn-Codes: `CPU_HIGH`, `CPU_STEAL_HIGH` (überbuchter VPS), `MEMORY_HIGH`, `SWAP_HIGH`, `DISK_HIGH`, `INODES_HIGH`,
`CONTAINER_MEMORY_NEAR_LIMIT`, `CONTAINER_OOM_KILLED`, `CONTAINER_RESTARTED` (Neustart in den letzten 15 min),
`CONTAINER_NOT_RUNNING`, `CONTAINER_UNHEALTHY`.
Schwellwerte: `config set alerts.<name> <prozent>` – `cpu_percent` 90, `memory_percent` 90, `swap_percent` 50,
`disk_percent` 85, `inode_percent` 90, `container_memory_percent` 90, `steal_percent` 10.

**Verlauf:** Timer `nodectl-metrics.timer` speichert alle 5 min einen kompakten Messpunkt (`state/metrics/JJJJ-MM-TT.jsonl`,
`config set metrics_retention_days 7`). `metrics history [app] --since 30m|6h|7d [--points 300]` liefert Zeitreihen
(`series.t`, `cpu_percent`, `memory_percent`, `disk_root_percent`, … bzw. je App `cpu_percent`, `memory_bytes`, `restart_count`),
`summary` (min/max/avg) und `warning_counts`.

**Von außen abfragen:** `nctl all metrics` (alle Knoten, ein JSON) oder per SSH `nodectl metrics`. Ein externes Monitoring
fragt periodisch ab, wertet `warnings` aus und bildet Raten aus den Zählern. Geplant: optionaler HTTPS-Endpunkt mit Token
und Prometheus-Format.

## 13. Übernahme, Updates, Umzug, Diagnose

**`app adopt`** liest einen vorhandenen Container (`docker inspect`) und beschreibt ihn als App: Image, Name (bleibt),
Neustart-Regel, Netz/Host-Netz, Geräte, privileged, Capabilities, Ports inkl. Bind-IP, Volumes (bestehende Docker-Volumes
werden `external` eingebunden, Bind-Mounts bleiben an Ort und Stelle; System-Binds wie `/etc/localtime` ohne Backup),
Healthcheck, Limits, eigene Labels; Umgebungsvariablen (ohne die Image-Defaults) wandern in `.env`.
Ohne `--confirm` nur Vorschau (App-Datei als Text). Mit `--confirm`: alter Container stoppen → in `<name>-pre-nodectl`
umbenennen (Autostart aus) → neuer Container mit gleichem Namen → warten bis er stabil läuft. Läuft er nicht (auch
Absturzschleifen werden sofort erkannt): neuen entfernen, alten zurückbenennen und starten (`ADOPT_FAILED`).
Nach Prüfung: `app adopt-cleanup`.

**`app outdated`** fragt die Registry direkt (Docker Hub, ghcr.io, lscr.io …, anonymes Token): neues Image unter gleichem
Tag (Digest-Vergleich) und neuere Versions-Tags gleichen Musters. `update` = innerhalb der Hauptversion,
`major_available` = Sprung über eine Hauptversion (Warnung `MAJOR_VERSION_AVAILABLE`). **`app update`** setzt optional den
Tag in der App-Datei, sichert vorher (wenn ein Ziel existiert) und startet neu; Datenbanken springen nur mit `--force`
über Hauptversionen.

**Zertifikate:** `merge_certs` übernimmt Zertifikate in den Resolver `le` – nie ein fremdes ACME-Konto (ein kaputtes
Konto legt den Resolver für alle Domains lahm). `acme.json` wird bei gestopptem Traefik an Ort und Stelle geschrieben
(Bind-Mount einer Datei); meldet Traefik danach einen fehlenden Resolver, wird die alte Datei automatisch zurückgespielt
(`CERTS_REJECTED`). Genutzt von der Migration (Easypanels `acme.json`) und von `app move`.

**`app move`** (in nctl): Quelle `app export --stream --stop` (Dump bei laufender DB, dann Stopp, dann Tar von Meta +
Volumes + Zertifikaten) → durch den lokalen Rechner → Ziel `app import --stream` (Konfig-Dateien gehen an den
nodectl-User des Ziels, Volume-Inhalte behalten ihre numerischen Eigentümer; DB frisch initialisiert + Dump; Zertifikate
übernommen; Start). Die Quelle bleibt gestoppt (`state.stopped = "move"`), nichts wird gelöscht; bei Fehlern startet nctl
die Quelle wieder. Ausgabe nennt DNS-Umstellung, Prüfung, Aufräumen und Rückweg. Knoten brauchen keinen Zugang zueinander.

**Vorab-Kopie (Standard ab 0.9.1):** (1) `app sync-plan` (Quelle) nennt die Docker-Volumes; `app sync-send` (Quelle) und
`app sync-recv --plan` (Ziel) laufen gleichzeitig, nctl verbindet stdout↔stdin in beide Richtungen. Auf beiden Seiten
rsync im Helper-Container ohne Netz; der Empfänger schickt rsyncs Server-Befehlszeile als erste Zeile, der Sender prüft
sie (nur `rsync --server --sender`, Pfad `/x/volumes/`). Exit 24 (Dateien während der Kopie verschwunden) ist in Runde 1
erlaubt. Das Ziel merkt sich die angelegten Volumes in `state/.presync-<app>.json`. (2) `app export --config-only` →
`app import --no-start`: Konfiguration, `.env`, Repo-Lese-Schlüssel, Webhook-Secret, Zertifikate, Commit-Stand; Image
gebaut (dockerfile, am deployten Commit) bzw. geladen; Zustand `stopped = "Umzug läuft"` (Watchdog/Auto-Deploy
ignorieren die App). (3) `sync-send --stop` / `sync-recv --final --force`: Stopp, nur Änderungen. (4) `app export --stop
--skip-volumes …` → `app import --force --presynced …`: Bind-Mounts, Start. Webhooks auf gestoppte Apps werden
ignoriert (`hook.skipped`); `nctl github connect --replace-url` stellt die Webhook-URL bei GitHub um.

**Webhook über die App-Domain (0.10):** `hook_url` = `https://<erste App-Domain>/.well-known/nodectl-hook/<app>`, ohne
Domain `https://<link_domain>/hook/<app>`. `hook_domain_routes()` schreibt `traefik/dynamic/nodectl-hooks.yaml`
(Router je Webhook-App: `(Host(d1) || …) && PathPrefix(/.well-known/nodectl-hook/<app>)`, Priorität 2000, Dienst
`nodectlhooks@docker`; gestoppte Apps ohne Router). Der Empfänger nimmt beide Pfade; beim Domain-Pfad muss der Host zu
den Domains der App gehören (`hooks/conf/<app>.json` → `domains`).

**DNS (0.10):** `dns provider add/ls/rm`, `dns show/switch/ensure/ttl`, `ips`. Zugang in `ROOT/keys/dns.json` (0600) über einen
Einmal-Link (Modus `dns`). LuaDNS: Basic Auth (E-Mail + API-Key), Namen mit Punkt am Ende. OVH: signiert
(`$1$` + SHA-1 über Secret+Consumer+Methode+URL+Inhalt+Zeit von `/auth/time`), Zonenliste notfalls aus
`/auth/currentCredential`, Änderungen erst nach `POST …/refresh`. `switch` ändert nur A/AAAA, die auf `--from-ip` zeigen;
AAAA ohne Ziel-IPv6 wird gelöscht; CNAME und fremde Ziele bleiben. nctl: `dns-node`; MCP: `dns_node` bzw. eigener Knoten.

**.env-Einordnung (0.10):** `env_is_public()` – Name (SECRET/TOKEN/KEY/PASSWORD/AUTH/SESSION/PIN …), Zugangsdaten in
URLs, lange Zufallswerte = geheim; Dauer-/Grenzwerte mit Zahl/Schalter = öffentlich; `[env] public/secret` in der
Knoten-Datei (public nicht aus dem Repo). `env ls` zeigt öffentliche Werte; `env set --public-only` (Konnektor) lehnt
Geheimes ab (`SECRET_IN_CHAT`). `link note`: Einmal-Link für einen Text (z. B. Monitoring-URL).

**`doctor`** prüft Docker, Traefik (läuft, Dateiprovider, Resolver seit dem letzten Start), ACME-Fehler je Domain,
Netz `edge`, Ressourcen-Warnungen, freigebbaren Docker-Speicher, je App Zustand (mit letzten Logzeilen), Konfig-Warnungen,
fehlende `.env`-Schlüssel, offene Änderungen, DNS, Proxy-Ziele, Zertifikatslaufzeit, Backups, Watchdog, verwaiste
Volumes, alte Adopt-Container – jeweils mit `fix`.

**`watchdog`** (Timer alle 2 min): startet Traefik, wenn es steht; legt fehlende Container angewendeter Apps neu an;
startet Container neu, die in zwei Läufen hintereinander *unhealthy* sind. Höchstens 3 Eingriffe je App und Stunde,
danach `WATCHDOG_GAVE_UP` (in `status`/`doctor`), nach einer Stunde neuer Versuch. Absichtlich gestoppte Apps
(`app move`) bleiben unberührt. Abschalten: `config set watchdog false` oder `[watchdog] enabled = false`.

**Host-Routen hinter ufw:** ufw blockiert Verbindungen aus Containern zum Host. `doctor` prüft für Host-Netz-Apps mit
Domain und proxy-Apps auf `host.docker.internal` aus dem Traefik-Container heraus (`app.<app>.route`) und nennt die
ufw-Regel für die Bridge des Netzes `edge`.

## 14. MCP-Server (nodectl-mcp)

`mcp/nodectl_mcp.py` (Python-SDK `mcp` 1.x und 2.x): ein Konnektor für alle Knoten; jedes Werkzeug hat `node`.
Der Server ruft auf den Knoten nur nodectl auf – lokal (Variante A) mit der nctl-Knotenliste und dem eigenen SSH-Zugang,
auf einem Server (Variante B) mit eigenen Gateway-Schlüsseln.

**Gateway-Schlüssel:** `gatewaykey add <name> --scope … [--from …]` schreibt
`command="nodectl ssh-gateway <name> --scope <s>",from="…",no-pty,no-port-forwarding,…` in `authorized_keys`.
`ssh-gateway` liest `SSH_ORIGINAL_COMMAND`, erlaubt nur `nodectl <befehl …>` (kein Shell-Parsing, kein env, keine
Steuerzeichen), prüft den Befehl gegen den Scope und protokolliert als `gateway:<name>` (abgelehnte Befehle als
`gateway.denied`). Ohne Befehl antwortet er mit Scope und erlaubten Befehlen.
`read` = nur nicht ändernde Befehle; `operate` = alles außer `env get`, `backup password` und Schlüsselverwaltung;
`full` = auch Klartext-Geheimnisse. Nie über einen Gateway: `gatewaykey *`, `ssh-deploy`, `ssh-gateway`, `link-serve`,
`watchdog`, `metrics record`. Hinweis: `operate` kann Apps mit beliebigen Mounts definieren (≈ Docker-Gruppe) –
Scopes sind Leitplanken, keine Sandbox.

**Werkzeuge (u. a. `app_rename`, `node_settings`, `app_webhook`, `app_repo_approve`, `dns_settings`, `backup_target`):** `nodes_list`, `node_status`, `node_doctor`, `node_metrics`, `apps_list`, `app_get`, `app_logs`,
`app_define`, `app_run`, `app_remove`, `app_adopt`, `app_move`, `app_files`, `app_env`, `app_exec`, `backups`, `backup_target`, `job_get`,
`updates_check`, `github_deploy`, `node_rules`, `node_settings`, `app_webhook`, `app_repo_approve`, `nodectl_read`. `app_exec` braucht je Befehl eine Bestätigung; mit
`grant_minutes` (max. 60) gibt der Mensch weitere Befehle für dieselbe App frei. Annotationen (`readOnlyHint`, `destructiveHint`, …) je Werkzeug.
Destruktives in zwei Schritten: Vorschau mit `confirm_token` (einmalig, 10 min, an die Parameter gebunden), dann Ausführung.
Logs und Dateiinhalte kommen als `untrusted_content`. Keine Klartext-Geheimnisse; Werte setzt der Mensch über Einmal-Links.
Lange Vorgänge starten als nodectl-Job (`--async`) und werden bis `wait_seconds` abgewartet; Umzüge laufen als Job im
MCP-Server (Stream Quelle → Ziel). Ressourcen `nodectl://guide[/<thema>]` (Skill-Inhalt), `nodectl://nodes`; Prompts
`health_check`, `deploy_github_app`, `plan_easypanel_migration`.

**Transport:** stdio (`nodectl-mcp`) oder Streamable HTTP (`serve --http`, zustandslos, JSON-Antworten). Zugang per Token:
`/<token>/mcp` (für Konnektoren, die nur eine URL kennen) oder `/mcp` mit `Authorization: Bearer <token>`; sonst 404.
`/healthz` antwortet `ok`.

**Installation B** (`mcp/install-mcp.sh`, root): Benutzer `nodectl-mcp`, Schlüssel und Token unter `/etc/nodectl-mcp`,
Gateway-Schlüssel auf dem eigenen Knoten (`--from 127.0.0.1` bzw. edge-Subnetz), dann
`--native` (venv `/opt/nodectl-mcp`, systemd `nodectl-mcp`, lauscht auf docker0, proxy-App `nodectl-mcp` für die Domain,
ufw-Regel für edge → Port) oder `--docker` (Image `nodectl/mcp`, App `nodectl-mcp`, Konfiguration per Bind read-only,
kein docker.sock). `--add-node`, `--rotate-token`, `--uninstall [--purge]`. Variante A: `mcp/install-local.sh`.

## 15. Befehle im Container und Hinweise für Agenten

**`app exec`** führt einen Befehl (nach `--`, nie als Optionen gelesen) oder ein Skript (`--stdin`, max. 1 MB) im
laufenden Container aus (`compose exec -T`), mit `--oneoff` in einem Einmal-Container aus dem Image (`compose run --rm`,
Label `traefik.enable=false`, eindeutiger Name, bei Zeitüberschreitung entfernt). Immer `--confirm <app>`.
Ausgabe: `exit_code`, `stdout`, `stderr` (je max. 60 000 Zeichen, das Ende), Werte der App-.env (≥ 6 Zeichen) als
`[env:KEY]` geschwärzt. Audit: Befehl, Modus, Exit-Code, Skriptgröße. Mit `--async` als Job (Skript über eine private,
sofort gelöschte Datei an den Job übergeben). Über Gateway-Schlüssel ab Scope `operate`.

**Hinweise:** `render_notices` schreibt nach `/opt/nodectl/notice/` (gehört nodectl, für alle lesbar) `AGENTS.md`, `notice.txt` (Login-Meldung über `/etc/update-motd.d/60-nodectl`)
und `banner.txt` (ASCII, ohne Knotenregeln; `sshd_config.d/60-nodectl-banner.conf`, nur mit `--ssh-banner`).
`init.sh` verlinkt `/AGENTS.md`, `/root/AGENTS.md`, `/home/nodectl/AGENTS.md` (nur wenn frei) und installiert den
Leitfaden nach `/opt/nodectl/skill` (`nodectl guide`). Keine `CLAUDE.md`. nctl, der MCP-Server und die GitHub Action
rufen ssh mit `LogLevel=ERROR` auf und sehen das Banner nicht.
**Root-Schutz:** Ruft root `nodectl` auf (außer `describe`, `version`, `guide`, `rules show`), führt nodectl sich per
`runuser` als Eigentümer von `/opt/nodectl/apps` (Benutzer nodectl) erneut aus.

## 16. Auto-Deploy, App-Datei im Repo, .env kopieren

**Webhook mit Nachschauen als Netz.** `[deploy] trigger = "webhook" | "poll" | "manual"`, `poll_minutes`
(Standard 15 bei webhook, 2 bei poll; 0 = aus). Ablauf: GitHub → `https://<link_domain>/hook/<app>` → Container
`nodectl-hooks` (Helper-Image, ohne Docker-Zugriff, nur `hooks/conf` lesend und `hooks/spool` schreibend) prüft
`X-Hub-Signature-256` (HMAC-SHA256, Secret je App in `hooks/conf/<app>.json`) und den Branch, legt
`hooks/spool/inbox/<app>.json` ab (neuester Push gewinnt) → systemd `nodectl-hooks.path` (DirectoryNotEmpty) →
`nodectl hook run` startet `deploy <app> --ref <sha>` als Job; läuft schon ein Vorgang, wartet der Auftrag in
`hooks/pending` und der Watchdog (alle 2 min) holt ihn nach. Der Watchdog schaut außerdem per `git ls-remote` nach
(Netz für verlorene Webhooks) und hält den Empfänger am Laufen. Ein fehlgeschlagener Commit wird nicht erneut
automatisch versucht (`state.last_auto`). Andere CI: `Authorization: Bearer <secret>`, optional `{"ref": "<sha>"}`.
Befehle: `hook show/enable/disable/link/secret/rotate`; `nctl github connect` richtet Lese-Schlüssel und Webhook
mit dem lokalen `gh` ein (Secret: Knoten → nctl → gh stdin).

**App-Datei im Repo.** `[source] app_file = "nodectl.toml"`: Inhalt wird beim Laden mit der Knoten-Datei
zusammengeführt (Knoten gewinnt; Tabellen `http/env/deploy/hooks/environment/resources` je Schlüssel; Listen ganz).
Nie aus dem Repo: `name`, `type`, `source`, Domains, Aliase, Umleitungen, `trigger`, `poll_minutes`. Freigabepflichtig:
`port`, Bind-Volumes, `privileged`, `cap_add`, `devices`, `security_opt`, `sysctls`, `network_mode` – Hash dieser Teile
muss `state.repo_approved` entsprechen; sonst lässt `load_app` sie weg und `deploy` bricht nach dem Checkout mit
`APPROVAL_REQUIRED` ab (Quelle zurück auf den laufenden Commit). `app approve <app> [--ref] --confirm <app>`.
`[env] generate = { KEY = "hex:32" }` erzeugt fehlende Werte beim Apply, `ask` = vom Menschen, `from_example = false`.

**.env.** `env generate --format base64url|base64|hex|alnum|uuid --length N --prefix P`; `env copy <von> KEY <nach>
[NEUER_KEY] [--template '…{url}…'] [--force]`; `env set … --template`; `env export` (intern, nur in eine Pipe,
Gateway-Scope operate) für `nctl env copy` und MCP `app_env(op="copy")` zwischen Knoten.

**Port-Bereiche und Absender-Listen.** `[[port]] published/target` als Zahl oder Bereich `"10000-10100"` (gleich
lang, max. 1000; Compose-Kurzform). `allow_from = ["NETZ/xx", …]` (IPv4): Port wird nur über IPv4 veröffentlicht;
nodectl schreibt den Sollzustand nach `run/firewall.json`, root (`nodectl-firewall.path/.timer/.service`) führt
`nodectl firewall sync` aus: je Port `-i <WAN> -p <proto> -m conntrack --ctorigdstport <ports> --ctdir ORIGINAL`
mit `-s NETZ -j RETURN` je Netz und abschließendem `-j DROP`, markiert mit `--comment nodectl:<app>:…`, oben in
`DOCKER-USER`; Ist-Stand in `run/firewall.applied.json` (für `firewall show`/`doctor`). Die Migration fasst Ports zu
Bereichen zusammen, übernimmt `! -s NETZ … --dport N -j DROP`-Regeln als `allow_from` und meldet Host-Dienste, die
den Easypanel-Dienst namentlich nutzen.

**Migration, Schnellweg.** `export --move-data [--dry-run]`: Vorprüfung (gleiche Platte wie Docker und Bundle,
keine Compose/DB-Dienste, keine fremden Swarm-Dienste), dann Easypanel-Systemdienste auf 0 (Stand in
`manifest.paused_system`), Apps stoppen, prüfen dass kein laufender Container das Volume nutzt, `rename` der Ordner
nach `<bundle>/data/<app>/<vol>.dir` (`mounts[].moved`). `import` benennt sie in das leere nodectl-Volume um
(`moved.into`); `uninstall` verweigert vorher; `resume` parkt die nodectl-App-Datei, entfernt ihre Container, stoppt
nodectl-Traefik, schiebt zurück und skaliert alles wieder hoch. `init --prepare` (ohne Traefik-Start, Easypanel darf
laufen) und `--during-migration` (Easypanel pausiert, Ports frei). Compose-Projekte bleiben im Schnellweg an Ort und
Stelle (`volumes_in_place`; `uninstall` lässt ihre Container stehen, `resume` startet sie aus Easypanels Dateien).
Zertifikate: `take_over_certs` vorab im Export (nodectl-Traefik läuft noch nicht) und im Import; Fehler als Warnung.

## 17. Roadmap

- Deploy ohne Ausfall (Blue-Green über Traefik)
- Koexistenz-Modus mit Easypanel: nodectl ohne eigenes Traefik, Routing über Easypanels Traefik, Migration App für App
- MCP: OAuth statt Token-URL
- Deploy-Gesundheitsprüfung (`[http] health`), bei Fehler automatisch zurück
- Deploy-Status zurück an GitHub (Commit-Status)
- Builds ohne Dockerfile (Nixpacks/Buildpacks), für Easypanel-Apps, die so gebaut wurden
- Monitoring: HTTPS-Endpunkt mit Token (`/metrics`, JSON + Prometheus), Benachrichtigung bei Warnungen (E-Mail/Webhook)
