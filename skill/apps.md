# Apps

Eine App = eine Datei `apps/<app>.toml` auf dem Knoten (Soll-Zustand) + Compose-Projekt `nc-<app>`, Container `nc-<app>`.
App-Namen: `a-z`, `0-9`, `-`, max. 40 Zeichen. Alle Apps hängen im Netz `edge` und erreichen sich als `nc-<app>`.

## Typen
| Typ | Quelle | Typisch |
|---|---|---|
| `dockerfile` | GitHub-Repo mit Dockerfile (`[source]`) | eigene Anwendungen, Auto-Deploy |
| `image` | fertiges Image (`image = "…"`) | Standardsoftware, übernommene Container |
| `compose` | Compose-Datei im Repo (`[source] compose_file`) | mehrteilige Stacks; nodectl legt nur ein Override darüber |
| `database` | `engine = "postgres:16"` (auch mysql, mariadb, mongo, redis, valkey) | Volume `data` und Pflicht-Env automatisch |
| `proxy` | `[http] url = "http://192.168.1.10:8123"` | Domain mit SSL auf ein Gerät im LAN oder einen Dienst auf dem Host |
| `redirect` | nur `[[redirect]]`-Blöcke | Alt-/Zweitdomains, die per 301/302 auf eine andere Domain umleiten |

## App-Datei (die wichtigsten Felder)
```toml
type = "dockerfile"
command = ["npm", "start"]            # optional, ebenso entrypoint, user, working_dir
restart = "unless-stopped"            # Standard = Autostart nach Reboot

[source]
repo = "git@github.com:acme/shop.git" # privat: Lese-Schlüssel per repokey
branch = "main"
path = "."                            # Build-Kontext im Repo
# dockerfile = "Dockerfile"

[http]
domain = "shop.example.com"           # oder domains = ["a.de", "www.a.de"]
port = 3000                           # Port IM Container
# path = "/api"                       # optional PathPrefix

[env]
required = ["STRIPE_KEY"]             # zusätzlich zu .env.example im Repo

[[volume]]
name = "uploads"
mount = "/app/uploads"
# backup = false
# type = "bind" + source = "/srv/daten"   Host-Pfad statt Docker-Volume
# readonly = true

[[port]]                              # nur für Nicht-HTTP; HTTP immer über [http]
published = 5432
target = 5432
host_ip = "127.0.0.1"                 # ohne host_ip öffentlich (IPv4 und IPv6)

[[port]]                              # Bereich, z. B. RTP für Asterisk (max. 1000 Ports)
published = "10000-10100"
target = "10000-10100"
protocol = "udp"

[[port]]                              # nur bestimmte Absender (z. B. SIP nur vom Trunk-Anbieter)
published = 5060
target = 5060
protocol = "udp"
allow_from = ["198.51.100.0/24"]       # IPv4-Netze; Port wird dann nur über IPv4 veröffentlicht

[resources]
memory = "512m"
cpus = 1.5

[hooks]                               # nur bei neuer Version
pre_deploy = ["npm run migrate"]      # mit dem NEUEN Image; Fehler → alte Version bleibt online
post_deploy = "php artisan cache:clear"

[environment]                         # nicht geheime Werte; Geheimes gehört in .env
TZ = "Europe/Berlin"

[backup]
exclude = ["/data/backup"]            # Ordner in Volumes, die nicht gesichert werden (z. B. eigene Backups der App)
dump = "mongo"                        # nur bei Datenbank IM App-Container: mongo | postgres | mysql | mariadb
# data_dir = "/data/db"               # Rohdateien der Datenbank (Standard je Engine) – werden nicht kopiert
# port = 27017; user = "…"; password_env = "DB_PASSWORD"; uri_env = "MONGODB_URI"   Zugang (Werte aus der .env)
# tools_image = "mongo:8"             # Werkzeug-Image (Standard: mongo:8, postgres:17, mysql:8.4, mariadb:11)
# service = "db"                      # bei Compose: Dienst mit der Datenbank
# keep_raw = true                     # Rohdateien zusätzlich sichern
```
Weitere Docker-Optionen werden durchgereicht: `container_name`, `network_mode` (`host` → Domain wird über
`host.docker.internal:<port>` geroutet), `networks`, `devices`, `privileged`, `cap_add`/`cap_drop`, `extra_hosts`,
`shm_size`, `sysctls`, `tmpfs`, `group_add`, `hostname`, `init`, `dns`, `healthcheck`, `[watchdog] enabled = false`.
Unbekannte Felder in `[[volume]]` werden abgelehnt. Keine Geheimnisse in die App-Datei.

