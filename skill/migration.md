# Migration von Easypanel

Alles hier sind **Root-Schritte** über `nctl node migrate <knoten> <schritt>` (lange Schritte mit `--async`,
dann `nctl node job <knoten> <id>`). Über den Konnektor nur vorbereiten und erklären, nicht ausführen.
Schrittweise, nie in einem Rutsch; vor `export` und vor `uninstall` jeweils ein ausdrückliches Ja.

## Ports und Host-Firewall
- Easypanel/Swarm listet jeden Port einzeln; die Migration fasst zusammenhängende Ports zu Bereichen zusammen.
- Eigene Regeln in `DOCKER-USER` der Form `! -s NETZ … --dport N -j DROP` (z. B. SIP nur vom Trunk) werden als
  `allow_from` übernommen (`FIREWALL_RULE_TAKEN_OVER`); andere Regeln meldet `FIREWALL_RULES_UNMAPPED`.
- Host-Dienste, die den Easypanel-Dienst namentlich ansprechen (z. B. ein Port-Wächter nach Redeploys), meldet
  `HOST_UNIT_REFERENCES_SERVICE`. Nach der Migration prüfen und abschalten, wenn nodectl die Aufgabe übernommen hat –
  die alte Regel erst entfernen lassen, wenn `firewall show` `in_sync: true` zeigt.

## Schnellweg bei großen Datenmengen (gleicher Server, gleiche Platte)
Statt Daten zu packen und zu entpacken (≈ 20 MB/s, bei 100 GB über eine Stunde Ausfall) werden die Datenordner
nur umbenannt. Ausfall ≈ 1 Minute. Ablauf:
1. Vorab, ohne Ausfall: `nctl node init <k> --existing-host --prepare` (alles außer Traefik-Start).
2. Prüflauf: `nctl node migrate <k> export --out /root/easypanel-export --confirm easypanel --move-data --dry-run`
   (`ok_to_proceed`, `problems`; ändert nichts).
3. Umstellung: `export … --move-data` (pausiert Easypanel-Verwaltung und -Traefik → keine Deploys, Ports frei; stoppt
   die Apps sauber; verschiebt die Ordner ins Bundle) → `nctl node init <k> --existing-host --during-migration`
   → `import --bundle … --apply` (verschiebt ins nodectl-Volume, startet) → prüfen.
4. Erst danach `uninstall --bundle … --confirm easypanel` (verweigert, solange Daten nicht im Volume sind).
Rückweg bis Schritt 4: `resume --bundle …` – entfernt die nodectl-App, schiebt die Daten zurück, startet Easypanel.
Compose-Projekte bleiben an Ort und Stelle (gleicher Projektname → gleiche Volumes; nur der Projektordner wird kopiert,
höchstens 500 MiB; Bind-Mounts in Easypanels Ordner außerhalb des Projekts verhindern den Schnellweg).
Zertifikate übernimmt der Export schon vorab, bevor nodectls Traefik startet; Fehler stehen als `CERTS_NOT_TAKEN` da.
Nicht möglich bei Datenbank-Diensten oder anderer Platte (`MOVE_NOT_POSSIBLE` → normaler Weg).

## Ablauf (auf demselben Server)
1. `inventory` (nur lesen): Dienste, Domains, Ports, Volumes, Env-Schlüssel (ohne Werte), Datenmenge.
   Mit dem Menschen durchgehen – besonders `inventory.untouched` und alle Warnungen `FOREIGN_*`, `EASYPANEL_GIT_BUILDS`.
2. `export --out /root/easypanel-export --confirm easypanel` → **Ausfall beginnt**: Datenbank-Dumps, Dienste stoppen,
   Daten, App-Dateien, Zertifikate (`certs/easypanel-acme.json`) sichern. Abbruch jetzt noch möglich: `resume --bundle …`.
3. `uninstall --bundle … --confirm easypanel` → prüft Prüfsummen, entfernt Easypanel, verlässt den Swarm, löscht
   `/etc/easypanel`. Nie `docker system prune`. Mit fremden Swarm-Diensten nur `--keep-swarm`.
