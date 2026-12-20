# Backups und Garage

Jeder Knoten sichert seine Apps auf ein eigenes Ziel: einen S3-Bucket, einen SFTP-Server, einen Ordner oder einen rsync-Spiegel. Diese Seite zeigt, was eine Sicherung enthält, wie du das Ziel festlegst und sein Passwort aufbewahrst, wie du Backups startest, auflistest und wiederherstellst, wie Garage zum Speicher für deine anderen Knoten wird und was mit den Backups einer App geschieht, die umzieht.

## Was eine Sicherung enthält

Jede App bekommt einen eigenen Snapshot: ihre App-Datei, ihre `.env`, ihre Dateien (`[[file]]`), die Daten ihrer Volumes und bei Datenbanken einen Dump.

| Teil | Wie er gesichert wird |
|---|---|
| Docker-Volumes | als Dateien; ein Volume mit `backup = false` in seinem `[[volume]]`-Block bleibt draußen |
| Host-Ordner (`type = "bind"`) | als Dateien, aus ihrem Ordner auf dem Knoten |
| Compose-Apps | jedes Volume des Compose-Projekts |
| Datenbank-Apps (`type = "database"`) | ein Dump aus dem laufenden Container: `pg_dumpall` für PostgreSQL, `mariadb-dump` oder `mysqldump` für MariaDB und MySQL, `mongodump` für MongoDB. Redis und Valkey speichern zuerst (`SAVE`) und werden als Dateien kopiert. Eine gestoppte Datenbank wird als Dateien kopiert. |
| Eine Datenbank im eigenen Container der App | ein Dump, wenn die App-Datei darum bittet (siehe unten) |

Manche Apps betreiben ihre Datenbank im eigenen Container, zum Beispiel MongoDB im Image der App. Sag es Nodus in der App-Datei:

```toml
[backup]
dump = "mongo"                # oder "postgres", "mysql", "mariadb"
exclude = ["/data/backup"]    # Ordner in Volumes, die draußen bleiben
```

Vor jeder Sicherung tritt ein kurzlebiger Werkzeug-Container dem Netz der App bei und zieht den Dump über 127.0.0.1. Die rohen Datenbankdateien (`data_dir`, bei MongoDB standardmäßig `/data/db`) bleiben draußen, und das Ergebnis meldet das in `dump.raw_skipped`. Läuft die App nicht, werden stattdessen ihre Dateien kopiert. Optionale Felder: `data_dir`, `port`, `user`, `password_env`, `uri_env`, `tools_image`, `service` (der Compose-Dienst mit der Datenbank) und `keep_raw`. Mit `network_mode = "host"` geht es nicht. `doctor` warnt, wenn die `.env` einer App auf eine Datenbank auf 127.0.0.1 zeigt und `[backup] dump` fehlt.

`exclude` nimmt bis zu 20 absolute Pfade im Container, die in einem Volume liegen, ohne Platzhalter: zum Beispiel den eigenen Backup-Ordner der App, damit du keine Backups von Backups sicherst. Das Ergebnis führt sie unter `excluded`, und eine Wiederherstellung lässt diese Ordner, wie sie sind.

## Ziele

| `--type` | Beispiel | Versionen | Verschlüsselt |
|---|---|---|---|
| `s3` | `--repository s3:https://s3.example.com/nodus-web-1` | ja | ja |
| `sftp` | `--repository sftp:backup@backup.example.com:/nodus/web-1` | ja | ja |
| `local` | `--repository local:/mnt/backup/restic` | ja | ja |
| `rsync` | `--target backup@backup.example.com:/nodus` | nur der letzte Stand | nein |

Die ersten drei nutzen restic: Es behält Versionen, dedupliziert und verschlüsselt alles mit dem Backup-Passwort des Knotens. `rsync` spiegelt nur den letzten Stand, unverschlüsselt, und lässt `.env`-Dateien weg, außer du gibst `--include-env` an (Warnung `RSYNC_NO_VERSIONS`); auf dem Ziel muss rsync installiert sein. Ein `local`-Ordner geht mit dem Server verloren, wenn er nicht auf einer eigenen Platte liegt.

