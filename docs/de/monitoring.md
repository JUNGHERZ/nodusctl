# Metriken und Watchdog

Nodus überwacht seine Knoten ohne Panel. `status` und `doctor` sagen, was nicht stimmt und wie du es behebst, Metriken führen einen Verlauf, ein Watchdog startet neu, was hängt, und eine Statusadresse versorgt den Überwachungsdienst, den du schon nutzt. Diese Seite ist für alle, die sich um die Knoten kümmern: dich oder deinen Agenten.

## Status

```bash
nodusctl web-1 status
nodusctl all status
```

`status` zeigt den Knoten (seine Regeln, Laufzeit, Last, Arbeitsspeicher, Platte und Version), den Zustand von Traefik, jede App mit `running`, ihren Domains, ihrem Image, `last_backup` und `stopped`, wenn sie bewusst gestoppt wurde, und die Container, die Nodus nicht verwaltet (`unmanaged_containers`). `nodusctl all` führt es auf jedem Knoten aus und gibt eine gemeinsame Antwort zurück. Über MCP: `node_status`.

| Warnung | Bedeutung |
|---|---|
| `APP_DOWN` | eine App ist deployt, läuft aber nicht |
| `TRAEFIK_DOWN` | Traefik läuft nicht |
| `DOCKER_UNAVAILABLE` | Docker antwortet nicht |
| `DISK_LOW` | weniger als 10 % frei auf `/` |
| `PROXY_TARGET_UNREACHABLE` | das Ziel einer Proxy-App antwortet nicht |
| `WATCHDOG_GAVE_UP` | der Watchdog hat bei einer App aufgegeben (siehe unten) |
| `BACKUP_NOT_CONFIGURED`, `BACKUP_NEVER`, `BACKUP_STALE`, `BACKUP_FAILED` | siehe [Backups und Garage](backups.md) |
| `DEAD_CONTAINERS` | namenlose Reste von Docker, harmlos |

## Doctor

```bash
nodusctl web-1 doctor
```

`doctor` prüft Docker, seinen Platzbedarf und das letzte Aufräumen des Build-Cache, Traefik und Let's Encrypt, die Absender-Freigaben der Firewall, Einmal-Links, die Ressourcen, jede App (Konfiguration, Container, Route, `.env`, DNS-Eintrag, noch nicht angewendete Änderungen), Zertifikate, die in den nächsten 14 Tagen ablaufen, Backups, den Watchdog und verwaiste Volumes. Es ändert nichts. Jeder Befund hat `check`, `status` (`fail`, `warn` oder `ok`), `message` und, wo es einen gibt, einen `fix`; Fehler stehen vorn. Gekürzt:

```json
{"ok": true, "command": "doctor", "node": "web-1", "data": {
  "summary": {"fail": 1, "warn": 1, "ok": 9}, "healthy": false, "findings": [
    {"check": "app.api", "status": "fail", "message": "nc-api exited", "fix": "nodectl logs api; nodectl apply api", "app": "api"},
    {"check": "certs", "status": "warn", "message": "Certificate shop.example.com expires in 9 days",
     "fix": "Check renewal: DNS + port 80; doctor shows ACME errors"},
    {"check": "docker", "status": "ok", "message": "Docker is running"}]},
 "warnings": []}
```

Ein `fix` nennt den Befehl so, wie er auf dem Knoten läuft. Von deinem Rechner aus setzt du `nodusctl web-1` davor, etwa `nodusctl web-1 logs api`. Über MCP: `node_doctor`.

## Metriken

```bash
nodusctl web-1 metrics
nodusctl web-1 metrics shop --volumes
```

Eine Antwort im Schema `nodectl.metrics/v1`: CPU des Hosts (mit iowait und steal), Arbeitsspeicher und Swap, Platten mit Inodes und das Netzwerk; je Container und je App CPU, Arbeitsspeicher, Neustarts, Health-Status und OOM-Kills; den Platzbedarf von Docker mit dem, was sich freigeben lässt; und mit `--volumes` die Größe jedes Volumes (`volume_bytes`). Docker zählt CPU je Kern, 200 % heißen also zwei volle Kerne; `cpu_percent_of_host` ist der Anteil am ganzen Server. Über MCP: `node_metrics`.

