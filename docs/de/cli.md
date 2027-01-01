# CLI

`nodusctl` ist die Kommandozeile auf deinem Rechner. Es führt deine Liste der Knoten, erledigt die Root-Schritte und die Arbeit über Knoten hinweg und reicht jeden anderen Befehl per SSH an `nodectl` auf dem Knoten weiter. Diese Seite nennt jeden Befehl mit seinen Flags, ob er etwas zerstört und welchen Scope ein Gateway-Schlüssel dafür braucht.

## So rufst du es auf

```bash
nodusctl <knoten> <befehl> [argumente] [flags]   # ein Knoten
nodusctl all <befehl> [argumente] [flags]        # jeder Knoten deiner Liste
nodusctl <client-befehl>                         # Knotenliste, Root-Schritte, Arbeit über Knoten hinweg
```

`nodus` ist dasselbe Programm mit kürzerem Namen: `nodus web-1 status` tut, was `nodusctl web-1 status` tut. In einem Checkout des Repositorys geht auch der alte Name `nctl`.

```bash
nodusctl web-1 status
nodusctl web-1 app show shop
nodusctl web-1 logs shop --tail 100 --since 30m
nodusctl all version
```

Deine Liste der Knoten liegt in `~/.config/nodectl/nodes.json`; `NCTL_CONFIG` zeigt auf eine andere Datei. Ein Knoten nennt seine eigenen Befehle mit Argumenten und Flags über `nodusctl web-1 describe`.

## Was jeder Aufruf gemeinsam hat

- **Ein JSON-Objekt.** Jeder Aufruf gibt genau ein JSON-Objekt auf stdout aus: `ok`, `command`, `node`, `data` und `warnings`, oder `error`, wenn er scheitert. Ausnahmen sind die Stream-Befehle, die stdout für Daten brauchen, und `nodusctl mcp`, das MCP spricht. Die Felder erklärt [JSON-Vertrag und Fehler](json-contract.md).
- **Exit-Codes.** `0` ok, `1` Fehler, `2` falscher Aufruf, `3` Bestätigung nötig.
- **Flags.** Ein Befehl nimmt die Flags, die sein Eintrag in `describe` nennt, als `--name wert` oder `--name=wert`. Jedes andere Flag ist `USAGE` mit Exit-Code `2`, bevor etwas läuft; der Hinweis nennt die Flags des Befehls. `--help` hinter einem Befehl zeigt seinen Eintrag und führt nichts aus.
- **stdin.** Ist stdin kein Terminal, reicht `nodusctl` es unverändert weiter. Befehle, die Inhalte annehmen, lesen ihn dort: `app add --stdin`, `env set`, `env import`, `file put`, `rules set`, `certs import`, `backup target set --stdin`, `deploykey add`, `gatewaykey add`, `link note` und `app exec --stdin`.
- **`--confirm`.** Ein destruktiver Befehl tut nichts ohne `--confirm <name>`. Der Name ist die App oder, was die Tabelle sagt: `backup`, `rules`, ein Anbieter, ein Schlüssel oder ein Knoten. Ohne ihn lautet die Antwort `CONFIRM_REQUIRED` mit Exit-Code `3`, und der Hinweis nennt das Flag.
- **`--async`.** Zehn lange Befehle laufen mit `--async` im Hintergrund: `deploy`, `apply`, `rollback`, `app update`, `app adopt`, `app exec`, `backup run`, `backup restore`, `cleanup` und `doctor`. Die Antwort enthält eine Job-ID. `job wait <id>` wartet bis zu 170 Sekunden je Aufruf, `job status <id>` antwortet sofort, und Jobs bleiben 7 Tage erhalten. `--async` bei jedem anderen Befehl ist ein `USAGE`-Fehler.

```bash
printf 'https://api.example.com' | nodusctl web-1 env set shop API_URL --public-only
nodusctl web-1 app remove shop --confirm shop
nodusctl web-1 deploy shop --async
nodusctl web-1 job wait 20261220-101500-a1b2c3
```