## Das Ziel festlegen

Für S3 mit Schlüsseln deines Anbieters:

1. Leg das Ziel mit einem Einmal-Link an:

   ```bash
   nodusctl web-1 backup target link --type s3 --repository s3:https://s3.example.com/nodus-web-1 --region eu-central-1
   ```

2. Gib den Link weiter: Wer die Schlüssel hat, trägt dort Access Key, Secret und, falls nötig, die Region ein; dann ist das Ziel gespeichert. Der Link braucht die Link-Domain des Knotens, sonst stoppt der Befehl mit `NOT_CONFIGURED`.
3. Prüf den Zugang. Dabei entsteht auch das restic-Repository (`initialized_now`):

   ```bash
   nodusctl web-1 backup target test
   ```

4. Bewahr das Passwort auf (nächster Abschnitt).

Hast du die Schlüssel selbst, gib sie stattdessen in deinem eigenen Terminal per Pipe hinein: `printf 'AWS_ACCESS_KEY_ID=…\nAWS_SECRET_ACCESS_KEY=…\n' | nodusctl web-1 backup target set --type s3 --repository s3:https://s3.example.com/nodus-web-1 --stdin`.

SFTP, local und rsync brauchen kein Geheimnis:

```bash
nodusctl web-1 backup target set --type sftp --repository sftp:backup@backup.example.com:/nodus/web-1 --port 23
```

Die Antwort enthält `public_key`, den Backup-Schlüssel des Knotens. Trag ihn beim Ziel in `authorized_keys` ein (eine Hetzner Storage Box zum Beispiel nimmt ihn dort an und lauscht auf Port 23), dann führ `backup target test` aus.

Legst du erneut ein Ziel fest, ersetzt es das alte. Dessen Backups bleiben, wo sie sind, aber Nodus liest sie nicht mehr. `nodusctl web-1 backup target show` zeigt das aktuelle Ziel ohne Geheimnisse. Über MCP: `backup_target` mit `op="link"`, `op="set"`, `op="test"` und `op="show"`; ein anderes Ziel zu ersetzen braucht vorher ein `confirm_token`.

## Das Backup-Passwort

restic verschlüsselt die Backups mit einem Passwort, das der Knoten erzeugt, wenn du zum ersten Mal ein Ziel festlegst (Warnung `SAVE_RESTIC_PASSWORD`). Ohne es kann niemand die Backups lesen, auch du nicht. Es bleibt gleich, wenn du das Ziel wechselst.

```bash
nodusctl web-1 backup password-link
```

Der Einmal-Link zeigt Passwort und Repository einmal, 30 Minuten lang (`--ttl` bis 60). Öffne ihn selbst und leg das Passwort in deinem Passwortmanager ab. In deinem eigenen Terminal gibt `nodusctl web-1 backup password --reveal --confirm backup` es stattdessen aus (Warnung `SECRET_REVEALED`). Über MCP: `backup_target` mit `op="password_link"`.

## Zeitplan und Aufbewahrung

Jeder Knoten führt einmal pro Nacht `backup run --all` aus, über den systemd-Timer `nodectl-backup.timer`: standardmäßig um 03:15, mit bis zu 20 Minuten zufälliger Verzögerung. Ein Lauf, der ausfiel, weil der Server aus war, folgt beim Start. Eine andere Zeit wählst du beim Einrichten des Knotens, mit `--backup-time 02:30` für `nodusctl node init`. Ohne Ziel tut der nächtliche Lauf nichts.

Nach jedem Lauf behält restic je App und Knoten:

| Flag | Standard | Behält |
|---|---|---|
| `--keep-daily N` | 7 | den letzten Snapshot jedes der letzten N Tage |
| `--keep-weekly N` | 4 | einen Snapshot pro Woche für N Wochen |
| `--keep-monthly N` | 6 | einen Snapshot pro Monat für N Monate |

