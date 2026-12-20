# Störungen und Fehlercodes

Immer zuerst `doctor` (MCP: `node_doctor`): je Befund `status` ok/warn/fail, `message`, `fix`. `fail` zuerst behandeln
und den `fix` vorschlagen. Dann gezielt `status`, `app show`, `logs --tail 200 [--since 30m]`.

## Fehlercodes (error.code)
| Code | Bedeutung → Vorgehen |
|---|---|
| `USAGE` (Exit 2) | falscher Aufruf → `describe` bzw. Werkzeugbeschreibung lesen, korrigieren |
| `CONFIRM_REQUIRED` (Exit 3) | Bestätigung fehlt → dem Menschen erklären, auf Ja warten, dann mit `--confirm <app>` |
| `CONFIRM_INVALID` / `CONFIRM_MISMATCH` | MCP: Token abgelaufen, schon benutzt oder Parameter geändert → neue Vorschau holen |
| `NOT_FOUND` | App/Knoten/Job/Snapshot unbekannt → `apps_list` / `nctl node ls` / `job ls` |
| `CONFLICT` | Regel verletzt oder anderer Vorgang derselben App läuft → Meldung lesen; bei Sperre kurz warten |
| `FORBIDDEN` | Gateway-Schlüssel darf das nicht (Scope) → nicht umgehen; nctl-Weg oder anderen Scope nennen |
| `SSH_FAILED` / `TIMEOUT` | Knoten nicht erreichbar → Host/Port/Schlüssel, `nodectl-mcp check`; lange Aufgaben als Job |
| `NOT_CONFIGURED` | z. B. `link_domain` oder Backup-Ziel fehlt → `setup.md` / `move-backup.md` |
| `BUILD_FAILED`, `GIT_FAILED` | Build/Clone → Ausgabe zeigen; privat? `repokey` eingetragen? Branch/Pfad richtig? |
| `HOOK_FAILED` | `pre_deploy` schlug fehl, alte Version läuft weiter → Hook-Ausgabe lesen |
| `APPLY_FAILED` | Container startet nicht → `logs`; oft fehlende `.env` (`env check`) oder falscher `[http] port` |
| `ADOPT_FAILED` | Übernahme zurückgerollt, alter Container läuft wieder → Ursache in der Meldung, nichts weiter tun |
| `CERTS_REJECTED` | Traefik akzeptierte importierte Zertifikate nicht → alter Stand ist wiederhergestellt |
| `BACKUP_UNREACHABLE` / `BACKUP_FAILED` / `RESTORE_FAILED` | Ziel/Zugang prüfen: `backup target test` |
| `REGISTRY_ERROR` | Registry für `app outdated` nicht erreichbar oder Rate-Limit → später erneut |
| `DISK_LOW` | Platz fehlt → `metrics` (`docker.disk.*.reclaimable_bytes`), alte Images/Exporte aufräumen lassen |
| `NOT_IMPLEMENTED` | geplant, noch nicht da → so sagen, nicht per Docker-Handarbeit nachbauen |

## Warnungen (warnings[].code)
`PORT_PUBLIC` (Port ohne `host_ip` = aus dem Internet erreichbar), `ENV_INCOMPLETE`, `PRIVILEGED`, `APP_DOWN`,
`TRAEFIK_DOWN`, `CERT_EXPIRING`, `PROXY_TARGET_UNREACHABLE`, `BACKUP_NOT_CONFIGURED|NEVER|STALE|FAILED|PARTIAL`,
`UPDATE_AVAILABLE`, `MAJOR_VERSION_AVAILABLE`, `NO_BACKUP_BEFORE_UPDATE`, `WATCHDOG_GAVE_UP`, `SECRET_REVEALED`.
Metriken: `CPU_HIGH`, `CPU_STEAL_HIGH` (Problem beim VPS-Anbieter), `MEMORY_HIGH`, `SWAP_HIGH`, `DISK_HIGH`,
`CONTAINER_OOM_KILLED` / `CONTAINER_MEMORY_NEAR_LIMIT` (`[resources] memory` erhöhen oder Leck suchen),
`CONTAINER_RESTARTED`, `CONTAINER_UNHEALTHY`. Für App-Last `cpu_percent_of_host` und `memory_bytes` nennen,
nicht Dockers `cpu_percent` (je Kern, kann über 100 liegen).

## Analysieren im Container
Wenn Logs nicht reichen: `app exec <app> --confirm <app> -- <befehl>` (z. B. Konfiguration prüfen, Verbindung zur
Datenbank testen, Migrationsstatus) – Vorschau/Bestätigung wie bei allem Destruktiven. Startet die App gar nicht:
`--oneoff`. Codes: `NONZERO_EXIT` (Befehl selbst schlug fehl, Ausgabe lesen), `OUTPUT_REDACTED`,
`TIMEOUT` (bei `exec` kann der Prozess im Container weiterlaufen), `NOT_RUNNING` (→ `--oneoff`).

## Typische Störungen
- **Domain zeigt 404 oder falsches Zertifikat:** DNS zeigt nicht auf den Knoten (`doctor` → `app.<app>.dns`),
  falscher `[http] port`, oder App läuft nicht. Let's Encrypt braucht Port 80 von außen.
- **Traefik findet keine Container (Docker 29+):** Traefik älter als v3.6 → `init` erneut ausführen (aktualisiert).
- **`app.<app>.route` fail:** Traefik erreicht einen Dienst auf dem Host nicht – Dienst aus oder ufw blockiert
  edge → Host. `fix` enthält die ufw-Regel (als root).
- **Absturzschleife:** `status` zeigt Neustarts, Watchdog gibt nach 3× pro Stunde auf (`WATCHDOG_GAVE_UP`) → Ursache
  in `logs` suchen, nicht weiter neu starten lassen.
- **Nach Übernahme Port nur noch per IPv4:** behoben seit v0.6 (Ports ohne `host_ip` binden IPv4 und IPv6);
  bei alten App-Dateien `host_ip = "0.0.0.0"` entfernen und `apply`.
- **Zertifikate nach Import kaputt für alle Domains:** fremdes ACME-Konto in acme.json – nodectl übernimmt nie Konten;
  falls von Hand kopiert: alte acme.json zurück, `certs import` nutzen.
- **`$VAR` im command leer:** nodectl maskiert `$` für Compose; Variable muss in `.env`/`[environment]` stehen.
- **Job `lost`:** Prozess endete ohne Ergebnis (Neustart des Knotens o. ä.) → `status`, dann Aktion wiederholen.
- **Gestoppte App wird gemeldet:** absichtlich gestoppt? Dann `app stop <app> --reason "…"` – doctor/Watchdog ignorieren sie.