`nodusctl all <befehl>` führt den Befehl auf jedem Knoten deiner Liste aus, nacheinander und ohne stdin. Die Antwort enthält die eigene Antwort jedes Knotens unter seinem Namen. `ok` ist nur `true`, wenn jeder Knoten erfolgreich war, und der Exit-Code ist der schlechteste.

```json
{"ok": true, "command": "all.version",
 "data": {"web-1": {"ok": true, "command": "version", "node": "web-1", "data": {"version": "1.1.3"}, "warnings": []},
          "web-2": {"ok": true, "command": "version", "node": "web-2", "data": {"version": "1.1.3"}, "warnings": []}}}
```

## Scopes

Die letzte Spalte der Knotentabellen nennt den kleinsten **Scope**, den ein Gateway-Schlüssel für den Befehl braucht. Dich schränken Scopes nicht ein: `nodusctl` meldet sich mit deinem eigenen SSH-Schlüssel an, der jeden Befehl ausführen darf.

| Scope | Was er ausführen darf |
|---|---|
| `read` | Befehle, die nichts ändern; eine echte Grenze |
| `operate` | alles andere, außer den `full`-Befehlen und den mit `–` markierten |
| `full` | auch Geheimnisse im Klartext: `env get`, `backup password`, `hook secret` |
| `–` | nichts, egal mit welchem Scope: die Schlüsselverwaltung und die internen Befehle; auch `guide --install` wird abgelehnt |

`operate` ist eine Leitplanke, keine Sandbox: Wer Apps definieren darf, darf Container mit beliebigen Mounts starten. Mehr dazu in [Agenten anbinden](connect-your-agent.md).

## Client-Befehle

Diese laufen auf deinem Rechner. Root-Schritte (`node init`, `node update`, `node migrate`) melden sich mit deinem SSH-Schlüssel als root an, oder als `--root-user` mit sudo; alles andere spricht als Benutzer `nodectl` mit `nodectl`. Scopes gelten hier nicht.

