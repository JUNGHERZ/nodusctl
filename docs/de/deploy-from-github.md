# Deploy aus GitHub

Eine App vom Typ `dockerfile` oder `compose` holt ihren Code aus einem GitHub-Repository. Diese Seite zeigt, was ein Deploy tut, wie du ihn verfolgst und zurückrollst, und die Wege, bei jedem Push zu deployen: einen Webhook mit `github connect`, die Nodus Action nach deinen Tests, einen von Hand eingerichteten Webhook oder eine Action über SSH.

## Öffentliche und private Repositories

Ein öffentliches Repository braucht nur seine Adresse: `repo = "https://github.com/acme/shop.git"`.

Ein privates nutzt die SSH-Adresse, `repo = "git@github.com:acme/shop.git"`, und der Knoten liest es mit einem eigenen Schlüssel:

1. Erzeuge den Leseschlüssel des Knotens und gib seine öffentliche Hälfte aus:
   ```bash
   nodusctl web-1 repokey shop
   ```
2. Trag sie bei GitHub unter **Settings → Deploy keys** des Repositorys ein. Lass **Allow write access** aus.
3. Deploye:
   ```bash
   nodusctl web-1 deploy shop
   ```

Ohne den Schlüssel stoppt ein Deploy mit `GIT_FAILED` und verweist auf `repokey`. `github connect` trägt den Schlüssel für dich ein. Über MCP erzeugt `github_deploy` ihn und sagt, wohin er gehört.

## Was ein Deploy tut

`deploy` nimmt den neuesten Commit des Branches aus `[source] branch`; `--ref` nimmt stattdessen einen Commit, Branch oder Tag. Bei einer `dockerfile`-App:

1. Er holt den Commit nach `/opt/nodectl/src/shop`.
2. Er liest die App-Datei aus dem Repository. Teile, die eine Freigabe brauchen, stoppen den Deploy mit `APPROVAL_REQUIRED`, siehe [Die App-Datei](app-file.md#die-app-datei-im-repository).
3. Er baut das Image `nodectl/shop:<die ersten 12 Zeichen des Commits>`, mit den Labels `nodectl.app` und `nodectl.ref` und dem Build-Argument `GIT_SHA`. Ein Image, das es schon gibt, wird wiederverwendet.
4. Er erzeugt die fehlenden Werte aus `[env] generate`.
5. Er führt `[hooks] pre_deploy` aus. Schlägt das fehl, stoppt der Deploy mit `HOOK_FAILED`, und die alte Version läuft weiter.
6. Er startet den neuen Container. Schlägt das fehl: `APPLY_FAILED`, und `logs` zeigt, warum.
7. Er führt `[hooks] post_deploy` aus. Ein Fehler hier ist eine Warnung: Die neue Version läuft.
8. Er entfernt alte Images über `[deploy] keep_images` hinaus.
9. Er wartet, bis der neue Container stabil läuft. Tut er das nicht, startet die Version davor wieder: siehe [Health-Check und Rollback](#health-check-und-rollback).

Eine `compose`-App baut Compose selbst, mit `docker compose up --build`. Hooks laufen nur, wenn sich die Version ändert, also bei einem neuen Commit oder Image oder beim ersten Start; `--skip-hooks` lässt sie aus.

```json
{"ok": true, "command": "deploy", "node": "web-1",
 "data": {"app": "shop", "ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90", "image": "nodectl/shop:3f2a9c1e7b4d",
          "domains": ["shop.example.com"], "urls": ["https://shop.example.com"], "pruned_images": []},
 "warnings": []}
```

## Einen Deploy verfolgen

Ein Build kann Minuten dauern. Mit `--async` startet `deploy` einen Job und antwortet sofort:

```bash
nodusctl web-1 deploy shop --async
nodusctl web-1 job wait 20261220-101500-a1b2c3
```

`job wait` wartet auf den Job, bis zu 170 Sekunden je Aufruf (`--timeout`, Standard 150), und antwortet mit dem Zustand: `running`, `done`, `failed` oder `lost`, wenn der Job ohne Ergebnis verschwunden ist, etwa bei einem Neustart. `job status` antwortet sofort; `job ls` listet die letzten Jobs. Deploys über einen Webhook laufen ebenfalls als Jobs.

Über MCP wartet `app_run` mit `action="deploy"` bis zu `wait_seconds` (Standard 120). Läuft der Job dann noch, verfolgt ihn `job_get`.

## Zurückrollen

```bash
nodusctl web-1 rollback shop                 # das Image vor dem aktuellen
nodusctl web-1 rollback shop --to 3f2a9c1e   # das Image eines früheren Commits
```

`rollback` startet ein früheres Image wieder, ohne Build und ohne Hooks. Das geht bei Apps vom Typ `dockerfile` und `image`. `app show` nennt die letzten 20 Versionen unter `state.history`; der Knoten behält die Images der letzten `keep_images` davon. Ist ein Image weg, baut `deploy shop --ref <commit>` es neu. Das Image bleibt bis zum nächsten `deploy` festgehalten. Über MCP: `app_run` mit `action="rollback"` und `ref` für einen früheren Commit.

## Health-Check und Rollback

Nach einem Deploy einer `dockerfile`- oder `image`-App wartet der Knoten, bis der neue Container stabil läuft: bis sein Health-Check `healthy` meldet oder, bei einem Image ohne `HEALTHCHECK`, bis er 10 Sekunden ohne Neustart gelaufen ist. Er wartet höchstens `[deploy] health_timeout` Sekunden, als Standard 120.

Beendet sich der Container, startet er zweimal neu oder meldet er `unhealthy`, startet der Knoten die Version davor wieder, ohne Build und ohne Hooks. Der Deploy schlägt dann mit `ROLLED_BACK` fehl, und `data` nennt beide Versionen:

```json
{"ok": false, "command": "deploy", "node": "web-1",
 "error": {"code": "ROLLED_BACK",
           "message": "The new version 3f2a9c1e7b4d did not come up: nc-shop does not start (status exited, 0 restarts). The version before, 9b8a7c6d5e4f, runs again.",
           "hint": "nodectl logs shop shows why; the next deploy replaces the version before"},
 "data": {"rolled_back_to": {"ref": "9b8a7c6d5e4f…", "image": "nodectl/shop:9b8a7c6d5e4f"},
          "failed_version": {"ref": "3f2a9c1e7b4d…", "image": "nodectl/shop:3f2a9c1e7b4d"}}}
```

Gibt es keine Version, zu der er zurückkann, schlägt der Deploy mit `NOT_RUNNING` fehl, und nichts wird zurückgerollt: beim ersten Deploy, bei einer `image`-App, deren Tag gleich bleibt, etwa `:latest`, und bei einer `dockerfile`-App, deren Image über `keep_images` hinaus entfernt ist. `[deploy] rollback = false` schaltet den Rollback ab; `rollback shop` geht dann von Hand zurück.

Meldet der Health-Check nach Ablauf der Zeit noch `starting`, gilt der Deploy als erledigt, mit der Warnung `HEALTH_PENDING`. `health_timeout = 0` schaltet die Prüfung ab. Apps vom Typ `compose` und `database` werden nicht geprüft.

Der Rollback macht nicht rückgängig, was `pre_deploy` geändert hat, etwa eine Datenbank-Migration. Kann die Version davor nicht mit der migrierten Datenbank laufen, setze `rollback = false` und behebe den Fehler mit einem neuen Deploy.

## Bei jedem Push deployen mit `github connect`

Ist die GitHub CLI `gh` auf deinem Rechner installiert und angemeldet, richtet ein Befehl das Auto-Deploy ein:

```bash
nodusctl github connect web-1 shop
```

1. Er trägt den Leseschlüssel des Knotens bei GitHub als Deploy-Key ohne Schreibrecht ein. Dafür braucht es Admin-Rechte am Repository.
2. Er schaltet das Auto-Deploy auf dem Knoten ein.
3. Er legt den Webhook bei GitHub für Push-Ereignisse an oder aktualisiert ihn, mit einem Secret, das vom Knoten zu GitHub geht, ohne angezeigt zu werden, und wartet auf den Ping von GitHub.

Das Repository kommt aus `[source] repo` oder aus `--repo acme/shop`. Ohne `gh` stoppt der Befehl mit `GH_MISSING`, ist `gh` nicht angemeldet, mit `GH_LOGIN`.

Der Webhook liegt auf der eigenen Domain der App: `https://shop.example.com/.well-known/nodectl-hook/shop`. Eine App ohne Domain nutzt die Link-Domain des Knotens: `https://<Link-Domain>/hook/shop`. Der Empfänger braucht in jedem Fall eine Link-Domain. `node init` setzt sie, wenn der Name des Knotens auf ihn zeigt; sonst setzt du sie mit `config set link_domain`.

Als Netz schaut der Knoten außerdem alle 15 Minuten nach dem Branch und deployt einen Commit, den kein Webhook gebracht hat. `--poll 5` ändert die Minuten, `--poll 0` schaltet das Nachschauen ab. Mit `--poll-only` gibt es keinen Webhook, und der Knoten schaut alle 2 Minuten nach.

## Nach deinen Tests deployen mit der Nodus Action

Ein Webhook deployt jeden Push sofort, auch einen, dessen Tests fehlschlagen. Die Nodus Action deployt stattdessen aus deinem Workflow, nach den Jobs, auf die sie wartet, und zeigt das Ergebnis im Lauf. Ein Befehl richtet sie ein:

```bash
nodusctl github connect web-1 shop --action
```

1. Er trägt den Leseschlüssel des Knotens bei GitHub ein, wie oben.
2. Er schaltet das Auto-Deploy auf dem Knoten ohne das Nachschauen ein, damit nur Commits live gehen, die den Workflow bestanden haben. `--poll 15` behält das Nachschauen.
3. Er speichert die Deploy-URL als Variable `NODUS_DEPLOY_URL` und das Token als Secret `NODUS_DEPLOY_TOKEN` im Repository. Das Token geht vom Knoten zu GitHub, ohne angezeigt zu werden.
4. Er schaltet einen Webhook bei GitHub ab, der auf dieselbe URL zeigt, damit kein Push vor den Tests deployt.

Kopiere dann die Vorlage `github/nodus-deploy.yml` nach `.github/workflows/deploy.yml` im Repository; `workflow_template` in der Antwort nennt ihren Pfad. Trag deine Tests in ihren Job `test` ein und pushe. Der Deploy-Job:

```yaml
  deploy:
    needs: test
    runs-on: ubuntu-latest
    environment:
      name: production
      url: ${{ steps.deploy.outputs.url }}
    steps:
      - id: deploy
        uses: JUNGHERZ/nodusctl/deploy@v1.0.0
        with:
          url: ${{ vars.NODUS_DEPLOY_URL }}
          token: ${{ secrets.NODUS_DEPLOY_TOKEN }}
```

Die Action schickt den Commit des Laufs an den Knoten und wartet auf den Deploy und seinen Health-Check. Ihr Log zeigt jeden Schritt: in der Warteschlange, wartet auf einen laufenden Deploy, deployt, fertig. Schlägt der Deploy fehl, schlägt der Schritt fehl, mit dem Fehlercode und seinem Hinweis; nach einem Rollback nennt er die Version, die wieder läuft. Die Zusammenfassung des Laufs zeigt Commit, Image und URL, und mit `environment` führt GitHub den Deploy mit seiner URL unter den Environments des Repositorys.

Ein neuerer Push ersetzt einen Deploy, der noch nicht begonnen hat. Dieser Lauf endet dann als `superseded`, ohne Fehler, und der neuere Lauf meldet den Deploy.

| Eingabe | Standard | Bedeutung |
|---|---|---|
| `url` | — | die Deploy-URL, `vars.NODUS_DEPLOY_URL` |
| `token` | — | das Token, `secrets.NODUS_DEPLOY_TOKEN` |
| `ref` | der Commit des Laufs | der Commit, Branch oder Tag, der deployt wird |
| `wait` | `true` | `false`: Der Schritt endet, sobald der Knoten den Deploy angenommen hat |
| `timeout` | `900` | Sekunden, die sie auf das Ergebnis wartet |
| `interval` | `5` | Sekunden zwischen zwei Fragen nach dem Stand |

Ausgaben: `state`, `request`, `job`, `ref`, `image`, `url` und `urls`, eine JSON-Liste. Die Action braucht nichts auf dem Runner; sie läuft mit dem Node.js, das GitHub mitbringt. Der Knoten muss HTTPS-Anfragen von GitHub annehmen.

## Ohne die GitHub CLI

1. Bei einem privaten Repository trägst du den Schlüssel aus `repokey` bei GitHub ein, wie oben.
2. Schalte das Auto-Deploy ein:
   ```bash
   nodusctl web-1 hook enable shop
   ```
3. Erzeuge einen Einmal-Link für den Menschen, der den Webhook einrichtet:
   ```bash
   nodusctl web-1 hook link shop
   ```
   Der Link zeigt die Payload-URL, den Content-Type `application/json`, das Secret und das Ereignis. Eingetragen werden sie bei GitHub unter **Settings → Webhooks**.

Für die Nodus Action schaltest du das Auto-Deploy mit `hook enable shop --poll 0` ein und trägst URL und Secret aus dem Link im Repository als Variable `NODUS_DEPLOY_URL` und als Secret `NODUS_DEPLOY_TOKEN` ein, statt eines Webhooks.

Über MCP: `github_deploy`, dann `app_webhook` mit `op="enable"` und `op="link"`.

| Befehl | Was er tut |
|---|---|
| `hook show shop` | URL, Branch, Nachschauen, letzte Zustellungen und der Fingerabdruck des Secrets |
| `hook disable shop` | zurück zu Deploys von Hand; den Webhook bei GitHub löschst du selbst |
| `hook rotate shop --confirm shop` | ein neues Secret; Pushes schlagen fehl, bis es mit `hook link` oder `github connect` bei GitHub eingetragen ist, das Nachschauen läuft weiter |

## Wie sich das Auto-Deploy verhält

- **Nur signiert.** GitHub signiert jede Zustellung mit dem Secret. Eine Anfrage ohne gültige Signatur und ohne das Secret als Bearer-Token bekommt `401`.
- **Ein Branch.** Pushes auf andere Branches werden ignoriert.
- **Der neueste Push gewinnt.** Läuft gerade ein Deploy, wartet der nächste und startet innerhalb weniger Minuten.
- **Gestoppt bleibt gestoppt.** Ein Push startet keine App, die absichtlich gestoppt wurde.
- **Keine Schleifen.** Einen Commit, dessen Deploy fehlschlug, versucht das Nachschauen nicht noch einmal; den nächsten Commit schon.
- **Nachschauen ab dem ersten Deploy.** Das Nachschauen beobachtet nur Apps, die schon einmal gelaufen sind.
- **Andere CI.** Jedes System kann einen Deploy starten und verfolgen, wie der nächste Abschnitt zeigt.

## Aus einer anderen CI

Jede CI kann tun, was die Nodus Action tut. Ein POST an die Deploy-URL mit `Authorization: Bearer <secret>` startet einen Deploy, vom Commit im optionalen JSON-Body `{"ref": "<sha>"}` oder vom neuesten Commit des Branches. Die Antwort, `202`, nennt einen `request`, und `GET <URL>/requests/<request>` mit demselben Token antwortet mit seinem Stand:

```bash
curl -sS -X POST -H "Authorization: Bearer $NODUS_DEPLOY_TOKEN" -H "Content-Type: application/json" \
  -d '{"ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90"}' "$NODUS_DEPLOY_URL"
curl -sS -H "Authorization: Bearer $NODUS_DEPLOY_TOKEN" "$NODUS_DEPLOY_URL/requests/5f0c2a9e1b7d4c36"
```

```json
{"ok": true, "accepted": true, "app": "shop", "ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90", "request": "5f0c2a9e1b7d4c36", "note": "…"}
```

```json
{"ok": true, "app": "shop", "request": "5f0c2a9e1b7d4c36", "state": "done", "ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90",
 "job": "20261220-101500-a1b2c3",
 "result": {"ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90", "image": "nodectl/shop:3f2a9c1e7b4d", "urls": ["https://shop.example.com"]},
 "warnings": []}
```

| `state` | Bedeutung |
|---|---|
| `queued` | der Knoten hat den Auftrag angenommen |
| `waiting` | ein anderer Deploy der App läuft; dieser startet danach |
| `running` | der Deploy läuft als `job` |
| `done` | fertig; `result` enthält Commit, Image und URLs |
| `failed` | `error` enthält Code, Meldung und Hinweis; nach einem Rollback nennt `rolled_back_to` die Version, die läuft |
| `superseded` | ein neuerer Auftrag hat diesen ersetzt, bevor er begann; `superseded_by` nennt ihn |
| `skipped` | der Knoten hat ihn nicht gestartet; `reason` sagt, warum, etwa bei einer gestoppten App |

Ein unbekannter Auftrag antwortet mit `404`, ein falsches Token mit `401`. Der Knoten behält die Stände 7 Tage.

## Mit einer Action über SSH

Soll der Knoten gar keine Anfragen von GitHub annehmen, deployt stattdessen eine Action über SSH:

1. Erzeuge einen Deploy-Schlüssel für die Action:
   ```bash
   nodusctl github-key web-1 shop --repo acme/shop
   ```
   Das erzeugt ein Schlüsselpaar auf deinem Rechner, legt die öffentliche Hälfte auf den Knoten und speichert mit `gh` die Secrets `NODECTL_SSH_KEY`, `NODECTL_HOST` und `NODECTL_KNOWN_HOSTS` im Repository. Ohne `gh` sagt `secrets_needed`, was du eintragen musst.
2. Kopiere die Vorlage `github/deploy.yml` nach `.github/workflows/deploy.yml` im Repository. `workflow_template` in der Antwort nennt ihren Pfad. Sie deployt Pushes auf `main`; für einen anderen Branch änderst du `branches`.
3. Pushe. Die Action schickt nur den Commit, und der Knoten führt `deploy shop --ref <commit>` aus.

Auf dem Knoten hat der Schlüssel einen erzwungenen Befehl: keine Shell, keine Weiterleitung, nichts außer diesem Deploy. `deploykey ls` listet solche Schlüssel, `deploykey rm shop --confirm shop` entfernt einen.

## Hooks und Startskripte

`pre_deploy` passt für Datenbank-Migrationen: Es läuft in einem kurzlebigen Container aus dem neuen Image, mit `.env`, Volumes und Netz der App, während die alte Version noch läuft. `post_deploy` läuft im neuen Container.

```toml
[hooks]
pre_deploy = ["npm run migrate"]
post_deploy = "npm run cache:warm"
timeout = 600
```

Ein Startskript, das nicht im Image steckt, kommt als Datei auf den Knoten und nur lesend in den Container:

```bash
nodusctl web-1 file put shop start.sh --mount /app/start.sh --mode 755 < start.sh
```

```toml
entrypoint = ["/app/start.sh"]
```

Mit `entrypoint` allein bleibt das Command des Images, ein Skript, das mit `exec "$@"` endet, läuft also direkt davor. Dateien sind für Konfiguration und Skripte da; Geheimnisse gehören in die `.env`. Über MCP: `app_files` mit `op="put"`.

## Weiter

- [Env und Geheimnisse](env-and-secrets.md) — die Werte, die die App braucht.
- [Domains, SSL, Umleitungen](domains-ssl-redirects.md) — wo die App erreichbar ist.
- [Die App-Datei](app-file.md) — jeder Schlüssel von `[deploy]` und `[hooks]`.
