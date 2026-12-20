# nodectl

Agent-first Docker-Knotenverwaltung für Ubuntu. Spezifikation: [SPEC.md](SPEC.md), Skill für Agenten: [skill/SKILL.md](skill/SKILL.md),
MCP-Konnektor: [mcp/](mcp/) (siehe [skill/mcp.md](skill/mcp.md)).

```
nctl                     lokaler Client (Knotenliste, init, Migration, GitHub-Key, SSH-Durchreichung)
node/nodectl             läuft auf dem Knoten (Python ≥ 3.10, nur Standardbibliothek)
node/init.sh             Bootstrap: Docker, User nodectl, SSH-Härtung, ufw, Auto-Updates, Traefik + Let's Encrypt
node/migrate-easypanel   Migration Easypanel → nodectl inkl. Deinstallation von Easypanel
github/deploy.yml        Vorlage für Auto-Deploy per GitHub Action
mcp/nodectl_mcp.py       MCP-Server: ein Konnektor für alle Knoten (stdio lokal, HTTP auf einem Server)
mcp/install-local.sh     Variante A: lokal für Claude Desktop / Claude Code
mcp/install-mcp.sh       Variante B: auf einem Knoten (nativ per systemd oder als Container), Gateway-Schlüssel, Token
skill/                   Skill: SKILL.md + Detaildateien (setup, apps, secrets, move-backup, migration, troubleshooting, mcp)
```

## Schnellstart

```bash
./nctl node add web-1 --host 203.0.113.10 --email du@domain.de
./nctl node init web-1                       # einmalig, braucht Root-Login per SSH-Key
./nctl web-1 status

./nctl web-1 app add shop --type dockerfile --repo git@github.com:acme/shop.git --domain shop.example.de --port 3000
./nctl web-1 repokey shop                    # nur bei privatem Repo: Key bei GitHub als Deploy-Key eintragen
./nctl web-1 env check shop
./nctl web-1 env generate shop SESSION_SECRET
printf '%s' "$STRIPE_KEY" | ./nctl web-1 env set shop STRIPE_KEY
./nctl web-1 plan shop
./nctl web-1 deploy shop
./nctl github connect web-1 shop                  # Auto-Deploy per Webhook (gh lokal angemeldet)
./nctl env copy web-1/db/POSTGRES_PASSWORD web-2/shop/DATABASE_URL --template 'postgres://app:{url}@nc-db/app'
```

Ganze `.env` übernehmen oder bequem per Browser pflegen:
```bash
./nctl web-1 env import shop < .env                  # zusammenführen; --replace ersetzt, --dry-run zeigt nur
./nctl web-1 config set link_domain nodectl.domain.de   # nur nötig, wenn der Knotenname nicht auf den Server zeigt
./nctl web-1 env link shop                           # Einmal-Link: .env einfügen/ergänzen
./nctl web-1 env link shop --edit --confirm shop     # Einmal-Link: vorhandene .env bearbeiten
```

Backup (z. B. Hetzner Storage Box per SFTP):
```bash
./nctl web-1 backup target set --type sftp --repository sftp:u123@u123.your-storagebox.de:/backups/web-1 --port 23
#   → öffentlichen Schlüssel aus der Antwort bei der Storage Box eintragen
./nctl web-1 backup target test
./nctl web-1 backup password --reveal --confirm backup   # in den Passwortmanager!
./nctl web-1 backup run --all                             # danach täglich per Timer
./nctl web-1 backup restore shop-db --confirm shop-db
```

Befehle im Container, Knotenregeln, Aktualisieren:
```bash
./nctl web-1 app exec shop --confirm shop -- php artisan migrate --force
printf 'php artisan tinker --execute="dump(config(\'app.env\'))"\n' | ./nctl web-1 app exec shop --confirm shop --stdin -- sh -s
./nctl web-1 app exec shop --confirm shop --oneoff -- sh -c 'ls -la /app'   # wenn die App nicht startet
printf -- '- Port 8420 gehört dem Release-Agent – nicht anfassen\n' | ./nctl web-1 rules set
./nctl node update web-1 --ssh-banner          # neues nodectl + Leitfaden + /AGENTS.md, Login-Meldung, Banner
```

Startskript / Konfigdatei ohne neues Image:
```bash
./nctl web-1 file put shop start.sh --mount /nodectl/start.sh --mode 755 < start.sh
#   App-Datei: entrypoint = ["/nodectl/start.sh"], optional [hooks] pre_deploy / post_deploy
```

Auslastung (Schema `nodectl.metrics/v1`, siehe SPEC §12):
```bash
./nctl all metrics                         # Host + Container + Apps aller Knoten, mit Warnungen
./nctl web-1 metrics history --since 24h   # Verlauf (Timer misst alle 5 min)
./nctl web-1 config set alerts.disk_percent 80
```

Vorhandene Container übernehmen, Updates, Umzug, Diagnose:
```bash
./nctl web-1 app adopt homeassistant              # Vorschau (ändert nichts)
./nctl web-1 app adopt homeassistant --confirm homeassistant
./nctl web-1 app outdated                         # neue Image-Versionen?
./nctl web-1 app update homeassistant --tag 2026.11.3
./nctl app move shop --from web-1 --to web-2      # samt Daten, .env, Zertifikaten
./nctl web-1 doctor                               # was ist kaputt und wie behebe ich es?
./nctl web-1 deploy shop --async && ./nctl web-1 job wait <id>
```

Datenbank daneben: `./nctl web-1 app add shop-db --type database --engine postgres:16`, dann
`env generate shop-db POSTGRES_PASSWORD`, `apply shop-db`. Erreichbar für andere Apps unter `nc-shop-db`.

## Migration von Easypanel (gleicher Server)