## Neue App aus GitHub
1. App-Namen aus dem Repo ableiten, Domain und internen Port klären (Dockerfile `EXPOSE`, README).
2. Datei anlegen: `app_define` bzw. `nctl <k> app add <app> --stdin < app.toml` (oder kurz
   `app add <app> --type dockerfile --repo … --domain … --port …`).
3. Privates Repo: `github_deploy` bzw. `repokey <app>` → öffentlichen Schlüssel dem Menschen geben:
   GitHub → Repo → Settings → Deploy keys, **ohne** Schreibrecht.
4. `.env`: `env check` → fehlende Werte erzeugen oder per Link eintragen lassen (`secrets.md`).
5. `plan` zeigen, dann `deploy`. Erfolg: `status`, bei Problemen `logs --tail 100`.
6. DNS-Hinweis für die Domain geben.

**Commit und Bauzeit in der App:** `[deploy] ref_env = true` setzt bei jedem Container `GIT_SHA` (deployter Commit)
und `DEPLOY_TIMESTAMP` (Bauzeit des Images); andere Namen: `ref_env = { ref = "APP_VERSION", time = "BUILT_AT" }`.
Als Build-Argument steht `GIT_SHA` ohnehin zur Verfügung.

## Auto-Deploy bei Push
Standard ist der **Webhook mit Nachschauen als Netz**:
- Lokal mit `gh` (auf dem Rechner des Menschen installiert und angemeldet) geht alles in einem Schritt:
  `nctl github connect <knoten> <app>` trägt den Lese-Schlüssel ein, schaltet den Webhook ein und legt ihn bei
  GitHub an. Das Secret geht dabei nur Knoten → nctl → gh, nie in den Chat.
- Ohne gh: `hook enable <app>` (MCP `app_webhook(op="enable")`), dann `hook link <app>` (MCP `op="link"`) → der Mensch
  sieht URL und Secret einmal im Browser und trägt sie unter Settings → Webhooks ein (application/json, push).
- `hook show <app>`: URL, Branch, letzte Zustellungen (Ping 200 = angekommen), letzter automatischer Deploy.
- **Webhook-URL:** Apps mit Domain bekommen `https://<app-domain>/.well-known/nodectl-hook/<app>` – Traefik leitet nur
  diesen Pfad an den Webhook-Empfänger, die App sieht ihn nie; nach `app move` folgt die URL der DNS-Umstellung.
  Apps ohne Domain: `https://<link_domain>/hook/<app>` (an den Knoten gebunden). Die Knoten-URL bleibt für ältere
  Webhooks gültig; `nctl github connect <knoten> <app>` stellt einen vorhandenen Webhook auf die neue URL um.
- Der Knoten schaut zusätzlich alle 15 min nach (`[deploy] poll_minutes`), falls ein Webhook verloren ging.
  Nur Nachschauen ohne Webhook: `hook enable <app> --poll-only` (Standard alle 2 min; braucht nur den Lese-Schlüssel).
- Fehlgeschlagener Build: alte Version läuft weiter, derselbe Commit wird nicht endlos neu versucht (nächster Push
  oder `deploy <app>`). Laufender Deploy: der Webhook wartet und läuft danach.
- Andere CI: `POST <url>` mit `Authorization: Bearer <secret>`, optional JSON `{"ref": "<sha>"}`.
- Alternative mit Tests vor dem Deploy: GitHub Action (`nctl github-key <knoten> <app> --repo owner/name` +
  `github/deploy.yml`); der Schlüssel darf auf dem Knoten nur `deploy <app>` auslösen.

App-Datei-Einträge dazu (auf dem Knoten, nie aus dem Repo):
```toml
[deploy]
trigger = "webhook"     # oder "poll" bzw. "manual" (Standard)
poll_minutes = 15       # Netz unter dem Webhook; 0 = aus
```

## App-Datei im Repo (`nodectl.toml`)
Was die App braucht, kann im Repo liegen; wo sie läuft, steht auf dem Knoten. Auf dem Knoten:
```toml
[source]
repo = "git@github.com:acme/shop.git"
branch = "main"
app_file = "nodectl.toml"            # relativ zu [source].path
[http]
domains = ["shop.example.com"]
```
Im Repo z. B. `[http] port`, `[[port]]`, `[[volume]]`, `[env]`, `[hooks]`, `[environment]`, `[resources]`, `[deploy] ref_env`.
- Der Knoten gewinnt bei gleichen Schlüsseln. Nie aus dem Repo: `name`, `type`, `[source]`, Domains, Aliase,
  Umleitungen, `trigger`/`poll_minutes` (stehen in `app show` → `_repo.ignored`).