| Befehl | Was er tut | Wichtige Flags | Destruktiv |
|---|---|---|---|
| `node add <name> --host <ip\|dns>` | Einen Knoten in deine Liste aufnehmen | `--user nodectl`, `--port 22`, `--email <acme-mail>`, `--env KEY=VALUE` | nein |
| `node ls` | Deine Liste der Knoten | | nein |
| `node rm <name>` | Einen Knoten aus deiner Liste nehmen; der Server bleibt, wie er ist | | nein |
| `node init <name>` | Root-Schritt: einen Server einrichten, mit Docker, Traefik, `nodectl`, Firewall, gehärtetem SSH und automatischen Updates | `--email`, `--root-user root`, `--existing-host` oder `--no-firewall --no-ssh-hardening --no-auto-updates`, `--prepare` oder `--during-migration`, `--allow-port N`, `--ssh-banner`, `--no-ssh-banner`, `--backup-time HH:MM`, `--async` | nein |
| `node update <name>` | Root-Schritt: `nodectl`, den Guide und die Hinweise für Agenten aktualisieren | `--ssh-banner`, `--no-ssh-banner`, `--root-user` | nein |
| `node migrate <name> <schritt>` | Root-Schritt: von Easypanel umziehen; Schritte `inventory`, `export`, `resume`, `uninstall`, `import` | die Flags des Schritts, `--async`; `export` und `uninstall` brauchen `--confirm easypanel` | ja |
| `node job <name> <job-id>` | Stand eines Root-Schritts, der mit `--async` gestartet wurde | `--wait 150` | nein |
| `github connect <knoten> <app>` | Auto-Deploy mit deinem lokalen `gh`: trägt Lese-Schlüssel und Webhook ein; das Secret geht direkt an GitHub. Mit `--action` deployt die Nodus Action nach deinen Tests: Deploy-URL und Token gehen statt eines Webhooks ins Repository | `--repo owner/name`, `--action`, `--poll-only`, `--poll N`, `--replace-url <alte URL>` | nein |
| `github-key <knoten> <app>` | Auto-Deploy über eine GitHub Action per SSH: Deploy-Schlüssel und Repository-Secrets | `--repo owner/name` | nein |
| `env copy <knoten>/<app>/<KEY> <knoten>/<app>[/<NEW_KEY>]` | Einen Wert in eine andere App kopieren, auch auf einem anderen Knoten, ohne ihn zu zeigen | `--template '…{url}…'`, `--force` | nein |
| `app move <app> --from <knoten> --to <knoten>` | Eine App mit Daten, Backups, DNS-Einträgen und Webhook umziehen; die Quelle wird gestoppt, nicht gelöscht | `--force`, `--keep-source-running`, `--no-presync`, `--no-dns`, `--dns-wait 300`, `--handoff 30` | nein, stoppt aber die Quelle |
| `<knoten> backup ls <app>` | Snapshots, auch die älteren auf Knoten, auf denen die App vorher lief (`data.older`) | | nein |
| `<knoten> backup restore <app> --from-node <alt>` | Ein älteres Backup vom vorigen Knoten auf diesem einspielen | `--snapshot <id>`, `--only a,b`, `--host`, `--confirm <app>` | ja |
| `garage-connect <knoten> --garage <garage-knoten>` | Nach Garage-S3 auf einem anderen Knoten sichern, mit eigenem Bucket und Schlüssel; die Schlüssel laufen durch eine Pipe, das Passwort kommt als Einmal-Link | `--app garage`, `--bucket <name>`, `--force`, `--allow-self`, `--keep-daily N`, `--keep-weekly N`, `--keep-monthly N` | nein |
| `dns-node [<name> \| --off]` | Welcher Knoten den Zugang zum DNS-Anbieter hat; ohne Argument zeigt es den aktuellen | | nein |
| `dns-ensure <knoten> <domain,…>` | Neue (Sub-)Domains auf den Knoten zeigen lassen: legt fehlende A/AAAA-Einträge an | `--dry-run` | nein |
| `mcp` | Den MCP-Server auf deinem Rechner über stdio starten | `--config <datei>` | nein |
| `mcp setup`, `mcp check`, `mcp url`, `mcp version`, `mcp serve --http` | Den Server vorbereiten und die Einstellungen für die Clients ausgeben; jeden Knoten prüfen; die Konnektor-URL zeigen (`--rotate` für ein neues Token); Version; über HTTP anbieten | | nein |
| `skill install` | Den Skill `nodus` für Claude Code (`~/.claude/skills/nodus`) und Codex (`~/.agents/skills/nodus`) kopieren | `--claude`, `--codex`, `--dir <Ordner>` | nein |
| `version`, `help` | Version und Aufruf von `nodusctl` | | nein |

## Knotenbefehle

`nodusctl <knoten> <befehl>` führt diese auf dem Knoten aus. Argumente in eckigen Klammern sind optional.