```bash
./nctl node add alt --host 203.0.113.20 --email du@domain.de
./nctl node migrate alt inventory                                         # nur lesen
./nctl node migrate alt export --out /root/ep-export --confirm easypanel  # Ausfall beginnt
./nctl node migrate alt uninstall --bundle /root/ep-export --confirm easypanel
./nctl node init alt
./nctl node migrate alt import --bundle /root/ep-export --apply
./nctl alt status
```
Abbruch nach dem Export: `./nctl node migrate alt resume --bundle /root/ep-export`.

## MCP-Konnektor

```bash
bash mcp/install-local.sh                         # A: lokal, gibt den Eintrag für Claude Desktop / Claude Code aus
# B: auf einem Knoten als root (DNS mcp.domain.de → Server):
bash mcp/install-mcp.sh --domain mcp.domain.de    # nativ (systemd); --docker = eigener Container ohne docker.sock
cat /etc/nodectl-mcp/connector-url                # URL für Claude → Konnektoren (enthält das Token)
bash mcp/install-mcp.sh --add-node web-2 --host 203.0.113.11   # weiterer Knoten, dann Schlüssel per nctl eintragen:
echo '<pubkey>' | ./nctl web-2 gatewaykey add mcp-web-1 --scope operate --from <server-ip>
```
Gateway-Schlüssel dürfen nur `nodectl …` ausführen (Scope `read`, `operate`, `full`), ohne Shell und Portweiterleitung.

## Stand v0.7 (getestet mit echtem Docker 29, Traefik 3.6, Postgres 16, sshd)
- MCP-Server mit 25 Werkzeugen über stdio und HTTP (SDK 1.x und 2.x), Token-Zugang, Vorschau/Bestätigung, Umzug
  zwischen zwei Knoten über Gateway-Schlüssel; Installation nativ und als Container (über Traefik) in der Testumgebung
- Gateway-Schlüssel: Shell, env-Präfix, Steuerzeichen, Portweiterleitung und Befehle außerhalb des Scopes werden abgewiesen
- `app exec` (Befehl, Skript per stdin, Einmal-Container, Compose-Dienst, Job, Zeitlimit) mit geschwärzter Ausgabe; über
  den Konnektor mit Vorschau, Bestätigung und befristeter Freigabe
- Hinweise für fremde Agenten (`/AGENTS.md`, Login-Meldung, SSH-Banner), `nodectl guide`, Knotenregeln, `nctl node update`
- Umleitungen (`redirect_www`, `[[redirect]]`, `type = redirect`; 301/302 mit Pfad) und Übernahme aus Easypanel;
  `app rename` mit Rückfall (Volumes, .env, Dateien, Alias, Datenbank)
- Dockerfile-Apps aus Git: Build, Traefik/HTTPS-Routing, `.env`, Redeploy, Rollback, Logs
- Image-, Datenbank- und Compose-Apps; Volumes, Port-Mapping, Speicherlimits
- Autostart nach Neustart des Docker-Daemons
- `nctl` über SSH inkl. `env set` per stdin; Deploy-Key mit forced command (andere Befehle werden abgewiesen)
- `env import`, Einmal-Links in allen vier Modi über Container + Traefik + HTTPS, inkl. Ablauf
- Backup + Restore gegen lokal, SFTP, rsync und S3 (S3-kompatibler Testserver); Datenbank-Dump, Volumes, Eigentümer
- Hooks (pre_deploy hält bei Fehler die alte Version online), Startskript per `file put` + `entrypoint`
- `app adopt` inkl. Host-Netz, Geräte, privileged; Rückfall auf den alten Container bei Fehlstart (getestet)
- `app move` zwischen zwei Docker-Daemons: Volumes mit Eigentümern, `.env`, Dateien, Datenbank per Dump, Zertifikate
- Zertifikatsübernahme bei Migration und Umzug, mit automatischem Rückfall bei Ablehnung durch Traefik
- `app outdated`/`app update` gegen Docker Hub, ghcr.io, lscr.io; `doctor`; Watchdog mit Begrenzung; Hintergrund-Jobs
- Erste echte Migration: Easypanel mit 3 gestoppten Diensten + Weiterleitung auf Home Assistant, ohne Eingriff in die übrigen Container
- Proxy-Apps (Domain → URL im LAN/auf dem Host) über Traefiks Dateiprovider; Migration übernimmt Easypanel-Weiterleitungen
- Metriken: Host (CPU inkl. iowait/steal, RAM, Swap, Disks, Netz), alle Container inkl. Neustartschleife/OOM, Verlauf, Schwellwerte
- `init.sh` bricht bei Easypanel oder belegtem Port 80/443 ab, bevor es etwas ändert
- Migration gegen nachgestellte Easypanel-Umgebung (Swarm, Bind-Volumes, Traefik-Dateikonfig, Postgres, Compose):
  Daten, Domains, Ports, Env und alte Hostnamen bleiben erhalten

**Auf echtem Server getestet (Ubuntu 24.04):** `init.sh --existing-host`, Migration aus Easypanel, Let's Encrypt,
Helper-Image per `apk`. **Noch nicht:** `init.sh` auf einem frischen Server (ufw, SSH-Härtung, Docker-Installation).
**Zweiter echter Server (Ubuntu 24.04):** leere Easypanel-Installation migriert (Dienste außerhalb Docker
unberührt), MCP als Container hinter Traefik mit Let's Encrypt, Aufruf über HTTPS von außen.
**Noch nicht auf echtem Server:** MCP nativ per systemd mit ufw. Geplant: Deploy ohne Ausfall, Benachrichtigungen,
Koexistenz-Modus mit Easypanel, OAuth für den Konnektor, Builds ohne Dockerfile.

Lokal testen ohne Server: `NODECTL_ROOT=$(mktemp -d) node/nodectl describe`
