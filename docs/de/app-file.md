# Die App-Datei

Eine App-Datei beschreibt eine App in TOML: woher Code oder Image kommen, ihre Domains, Ports und Volumes und welche `.env`-Schlüssel sie braucht. Diese Seite ist die Referenz zur Datei: ein vollständiges Beispiel, jeder Abschnitt und jeder Schlüssel, die sechs App-Typen, was eine App-Datei im Repository darf und wie du eine Datei anwendest.

## Wo die Datei liegt

`nodectl` hält je App eine Datei auf dem Knoten, in `/opt/nodectl/apps/<app>.toml`. Dort bearbeitest du sie nicht: `app add` prüft eine Datei und schreibt sie, `app show` zeigt sie. Ein App-Name hat bis zu 40 Zeichen aus `a-z`, `0-9` und `-` und beginnt nicht mit `-`. Ein Teil der Datei kann auch im Repository der App liegen, siehe [unten](#die-app-datei-im-repository).

## Ein vollständiges Beispiel

```toml
name = "shop"
type = "dockerfile"

[source]
repo = "git@github.com:acme/shop.git"
branch = "main"
app_file = "nodus.toml"

[http]
domains = ["shop.example.com"]
port = 3000
redirect_www = true

[env]
required = ["STRIPE_KEY"]
generate = { SESSION_SECRET = "hex:32" }

[environment]
TZ = "UTC"

[[volume]]
name = "uploads"
mount = "/app/uploads"

[resources]
memory = "512m"
cpus = 1.5

[healthcheck]
test = ["CMD", "wget", "-qO-", "http://localhost:3000/health"]
interval = "30s"

[hooks]
pre_deploy = "npm run migrate"

[deploy]
trigger = "webhook"
ref_env = true
```

Die Datei enthält keine Geheimnisse. Werte gehören in die `.env`: siehe [Env und Geheimnisse](env-and-secrets.md).

## Schlüssel auf oberster Ebene

| Schlüssel | Typ | Bedeutung | Standard |
|---|---|---|---|
| `name` | Text | Name der App; muss zum Dateinamen passen | der App-Name |
| `type` | Text | `dockerfile`, `image`, `compose`, `database`, `proxy` oder `redirect` | Pflicht |
| `image` | Text | Image einer `image`-App, z. B. `ghcr.io/acme/api:1.4` | — |
| `engine` | Text | Image einer `database`-App, z. B. `postgres:16` | — |
| `restart` | Text | Restart-Policy von Docker | `unless-stopped` |
| `command`, `entrypoint` | Liste oder Text | ersetzen Command oder Entrypoint des Images; mit `entrypoint` allein bleibt das Command des Images | aus dem Image |
| `user`, `working_dir` | Text | Benutzer und Arbeitsverzeichnis im Container | aus dem Image |
| `aliases` | Liste | weitere Hostnamen im Docker-Netz `edge` | nur `nc-<app>` |
| `container_name` | Text | Name des Containers | `nc-<app>` |
| `network_mode` | Text | `host`, `none`, `bridge` oder `container:<name>`; die App verlässt `edge`, und `[[port]]` wird ignoriert | — |
| `networks` | Liste | weitere externe Docker-Netze | — |
| `privileged`, `cap_add`, `cap_drop`, `devices`, `security_opt`, `sysctls`, `extra_hosts`, `shm_size`, `tmpfs`, `group_add`, `hostname`, `init`, `dns`, `ulimits`, `stop_grace_period`, `stop_signal` | wie in Compose | gehen unverändert an Docker Compose | — |
| `backup_raw` | Boolean | `database`: neben dem Dump auch die Rohdateien sichern | `false` |

Compose lässt ein `$` in `command`, `entrypoint`, `user`, `working_dir`, `[healthcheck]` und `[environment]` in Ruhe: Es kommt so im Container an, wie es dasteht, und die Shell im Container setzt `$VAR` ein.

## [source]

| Schlüssel | Typ | Bedeutung | Standard |
|---|---|---|---|
| `repo` | Text | `https://github.com/…` für ein öffentliches Repository, `git@github.com:…` für ein privates | Pflicht bei `dockerfile` und `compose` |
| `branch` | Text | der Branch, der deployt wird | `main` |
| `path` | Text | Ordner im Repository: Build-Kontext oder Compose-Ordner | `.` |
| `dockerfile` | Text | Dockerfile, relativ zu `path` | `Dockerfile` |
| `compose_file` | Text | Compose-Datei, relativ zu `path` | `docker-compose.yml` |
| `compose_project` | Text | ein bestehender Compose-Projektname, der bleiben soll, mit seinen Volumes | `nc-<app>` |
| `app_file` | Text | App-Datei im Repository, relativ zu `path`, mit der Endung `.toml` | — |

## [http]

| Schlüssel | Typ | Bedeutung | Standard |
|---|---|---|---|
| `domain` oder `domains` | Text oder Liste | öffentliche Domains, mit SSL von Let's Encrypt | — |
| `port` | Zahl | Port im Container; Pflicht mit einer Domain, außer bei `proxy` | — |
| `path` | Text | nur Anfragen unter diesem Pfad-Präfix weiterleiten | — |
| `redirect_www` | Boolean | `www.<domain>` auf `<domain>` umleiten | `false` |
| `service` | Text | `compose`: der Dienst, der die Domains bekommt | `web`, `app`, `frontend`, `server`, sonst der erste |
| `url` | Text | `proxy`: das Ziel, z. B. `http://192.0.2.20:5000` | — |
| `tls_skip_verify` | Boolean | `proxy`: ein selbst signiertes Zertifikat bei einem `https`-Ziel annehmen | `false` |

## [env]

| Schlüssel | Typ | Bedeutung | Standard |
|---|---|---|---|
| `required` | Liste | Schlüssel, die die App braucht, zusätzlich zu `.env.example` im Repository | — |
| `ask` | Liste | Schlüssel, die ein Mensch über einen Einmal-Link eingibt; `env check` nennt sie unter `ask_human` | — |
| `generate` | Tabelle | Schlüssel, die einen Zufallswert bekommen, wenn sie fehlen, z. B. `{ SESSION_SECRET = "hex:32" }` | — |
| `from_example` | Boolean | die Schlüssel aus `.env.example` als Pflicht zählen | `true` |
| `public`, `secret` | Liste | Schlüssel als einfache Einstellung oder als Geheimnis markieren | geschätzt aus Name und Wert |

## [[volume]]

Ein Block je Volume. Unbekannte Felder werden abgelehnt.

| Schlüssel | Typ | Bedeutung | Standard |
|---|---|---|---|
| `name` | Text | Name; das Docker-Volume heißt `nc-<app>-<name>` | Pflicht |
| `mount` | Text | Pfad im Container | Pflicht |
| `backup` | Boolean | in Backups aufnehmen | `true` |
| `readonly` | Boolean | nur lesend einhängen | `false` |
| `type`, `source` | Text | `type = "bind"` mit `source = "/srv/data"` hängt einen Ordner des Knotens ein | Docker-Volume |
| `docker_name`, `external` | Text, Boolean | ein bestehendes Docker-Volume unter seinem eigenen Namen nutzen | — |

## [[port]]

Ein Block je Port, der kein HTTP spricht. Portbereiche, öffentliche Ports und erlaubte Quellen: [Domains, SSL, Umleitungen](domains-ssl-redirects.md).

| Schlüssel | Typ | Bedeutung | Standard |
|---|---|---|---|
| `published` | Zahl oder Text | Port auf dem Knoten oder ein Bereich wie `"10000-10100"` | Pflicht |
| `target` | Zahl oder Text | Port im Container, ein Bereich gleicher Länge | Pflicht |
| `protocol` | Text | `tcp` oder `udp` | `tcp` |
| `host_ip` | Text | Adresse, an die der Port gebunden wird, z. B. `127.0.0.1` nur für den Knoten selbst | alle IPv4- und IPv6-Adressen |
| `allow_from` | Liste | IPv4-Netze, die sich verbinden dürfen; der Port wird dann nur über IPv4 veröffentlicht | alle |

## [deploy] und [hooks]

| Schlüssel | Typ | Bedeutung | Standard |
|---|---|---|---|
| `[deploy] trigger` | Text | `manual`, `webhook` oder `poll` | `manual` |
| `[deploy] poll_minutes` | Zahl | wie oft der Knoten den Branch prüft, 0 bis 1440; `0` = aus | 15 bei `webhook`, 2 bei `poll` |
| `[deploy] keep_images` | Zahl | Images, die für `rollback` bleiben | `5` |
| `[deploy] health_timeout` | Zahl | Sekunden, die der Knoten nach einem Deploy wartet, bis der neue Container stabil läuft, 0 bis 3600; `0` = keine Prüfung | `120` |
| `[deploy] rollback` | Boolean | die Version davor wieder starten, wenn die neue nicht hochkommt | `true` |
| `[deploy] ref_env` | Boolean oder Tabelle | setzt `GIT_SHA` und `DEPLOY_TIMESTAMP` im Container; andere Namen mit `{ ref = "APP_VERSION", time = "BUILT_AT" }` | aus |
| `[hooks] pre_deploy` | Text oder Liste | läuft in einem kurzlebigen Container aus dem neuen Image, bevor es live geht | — |
| `[hooks] post_deploy` | Text oder Liste | läuft nach dem Start im neuen Container | — |
| `[hooks] service` | Text | `compose`: der Dienst, in dem die Hooks laufen | Pflicht bei `compose` |
| `[hooks] timeout` | Zahl | Sekunden je Befehl | `900` |

Wie Deploys und Hooks ablaufen: [Deploy aus GitHub](deploy-from-github.md).

## Weitere Abschnitte

| Abschnitt | Beispiel | Bedeutung |
|---|---|---|
| `[resources]` | `memory = "512m"`, `cpus = 1.5` | Grenzen für Speicher und CPU |
| `[healthcheck]` | `test = [...]`, `interval = "30s"` | Healthcheck von Docker, Schlüssel wie in Compose; der Watchdog startet einen Container neu, der ungesund bleibt |
| `[environment]` | `TZ = "UTC"` | einfache Variablen, sichtbar in der Datei |
| `[extra_labels]` | `"com.example.team" = "web"` | weitere Docker-Labels |
| `[watchdog]` | `enabled = false` | der Watchdog lässt diese App in Ruhe |
| `[build]` | `args_from_env = ["PUBLIC_API_URL"]` | Werte aus der `.env`, die `docker build` als Build-Argumente bekommt |
| `[backup]` | `dump = "postgres"`, `exclude = ["/data/cache"]` | eine Datenbank im Container der App, Ordner, die ausgelassen werden; siehe [Backups und Garage](backups.md) |
| `[[file]]` | `name`, `mount`, `mode` | eine mit `file put` abgelegte Datei, nur lesend eingehängt |
| `[[redirect]]` | `from`, `to`, `permanent`, `keep_path` | Umleitungen; siehe [Domains, SSL, Umleitungen](domains-ssl-redirects.md) |

## App-Typen

**`dockerfile`** baut ein Image aus einem Repository mit Dockerfile, eines je Commit.

```toml
type = "dockerfile"
[source]
repo = "https://github.com/acme/shop.git"
[http]
domain = "shop.example.com"
port = 3000
```

**`image`** betreibt ein fertiges Image. `deploy` zieht es neu; `app update` wechselt auf einen neueren Tag.

```toml
type = "image"
image = "ghcr.io/acme/api:1.4"
[http]
domain = "api.example.com"
port = 8080
```

**`compose`** betreibt eine Compose-Datei aus einem Repository. Deine Datei bleibt, wie sie ist; `nodectl` legt eine Override-Datei darüber, mit Labels, dem Netz `edge`, dem Routing für Traefik und einer Restart-Policy für Dienste ohne eigene. Die `.env` ist die Variablendatei von Compose, deine Compose-Datei nutzt ihre Werte also als `${KEY}`.

```toml
type = "compose"
[source]
repo = "https://github.com/acme/blog.git"
compose_file = "compose.yml"
[http]
domain = "blog.example.com"
port = 8080
service = "web"
```

**`database`** betreibt `postgres`, `mysql`, `mariadb`, `mongo`, `redis` oder `valkey` aus dem offiziellen Image. Das Volume `data` kommt von selbst, `env check` fragt nach `POSTGRES_PASSWORD` (oder `MYSQL_ROOT_PASSWORD`, `MARIADB_ROOT_PASSWORD`), und Backups ziehen vorher einen Dump. Andere Apps erreichen sie als `nc-db`.

```toml
type = "database"
engine = "postgres:16"
```

**`proxy`** gibt einem Ziel außerhalb von Docker eine Domain mit SSL: einem Gerät in deinem Netz, einem Dienst auf dem Knoten (`http://host.docker.internal:<port>`) oder einem anderen Server. Einen Container gibt es nicht; `status` prüft, ob das Ziel antwortet.

```toml
type = "proxy"
[http]
domain = "nas.example.com"
url = "http://192.0.2.20:5000"
```

**`redirect`** hält Domains, die nur umleiten, ohne Container.

```toml
type = "redirect"
[[redirect]]
from = ["old-shop.example.com", "www.old-shop.example.com"]
to = "https://shop.example.com"
```

## Die App-Datei im Repository

Was die App braucht, kann in ihrem Repository stehen; wo sie läuft, bleibt auf dem Knoten. Für Apps vom Typ `dockerfile` und `compose` setzt du `[source] app_file` in der Datei auf dem Knoten. Jeder relative Pfad zu einer `.toml`-Datei geht; diese Seiten nutzen `nodus.toml`.

```toml
# auf dem Knoten: apps/shop.toml
type = "dockerfile"
[source]
repo = "https://github.com/acme/shop.git"
app_file = "nodus.toml"
[http]
domain = "shop.example.com"
```

```toml
# im Repository: nodus.toml
[http]
port = 3000
[env]
required = ["STRIPE_KEY"]
[[volume]]
name = "uploads"
mount = "/app/uploads"
```

`nodectl` liest die Datei nach jedem Checkout und führt sie mit der Datei auf dem Knoten zusammen:

- **Der Knoten gewinnt.** In `[http]`, `[env]`, `[deploy]`, `[hooks]`, `[environment]` und `[resources]` werden die Schlüssel einzeln zusammengeführt, und die Listen `[env] required` und `ask` addieren sich. Jeder andere Abschnitt und jede andere Liste, etwa `[[volume]]` oder `[backup]`, kommt nur dann aus dem Repository, wenn die Datei auf dem Knoten keine hat.
- **Nie aus dem Repository:** `name`, `type`, `[source]`, `aliases`, `container_name`, `networks`, `[extra_labels]`, `[[redirect]]`, die Schlüssel `domain`, `domains`, `redirect_www` und `url` in `[http]`, `trigger` und `poll_minutes` in `[deploy]` sowie `[env] public`. `plan` nennt sie unter `ignored`.
- **Erst nach Freigabe:** `[[port]]`, Ordner des Knotens (`type = "bind"`), `privileged`, `cap_add`, `devices`, `security_opt`, `sysctls` und `network_mode`. Bis ein Mensch sie freigibt, bleiben sie außen vor, und der Deploy eines Commits, der neue oder geänderte verlangt, stoppt mit `APPROVAL_REQUIRED`. Die laufende Version bleibt.

`plan` zeigt unter `repo_file`, was aus dem Repository kommt und was unter `needs_approval` wartet. Zeig die Anfrage dem Menschen, dann gib frei:

```bash
nodusctl web-1 app approve shop                  # Vorschau: was die Datei verlangt
nodusctl web-1 app approve shop --confirm shop   # freigeben; ein wartender Commit wird als Job deployt
```

Über MCP erledigt `app_repo_approve` dasselbe in zwei Schritten, den zweiten mit dem `confirm_token`. Eine Freigabe gilt genau für diese Teile; ändern sie sich, fragt die App erneut.

## Eine Datei anwenden

1. Gib die Datei an den Knoten:
   ```bash
   nodusctl web-1 app add shop --stdin < shop.toml
   ```
   `app add` prüft die Datei, schreibt sie und startet nichts. Eine Datei, die nicht passt, stoppt mit `CONFLICT` und sagt, warum. `--force` ersetzt eine vorhandene Datei. Flags gehen auch: `app add shop --type dockerfile --repo https://github.com/acme/shop.git --domain shop.example.com --port 3000`.
2. Sieh nach, was fehlt und was sich ändern würde:
   ```bash
   nodusctl web-1 env check shop
   nodusctl web-1 plan shop
   ```
   `plan` ändert nichts. Es listet `actions` wie `build`, `create`, `recreate` und `update_redirects`, die `changes` Feld für Feld und Warnungen wie `ENV_INCOMPLETE` oder `PORT_PUBLIC`.
3. Starte die App:
   ```bash
   nodusctl web-1 deploy shop
   ```
   `deploy` holt den neuesten Code oder das neueste Image. Nach einer Änderung an der Datei oder der `.env` reicht `apply`: Es baut nur, wenn es noch kein Image gibt.

Einzelne Teile änderst du mit eigenen Befehlen, danach `plan` und `apply`: `volume add`, `port add` und `file put`. Über MCP schreibt `app_define` die Datei (`replace=true` ersetzt sie) und gibt den Plan zurück, und `app_run` mit `action="deploy"` oder `"apply"` startet die App.

## Weiter

- [Deploy aus GitHub](deploy-from-github.md) — Builds, Auto-Deploy und Rollback.
- [Env und Geheimnisse](env-and-secrets.md) — die `.env` ohne Chat füllen.
- [Domains, SSL, Umleitungen](domains-ssl-redirects.md) — Domains, Zertifikate und Ports.