### Knoten und Status

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `describe` | Alle Befehle dieses Knotens als JSON | | nein | read |
| `version` | Version von `nodectl` | | nein | read |
| `status` | Knoten, Traefik, Apps, Container, die er nicht verwaltet, Warnungen | `--containers` | nein | read |
| `audit` | Neueste Einträge des Audit-Logs | `--last N` | nein | read |
| `doctor` | Diagnose mit einer Lösung je Befund: Docker, Traefik, Zertifikate, DNS, Apps, `.env`, Backups, Ressourcen | `--async` | nein | read |
| `cleanup` | Build-Cache löschen, den seit `build_cache_days` kein Build benutzt hat; Images, Container und Volumes bleiben | `--dry-run`, `--async` | nein | operate |
| `config show` | Einstellungen des Knotens | | nein | read |
| `config set <key> <value>` | `link_domain` (`<domain>`, `auto`, `off`), `node_domain`, `metrics_retention_days` (1–90), `build_cache_days` (0–365, 0 = kein Aufräumen), `request_timeout` (10–3600 Sekunden; legt Traefik neu an), `watchdog` (`true`, `false`) oder `alerts.<name>` (1–100 %) setzen | `--confirm traefik` für `request_timeout` | nein | operate |
| `certs ls` | Zertifikate mit Ablaufdatum und verbleibenden Tagen | | nein | read |
| `certs import` | Zertifikate aus einer `acme.json` auf stdin übernehmen, etwa aus Easypanel; Traefik lädt neu | `--domains a,b` | nein | operate |
| `helper build` | Das Helfer-Image bauen (restic, rsync, ssh, python) | | nein | operate |

### Apps

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `app ls` | Definierte Apps | | nein | read |
| `app show <app>` | Soll-Zustand (die App-Datei), Ist-Zustand, Verlauf | | nein | read |
| `app add <app>` | Eine App anlegen: die ganze App-Datei als TOML auf stdin oder eine einfache aus Flags | `--stdin`, `--type`, `--repo`, `--branch`, `--path`, `--image`, `--engine`, `--domain`, `--port`, `--url` (Proxy), `--from`, `--to`, `--temporary` (Umleitung), `--force` | nein | operate |
| `app rename <app> <new-name>` | Eine App umbenennen: Konfiguration, `.env`, Dateien, Schlüssel und Routen ziehen mit; Volumes behalten ihre Namen, der alte Hostname bleibt als Alias | `--confirm <app>` | ja | operate |
| `app stop <app>` | Eine App absichtlich stoppen; `doctor` und der Watchdog lassen sie dann in Ruhe | `--reason text` | nein | operate |
| `app start <app>` | Eine gestoppte App wieder starten | | nein | operate |
| `app remove <app>` | Die App stoppen und ihre Datei archivieren; Volumes bleiben, außer mit `--purge-volumes` | `--confirm <app>`, `--purge-volumes` | ja | operate |
| `app adopt <container>` | Einen laufenden Container übernehmen; ohne `--confirm` nur eine Vorschau; Daten bleiben, bei Fehlern geht es zurück | `--name <app>`, `--dry-run`, `--confirm <app>`, `--async` | ja | operate |
| `app adopt-cleanup <app>` | Den alten Container löschen, der nach einer gelungenen Übernahme aufbewahrt wurde | `--confirm <app>` | ja | operate |
| `app exec <app> -- <befehl…>` | Einen Befehl oder ein Skript von stdin im Container ausführen; Werte aus der `.env` werden aus der Ausgabe entfernt | `--confirm <app>`, `--service`, `--user`, `--workdir`, `--oneoff`, `--timeout SEC` (max. 3600), `--stdin` (max. 1 MB), `--async` | ja | operate |
| `app outdated [app]` | Neuere Images? Digest-Vergleich und neuere Versions-Tags (Docker Hub, ghcr, lscr, …) | | nein | read |
| `app update <app>` | Das Image aktualisieren: erst ein Backup, dann ein Neustart | `--tag <version>`, `--no-backup`, `--force`, `--skip-hooks`, `--async` | nein | operate |
| `app approve <app>` | Freigeben, was die App-Datei im Repository an Ports, Host-Ordnern und Rechten verlangt; ohne `--confirm` nur eine Vorschau; ein wartender Deploy startet dann | `--ref <sha>`, `--confirm <app>` | ja | operate |

