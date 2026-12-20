# Von Easypanel migrieren

Nodus übernimmt einen Server, auf dem Easypanel läuft: Die Dienste von Easypanel mit ihren Domains, Volumes, Env-Dateien und Zertifikaten werden Apps auf einem Knoten, auf demselben Server oder auf einem neuen. Diese Seite ist für den Menschen, der die Migration plant und durchführt. Sie geht die Schritte der Reihe nach durch, sagt, was du zwischen ihnen prüfst, und wie du zurückkommst.

## Bevor du anfängst

Die Migration ist eingebaut und hat sich auf mehreren Produktivservern bewährt. Trotzdem ist sie ein Schritt, den du planst, kein Befehl zum Ausprobieren:

1. **Erst sichern.** Mach beim Anbieter einen Snapshot des Servers oder sichere seine Daten auf einem anderen Weg, dem du vertraust. Der Export behält eine Kopie der Konfiguration von Easypanel, aber er ersetzt kein Backup.
2. **Ein Zeitfenster wählen.** Deine Apps sind vom Export an weg, bis der Import sie wieder gestartet hat.
3. **Den Server in deine Liste aufnehmen**, mit Root-Zugang per SSH-Schlüssel. Führe `node init` nur dort aus, wo die Schritte unten es sagen: Solange Easypanel läuft, bricht ein einfaches `init` mit `EASYPANEL_DETECTED` ab.

```bash
nodusctl node add web-1 --host 203.0.113.10 --email you@example.com
```

Jeder Schritt läuft als root mit `nodusctl node migrate <node> <step>` und antwortet mit einem JSON-Objekt. Lange Schritte nehmen `--async`; du verfolgst sie dann mit `nodusctl node job web-1 <job-id>`. Ein Agent kann die Migration über MCP vorbereiten, mit dem Prompt `plan_easypanel_migration` und der Anleitung `nodus://guide/migration`, und das Ergebnis mit `node_status` und `node_doctor` prüfen. Die Schritte selbst laufen mit `nodusctl`, von deinem Rechner aus.

## Was mitkommt

| In Easypanel | Auf dem Knoten |
|---|---|
| Dienst `<project>_<service>` | App `<project>-<service>` (aus `shop_db` wird `shop-db`, aus `shop_shop` wird `shop`), mit dem alten Namen als Alias, damit Hostnamen in Werten wie `DATABASE_URL` weiter funktionieren |
| Image eines Dienstes | `type = "image"`; Postgres, MySQL, MariaDB, MongoDB, Redis und Valkey werden `type = "database"` |
| Compose-Dienst | `type = "compose"` unter seinem alten Projektnamen, damit seine Volumes ihre Namen behalten |
| Umgebung | die `.env`-Datei der App |
| Domains und Pfade | `[http]` mit Domains, Port und Pfad |
| Volumes und eingebundene Ordner | Docker-Volumes `nc-<app>-<name>` mit den Daten; eingebundene Dateien kommen nach `/opt/nodectl/files/<app>/` |
| veröffentlichte Ports | `[[port]]`, benachbarte Ports als ein Bereich; einfache Absender-Freigaben aus `DOCKER-USER` werden `allow_from` |
| Befehl, Entrypoint, Limits, Healthcheck | dieselben Einstellungen in der App-Datei |
| Zertifikate | in Traefik importiert, damit HTTPS sofort funktioniert |
| eigene Routen zu einer URL | Apps mit `type = "proxy"` |
| Domain-Umleitungen in `custom.yaml` | `[[redirect]]` an der App der Zieldomain oder eine App mit `type = "redirect"` |
| gestoppte Dienste | importiert, aber nicht gestartet; `app start` startet sie später |

