# Einen Knoten einrichten

Ein Knoten ist ein Ubuntu-Server, der deine Apps betreibt. Diese Seite zeigt, wie du `nodusctl` auf deinem Rechner installierst, einen Server einmal mit `nodusctl node init` einrichtest und ihn aktuell hältst. Dafür brauchst du Root-Zugang zum Server; danach kann dein Agent übernehmen.

## Was ein Knoten braucht

| Was | Wozu |
|---|---|
| Ein frischer Server mit Ubuntu 22.04 oder 24.04 | die Versionen, auf denen Nodus getestet ist; `init` lehnt andere Systeme als Ubuntu ab. Das Python, das Ubuntu mitbringt (3.10 oder 3.12), reicht. |
| Root-Zugang per SSH-Schlüssel von deinem Rechner | `init` und `node update` melden sich als root an; `nodusctl` fragt nie nach einem Passwort. |
| Ports 22, 80 und 443 von außen erreichbar | SSH; Port 80 für Let's Encrypt und die Umleitung auf HTTPS; Port 443 für deine Apps. |
| Ein DNS-Name für den Server, wenn du magst | zum Beispiel `web-1.example.com`; er wird die Link-Domain des Knotens. |

Auch ein Server, auf dem schon andere Container oder Dienste laufen, kann ein Knoten werden: `init` prüft ihn zuerst und ändert nichts, wenn es auf einen Konflikt stößt. Für einen Server mit Easypanel lies [Von Easypanel migrieren](migrate-from-easypanel.md).

## nodusctl installieren

```bash
npm install -g @jungherz-de/nodusctl
nodusctl version
```

Dein Rechner braucht macOS oder Linux mit Node.js 20 oder neuer, Python 3.9 oder neuer, `ssh` und `scp`. Das Paket bringt `nodusctl` und die Kurzform `nodus` mit, dazu das Programm für die Knoten, den MCP-Server und den Skill. Deine Liste der Knoten liegt in `~/.config/nodectl/nodes.json`; die Variable `NCTL_CONFIG` zeigt auf eine andere Datei.

## Den Knoten hinzufügen

```bash
nodusctl node add web-1 --host 203.0.113.10 --email you@example.com
```

| Flag | Bedeutung |
|---|---|
| `--host` | IP-Adresse oder DNS-Name des Servers; Pflicht. Ein DNS-Name, der auf den Server zeigt, wird die Link-Domain. |
| `--port` | SSH-Port, wie dein Rechner ihn erreicht, Standard `22` |
| `--user` | Benutzer für die alltäglichen Befehle, Standard `nodectl`, den `init` anlegt |
| `--email` | E-Mail für dein Konto bei Let's Encrypt; `init` braucht sie |

Den Namen wählst du selbst, mit einer Regel: Er darf kein Befehl von `nodusctl` sein, sonst könnte `nodusctl <name> …` den Knoten nicht erreichen. `node`, `app`, `env`, `github`, `github-key`, `garage-connect`, `dns-node`, `dns-ensure`, `all`, `mcp`, `skill`, `version` und `help` werden mit `USAGE` abgelehnt, ebenso ein Name, der mit `-` beginnt. Fügst du einen Namen erneut hinzu, ersetzt das seinen Eintrag. `nodusctl node ls` listet deine Knoten; `nodusctl node rm web-1` entfernt einen aus der Liste und lässt den Server in Ruhe.

## Den Server einrichten

```bash
nodusctl node init web-1
```

`init` kopiert `nodectl` und sein Einrichtungsskript auf den Server und führt sie als root aus. Du kannst es gefahrlos wiederholen. Die Installation von Docker dauert eine Weile; mit `--async` läuft der Schritt im Hintergrund weiter, und du verfolgst ihn mit der Job-ID aus der Antwort:

```bash
nodusctl node init web-1 --async
nodusctl node job web-1 20261220-101500-3f9a1c
```

`node job` wartet je Aufruf bis zu 150 Sekunden (`--wait`) und meldet `running`, `done`, `failed` oder `lost`, mit der Antwort von `init` in `result`.

### Was init einrichtet

