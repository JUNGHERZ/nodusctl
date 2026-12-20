# Apps umziehen

`nodusctl app move` bringt eine App auf einen anderen Knoten, mit ihren Daten, ihren Zertifikaten, ihrem Webhook, ihren Backups und ihren DNS-Einträgen. Diese Seite zeigt, was du vorher prüfst, was Schritt für Schritt passiert, wie du zurück umziehst und was zu tun ist, wenn ein Umzug scheitert.

## Vor dem Umzug

- **Beide Knoten stehen in deiner Knotenliste** (`nodusctl node ls`) und sind mit Nodus eingerichtet.
- **Der Zielknoten hat Platz.** Das prüft Nodus nicht für dich. Vergleich die Größe der App mit freier Platte und freiem Arbeitsspeicher des Zielknotens:

  ```bash
  nodusctl web-1 metrics shop --volumes
  nodusctl web-2 metrics
  ```

- **Ein DNS-Knoten ist gesetzt**, wenn die App Domains hat und Nodus ihre Einträge umstellen soll: `nodusctl dns-node web-1` (siehe [DNS](dns.md)). Ohne ihn stellst du die Einträge selbst um; das Ergebnis sagt dir, welche Domain wohin zeigen soll.
- **Der Zielknoten hat ein Backup-Ziel.** Sonst wird die App dort nicht gesichert, und der Umzug warnt mit `BACKUP_TARGET_MISSING`.

## Eine App umziehen

```bash
nodusctl app move shop --from web-1 --to web-2
```

| Flag | Standard | Was es tut |
|---|---|---|
| `--force` | aus | überschreibt eine gleichnamige App, die auf dem Zielknoten läuft |
| `--keep-source-running` | aus | lässt die App auf dem alten Knoten laufen, für Tests: keine Weiterleitung, keine DNS-Umstellung und ab dann zwei Kopien mit zwei Ständen |
| `--no-presync` | aus | lässt das Vorauskopieren aus: erst stoppen, dann alles streamen |
| `--no-dns` | aus | lässt die DNS-Einträge in Ruhe, auch mit DNS-Knoten |
| `--handoff N` | 30 | Minuten, die der alte Knoten die Domains an den neuen weiterleitet; `0` schaltet die Weiterleitung aus |
| `--dns-wait N` | 300 | nur mit `--handoff 0`: so viele Sekunden wartet der Umzug vor dem Stopp höchstens auf die alte TTL |

## Was passiert

1. **Vorauskopieren.** Während die App weiterläuft, gehen ihre Docker-Volumes per rsync zum Zielknoten. Die Daten fließen über deinen Rechner: Die Knoten brauchen keinen Zugang zueinander, und nichts läuft durch das Modell.
2. **Zielknoten vorbereiten.** App-Datei, `.env`, Dateien, Schlüssel, Zertifikate und Webhook-Geheimnis gehen zum Zielknoten, und das Image wird beim deployten Commit gebaut oder gezogen. Noch startet nichts.
3. **Kurzer Stopp.** Die App stoppt auf dem alten Knoten, und eine zweite rsync-Runde kopiert nur, was sich seit Schritt 1 geändert hat.
4. **Start auf dem Zielknoten.** Ist die Konfiguration unverändert und hat die App keine Host-Ordner, startet die vorbereitete App sofort (`fast_start`). Sonst bringt ein letzter Stream den Rest, etwa Host-Ordner oder einen Datenbank-Dump, und startet sie.
5. **Weiterleitung.** Das Traefik des alten Knotens reicht Anfragen für die Domains der App per HTTPS an den neuen Knoten weiter, mit unverändertem Hostnamen und geprüftem Zertifikat. Geräte, die noch die alte Adresse im Cache haben, merken nichts. Die Weiterleitung läuft 30 Minuten, mindestens so lange wie die alte TTL plus 5 Minuten, und 24 Stunden, wenn kein DNS-Knoten gesetzt ist oder du `--no-dns` angibst. Sie endet von selbst, oder sofort, wenn die App auf dem alten Knoten wieder startet; `nodusctl web-1 app handoff shop --off` beendet sie von Hand.
6. **DNS-Umstellung.** Mit DNS-Knoten bekommen A- und AAAA-Einträge, die auf den alten Knoten zeigen, die Adressen des neuen, bei LuaDNS oder OVH. Einträge, die woandershin zeigen, und CNAMEs bleiben, wie sie sind.
7. **Webhook und Backups ziehen mit.** Ein Webhook auf der eigenen Domain der App folgt der DNS-Umstellung. Ein Webhook auf der Adresse des Knotens wird bei GitHub umgestellt, wenn `gh` auf deinem Rechner angemeldet ist; sonst steht der Befehl im Ergebnis unter `auto_deploy.fix`, und bis dahin deployt das Nachschauen. Der neue Knoten merkt sich, wo die älteren Backups liegen, und startet eine erste Sicherung.