| Schwelle | Standard | Warnung |
|---|---|---|
| `cpu_percent` | 90 | `CPU_HIGH` |
| `steal_percent` | 10 | `CPU_STEAL_HIGH` |
| `memory_percent` | 90 | `MEMORY_HIGH` |
| `swap_percent` | 50 | `SWAP_HIGH` |
| `disk_percent` | 85 | `DISK_HIGH` |
| `inode_percent` | 90 | `INODES_HIGH` |
| `container_memory_percent` | 90 | `CONTAINER_MEMORY_NEAR_LIMIT` |

Weitere Warnungen kommen ohne Schwelle: `CONTAINER_OOM_KILLED`, `CONTAINER_RESTARTED` (in den letzten 15 Minuten), `CONTAINER_NOT_RUNNING` und `CONTAINER_UNHEALTHY`. Setz eine Schwelle auf einen Wert von 1 bis 100; `config show` zeigt alle:

```bash
nodusctl web-1 config set alerts.disk_percent 80
```

## Verlauf

Der Timer `nodectl-metrics.timer` speichert alle 5 Minuten eine Messung in `/opt/nodectl/state/metrics/` und behält 7 Tage; mit `nodusctl web-1 config set metrics_retention_days 30` behält er mehr, bis zu 90.

```bash
nodusctl web-1 metrics history --since 7d
nodusctl web-1 metrics history shop --since 6h --points 100
```

`--since` nimmt Minuten, Stunden oder Tage (`30m`, `6h`, `7d`; Standard `6h`), und `--points` dünnt die Reihen auf 10 bis 2000 Punkte aus (Standard 300). Die Antwort hat `series` mit den Zeiten in `t` und den Werten: für den Knoten CPU, iowait, steal, Last, Arbeitsspeicher, Swap, die Root-Platte und die Summen des Netzwerks; für eine App ihre CPU, ihren Arbeitsspeicher und ihre Neustarts. `summary` gibt Minimum, Maximum und Mittelwert je Reihe, und `warning_counts`, wie oft jede Warnung vorkam. Über MCP: `node_metrics` mit `since`.

Nodus verteilt keine Last von selbst. Dein Agent vergleicht den Verlauf deiner Knoten und schlägt vor, eine App dorthin umzuziehen, wo Platz ist; siehe [Apps umziehen](moving-apps.md).

## Watchdog

Der Timer `nodectl-watchdog.timer` startet den Watchdog alle 2 Minuten, das erste Mal 3 Minuten nach dem Booten. Der Watchdog:

1. startet Traefik, wenn es nicht läuft;
2. legt die Container einer App neu an, wenn sie fehlen;
3. startet Container neu, die in zwei Läufen hintereinander `unhealthy` sind, also nach etwa 4 Minuten; dafür braucht es einen Health-Check im Image oder in der App-Datei;
4. gibt nach 3 Eingriffen bei einer App innerhalb einer Stunde auf (`WATCHDOG_GAVE_UP` in `status` und `doctor`) und versucht es eine Stunde später wieder.

Einen abgestürzten Container startet Docker selbst neu (Neustart-Regel standardmäßig `unless-stopped`). Der Watchdog lässt bewusst gestoppte Apps (`app stop`), Proxys, Umleitungen und Apps mit `[watchdog] enabled = false` in Ruhe. `nodusctl web-1 config set watchdog false` schaltet diese Prüfungen für einen Knoten ab; derselbe Timer erledigt weiter das Auto-Deploy (Webhook-Jobs, Nachschauen), beendet die Weiterleitung nach einem Umzug und räumt auf, wenn eine Platte voll ist (siehe unten).

## Build-Cache

