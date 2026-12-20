# Backup, Wiederherstellung, Umzug

## Backup-Ziel (einmal pro Knoten) – Zugangsdaten nie durch den Chat
| Typ | Beispiel | Versionen | verschlüsselt |
|---|---|---|---|
| `s3` | `--repository s3:https://s3.eu-central-1.amazonaws.com/bucket/knoten1` | ja (restic) | ja |
| `sftp` | `--repository sftp:u123@u123.your-storagebox.de:/backups/knoten1 --port 23` | ja (restic) | ja |
| `local` | `--repository local:/mnt/backup/restic` | ja (restic) | ja |
| `rsync` | `--target u123@host:/backups --port 23` | nur letzter Stand | nein (.env nur mit `--include-env`) |

**Garage (eigener S3-Speicher im Verbund) – bevorzugt, wenn vorhanden.** Garage läuft als ganz normale App
(Image `dxflrs/garage`, S3-API über Traefik, z. B. `s3.example.com`, Admin-Token als `GARAGE_ADMIN_TOKEN` in ihrer
`.env`). Nicht jeder Knoten braucht eine Garage – ein Knoten wird nur **angebunden**:
- MCP: `backup_target(node="<knoten>", op="garage_connect", garage_node="<garage-knoten>")`;
  nctl: `nctl garage-connect <knoten> --garage <garage-knoten>`.
- Legt auf der Garage den Bucket `nodectl-<knoten>` und einen Schlüssel **nur für diesen Bucket** an (Admin-API,
  `garage grant`), schickt den Schlüssel per Pipe direkt in `backup target set --stdin` des Knotens (niemand sieht
  ihn), legt das restic-Repository an (`backup target test`) und gibt bei neuem Passwort einen Einmal-Link zurück
  (`password_link`) → dem Menschen geben, er legt das Passwort im Passwortmanager ab.
- Ein Knoten wird **nicht** an die Garage auf sich selbst angebunden (fällt er aus, wären die Backups mit weg);
  dafür eine zweite Garage an einem anderen Ort (z. B. auf einem Server an einem zweiten Standort) nutzen. Nur bewusst: `allow_self` / `--allow-self`.
- Erneut ausführen ist harmlos (gleicher Bucket, gleicher Schlüssel). Ein anderes vorhandenes Ziel wird nur nach
  Bestätigung ersetzt; die alten Backups bleiben dort liegen. Stand der Garage: `backup_target(op="garage_info")`
  bzw. `nctl <garage-knoten> garage info`.
- Garage kennt keine Objekt-Versionierung: Schutz entsteht durch die Trennung (jeder Knoten sieht nur seinen Bucket).
- Vorhandenen Bucket nutzen statt `nodectl-<knoten>`: `bucket=` bzw. `--bucket`. Knoten abbinden (Schlüssel löschen):
  `nctl <garage-knoten> garage revoke <knoten> --confirm <knoten> [--delete-bucket]` (Garage löscht nur leere Buckets).

**Anderer S3-Anbieter:** `backup_target(op="link", type="s3", repository="s3:https://…/bucket")` bzw.
`nctl <k> backup target link --type s3 --repository …` → Einmal-Link, der Mensch trägt Access Key, Secret und ggf.
Region ein. Danach `op="test"` und `op="password_link"`.
**SFTP/local/rsync:** `backup_target(op="set", type="sftp", repository=…, port=23)` bzw. `backup target set …` – keine
Geheimnisse; den ausgegebenen `public_key` beim Ziel eintragen lassen (Hetzner Storage Box: authorized_keys), dann `test`.
**Passwort:** `backup password-link` (MCP `op="password_link"`) zeigt das restic-Passwort einmal – ohne es sind die
Sicherungen bei Verlust des Knotens wertlos. Im Terminal geht weiter `backup password --reveal --confirm backup`.
Per Pipe geht auch: `printf 'AWS_ACCESS_KEY_ID=…\nAWS_SECRET_ACCESS_KEY=…\n' | nctl <k> backup target set … --stdin`.

Retention: `--keep-daily 7 --keep-weekly 4 --keep-monthly 6`. Timer täglich (`init.sh --backup-time`).