Nicht übernommen werden Docker-Secrets und -Configs, mehr als ein Replikat (eine App läuft in einem Container), die eigenen Backups und Cron-Jobs von Easypanel und sein Zugang zu GitHub. Images, die Easypanel aus Git gebaut hat, laufen als `type = "image"` weiter, aber ohne Auto-Deploy (Warnung `EASYPANEL_GIT_BUILDS`). Mit `--api-url https://panel.example.com/api --api-key-stdin` und dem API-Schlüssel von Easypanel auf stdin lesen `inventory` und `export` die Repositories, und der Export schreibt sie als auskommentierten Vorschlag in die App-Dateien. Wie du eine solche App auf `type = "dockerfile"` umstellst, zeigt [Deploy aus GitHub](deploy-from-github.md).

## Zwei Wege

| | Normaler Weg | Schnellweg |
|---|---|---|
| Daten | in den Export-Ordner gepackt, dann in die Volumes entpackt | Datenordner auf derselben Platte umbenannt; nichts wird kopiert |
| Ausfallzeit | wächst mit der Datenmenge | wächst nicht mit der Datenmenge |
| Easypanel geht | vor `init`, also bevor die Apps auf Nodus laufen | am Ende, nachdem du die Apps geprüft hast |
| Geht für | jeden Server, auch für den Wechsel auf einen neuen Knoten | denselben Server, wenn der Probelauf kein Problem findet: Datenbank-Dienste, Daten auf einer anderen Platte als Docker, große Compose-Projektordner und andere Swarm-Dienste schließen ihn aus |

`inventory` und `init --prepare` kosten keine Ausfallzeit. Und weil die Zertifikate mitkommen, funktioniert HTTPS, sobald die Apps laufen, ohne Warten auf Let's Encrypt.

## Der normale Weg

1. **Bestandsaufnahme.** `inventory` liest nur:

   ```bash
   nodusctl node migrate web-1 inventory
   ```

   ```json
   {"ok": true, "command": "migrate.inventory", "node": "web-1",
    "data": {"apps": [{"app": "shop", "easypanel_service": "shop_shop", "type": "image", "domains": ["shop.example.com"], "http_port": 3000,
                       "mounts": [{"name": "uploads", "target": "/app/uploads", "kind": "dir", "bytes": 734003200, …}],
                       "env_keys": ["DATABASE_URL", "SESSION_SECRET"], "notes": [], …}, …],
             "compose": [], "data_bytes": 1073741824, "free_bytes": 42949672960,
             "untouched": {"swarm_services": [], "containers": [], "foreign_routes": [], "custom_routes": []},
             "next": "export --out /root/easypanel-export --confirm easypanel  (stops the services)"}, "warnings": []}
   ```

   Prüfe, dass jeder Dienst, den du erwartest, in `apps` oder `compose` steht und dass jeder Dienst mit Domain seine `domains` hat. Lies die `notes` jeder App, `untouched` (was die Migration in Ruhe lässt) und jede Warnung:

   | Warnung | Bedeutung | Was zu tun ist |
   |---|---|---|
   | `FOREIGN_SWARM_SERVICES`, `FOREIGN_ON_EASYPANEL_NETWORK` | andere Swarm-Dienste oder andere Container im Netz von Easypanel | mit `--keep-swarm` deinstallieren |
   | `FOREIGN_ROUTES` | Domains, die zu Containern außerhalb von Easypanel führen; nach der Deinstallation funktionieren sie nicht mehr | diese Dienste vorher als Apps einrichten |
   | `CUSTOM_ROUTES_UNMAPPED` | eigene Traefik-Regeln, die keine einfachen Umleitungen sind | danach von Hand nachbauen |
   | `HOST_UNIT_REFERENCES_SERVICE` | ein systemd-Dienst auf dem Host nennt einen Dienst von Easypanel | nach der Migration prüfen |
   | `YAML_UNAVAILABLE` | die Traefik-Konfiguration von Easypanel ließ sich nicht lesen | auf dem Server `apt-get install python3-yaml`, dann `inventory` erneut |
   | `DISK_LOW` | der Export passt nicht auf die Platte | `--out` auf eine andere Platte legen |