- `[env]` im Repo: `required = […]`, `ask = […]` (Mensch per Link), `generate = { KEY = "hex:32" }` (nodectl erzeugt
  fehlende Werte beim Deploy selbst; Formate `base64url`, `base64`, `hex`, `alnum`, `uuid`, auch
  `{ format = "alnum", length = 40, prefix = "sk_" }`), `from_example = false` (`.env.example` nicht als Pflicht).
- **Heikles nur nach Freigabe:** `[[port]]`, Host-Ordner (`type = "bind"`), `privileged`, `cap_add`, `devices`,
  `security_opt`, `sysctls`, `network_mode`. Kommt so etwas neu oder geändert mit einem Push, bricht der Deploy mit
  `APPROVAL_REQUIRED` ab, die alte Version läuft weiter. Dem Menschen zeigen (`app approve <app>` = Vorschau), nach
  seinem OK `app approve <app> --confirm <app>` (MCP `app_repo_approve`) – das startet den Deploy.
- `plan` zeigt unter `repo_file`, was aus dem Repo kommt und was auf Freigabe wartet.
- Aus dem Dockerfile allein lässt sich das nicht ableiten: `EXPOSE` sagt nicht, welcher Port die Weboberfläche ist oder
  welcher öffentlich auf welchem Host-Port liegen soll; Domain, Sicherung und Pflicht-Variablen stehen dort nicht.

## Ports, Bereiche, Absender-Listen
- `port add <app> 10000-10100:10000-10100/udp`, mit Absender-Liste `port add <app> 5060:5060/udp --allow-from 198.51.100.0/24`.
- `allow_from` setzt nodectl als iptables-Regel in `DOCKER-USER` (Root-Dienst `nodectl-firewall`, nach jeder Änderung,
  beim Booten und alle 5 min). Docker umgeht ufw – das hier wirkt trotzdem. `firewall show` zeigt Soll und Ist;
  `doctor` meldet, wenn die Regeln fehlen. Nur IPv4: solche Ports werden nicht über IPv6 veröffentlicht.
- Telefonie (Asterisk): SIP 5060/udp + RTP-Bereich 1:1 veröffentlichen, `PUBLIC_IP` in der App setzen. Absender-IP bleibt
  erhalten (anders als im Swarm-Ingress), RTP funktioniert.

## Ändern, neu starten, zurück
- Datei ersetzen (`app_define(replace=true)` / `app add --stdin --force`) oder gezielt `volume add`, `port add`,
  `file put` → `plan` → `apply`. `.env`-Änderungen brauchen ebenfalls `apply`.
- `deploy` holt immer den neuesten Stand (oder `--ref <sha|branch|tag>`); `apply` baut nur, wenn kein Image existiert.
- Neustart: `apply --force-recreate` (MCP: `action="restart"`).
- Zurück: `rollback` (vorheriges Image) oder `--to <sha>`; das nächste `deploy` hebt den Pin auf.
- Absichtlich stoppen: `app stop <app> --reason "…"` – doctor und Watchdog lassen die App dann in Ruhe. `app start`.
- Entfernen: `app remove --confirm <app>`; Volumes bleiben, außer `--purge-volumes` (vorher Backup anbieten).

## Startskripte und Konfigdateien
`file put <app> <name> --mount /pfad [--mode 755]` (Inhalt per stdin) bindet die Datei schreibgeschützt ein.
Eigenes Startskript: `entrypoint = ["/nodectl/start.sh"]` – das CMD des Images bleibt automatisch erhalten.
`$VAR` in `command`/`entrypoint` wird für Compose maskiert und erst im Container ausgewertet.

## Befehle und Skripte im Container
Für Migrationen, Einrichtungs- und Analyseskripte – statt `docker exec`:
- `app exec <app> --confirm <app> -- php artisan migrate --force` (MCP: `app_exec(command=[…])`).
- Skript: `printf '…' | nctl <k> app exec <app> --confirm <app> --stdin -- sh -s` (MCP: `app_exec(script="…")`).
- Compose-Apps: `--service <dienst>`; außerdem `--user`, `--workdir`, `--timeout` (Standard 120 s, max. 3600).
- App startet nicht (Absturzschleife, fehlende Migration): `--oneoff` startet einen Einmal-Container aus dem Image mit
  Env, Volumes und Netz der App, ohne Traefik-Verkehr; danach wird er entfernt.