## Sichern
- `backup run <app>` / `--all` (MCP: `backups(op="run")`), je App ein Snapshot: App-Datei, `.env`, Dateien, Volumes mit
  `backup = true`, Datenbanken als Dump (`pg_dumpall`, `mysqldump`/`mariadb-dump`, `mongodump`, Redis `SAVE`).
- Vor riskanten Schritten anbieten: Datenbank-Update, `volume rm --purge`, `app remove --purge-volumes`, Migration.
- `status` warnt mit `BACKUP_NOT_CONFIGURED`, `BACKUP_NEVER`, `BACKUP_STALE` (> 26 h), `BACKUP_FAILED`.
- Gestoppte Datenbank: kein Dump möglich – die Volume-Dateien werden roh gesichert (bei gestoppter DB konsistent).
- **Datenbank im App-Container** (z. B. mongod im eigenen Image, `MONGODB_URI=mongodb://127.0.0.1…`): Typ `database`
  erkennt nodectl am Image (postgres, mysql, mariadb, mongo, redis, valkey) – eine eingebaute Datenbank nicht. Dann in
  die App-Datei `[backup] dump = "mongo"` (oder postgres/mysql/mariadb, Felder siehe `apps.md`). Vor jeder Sicherung
  läuft kurz ein Werkzeug-Container im Netz des App-Containers (127.0.0.1 dort) und macht den Dump; die Rohdateien
  (`data_dir`, Standard z. B. `/data/db`) werden ausgelassen (`dump.raw_skipped`). Wiederherstellen: Volumes zurück,
  App startet mit leerem Datenbank-Ordner, Dump wird eingespielt (`mongorestore --drop`, `psql`, `mysql`).
  `--only <volume>` ohne `dump` lässt die Datenbank unberührt. Läuft die App nicht, wird roh gesichert. Umzüge
  kopieren weiter die Rohdateien (App dabei gestoppt). Nicht mit `network_mode = "host"` (127.0.0.1 wäre der Host).
  `doctor` warnt, wenn die `.env` einer App auf eine Datenbank auf 127.0.0.1/localhost zeigt und `[backup] dump` fehlt.
- Die gestoppte Kopie, die ein Umzug zurücklässt, sichert der nächtliche Lauf nicht mehr (`skipped` im Ergebnis).
- Ganze Volumes ausnehmen: `backup = false` am `[[volume]]`. Einzelne Ordner darin: `[backup] exclude = ["/data/backup"]`
  (Pfade im Container, z. B. eigene Sicherungen der App – sonst entstehen Backups von Backups). Steht im Ergebnis unter
  `excluded`. Beim Wiederherstellen bleiben diese Ordner, wie sie sind.

## Backups folgen der App (Umzug)
- Nach `app move` merkt sich der Zielknoten, wo die App vorher lief (`backup origin <app>`), und startet sofort ein
  erstes Backup (`result.backup.first_backup` = Job). Hat das Ziel kein Backup-Ziel, warnt der Umzug
  (`BACKUP_TARGET_MISSING`) – dann `backup_target` einrichten.
- `backup ls <app>` (MCP `backups(op="list", app=…)`) zeigt die eigenen Snapshots und unter `data.older` die Stände
  auf den Knoten davor (nur bis zum Umzug – eine spätere gleichnamige App dort zählt nicht dazu).
- Älteren Stand einspielen: `backups(op="restore", app=…, from_node="<alter knoten>", snapshot=<id|latest>)` bzw.
  `nctl <neu> backup restore <app> --from-node <alt> [--snapshot <id>] --confirm <app>`. Der alte Knoten packt den
  Snapshot aus (`backup export --stream`), der Stream läuft über den Rechner bzw. MCP-Server zum neuen Knoten
  (`backup restore --stream`) – Schlüssel und Passwörter bleiben, wo sie sind. Ohne Umzug (App von Hand neu angelegt):
  nctl mit `--host <rechnername des alten knotens>`.
- Auf dem alten Knoten bleiben die Snapshots so lange, wie die Aufbewahrung reicht (größtes von keep-daily Tagen,
  keep-weekly Wochen, keep-monthly Monaten; Standard ~6 Monate), dann löscht der nächtliche Lauf sie (`expired`).
  Gleiches gilt für entfernte Apps. Kommt die App zurück, bleibt alles.