### Deploys

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `plan <app>` | Was ein `apply` ändern würde, ohne etwas zu ändern | | nein | read |
| `apply <app>` | Die App in ihren Soll-Zustand bringen; baut nur, wenn es noch kein Image gibt | `--force-recreate`, `--skip-hooks`, `--async` | nein | operate |
| `deploy <app>` | Die neueste Version holen (oder `--ref`), bauen, Hooks ausführen, ausrollen | `--ref <sha\|branch\|tag>`, `--skip-hooks`, `--async` | nein | operate |
| `rollback <app>` | Zurück zum vorigen Image oder zu `--to <sha>`; Hooks nur mit `--with-hooks` | `--to <sha>`, `--with-hooks`, `--async` | nein | operate |
| `logs <app>` | Container-Logs | `--tail N`, `--since 10m` | nein | read |
| `hook show [app]` | Auto-Deploy: Webhook-URL, Branch, Nachschauen, letzte Zustellungen; ohne App für alle Apps | | nein | read |
| `hook enable <app>` | Auto-Deploy einschalten: Webhook und ein Nachschauen alle 15 Minuten, oder nur Nachschauen | `--poll MINUTES`, `--poll-only` | nein | operate |
| `hook disable <app>` | Auto-Deploy ausschalten; Deploys von Hand gehen weiter | | nein | operate |
| `hook link <app>` | Einmal-Link für einen Menschen: Webhook-URL und Secret zum Eintragen in GitHub | `--ttl MIN` | nein | operate |
| `hook secret <app>` | Das Webhook-Secret im Klartext, für eine Pipe zu GitHub | `--reveal`, `--confirm <app>` | ja | full |
| `hook rotate <app>` | Ein neues Webhook-Secret; trag es danach in GitHub ein | `--confirm <app>` | ja | operate |

### Env und Geheimnisse

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `env ls <app>` | Schlüssel mit Länge und Fingerabdruck; Werte, die nicht geheim sind (URLs, Schalter), im Klartext | | nein | read |
| `env check <app>` | Fehlende Schlüssel, aus `.env.example`, `[env] required` und der Datenbank-Engine | | nein | read |
| `env set <app> [KEY]` | Werte setzen, nur über stdin: ein Wert für `KEY` oder Zeilen `KEY=VALUE` | `--allow-empty`, `--template '…{}…'` (`{url}` = URL-kodiert), `--public-only` | nein | operate |
| `env import <app>` | Eine ganze `.env`-Datei von stdin übernehmen, zusammengeführt oder ersetzt | `--replace`, `--dry-run` | nein | operate |
| `env generate <app> <KEY>` | Einen Zufallswert erzeugen, ohne ihn auszugeben | `--format base64url\|base64\|hex\|alnum\|uuid`, `--length N`, `--prefix sk_`, `--force` | nein | operate |
| `env copy <from-app> <KEY> <to-app> [NEW_KEY]` | Einen Wert in eine andere App auf diesem Knoten kopieren, ohne ihn zu zeigen | `--as NEW_KEY`, `--template '…{url}…'`, `--force` | nein | operate |
| `env link <app> [KEY]` | Einmal-Link: einen Wert eingeben (`KEY`), eine ganze `.env` einfügen (ohne `KEY`), die Werte zeigen oder bearbeiten | `--ttl MIN`, `--replace`, `--view --confirm <app>`, `--edit --confirm <app>` | nein | operate |
| `env rm <app> <KEY>` | Einen Schlüssel löschen | `--confirm <app>` | ja | operate |
| `env get <app> <KEY>` | Einen Wert im Klartext, für Notfälle; wird protokolliert | `--reveal`, `--confirm <app>` | ja | full |
| `link note` | Einmal-Link, der einen Text von stdin einmal zeigt, etwa eine URL mit Token | `--title …`, `--ttl MIN` | nein | operate |