Du setzt sie mit `backup target set` oder `backup target link`. Um nur die Aufbewahrung zu ändern, führ `backup target set` noch einmal mit demselben Typ und Repository aus; Schlüssel und Passwort bleiben. `--no-prune` bei `backup run` lässt das Aufräumen einmal aus.

## Sichern und auflisten

```bash
nodusctl web-1 backup run shop
nodusctl web-1 backup run --all --async
nodusctl web-1 job wait 20261220-094102-a1b2c3
```

```json
{"ok": true, "command": "backup.run", "node": "web-1", "data": {"results": [
  {"snapshot": "4f2a9c1e", "bytes_added": 2097152, "bytes_total": 734003200, "files": 5120,
   "app": "shop", "volumes": ["uploads"], "dump": null, "at": "2026-12-20T09:41:07+00:00", "duration_s": 18.6}],
 "errors": [], "retention_applied": true}, "warnings": []}
```

Ist das Ziel nicht erreichbar, stoppt der Lauf mit `BACKUP_UNREACHABLE`, bevor er etwas kopiert. Scheitern einzelne Apps, ist `ok` gleich `false` mit `BACKUP_PARTIAL` (oder `BACKUP_FAILED`, wenn keine geklappt hat), und `data` führt trotzdem auf, was geklappt hat.

```bash
nodusctl web-1 backup ls shop
nodusctl web-1 backup status
```

`backup ls` listet Snapshots mit `id`, `time`, `host`, `app` und `bytes`; ohne App die aller Apps dieses Knotens. `backup status` zeigt den letzten Lauf je App. `status` und `doctor` warnen mit `BACKUP_NOT_CONFIGURED`, `BACKUP_NEVER`, `BACKUP_STALE` (letzte Sicherung älter als 26 Stunden) und `BACKUP_FAILED`. Über MCP: `backups` mit `op="run"`, `op="list"` und `op="status"`.

## Wiederherstellen

1. Such dir mit `nodusctl web-1 backup ls shop` einen Snapshot aus.
2. Mach dir klar, was passiert: Die App stoppt, ihre Volumes werden geleert und aus dem Snapshot gefüllt, eine Datenbank startet leer und der Dump wird eingespielt, dann startet die App wieder, ohne Hooks. App-Datei und `.env` bleiben, wie sie auf dem Knoten sind.
3. Stell wieder her:

   ```bash
   nodusctl web-1 backup restore shop --snapshot 4f2a9c1e --confirm shop
   ```

Ohne `--snapshot` nimmt Nodus den neuesten Snapshot. `--only uploads,dump` stellt Teile wieder her: Volume-Namen und `dump`; ohne `dump` bleibt die Datenbank unberührt. Lange Wiederherstellungen laufen mit `--async`. Über MCP: `backups` mit `op="restore"`. Der erste Aufruf zeigt eine Vorschau mit den neuesten Snapshots und ein `confirm_token`, der zweite Aufruf mit dem Token stellt wieder her.

## Garage für deine anderen Knoten

Garage ist ein S3-Speicher, der als ganz normale App auf einem deiner Knoten läuft, hier `store-1`. Die anderen Knoten sichern dorthin, jeder in einen eigenen Bucket mit eigenem Schlüssel. Garage kennt keine Objekt-Versionen; der Schutz liegt in der Trennung, denn jeder Knoten sieht nur seinen eigenen Bucket.

Was Nodus von der Garage-App braucht:

- das Image `dxflrs/garage`: Daran findet Nodus die App, und `--app` nennt sie, wenn ein Knoten mehr als eine betreibt;
- die S3-API auf einer Domain: `[http]` mit `domain = "s3.example.com"` und `port = 3900`;
- das Admin-Token als `GARAGE_ADMIN_TOKEN` in ihrer `.env` oder als `admin_token` in ihrer `garage.toml`;
- die laufende App, mit Garage selbst so eingerichtet, wie die Garage-Dokumentation es beschreibt.