## Wiederherstellen
1. `backup ls <app>` zeigen, Snapshot mit dem Menschen auswählen (ältere Stände nach Umzug: `data.older`, siehe oben).
2. Sagen, was passiert: App stoppt, Volumes werden geleert und gefüllt, Datenbank frisch initialisiert und der Dump
   eingespielt, App startet (ohne Hooks). Teilweise: `--only uploads,dump`.
3. Nach OK: `backup restore <app> --snapshot <id> --confirm <app>` (MCP: Vorschau → `confirm_token`). Läuft als Job.

## App auf einen anderen Knoten umziehen
`nctl app move <app> --from <a> --to <b>` bzw. `app_move` (Vorschau → OK → `confirm_token`).
- Überträgt App-Datei, `.env`, Dateien, Volumes, Datenbank-Dump und Zertifikate als Stream über den Rechner bzw. den
  MCP-Server – die Knoten brauchen keinen Zugang zueinander, die Daten laufen nicht durch das Modell.
- Zurück auf einen Knoten mit gestoppter Kopie (früherer Umzug): geht ohne `--force`; die alte Kopie dient als
  Grundlage, rsync überträgt nur die Änderungen, das Image ist meist schon da. Ein Fehlschlag löscht diese Kopie nie.
- Standard: Quelle wird gestoppt, **nicht** gelöscht. `--keep-source-running` für Tests (Achtung: zwei Stände).
- Danach: DNS der Domains auf den Zielknoten (steht im Ergebnis), Ziel prüfen, erst auf Wunsch die Quelle entfernen
  (`app remove … --confirm`). Rückweg steht in `data.rollback` (nctl).
- Zertifikate werden mitgenommen: das Ziel antwortet nach der DNS-Umstellung sofort mit HTTPS.
- Fehlschlag: Quelle wird automatisch wieder gestartet; was der Umzug auf dem Ziel angelegt hat (vorbereitete App im
  Zustand „Umzug läuft“, vorab kopierte Volumes), räumt er selbst wieder ab (`app sync-abort <app>` auf dem Ziel, rührt
  keine laufende App an). Ergebnis nennt `failed_phase`.

**Kurzer Ausfall auch bei viel Daten (Standard):**
1. Während die App weiterläuft: Docker-Volumes per rsync vorab kopieren, das Ziel vorbereiten (App-Datei, `.env`,
   Schlüssel, Zertifikate; Image bauen bzw. laden – nicht starten).
2. Quelle stoppen, nur die Änderungen seit Schritt 1 abgleichen (rsync), App auf dem Ziel starten.
Der Ausfall hängt damit an den Änderungen, nicht an der Datenmenge; ein Build fällt nicht in den Ausfall.
Schnellstart: Ohne Bind-Mounts und mit unveränderter Konfiguration seit der Vorbereitung startet das Ziel nach dem
letzten Abgleich direkt (`app sync-start`), ohne zweiten Stream (`fast_start` im Ergebnis). `downtime_seconds` misst
bis die App auf dem Ziel wirklich antwortet (`ready`; Apps mit Health-Check routet Traefik erst, wenn sie gesund sind).
Direkt danach richtet der alte Knoten die Weiterleitung ein, erst dann wird die DNS umgestellt. Ergebnis:
`presync` (Statistik je Runde), `downtime_seconds`. Ausnahmen: Datenbank-Apps (konsistenter Dump wie bisher), Bind-Mounts
(laufen im Stream mit), `--keep-source-running`, Ziel hat die App schon (`--force`). `--no-presync` = alter Weg.

**Auto-Deploy zieht mit um:** Lese-Schlüssel fürs Repo und Webhook-Secret gehen mit (der Deploy-Key bei GitHub
bleibt gültig), der Commit-Stand auch. Auf dem Ziel greift das Nachschauen sofort. Die alte Kopie ist gestoppt und
ignoriert Webhooks.
- Apps mit Domain: die Webhook-URL liegt auf der App-Domain (`https://<domain>/.well-known/nodectl-hook/<app>`) und
  folgt der DNS-Umstellung – bei GitHub ist nichts zu ändern.