### Dateien und Volumes

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `file ls <app>` | Gespeicherte Dateien | | nein | read |
| `file get <app> <name>` | Inhalt einer gespeicherten Datei | | nein | operate |
| `file put <app> <name>` | Eine Datei von stdin speichern, etwa eine Konfigurationsdatei oder ein Startskript; nur lesbar eingehängt | `--mount /path`, `--mode 755` | nein | operate |
| `file rm <app> <name>` | Eine Datei entfernen | `--confirm <app>` | ja | operate |
| `volume ls [app]` | Volumes mit Größe; verwaiste `nc-*`-Volumes | | nein | read |
| `volume add <app> <name>` | Ein Volume in die App-Datei aufnehmen | `--mount /path`, `--bind /host/path`, `--no-backup` | nein | operate |
| `volume rm <app> <name>` | Ein Volume aus der App-Datei nehmen; löscht die Daten nur mit `--purge` | `--confirm <app>`, `--purge` | ja | operate |

### Ports und Firewall

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `port ls [app]` | Veröffentlichte Ports, öffentlich oder nur lokal | | nein | read |
| `port add <app> <spec>` | Einen Port veröffentlichen: `[127.0.0.1:]HOST:CONTAINER[/udp]`, auch Bereiche wie `10000-10100:10000-10100/udp` | `--allow-from net[,net]` (nur IPv4) | nein | operate |
| `port rm <app> <published>` | Einen Port entfernen | `--confirm <app>`, `--protocol udp` | ja | operate |
| `firewall show` | Erlaubte Absender der Ports (`allow_from`): Soll-Zustand und was der Root-Dienst gesetzt hat | | nein | read |

### Backups und Garage

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `backup target show` | Backup-Ziel, ohne Geheimnisse | | nein | read |
| `backup target set` | Das Ziel setzen; Zugangsdaten als Zeilen `KEY=VALUE` auf stdin | `--type s3\|sftp\|local\|rsync`, `--repository …`, `--target user@host:/path`, `--port N`, `--stdin`, `--keep-daily N`, `--keep-weekly N`, `--keep-monthly N`, `--include-env` | nein | operate |
| `backup target link` | Ein S3-Ziel setzen; ein Mensch trägt die Schlüssel über einen Einmal-Link ein | `--type s3`, `--repository s3:https://…/bucket`, `--region …`, `--keep-daily N`, `--keep-weekly N`, `--keep-monthly N`, `--ttl MIN` | nein | operate |
| `backup target test` | Die Verbindung prüfen, das Repository bei Bedarf anlegen | | nein | operate |
| `backup password-link` | Einmal-Link, der einem Menschen das Backup-Passwort für seinen Passwortmanager zeigt | `--ttl MIN` | nein | operate |
| `backup password` | Das Backup-Passwort im Klartext | `--reveal`, `--confirm backup` | ja | full |
| `backup run [app…]` | Alle oder einzelne Apps sichern: Datenbank-Dumps, Volumes, App-Datei, `.env` | `--all`, `--no-prune`, `--async` | nein | operate |
| `backup status` | Letzter Lauf je App | | nein | read |
| `backup ls [app]` | Snapshots; für eine App auch, wo ältere Snapshots liegen (`origins`) | `--all-hosts`, `--host <host>`, `--until <iso>` | nein | read |
| `backup restore <app>` | Eine App aus einem Snapshot zurückholen; überschreibt Volumes und Datenbank | `--confirm <app>`, `--snapshot <id\|latest>`, `--only vol1,dump`, `--stream`, `--async` | ja | operate |
| `backup origin <app>` | Knoten, auf denen die App vorher lief und wo ältere Backups liegen | `--stdin` (zur Liste hinzufügen) | nein | operate |
| `backup export <app>` | Einen Snapshot als Tar-Stream auf stdout, zum Einspielen auf einem anderen Knoten | `--stream`, `--snapshot <id\|latest>`, `--host <host>`, `--until <iso>` | nein | operate |
| `garage info` | Garage-S3 auf diesem Knoten: Endpunkt, Region, Buckets, ohne Geheimnisse | `--app <name>` | nein | read |
| `garage grant <node>` | Bucket `nodectl-<node>` und ein Schlüssel nur dafür, als Stream in `backup target set --stdin` auf dem anderen Knoten | `--stream`, `--app <name>`, `--bucket <name>` | nein | operate |
| `garage revoke <node>` | Einen Knoten abkoppeln: seinen Schlüssel löschen, mit `--delete-bucket` auch den leeren Bucket | `--confirm <node>`, `--app <name>`, `--bucket <name>`, `--delete-bucket` | ja | operate |