4. `nctl node init <knoten>` – auf Servern mit anderen Containern `--existing-host`.
5. `import --bundle … --apply` → Volumes zurück, Datenbanken zuerst, Zertifikate übernommen, Apps starten.
6. `status`, `doctor`, Domains im Browser prüfen lassen.

Auf einen **neuen** Server: Export mit `--save-images`, Ordner kopieren, dort nach `init` den `import`.

## Was wie übernommen wird
- Swarm-Dienst `projekt_dienst` → App `projekt-dienst` mit Alias `projekt_dienst` (alte Hostnamen in `DATABASE_URL`
  funktionieren weiter). Postgres/MySQL/MariaDB → `type = database`, Compose → `type = compose` mit altem Projektnamen.
- Env-Werte, Command, Mounts, Ports, Limits, Healthchecks, Domains.
- In Easypanel **gestoppte** Dienste werden importiert, aber nicht gestartet (als „war in Easypanel gestoppt“ markiert;
  doctor/Watchdog lassen sie in Ruhe). Start später mit `app start`.
- Eigene Weiterleitungen („Custom“-Routen auf eine URL) → `type = proxy`.
- **Domain-Umleitungen** aus Easypanels eigener Traefik-Konfiguration (`custom.yaml`: Router → `redirectRegex` →
  `noop@internal`) werden übernommen: zeigt die Zieldomain auf eine migrierte App, hängt die Umleitung als
  `[[redirect]]` an dieser App, sonst entsteht je Zieldomain eine App `redirect-<ziel>` (`type = redirect`). Ihre
  Zertifikate werden mit übernommen. Andere eigene Regeln nennt `CUSTOM_ROUTES_UNMAPPED` (von Hand nachbauen).
- Compose-Dienste, die Easypanel als `<projekt>_<dienst>` anspricht, bekommen ihre Domain am Compose-Stack.
- **Zertifikate** werden übernommen (`certs import --domains …`), das ACME-Konto von Easypanel nie – Traefik erneuert
  später mit dem eigenen Konto. Ergebnis: HTTPS geht sofort, keine Let's-Encrypt-Limits. Lehnt Traefik die Datei ab,
  wird automatisch der alte Stand wiederhergestellt (`CERTS_REJECTED`).
- Nicht übernommen: Docker-Secrets/Configs, Replikas > 1 (ein Container), Easypanel-Backups und -Cronjobs.

## GitHub-Deploys aus Easypanel
Easypanel baut aus Git mit einem eigenen GitHub-Zugang (Token oder GitHub-App, in Easypanels Einstellungen). Das ist
nicht das nodectl-Verfahren und wird **bewusst nicht übernommen** (Warnung `EASYPANEL_GIT_BUILDS`):
1. Die von Easypanel gebauten Images (`easypanel/…`) laufen nach dem Import als `type = image` unverändert weiter –
   kein Ausfall, aber kein Auto-Deploy mehr.
2. Mit `--api-url https://<panel>/api --api-key-stdin` bei `inventory`/`export` schreibt die Migration das Repo als
   auskommentierten Vorschlag in die App-Datei (`type = "dockerfile"`, `[source] repo/branch/path`).
3. Umstellen je App: Kommentar übernehmen (`app add --stdin --force`), Lese-Schlüssel `repokey <app>` als Deploy-Key
   ohne Schreibrecht ins Repo, `deploy`, dann Auto-Deploy per `nctl github-key <knoten> <app> --repo owner/name` +
   Workflow `github/deploy.yml`.
4. Bei GitHub aufräumen lassen: Easypanels Webhook im Repo, die Easypanel-GitHub-App bzw. den Token widerrufen.
5. Baute Easypanel **ohne Dockerfile** (Nixpacks/Buildpacks; Hinweis in den `notes`): nodectl braucht ein Dockerfile im
   Repo. Bis dahin läuft das alte Image weiter.

## Erfahrungen aus echten Migrationen
- Server mit fremden, produktiven Containern: Die Migration fasst nur Dienste unter `/etc/easypanel/projects` an;
  `uninstall` prüft danach, dass alle vorher laufenden fremden Container noch laufen. Trotzdem vorher `inventory.untouched`
  vorlegen und die Reihenfolge absprechen.