- Lange Befehle mit `--async` (MCP automatisch ab 150 s) → Job.
- Ausgabe: `exit_code`, `stdout`, `stderr` (je die letzten 60 000 Zeichen). Werte aus der .env der App werden durch
  `[env:KEY]` ersetzt (`OUTPUT_REDACTED`); ein Exit-Code ≠ 0 ist kein Fehler des Werkzeugs (`NONZERO_EXIT`).
- Jeder Aufruf steht im Audit-Log (Befehl, Exit-Code – keine Ausgabe). Deshalb keine Geheimnisse in den Befehl schreiben.
- Über den Konnektor: Vorschau → OK → `confirm_token`. Erlaubt der Mensch ausdrücklich mehrere Befehle, beim
  bestätigten Aufruf `grant_minutes` (max. 60) setzen; die Freigabe gilt nur für diese App.

## Umleitungen (301/302)
- `www` auf die Hauptdomain: in `[http]` einfach `redirect_www = true`.
- Weitere Domains (Alt-Domains, Tippfehler-Domains, andere Endung) – in der App, deren Domain das Ziel ist:
  ```toml
  [[redirect]]
  from = ["alt-shop.de", "www.alt-shop.de"]
  to = "https://shop.example.com"   # Pfad und Parameter werden angehängt
  # permanent = false               # 302 statt 301
  # keep_path = false               # immer auf die Startseite
  ```
- Domains, die nur umleiten (kein Container): eigene App `type = "redirect"` mit `[[redirect]]`-Blöcken
  (kurz: `app add alt --type redirect --from a.de,www.a.de --to https://b.de`).
- Umleitungen ändern startet keinen Container neu; `plan` zeigt `update_redirects`. Zertifikate holt Traefik für jede
  Quelldomain (DNS muss auf den Knoten zeigen; `doctor` prüft das). Beim Umzug wandern sie mit der App.

## Umbenennen
`app rename <alt> <neu> --confirm <alt>` (MCP: `app_rename`, zwei Schritte): Konfiguration, .env, Dateien, Status,
Quellcode, Repo-/Deploy-Schlüssel und Routen ziehen mit; Docker-Volumes bleiben unter ihrem alten Namen
(`docker_name`, keine Kopie), der alte Hostname `nc-<alt>` bleibt als Alias, damit `DATABASE_URL` & Co. weiter
funktionieren. Kurze Unterbrechung; schlägt der Start fehl, wird automatisch der alte Stand wiederhergestellt.
Compose-Apps behalten ihren Projektnamen. Alte Backups bleiben unter `app:<alt>` abrufbar (`backup ls <alt>`).
Nur den Containernamen ändern (z. B. übernommene Container): `container_name` in der App-Datei, dann `apply`.

## Proxy-Apps
`app add <name> --type proxy --domain home.example.com --url http://192.168.1.10:8123`
(Dienst auf demselben Host: `http://host.docker.internal:<port>`; selbstsigniertes https-Ziel: `tls_skip_verify = true`).
`status`/`doctor` prüfen, ob das Ziel antwortet.

## Vorhandene Container übernehmen
1. `status --containers` → `unmanaged_containers`.
2. `app adopt <container>` (Vorschau): App-Datei, Ports, Geräte, privileged, Volumes. Mit dem Menschen durchgehen:
   öffentliche Ports? Verweise anderer Container auf den Namen? (Name bleibt gleich, die interne IP ändert sich.)
3. Mit OK: `--confirm <app>` – kurzer Neustart; der alte Container bleibt als `<name>-pre-nodectl` gestoppt liegen,
   bei Fehlern (auch Absturzschleifen) automatischer Rückfall (`ADOPT_FAILED`). Env-Variablen wandern in `.env`.
4. Nach 1–2 Tagen ohne Probleme: `app adopt-cleanup <app> --confirm <app>`.

Bewährt: Home Assistant mit `network_mode = "host"` und Geräten (`/dev/ttyACM0`) läuft nach der Übernahme in
Sekunden wieder; IPv6-Portbindungen bleiben erhalten.

## Updates
`app outdated` vergleicht Digests und sucht neuere Versions-Tags (Docker Hub, ghcr, lscr, …).
`update` normal anbieten, `major_available` nur mit Hinweis auf Änderungen/Datenmigration.
Ausführen: `app update <app> [--tag <version>]` – sichert vorher (falls Backup-Ziel), startet neu, Rückweg per `rollback`.