### Umzüge und Abgleich

`nodusctl app move` und das MCP-Werkzeug `app_move` rufen diese auf; selbst brauchst du sie selten.

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `app sync-plan <app>` | Welche Volumes ein Umzug vorab mit rsync kopieren kann | | nein | read |
| `app export <app>` | Die App als Tar-Stream auf stdout: Konfiguration, `.env`, Dateien, Volumes, Dump, Zertifikate | `--stream`, `--stop`, `--skip-volumes a,b`, `--config-only` | nein | operate |
| `app import <app>` | Einen Stream aus `app export` von stdin einspielen und die App starten | `--stream`, `--force`, `--presynced a,b`, `--no-start` | nein | operate |
| `app handoff <app>` | Nach einem Umzug die Domains der gestoppten App eine Weile an den neuen Knoten weiterleiten; endet von selbst | `--to-ip x`, `--minutes 30`, `--off` | nein | operate |
| `app sync-abort <app>` | Entfernen, was ein abgebrochener Umzug auf dem Ziel hinterlassen hat | | nein | operate |

### DNS

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `ips` | Öffentliche IP-Adressen dieses Knotens | | nein | read |
| `dns provider add <name>` | Einen DNS-Anbieter einrichten (LuaDNS, OVH): Einmal-Link für die Zugangsdaten | `--type luadns\|ovh`, `--endpoint eu\|ca\|us` (OVH), `--ttl MIN` | nein | operate |
| `dns provider ls` | Eingerichtete Anbieter, Zugangsprüfung, Zonen | | nein | read |
| `dns provider rm <name>` | Einen DNS-Anbieter entfernen | `--confirm <name>` | ja | operate |
| `dns show` | A-, AAAA- und CNAME-Einträge von Domains bei den eingerichteten Anbietern | `--domains a,b` | nein | read |
| `dns ensure` | Fehlende A/AAAA-Einträge für neue (Sub-)Domains anlegen; bestehende bleiben | `--domains a,b`, `--to-ip x,y`, `--ttl N`, `--dry-run` | nein | operate |
| `dns switch` | A/AAAA-Einträge von `--from-ip` auf `--to-ip` umstellen | `--domains a,b`, `--from-ip x,y` oder `--any-from`, `--to-ip x,y`, `--ttl N`, `--dry-run` | nein | operate |
| `dns ttl` | Die TTL der A/AAAA-Einträge setzen, etwa 60 vor einem geplanten Umzug | `--domains a,b`, `--ttl N` (0 = Standard der Zone, OVH) | nein | operate |

### Metriken und Jobs

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `metrics [app]` | Ressourcenverbrauch im Schema `nodectl.metrics/v1`: CPU, RAM, Swap, Platten und Netz des Hosts und jedes Containers | `--interval SEC`, `--volumes` | nein | read |
| `metrics history [app]` | Verlauf als Zeitreihen mit Minimum, Maximum und Durchschnitt | `--since 6h\|7d`, `--points N` | nein | read |
| `job status <job>` | Stand eines Hintergrund-Jobs (`running`, `done`, `failed`, `lost`) mit seinem Ergebnis | | nein | read |
| `job wait <job>` | Auf einen Job warten, höchstens 170 Sekunden je Aufruf | `--timeout SEC` | nein | read |
| `job ls` | Neueste Jobs | `--last N` | nein | read |

