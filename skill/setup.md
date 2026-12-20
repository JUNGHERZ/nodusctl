# Knoten einrichten

## Neuer Server (frisches Ubuntu)
1. Der Mensch braucht Root-Zugang per SSH-Schlüssel. Abweichender Port (Portweiterleitung, externe Firewall):
   den **von außen** erreichbaren Port angeben.
2. `nctl node add <name> --host <ip|dns> [--port 22] --email <mail-für-lets-encrypt>`
3. `nctl node init <name> --async` → `nctl node job <name> <job-id>` bis `state: done`.
4. `nctl <name> status` und `nctl <name> doctor`.

`init` (idempotent, darf wiederholt werden) installiert nur fehlende Pakete, aktualisiert keine vorhandenen und
verhindert automatische Dienst-Neustarts durch `needrestart`. Es richtet ein: Docker + Compose (nur falls fehlend), Benutzer `nodectl`
(Docker-Gruppe, kein sudo), `/opt/nodectl`, Traefik v3.6 mit Let's Encrypt (HTTP-Challenge), Netz `edge`, Helper-Image,
Timer für Backup (täglich, ohne Ziel inaktiv), Metriken (5 min) und Watchdog (2 min). Außerdem – abschaltbar –
ufw (SSH-Ports aus der laufenden sshd-Konfiguration, 80, 443), SSH ohne Passwort, automatische Sicherheitsupdates.
Optionen: `--backup-time 03:15`, `--no-firewall`, `--no-ssh-hardening`, `--no-auto-updates`, `--allow-port <port>`.

## Bestehender Server mit laufenden Containern
`init` bricht ab, **bevor** es etwas ändert, wenn es Probleme sieht:
- `EASYPANEL_DETECTED` → Migration vorschlagen (`migration.md`).
- `EXISTING_WORKLOAD` (fremde Container) → mit dem Menschen klären; dann `--existing-host`
  (= keine Firewall-, SSH- oder Update-Änderungen). Fremde Container bleiben unberührt.
- `PORT_IN_USE` (80/443 belegt) → wer belegt sie? Erst danach weiter.
- `NAME_CONFLICT` → Container/Netz namens `traefik`/`edge` existiert schon.
- `HOST_SERVICES_EXPOSED` → Dienste außerhalb Docker (pm2/Node, NFS, Datenbanken …) lauschen öffentlich und würden
  durch ufw gesperrt. Mit dem Menschen klären: `--allow-port <port>` je Dienst, der erreichbar bleiben soll, oder
  `--existing-host` (Firewall bleibt, wie sie ist).

Danach kann der Mensch vorhandene Container einzeln übernehmen (`apps.md` → Übernahme).

## Aktualisieren
`nctl node update <k> [--ssh-banner]` (root): neues nodectl (altes bleibt als `nodectl.prev`), Leitfaden und Hinweise –
ohne Docker, Traefik oder Firewall anzufassen. Vorher bei Produktivknoten `plan` je App mit der neuen Version vergleichen.

## Hinweise für fremde Agenten und Knotenregeln
Jeder Knoten weist auf sich hin, damit andere KI-Chats oder Agenten nodectl nutzen statt Docker direkt:
- `/AGENTS.md` (auch `/root/AGENTS.md`, `/home/nodectl/AGENTS.md`; Datei in `/opt/nodectl/notice/`): Regeln für Agenten + Knotenregeln.
- Login-Meldung (MOTD) mit Kurzfassung und Knotenregeln.
- Optional SSH-Banner (`--ssh-banner`): erscheint vor dem Login, auch bei einzelnen SSH-Befehlen (stderr) – ohne
  Knotenregeln, weil ihn jeder sieht. nctl und der Konnektor blenden ihn aus.
- `nodectl guide [thema]` liefert den Leitfaden vom Knoten selbst; `nodectl guide --install ~/.claude/skills/nodectl`
  installiert ihn für Claude Code. `nodectl describe` enthält `for_agents`.
- **Knotenregeln:** `printf '…' | nctl <k> rules set` (Markdown, max. 4000 Zeichen), `rules show`,
  `rules clear --confirm rules`. Erscheinen in `/AGENTS.md`, Login-Meldung, `status` (`node.rules`) und im Konnektor.
  Beispiel: „Port 8420 gehört dem Release-Agent (pm2) – nicht anfassen; ufw nicht einschalten.“
- Ruft root `nodectl` auf, läuft es automatisch als Benutzer `nodectl` (Dateien bleiben richtig zugeordnet).

## Nach der Einrichtung
- **Link-Domain** für Einmal-Links (nötig für `.env` über den Browser): richtet sich selbst ein. `init`/`node update`
  nehmen den Namen, unter dem nctl den Knoten erreicht (z. B. `node-1.example.com`), wenn sein DNS auf den Server zeigt
  (bei NAT: dieselbe Adresse wie eine Domain, für die der Server schon ein Zertifikat hat). Sonst DNS-Eintrag setzen und
  `config set link_domain <domain>` (MCP: `node_settings`); `config set link_domain auto` prüft erneut, `off` schaltet ab.
- **Backup-Ziel** einrichten (`move-backup.md`), sonst meldet `status` `BACKUP_NOT_CONFIGURED`.
- Weitere Einstellungen: `config set alerts.<name> <prozent>`, `config set metrics_retention_days 14`,
  `config set watchdog false`.

## DNS und Zertifikate
- Jede Domain einer App braucht einen A-/AAAA-Record auf den Knoten. Traefik holt das Zertifikat beim ersten Aufruf;
  Port 80 muss von außen erreichbar sein. `doctor` prüft DNS je Domain.
- Zertifikate ansehen: `certs ls` (Resttage). Läuft eins ab, ohne erneuert zu werden: `doctor` → meist DNS oder Port 80.
- Let's-Encrypt-Limits: bei Tests nicht wiederholt neue Domains anlegen und löschen.

## Firewall und Dienste auf dem Host
Docker-Ports (`[[port]]`) umgehen ufw – deshalb warnt `plan` mit `PORT_PUBLIC`; nur lokal: `127.0.0.1:5432:5432`.
Umgekehrt blockiert ufw Verbindungen **aus Containern zum Host** (Host-Netz-Apps mit Domain, proxy-Apps auf
`host.docker.internal`). `doctor` meldet das als `app.<app>.route` und nennt die passende ufw-Regel für das edge-Netz.

## Mehrere Knoten
`nctl node ls` zeigt alle. `nctl all status` / `nctl all metrics` liefern ein kombiniertes JSON. Über den Konnektor
heißen die Knoten wie in seiner Konfiguration (`nodes_list`); neue Knoten bindet der Mensch dort an (`mcp.md`).