Jeder Build hinterlässt Schichten, die Docker für den nächsten aufhebt. Bei vielen Rebuilds, etwa durch einen Coding-Agenten, wächst dieser Cache auf viele Gigabyte. Deshalb führt der Timer `nodectl-cleanup.timer` jede Nacht `cleanup` aus, zwei Stunden vor dem Backup, und löscht den Build-Cache, den seit 7 Tagen kein Build benutzt hat.

```bash
nodusctl web-1 cleanup --dry-run
nodusctl web-1 cleanup
nodusctl web-1 config set build_cache_days 3
```

- **Was bleibt.** Images, Container und Volumes. `rollback` funktioniert weiter; `[deploy] keep_images` begrenzt die Images einer App. Nur der nächste Build von etwas, das eine Weile nicht gebaut wurde, dauert länger.
- **Vorschau.** `--dry-run` löscht nichts. Es zeigt die Größe des Cache (`cache_bytes`) und was jetzt wegfiele (`freeable_bytes_estimate`). Alte Schichten, auf denen neuere aufbauen, bleiben, bis auch diese wegfallen.
- **Antwort.** `cache_before_bytes` und `cache_after_bytes` sind der Cache ohne die Schichten, die Images nutzen, und `freed_bytes` ist der gewonnene Plattenplatz.
- **Deploys gehen vor.** Solange ein Deploy, ein Backup, ein anderer Schritt einer App oder irgendein Docker-Build läuft, wartet der Timer bis zu 30 Minuten und lässt die Nacht dann aus. Von Hand lautet die Antwort `CONFLICT`; mit `--async` wartet der Job. Ein Deploy, der während des Aufräumens startet, geht vor, danach läuft es weiter. Der erste Lauf auf einem Knoten mit großem Cache kann Stunden dauern; die Apps merken davon nichts.
- **Volle Platte.** Liegt eine Platte, die Docker nutzt, über `alerts.disk_percent`, startet der Timer des Watchdogs ein Aufräumen von allem, was 24 Stunden unbenutzt ist, höchstens einmal am Tag.
- **Einstellung.** `build_cache_days` nimmt 0 bis 365 Tage; 0 schaltet all das ab.
- **Docker vor 29.10.** Mit dem containerd-Image-Speicher erkennen diese Versionen nicht, welchen Cache Images noch nutzen. Deshalb löscht `cleanup` dort auch den Cache hinter vorhandenen Images, wenn er so lange unbenutzt ist, und sagt das mit der Warnung `BUILD_CACHE_SHARED`. Die Images bleiben; nur der nächste Build einer solchen App beginnt von vorn.

Das Audit-Log hat für jeden Lauf einen Eintrag mit Auslöser (`timer`, `manual` oder `disk_full`), gewonnenem Platz und einem Fehler, falls es einen gab. `doctor` zeigt den letzten Lauf und warnt, wenn er fehlschlug oder der letzte erfolgreiche mehr als 3 Tage her ist. Über MCP: `node_cleanup` und `node_settings`.

Nimm auf einem Knoten nicht `docker system prune` oder `docker image prune -a`: Sie löschen auch die Images, die `rollback` braucht.

## Updates

```bash
nodusctl web-1 app outdated
nodusctl web-1 app update db --tag 16.6
```

`app outdated` prüft die Apps vom Typ `image` und `database` bei ihrer Registry (Docker Hub, ghcr.io, lscr.io und andere): ein neues Image unter demselben Tag, neuere Versionen derselben Hauptversion (`newer_tags`, `latest_newer`) oder eine neue Hauptversion (`newer_major_tags`). Jede App bekommt einen `status`, `update`, `major_available`, `current` oder `unknown`, und die Warnungen heißen `UPDATE_AVAILABLE` und `MAJOR_VERSION_AVAILABLE`.