### Regeln, Guide und Hinweise

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `rules show` | Knotenregeln | | nein | read |
| `rules set` | Die Knotenregeln von stdin setzen (Markdown); sie erscheinen in `/AGENTS.md`, in der Login-Nachricht und in `status` | | nein | operate |
| `rules clear` | Die Knotenregeln löschen | `--confirm rules` | ja | operate |
| `guide [topic]` | Der Guide (der Skill) auf diesem Knoten; `--install DIR` kopiert ihn, etwa nach `~/.claude/skills/nodus` | `--install DIR` | nein | read |

Die Hinweise selbst (`/AGENTS.md`, Login-Nachricht, SSH-Banner) schreibt der interne Befehl `notice`.

### Gateway- und Deploy-Schlüssel

| Befehl | Was er tut | Wichtige Flags | Destruktiv | Scope |
|---|---|---|---|---|
| `gatewaykey add <name>` | Einen Gateway-Schlüssel eintragen (öffentlicher Schlüssel auf stdin), der nur `nodectl`-Befehle seines Scopes ausführen darf | `--scope read\|operate\|full` (Standard `operate`), `--from IP/net,…` | nein | – |
| `gatewaykey ls` | Eingetragene Gateway-Schlüssel mit ihrem Scope | | nein | – |
| `gatewaykey rm <name>` | Einen Gateway-Schlüssel entfernen | `--confirm <name>` | ja | – |
| `deploykey add <app>` | Einen öffentlichen Schlüssel (stdin) eintragen, der nur `deploy <app>` ausführen darf | | nein | operate |
| `deploykey ls` | Eingetragene Deploy-Schlüssel | | nein | read |
| `deploykey rm <app>` | Die Deploy-Schlüssel einer App entfernen | `--confirm <app>` | ja | operate |
| `repokey <app>` | Einen Lese-Schlüssel für ein privates Repository erzeugen; gibt nur die öffentliche Hälfte aus | | nein | operate |

### MCP

Der MCP-Server hat auf einem Knoten keine eigenen Befehle: Er führt die Befehle oben aus, über einen Gateway-Schlüssel oder deinen eigenen SSH-Zugang. Du startest ihn mit `nodusctl mcp` (siehe Client-Befehle); seine Werkzeuge stehen in [MCP-Werkzeuge](mcp-tools.md).

### Interne Befehle

Diese ruft `nodectl` selbst auf, aus Timern, Containern oder während eines Umzugs. Kein Gateway-Schlüssel darf sie ausführen, und du brauchst sie nicht.

- `ssh-gateway` — der erzwungene Befehl eines Gateway-Schlüssels; prüft jeden Befehl gegen den Scope des Schlüssels.
- `ssh-deploy` — der erzwungene Befehl eines Deploy-Schlüssels; führt nur `deploy <app>` aus.
- `link-serve`, `hook-serve` — bieten Einmal-Links an und nehmen Webhooks an, jeweils in einem Container.
- `hook run` — systemd: holt angekommene Webhooks ab und deployt.
- `notice` — schreibt `/AGENTS.md`, die Login-Nachricht und das SSH-Banner neu.
- `watchdog` — Timer: startet ungesunde Container neu und legt fehlende neu an, höchstens dreimal pro Stunde je App.
- `metrics record` — Timer: speichert alle 5 Minuten eine Messung.
- `firewall sync` — root, systemd: setzt die iptables-Regeln (`DOCKER-USER`) für `allow_from`.
- `env export` — die Pipe hinter `env copy` über Knoten hinweg; verweigert ein Terminal.
- `app sync-send`, `app sync-recv`, `app sync-start` — die rsync-Kopie und der Start auf dem Ziel während `app move`.

## Weiter

- [JSON-Vertrag und Fehler](json-contract.md) — die Antwort, die Exit-Codes und jeder Fehlercode.
- [MCP-Werkzeuge](mcp-tools.md) — dieselbe Arbeit als Werkzeuge für deinen Agenten.
- [Einen Knoten einrichten](prepare-a-node.md) — `node add` und `node init` Schritt für Schritt.