Der Ausfall reicht vom Stopp in Schritt 3 bis zum Start in Schritt 4. Wie lange er dauert, hängt davon ab, wie viel sich seit der ersten Runde geändert hat und wie schnell die App startet, nicht davon, wie viele Daten sie hat: Gemessene Umzüge kamen auf etwa ein Dutzend Sekunden Ausfall. Eine Datenbank-App (`type = "database"`) wird nicht vorauskopiert. Sie zieht als konsistenter Dump um, ihr Stopp dauert also so lange wie Dump und Einspielen. `--keep-source-running`, `--no-presync` und `--force` auf eine laufende App lassen das Vorauskopieren ebenfalls aus. Ein Volume oder Host-Ordner mit `backup = false` zieht nicht mit: Auf dem Zielknoten beginnt er leer.

## Die Antwort

Gekürzt:

```json
{"ok": true, "command": "app.move", "data": {
  "app": "shop", "from": "web-1", "to": "web-2", "seconds": 96, "downtime_seconds": 11.4, "fast_start": true,
  "presync": {"volumes": ["uploads"], "prepare_seconds": 74},
  "handoff": {"until": "2026-12-20T11:17:31.204816+00:00", "domains": ["shop.example.com"]},
  "dns_switch": {"ok": true, "via": "web-1", "results": [
    {"domain": "shop.example.com", "provider": "luadns", "zone": "example.com", "steps": ["A 203.0.113.10 → 198.51.100.20"]}]},
  "backup": {"older_backups_on": ["web-1"],
             "first_backup": {"job": "20261220-101231-9f8e7d", "check": "nodusctl web-2 job wait 20261220-101231-9f8e7d"}},
  "source_state": "stopped (not deleted)",
  "rollback": "nodusctl web-2 app remove shop --confirm shop && nodusctl web-1 apply shop"},
 "warnings": []}
```

`downtime_seconds` läuft vom Stopp, bis der Start auf dem Zielknoten abgeschlossen ist. `dns` nennt die Domains, die du selbst umstellen musst, mit der Adresse. `next` sagt, was du prüfen solltest.

## Nach dem Umzug

1. Prüf die App: `nodusctl web-2 status`, dann öffne ihre Domain.
2. Behalte die gestoppte Kopie auf dem alten Knoten eine Weile: Sie ist der schnellste Weg zurück. Entferne sie, wenn du sicher bist: `nodusctl web-1 app remove shop --confirm shop`.
3. Deployt die App über eine GitHub Action (`nodusctl github-key`), richte das für den neuen Knoten neu ein.

## Zurück umziehen

```bash
nodusctl app move shop --from web-2 --to web-1
```

Das geht ohne `--force`, solange `web-1` noch die gestoppte Kopie hat. Die Kopie ist die Basis: rsync schickt nur die Änderungen, und das Image ist meist schon da. Ein gescheiterter Umzug entfernt diese Kopie nie.

## Wenn ein Umzug scheitert

- Die Antwort ist `MOVE_FAILED` mit einem Hinweis. War die App schon gestoppt, startet der alte Knoten sie wieder, und eine gesenkte TTL wird zurückgesetzt.
- Auf dem Zielknoten entfernt der Umzug nur, was er selbst angelegt hat: eine App im Zustand `move in progress` und die vorauskopierten Volumes. Eine laufende App und eine gestoppte Kopie aus einem früheren Umzug bleiben unberührt. Der Hinweis sagt, was aufgeräumt wurde.
- Sagt der Hinweis, dass der Zielknoten nicht aufgeräumt wurde, räum selbst auf. Der Befehl bricht mit `CONFLICT` ab, wenn die App auf diesem Knoten in Betrieb ist:

  ```bash
  nodusctl web-2 app sync-abort shop
  ```

- Dann versuch es noch einmal. War das Vorauskopieren das Problem, nimmt `--no-presync` den einfachen Weg.

## Über MCP

`app_move` mit `app`, `from_node` und `to_node`, bei Bedarf dazu `force`, `keep_source_running`, `dns_wait_max_seconds` und `handoff_minutes`. Der erste Aufruf liefert eine Vorschau: die Volumes, was mit der alten Kopie passiert, welche Domain wohin zeigen soll, ob DNS von selbst umgestellt wird, und die Weiterleitung. Dein Agent zeigt sie dir und ruft erst nach deinem OK noch einmal mit dem `confirm_token` auf. Der Umzug läuft als Job `move-…` auf dem MCP-Server; `job_get` zeigt seine `phase`, und ein Fehlschlag nennt seine `failed_phase`. Über MCP wartet der Umzug außerdem bis zu 2 Minuten, bis die App auf dem Zielknoten unter ihrer Domain antwortet (`ready`), bevor er die Weiterleitung einrichtet, und `downtime_seconds` läuft bis dahin.

## Last verteilen

Nodus verteilt keine Last von selbst. Dein Agent liest die Metriken jedes Knotens, schlägt vor, wo eine App Platz hätte, und zieht sie nach deinem OK um. Siehe [Metriken und Watchdog](monitoring.md).

## Weiter

- [DNS](dns.md) — den DNS-Knoten einrichten, der die Einträge umstellt.
- [Backups und Garage](backups.md) — was mit den Backups einer umgezogenen App passiert.