- Apps ohne Domain (Knoten-URL `https://<knoten>/hook/<app>`): `nctl app move` mit angemeldetem `gh` stellt die URL
  selbst um; über den Konnektor `result.auto_deploy.fix` dem Menschen nennen. Bis dahin deployt das Nachschauen.
- Auto-Deploy per GitHub Action (`nctl github-key`) muss für das Ziel neu eingerichtet werden.

**DNS umstellen (LuaDNS, OVH):** Einmal einrichten – der Zugang liegt auf einem Knoten (beim Konnektor: dessen Server):
1. `nctl <knoten> dns provider add <name> --type luadns|ovh [--endpoint eu]` bzw. `dns_settings(op="add_provider")` →
   Einmal-Link dem Menschen geben, er trägt die Zugangsdaten ein (LuaDNS: E-Mail + API-Key; OVH: Application Key,
   Application Secret, Consumer Key mit Rechten auf `/domain/zone/*`).
2. Prüfen: `dns provider ls` (Zugang ok, Zonen). Für nctl einmal `nctl dns-node <knoten>`.
3. `app move` stellt danach alle Domains und Umleitungs-Domains der App um: A/AAAA-Einträge, die auf den alten Knoten
   zeigen, bekommen die Adressen des Ziels (`nodectl ips`); AAAA wird gelöscht, wenn das Ziel kein IPv6 hat. Einträge,
   die woandershin zeigen (CDN, andere Server), und CNAMEs bleiben unberührt und stehen im Ergebnis (`dns_switch`).
   `--no-dns` lässt die DNS in Ruhe. Vorschau: `dns switch … --dry-run`, Stand: `dns show --domains …`.
4. Neue (Sub-)Domain für eine App: `nctl dns-ensure <knoten> app.example.de` bzw.
   `dns_settings(op="ensure", domains=[…], point_to="<knoten>")` legt fehlende A/AAAA an (vorhandene bleiben, `--dry-run`
   zeigt vorher). Danach die App mit der Domain anlegen – Traefik holt das Zertifikat sofort.
5. Ohne Umzug umstellen (z. B. Domain auf einen anderen Knoten zeigen lassen): Konnektor
   `dns_settings(op="switch", domains=[…], point_to="<knoten>", from_node="<alter knoten>")` – Vorschau mit
   `confirm_token`, nach OK ausführen; ohne `from_node` werden alle A/AAAA der Namen umgestellt. nctl:
   `nctl <dns-knoten> dns switch --domains … --from-ip … --to-ip …` (IPs: `nctl <knoten> ips`).
6. TTL beim Umzug: Mit Weiterleitung (Standard, Punkt 7) wird nicht gewartet – Geräte mit alter Adresse landen auf
   dem alten Knoten und werden weitergereicht; die Weiterleitung läuft mindestens die alte TTL + 5 Min. Nur ohne
   Weiterleitung (`--handoff 0` bzw. `handoff_minutes=0`) senkt der Umzug die TTL auf 60 s und wartet vor dem Stopp,
   bis die alte abgelaufen ist (höchstens 300 s, `--dns-wait N` / `dns_wait_max_seconds`), danach alte TTL zurück.
   Zertifikate: im Ergebnis `certificates` (übernommen oder schon vorhanden).
7. Weiterleitung danach: Der alte Knoten reicht die Domains der App 30 Min. (mindestens alte TTL + 5 Min.; ohne
   DNS-Automatik 24 h) über HTTPS an den
   neuen weiter (`app handoff`, Host und SNI bleiben, Zertifikat wird geprüft) – Geräte mit zwischengespeicherter alter
   Adresse merken nichts. Endet von selbst (Watchdog) oder sofort, wenn die App auf dem alten Knoten wieder startet;
   von Hand: `app handoff <app> --off`. Dauer: `--handoff N` bzw. `handoff_minutes` (0 = aus).
8. Bei großen TTLs (z. B. 7200) trotzdem einige Stunden vorher `dns ttl --domains … --ttl 60` (bzw. `dns_settings(op="ttl")`), damit der
   Wechsel schnell überall ankommt; danach wieder 3600.