Einen Knoten anbinden:

```bash
nodusctl garage-connect web-1 --garage store-1
```

1. Auf `store-1` legt Nodus den Bucket `nodectl-web-1` an und einen Schlüssel, der nur diesen Bucket lesen und schreiben darf.
2. Der Schlüssel geht per Pipe direkt in `backup target set --stdin` auf `web-1`; niemand sieht ihn.
3. `backup target test` legt das restic-Repository an.
4. Hatte `web-1` noch kein Backup-Passwort, enthält die Antwort `password_link` für dich.

Dann führ `nodusctl web-1 backup run --all` aus oder warte auf die Nacht.

- Ein Knoten sichert nie in seine eigene Garage: `garage-connect` stoppt mit `SELF_TARGET`, denn die Backups gingen mit dem Knoten verloren. Sichere `store-1` in eine Garage oder ein anderes Ziel an einem anderen Ort. `--allow-self` gibt es für eine bewusste Ausnahme.
- Erneut ausführen ist harmlos: gleicher Bucket, gleicher Schlüssel. Sichert der Knoten schon auf ein anderes Ziel, stoppt `garage-connect` mit `CONFLICT`; `--force` ersetzt das Ziel, und die alten Backups bleiben dort ungelesen liegen. `--bucket` nimmt einen vorhandenen Bucket statt `nodectl-<knoten>`.
- `nodusctl store-1 garage info` zeigt Endpunkt, Region, Zustand und Buckets, ohne Geheimnisse.
- `nodusctl store-1 garage revoke web-1 --confirm web-1` löscht den Schlüssel des Knotens. `--delete-bucket` entfernt auch den Bucket, aber Garage löscht nur leere Buckets.

Über MCP: `backup_target` mit `op="garage_connect"` und `garage_node="store-1"` sowie `op="garage_info"`.

## Wenn eine App umzieht oder geht

- Nach `nodusctl app move` merkt sich der neue Knoten, wo die App vorher lief (`backup origin`), und startet sofort eine erste Sicherung (`backup.first_backup` im Ergebnis). Hat der neue Knoten kein Ziel, warnt der Umzug mit `BACKUP_TARGET_MISSING`.
- Die älteren Snapshots bleiben am Ziel des alten Knotens. `nodusctl web-2 backup ls shop` listet sie unter `data.older`, nur die aus der Zeit vor dem Umzug.
- Einen davon stellst du über deinen Rechner wieder her; Schlüssel und Passwörter bleiben auf ihren Knoten:

  ```bash
  nodusctl web-2 backup restore shop --from-node web-1 --snapshot 4f2a9c1e --confirm shop
  ```

  Für eine App, die du von Hand neu angelegt statt umgezogen hast, gib `--host` mit dem Rechnernamen des alten Knotens an. Über MCP: `backups` mit `op="restore"` und `from_node`; das läuft als Job `brestore-…` auf dem MCP-Server, und `job_get` verfolgt ihn.
- Eine App, die einen Knoten verlassen hat, durch einen Umzug oder durch `app remove`, behält dort ihre Snapshots, solange die Aufbewahrung überhaupt Snapshots hält: das Längste aus `--keep-daily` Tagen, `--keep-weekly` Wochen und `--keep-monthly` Monaten zu 31 Tagen, standardmäßig also 186 Tage. Dann vergisst der nächtliche Lauf sie (`expired` in seinem Ergebnis). Kommt die App auf diesen Knoten zurück, bleiben sie.
- Die gestoppte Kopie, die ein Umzug zurücklässt, wird nicht mehr gesichert (`skipped` im Ergebnis).

## Weiter

- [Apps umziehen](moving-apps.md) — eine App mit ihren Daten und Backups auf einen anderen Knoten bringen.
- [Metriken und Watchdog](monitoring.md) — Backup-Warnungen in `status` und `doctor`.