2. **Export.** Die Ausfallzeit beginnt:

   ```bash
   nodusctl node migrate web-1 export --out /root/easypanel-export --confirm easypanel --async
   nodusctl node job web-1 20261220-101500-3f9a1c
   ```

   Der Export sichert die Konfiguration und die Zertifikate von Easypanel, macht Dumps der Datenbanken in PostgreSQL, MySQL und MariaDB, stoppt die Dienste und packt die Daten, die Env-Dateien und je App eine App-Datei nach `/root/easypanel-export`. Prüfe, dass kein `DUMP_FAILED` und kein `STOP_TIMEOUT` kommt, und vergleiche die Archive in seinem Ordner `data/` mit den `bytes` jedes Mounts in der Bestandsaufnahme: Sie sind komprimiert und kleiner, aber keines darf fast leer sein, wo das Volume Daten hatte. Verschwinden Daten zwischen Bestandsaufnahme und Export, bricht der Export mit `DATA_VANISHED` ab, löscht nichts und startet die Dienste wieder.

3. **Easypanel deinstallieren**, wie unten beschrieben:

   ```bash
   nodusctl node migrate web-1 uninstall --bundle /root/easypanel-export --confirm easypanel
   ```

4. **Den Knoten einrichten.** Nimm `--existing-host`, wenn auf dem Server andere Container oder Dienste außerhalb von Docker laufen; ohne das richtet `init` auch Firewall, SSH-Härtung und automatische Updates ein:

   ```bash
   nodusctl node init web-1 --existing-host
   ```

5. **Importieren:**

   ```bash
   nodusctl node migrate web-1 import --bundle /root/easypanel-export --apply
   ```

   Der Import schreibt die App-Dateien und `.env`-Dateien, entpackt die Volumes, übernimmt die Zertifikate und startet die Apps, Datenbanken zuerst. Ohne `--apply` stellt er nur wieder her, und du startest jede App mit `apply`. `--force` überschreibt auch vorhandene App-Dateien und schreibt in Volumes, die nicht leer sind.

6. **Prüfen.** In der Antwort des Imports sagt `apply` für jede App `ok`, oder `not started` für einen Dienst, der in Easypanel gestoppt war. Dann sieh dir den Knoten an, führe `env check` für jede App aus und öffne jede Domain im Browser:

   ```bash
   nodusctl web-1 status
   nodusctl web-1 doctor
   nodusctl web-1 env check shop
   ```

## Der Schnellweg

1. **Vorbereiten**, ohne Ausfallzeit. `init` richtet alles ein, startet Traefik aber nicht, weil die Ports 80 und 443 noch Easypanel gehören:

   ```bash
   nodusctl node init web-1 --existing-host --prepare
   ```

2. **Probelauf.** Er ändert nichts; `ok_to_proceed` muss `true` sein und `problems` leer:

   ```bash
   nodusctl node migrate web-1 export --out /root/easypanel-export --confirm easypanel --move-data --dry-run
   ```

3. **Umstellen.** Die Ausfallzeit beginnt. Der Export pausiert das Panel und Traefik von Easypanel, stoppt die Apps, verschiebt ihre Datenordner in den Export-Ordner und übernimmt die Zertifikate. `init` startet dann Traefik für Nodus, und der Import verschiebt die Ordner in die Volumes und startet die Apps:

   ```bash
   nodusctl node migrate web-1 export --out /root/easypanel-export --confirm easypanel --move-data
   nodusctl node init web-1 --existing-host --during-migration
   nodusctl node migrate web-1 import --bundle /root/easypanel-export --apply
   ```

   Compose-Projekte bleiben, wo sie sind: Derselbe Projektname behält dieselben Volumes, und nur der Projektordner wird kopiert.

4. **Prüfen** wie auf dem normalen Weg, dann Easypanel deinstallieren.

## Auf einen neuen Knoten

Exportiere auf dem Easypanel-Server mit `--save-images`; das sichert auch die Images, die Easypanel selbst gebaut hat. Kopiere den Export-Ordner als root auf den neuen Knoten und halte ihn privat: Er enthält die Env-Werte im Klartext. Dann richte den neuen Knoten ein und importiere dort:

```bash
nodusctl node migrate web-1 export --out /root/easypanel-export --confirm easypanel --save-images
nodusctl node add web-2 --host 198.51.100.20 --email you@example.com
nodusctl node init web-2
nodusctl node migrate web-2 import --bundle /root/easypanel-export --apply
```

Danach lässt du die Domains auf den neuen Knoten zeigen ([DNS](dns.md)). Auf dem alten Server startet `resume` Easypanel wieder, und `uninstall` entfernt es, sobald du es nicht mehr brauchst. Für eine Probe kopiert `export --no-stop`, während die Dienste weiterlaufen; dann sind nur die Datenbank-Dumps konsistent (Warnung `HOT_COPY`), und der echte Export braucht ein anderes `--out` oder `--force`.

## Abbrechen oder zurück

| Wo du stehst | Rückweg |
|---|---|
| nach `inventory` | nichts rückgängig zu machen; es liest nur |
| auf dem normalen Weg, nach `export` | `resume` startet die Dienste von Easypanel wieder; der Export bleibt |
| auf dem Schnellweg, nach `export`, `init` oder `import` | `resume` entfernt die importierten Apps, stoppt Traefik von Nodus, verschiebt die Daten zurück und startet Easypanel |
| nach `uninstall` | kein Befehl: Der Export-Ordner enthält weiter alles für einen neuen `import`; um zu Easypanel zurückzukehren, installiere es neu und entpacke `easypanel-etc.tar.gz` aus dem Export-Ordner nach `/` |

```bash
nodusctl node migrate web-1 resume --bundle /root/easypanel-export
```

Die Migration löscht unterwegs keine Daten: Der Export behält die Konfiguration von Easypanel in `easypanel-etc.tar.gz`, und `uninstall` räumt nie Docker-Volumes oder -Images ab und schiebt `/etc/easypanel` beiseite, statt es zu entfernen.

## Easypanel deinstallieren

```bash
nodusctl node migrate web-1 uninstall --bundle /root/easypanel-export --confirm easypanel
```

`uninstall` prüft den Export zuerst gegen seine Prüfsummen und lehnt ab, wenn er unvollständig ist, und auf dem Schnellweg, solange noch Daten im Export-Ordner warten. Dann entfernt es die Dienste von Easypanel, verlässt den Docker-Swarm und verschiebt `/etc/easypanel` nach `/root/easypanel-etc.removed-<time>`. Am Ende prüft es, dass die Container, die vorher liefen, noch laufen (`FOREIGN_CONTAINER_GONE`), und, wenn Traefik von Nodus noch nicht läuft, dass die Ports 80 und 443 frei sind (`PORTS_BUSY`). Domains unter `easypanel.host` gehören Easypanel und funktionieren danach womöglich nicht mehr.

| Flag | Wirkung |
|---|---|
| `--keep-swarm` | entfernt nur Easypanel und behält den Swarm; nötig nach `FOREIGN_SWARM_SERVICES` oder `FOREIGN_ON_EASYPANEL_NETWORK` |
| `--keep-etc` | lässt `/etc/easypanel`, wo es ist |

Wenn alles läuft, räum auf:

- Lösche den Export-Ordner: Er enthält die `.env`-Werte im Klartext.
- Lösche `/root/easypanel-etc.removed-<time>`, sobald du es nicht mehr brauchst.
- Entferne bei GitHub die Webhooks von Easypanel und seine GitHub-App oder sein Token.
- Gib dem Knoten ein Backup-Ziel; bis dahin warnt `status` mit `BACKUP_NOT_CONFIGURED`.

## Weiter

- [Einen Knoten einrichten](prepare-a-node.md) — was `node init` einrichtet, und seine Optionen.
- [Deploy aus GitHub](deploy-from-github.md) — Auto-Deploy für die Apps, die Easypanel aus Git gebaut hat.
- [Backups und Garage](backups.md) — ein Backup-Ziel für den Knoten.