- Ausfallzeit für Domains über Easypanels Traefik: wenige Minuten zwischen `uninstall` und Import (Zertifikate werden
  übernommen, daher kein Warten auf Let's Encrypt).
- Fremde Container danach optional übernehmen (`app adopt`, `apps.md`). Vorher prüfen, ob andere Container sie über den
  **Containernamen** ansprechen (Name bleibt, IP ändert sich) – Home Assistant nutzte z. B. Host-IP-Adressen, also kein Problem.
- Nach erfolgreichem Abschluss aufräumen lassen: `/root/easypanel-export` enthält `.env` im Klartext → löschen, sobald alles
  läuft; `*-pre-nodectl`-Container nach 1–2 Tagen mit `app adopt-cleanup`; temporäre SSH-Schlüssel entfernen.
- Dienste außerhalb Docker (z. B. ein pm2-Node-Dienst auf eigenem Port, NFS): Die Migration lässt sie in Ruhe, aber ein
  `init` ohne `--existing-host` würde sie per ufw abschneiden – `init` bricht dann mit `HOST_SERVICES_EXPOSED` ab.
  Auf solchen Servern `--existing-host` oder gezielt `--allow-port`.
- Leere Easypanel-Installation (nur Panel): `inventory` meldet `NOTHING_FOUND`; export → uninstall → init → import dauert
  wenige Minuten. Die Panel-Domain hat danach keine Route mehr.
- Neuere Easypanel-Versionen schreiben `Host("domain")` statt ``Host(`domain`)`` – beides wird erkannt. Zeigt
  `inventory` bei Diensten mit Domain trotzdem `domains: []`, vor dem Export stoppen und prüfen.
- **Easypanel-Volumes als Verweis:** Easypanel legt Volumes oft als lokale „bind“-Volumes an, deren Daten unter
  `/etc/easypanel/projects/<projekt>/<dienst>/volumes/…` liegen; das Docker-Volume ist leer, sobald der Dienst steht.
  Die Migration kopiert deshalb den Ordner selbst, bricht den Export ab, wenn Daten zwischen Bestandsaufnahme und
  Kopie „verschwinden“ (`DATA_VANISHED`, Dienste starten automatisch wieder), und `uninstall` verschiebt `/etc/easypanel`
  nach `/root/easypanel-etc.removed-<zeit>`, statt es zu löschen. Erst nach erfolgreicher Prüfung löschen lassen.
  Immer vor `uninstall`: Archivgröße im Export mit der Datenmenge der Bestandsaufnahme vergleichen.
- **Dienste außerhalb Docker (z. B. produktive Datenbank):** `init` installiert nur fehlende Pakete und schaltet
  `needrestart` ab – frühere Versionen haben vorhandene Pakete aktualisiert, und Ubuntu hat danach Dienste neu gestartet.
  Trotzdem den Dienst vor und nach jedem Schritt prüfen und als Knotenregel festhalten.
- Kein Backup-Ziel? `status` meldet `BACKUP_NOT_CONFIGURED` – bewusst akzeptieren oder einrichten (`move-backup.md`).
- **Compose-Projekte mit Easypanel-Netz:** Hängt ein Compose-Dienst am externen Netz `easypanel-<projekt>`, damit andere
  Apps ihn erreichen (z. B. n8n → Sandbox-API), ersetzt der Import das Netz durch `edge` (Warnung
  `COMPOSE_NETWORK_SWITCHED`, Original als `<datei>.easypanel`). Aliase bleiben erhalten. Danach aus der anderen App
  prüfen, ob der Name auflöst.
- **Einmal-Dienste in Compose** (andere warten mit `service_completed_successfully`, z. B. Zertifikate erzeugen):
  nodectl setzt bei ihnen keine Neustart-Regel und zählt sie nach Ende mit Code 0 als erledigt (ab 0.8.6). Mit älteren Versionen startete der Dienst endlos neu und
  `compose up` wartete ohne Ende.
- **Easypanel-Sicherungen unter `/etc/easypanel/backups`** landen mit im Konfigurations-Archiv des Exports und
  verlängern die Vorbereitung (Beispiel: 5,9 GB ≈ 5 Minuten, ohne Ausfall – die Dienste laufen dabei noch).