`app update` sichert die App zuerst, wenn der Knoten ein Ziel hat und die App Daten hat (`backup_snapshot`; ohne Ziel die Warnung `NO_BACKUP_BEFORE_UPDATE`; `--no-backup` lässt die Sicherung aus), zieht dann das Image und legt die Container der App neu an. `--tag` schreibt die neue Version in die App-Datei. Eine neue Hauptversion einer Datenbank braucht `--force`, weil ihre Daten vielleicht migriert werden müssen; lies vorher ihre Release Notes. Apps, die aus einem Repository gebaut werden, aktualisierst du mit einem Deploy. Über MCP: `updates_check` und `app_run` mit `action="update"` und `tag`.

## Statusadresse

Die Statusadresse ist für einen Überwachungsdienst: Uptime Kuma, UptimeRobot, Better Stack oder jede Prüfung, die auf den HTTP-Statuscode schaut, und Prometheus. Der MCP-Server liefert sie, wenn er auf einem Knoten mit eigener Domain läuft (siehe [Agenten anbinden](connect-your-agent.md)), und sie umfasst jeden Knoten dieses Servers.

1. Führ auf dem Knoten mit dem Server als root aus:

   ```bash
   bash mcp/install-mcp.sh --monitor on
   ```

2. Die Antwort enthält `reveal_link`, einen Einmal-Link, der die Adressen einmal zeigt, 30 Minuten lang. Sie enthalten ein eigenes Token, das nur lesen darf, nicht das Token der Konnektor-Adresse. Führst du `--monitor on` noch einmal aus, bekommst du einen neuen Link zu denselben Adressen.
3. Trag die Adresse in deinen Überwachungsdienst ein.

| Adresse | Antwort |
|---|---|
| `https://mcp.example.com/status/<monitor-token>` | JSON für alle Knoten: HTTP 200, wenn alles in Ordnung ist, 503, wenn etwas Aufmerksamkeit braucht |
| `https://mcp.example.com/status/<monitor-token>/metrics` | dieselben Werte im Textformat von Prometheus, immer mit 200 |
| `https://mcp.example.com/status` mit dem Header `Authorization: Bearer <monitor-token>` | das JSON, für Dienste, die Header senden |

```json
{"ok": false, "checked_at": "2026-12-20T09:30:00Z", "nodes": {
  "web-1": {"reachable": true, "version": "1.1.2", "memory_percent": 41.2, "disk_percent": 38.0, "load": [0.42, 0.37, 0.31],
            "apps": {"total": 4, "running": 3, "stopped": [], "down": ["api"]}, "traefik": "running", "cpu_percent": 12.5,
            "certs_expiring": [], "problems": ["api is deployed but not running"], "notes": [], "ok": false}},
 "age_seconds": 12}
```

Die Antwort ist 503, wenn ein Knoten nicht erreichbar ist, eine App ausgefallen ist, Docker oder Traefik nicht laufen, die Platte fast voll ist (`DISK_LOW`, `DISK_HIGH`), Arbeitsspeicher oder Inodes über ihrer Schwelle liegen oder ein Zertifikat in den nächsten 7 Tagen abläuft. Alles andere, etwa ein fehlendes Backup-Ziel oder hohe CPU-Last, ist ein Hinweis (`notes`) und lässt es bei 200. Die Werte werden 30 Sekunden zwischengespeichert, Zertifikate 10 Minuten, damit häufige Prüfungen die Knoten nicht belasten. Prometheus bekommt `nodectl_up`, `nodectl_node_reachable`, `nodectl_node_ok`, `nodectl_node_cpu_percent`, `nodectl_node_memory_percent`, `nodectl_node_disk_percent`, `nodectl_apps_total`, `nodectl_apps_down`, `nodectl_app_down` und `nodectl_cert_days_left`.

`--monitor rotate` erzeugt ein neues Token, und die alten Adressen funktionieren nicht mehr; `--monitor off` schaltet die Adresse ab, und sie antwortet mit 404. `https://mcp.example.com/healthz` antwortet ohne Token mit `ok`, sagt aber nur, dass der MCP-Server läuft.

## Weiter

- [Apps umziehen](moving-apps.md) — eine App dorthin bringen, wo Platz ist.
- [Backups und Garage](backups.md) — was die Backup-Warnungen bedeuten.