| Teil | Was passiert |
|---|---|
| Pakete | installiert nur, was fehlt (darunter curl, git, ufw, unattended-upgrades und auf 22.04 python3-tomli), aktualisiert nie vorhandene Pakete und hält `needrestart` davon ab, Dienste neu zu starten |
| Docker | Docker Engine mit Compose aus dem Repository von Docker, falls es fehlt |
| Benutzer `nodectl` | in der Gruppe `docker`, mit den SSH-Schlüsseln von root; `nodusctl` meldet sich von nun an als dieser Benutzer an |
| `/opt/nodectl` | App-Dateien, `.env`-Dateien, Zustand und das Audit-Log; das Programm selbst liegt in `/usr/local/bin/nodectl` |
| SSH-Härtung | keine Passwörter, root nur mit Schlüssel (`/etc/ssh/sshd_config.d/10-nodectl.conf`) |
| Firewall | ufw mit den SSH-Ports des laufenden sshd, 80, 443 und jedem `--allow-port` |
| Automatische Updates | Sicherheitsupdates jeden Tag mit unattended-upgrades |
| Traefik | Traefik v3.6 auf den Ports 80 und 443 im Docker-Netz `edge`, HTTP umgeleitet auf HTTPS, Zertifikate von Let's Encrypt, 10 Minuten, bis eine Anfrage angekommen sein muss ([lange Uploads](domains-ssl-redirects.md#lange-uploads)) |
| Timer | Backup jeden Tag um 03:15 (inaktiv, bis du ein Ziel setzt), Aufräumen von ungenutztem [Build-Cache](monitoring.md#build-cache) zwei Stunden vorher, Metriken alle 5 Minuten mit 7 Tagen Verlauf, Watchdog alle 2 Minuten |
| Helfer | ein Image für Backups und Einmal-Links; die systemd-Units `nodectl-hooks` für Webhooks und `nodectl-firewall` für Absender-Freigaben |
| Anleitung und Hinweise | die Anleitung in `/opt/nodectl/skill` (`nodectl guide [topic]`), dazu `/AGENTS.md`, eine Login-Meldung und ein SSH-Banner, die Agenten auf dem Server sagen, dass sie `nodectl` verwenden sollen |
| Link-Domain | der Name des Knotens, wenn sein DNS auf den Server zeigt |

### Optionen

| Flag | Wirkung |
|---|---|
| `--email <address>` | E-Mail für Let's Encrypt, falls `node add` keine hatte |
| `--existing-host` | für einen Server, auf dem schon anderes läuft: lässt Firewall, SSH-Konfiguration und Update-Einstellungen, wie sie sind, und setzt kein SSH-Banner |
| `--no-firewall`, `--no-ssh-hardening`, `--no-auto-updates` | lassen je einen dieser Teile weg; `--existing-host` steht für alle drei |
| `--allow-port <port>` | hält in ufw einen Port für einen Dienst außerhalb von Docker offen, zum Beispiel `--allow-port 8420`; wiederhole es für weitere Ports |
| `--ssh-banner`, `--no-ssh-banner` | setzen oder entfernen das SSH-Banner; es ist von Haus aus an, außer mit `--existing-host` oder `--no-ssh-hardening` |
| `--backup-time <HH:MM>` | Uhrzeit des täglichen Backups, Standard `03:15` |
| `--root-user <user>` | meldet sich als dieser Benutzer statt als root an und führt die Schritte mit `sudo` aus, das nicht nach einem Passwort fragen darf |
| `--async` | läuft im Hintergrund; du verfolgst es mit `nodusctl node job` |
| `--prepare`, `--during-migration` | nur mit `--existing-host`, für die [Migration von Easypanel](migrate-from-easypanel.md) |

### Wann init abbricht

`init` sieht sich den Server zuerst an. Findet es eines hiervon, bricht es ab und ändert nichts:

| Code | Gefunden | Was zu tun ist |
|---|---|---|
| `EASYPANEL_DETECTED` | auf dem Server läuft Easypanel | zuerst [von Easypanel migrieren](migrate-from-easypanel.md) |
| `EXISTING_WORKLOAD` | Container, die nodectl nicht verwaltet | mit `--existing-host` ausführen; diese Container bleiben unberührt |
| `NAME_CONFLICT` | ein Container namens `traefik`, den nodectl nicht verwaltet | umbenennen oder entfernen |
| `PORT_IN_USE` | Port 80 oder 443 ist belegt | auf dem Server zeigt `sudo ss -ltnp` den Prozess |
| `HOST_SERVICES_EXPOSED` | Dienste außerhalb von Docker lauschen öffentlich, und ufw würde sie sperren | `--allow-port <port>` für jeden, der erreichbar bleiben muss, oder `--existing-host` oder `--no-firewall` |

## Den Knoten prüfen

```bash
nodusctl web-1 status
nodusctl web-1 doctor
```

`status` zeigt den Knoten (Hostname, Regeln, Arbeitsspeicher, Platte, Version von `nodectl`), den Zustand von Traefik, die Apps und Container, die nodectl nicht verwaltet. `doctor` prüft Docker, Traefik, Zertifikate, DNS, Einmal-Links, Ressourcen, Apps und Backups und nennt zu jedem Befund eine Lösung. Es ändert nichts. Auf einem frischen Knoten ohne Link-Domain sieht die Antwort so aus:

```json
{"ok": true, "command": "doctor", "node": "web-1", "data": {"summary": {"fail": 0, "warn": 1, "ok": 4}, "healthy": true,
 "findings": [{"check": "links", "status": "warn", "message": "No domain for one-time links (.env links do not work)",
               "fix": "nodectl config set link_domain auto – or set a DNS record and config set link_domain <domain>"}, …]}, "warnings": []}
```

Über MCP: `node_status` und `node_doctor`. `nodusctl all status` fragt alle Knoten auf einmal.

## Knotenregeln

Knotenregeln sind, was du für einen Knoten vereinbarst, in deinen Worten: ein Dienst außerhalb von Docker, den niemand anfassen darf, Zeiten für Deploys, wen man fragt. Agenten lesen sie zuerst und geben ihnen Vorrang. Sie stehen in `/AGENTS.md`, in der Login-Meldung, in `status` (`node.rules`) und in `describe`.

```markdown
- Port 8420 gehört zu einem Dienst außerhalb von Docker. Nicht anfassen.
- Deploys nur zwischen 18:00 und 22:00.
```

```bash
nodusctl web-1 rules set < rules.md         # Markdown, höchstens 4000 Zeichen
nodusctl web-1 rules show
nodusctl web-1 rules clear --confirm rules
```

Über MCP: `node_rules`.

## Die Link-Domain

Einmal-Links und die Webhooks von Apps ohne eigene Domain brauchen eine Domain, die auf den Knoten zeigt. `init` und `node update` nehmen den Namen des Knotens, wenn sein DNS auf den Server zeigt: den `--host` von `node add`, wenn er ein DNS-Name ist, sonst den Hostnamen des Servers. Gibt es keinen, warnt `doctor`, und du setzt die Domain selbst:

```bash
nodusctl web-1 config set link_domain web-1.example.com   # ein Name, dessen DNS auf den Knoten zeigt
nodusctl web-1 config set link_domain auto                # die eigenen Namen des Knotens erneut prüfen
nodusctl web-1 config set link_domain off
```

Zeigt der Name noch nicht auf den Knoten, trägt die Antwort die Warnung `LINK_DOMAIN_DNS`. `nodusctl web-1 config show` listet die Einstellungen. Über MCP: `node_settings`.

## Einen Knoten aktualisieren

Aktualisiere zuerst `nodusctl`, dann jeden Knoten:

```bash
npm install -g @jungherz-de/nodusctl
nodusctl node update web-1
nodusctl all version
```

`node update` läuft als root. Es installiert das neue `nodectl` und behält das vorige als `/usr/local/bin/nodectl.prev`, erneuert die Anleitung, die Hinweise und die systemd-Units für Webhooks, Absender-Freigaben und das Aufräumen des Build-Cache und prüft die Link-Domain. Docker, Traefik, ufw und deine Apps fasst es nicht an. Das SSH-Banner bleibt, wie es ist, außer du gibst `--ssh-banner` oder `--no-ssh-banner` mit. Knoten, die mit nodectl 0.12 eingerichtet wurden, aktualisierst du genauso. Über MCP zeigt `nodes_list` mit `check=true` die Version jedes Knotens.

## Gateway-Schlüssel

`nodusctl` erreicht einen Knoten mit deinem eigenen Schlüssel, als Benutzer `nodectl`. Ein MCP-Server auf einem Knoten oder eine andere Automatisierung nimmt stattdessen einen Gateway-Schlüssel: einen SSH-Schlüssel, der nichts als `nodectl`-Befehle seines Scopes ausführen darf.

| Scope | Darf ausführen |
|---|---|
| `read` | Befehle, die nur lesen, etwa `status`, `doctor`, `logs`, `app show`, `plan` und `metrics` |
| `operate` | alles außer den drei Befehlen, die ein Geheimnis im Klartext zeigen: `env get`, `backup password`, `hook secret`; der Standard |
| `full` | auch diese drei |

Kein Gateway-Schlüssel darf Gateway-Schlüssel verwalten oder einen Root-Schritt wie `node init`, `node update` oder `node migrate` ausführen.

```bash
nodusctl web-1 gatewaykey add mcp-web-2 --scope operate --from 198.51.100.20 < mcp-web-2.pub
nodusctl web-1 gatewaykey ls
nodusctl web-1 gatewaykey rm mcp-web-2 --confirm mcp-web-2
```

Wie der MCP-Server zu seinen Schlüsseln kommt, zeigt [Agenten anbinden](connect-your-agent.md).

## Weiter

- [Agenten anbinden](connect-your-agent.md) — der MCP-Server und der Skill.
- [Die App-Datei](app-file.md) — deine erste App beschreiben.
- [Backups und Garage](backups.md) — dem Knoten ein Backup-Ziel geben.
