# Env und Geheimnisse

Jede App hat auf ihrem Knoten eine `.env`-Datei, in `/opt/nodectl/env/<app>.env`, lesbar nur für `nodectl`. Diese Seite zeigt, wie Werte dorthin kommen, ohne durch einen Chat zu gehen: Einmal-Links für Menschen, erzeugte und kopierte Werte für Agenten und die Befehle, mit denen du Werte prüfst, importierst und entfernst.

## Warum Werte aus dem Chat bleiben

Was ein Chat sieht, kann in Logs, Verläufen und bei einem Modellanbieter landen. Deshalb bleiben Werte auf dem Knoten. Menschen geben sie über einen Einmal-Link ein, und Agenten arbeiten mit Schlüsseln und **Fingerabdrücken**: `sha256:` und die ersten 12 Hex-Zeichen des SHA-256 des Werts. Gleiche Werte haben gleiche Fingerabdrücke, du kannst also zwei Apps oder zwei Knoten vergleichen, ohne einen der Werte zu sehen. Gewöhnliche Antworten enthalten nie ein Geheimnis, und die Ausgabe von `app exec` zeigt `[env:KEY]`, wo ein Wert aus der `.env` stünde.

## Sehen, was eine App hat und braucht

```bash
nodusctl web-1 env ls shop
nodusctl web-1 env check shop
```

`env ls` listet jeden Schlüssel mit Länge, Fingerabdruck und Zeitpunkt der Änderung. Einfache Einstellungen wie URLs und Schalter zeigen auch ihren Wert:

```json
{"ok": true, "command": "env.ls", "node": "web-1",
 "data": {"app": "shop", "keys": [
   {"key": "APP_URL", "length": 24, "fingerprint": "sha256:b4981fa59296", "changed": "2026-12-20T09:24:34+00:00", "value": "https://shop.example.com"},
   {"key": "JWT_SECRET", "length": 43, "fingerprint": "sha256:09101005b8d8", "changed": "2026-12-20T09:41:51+00:00"}],
  "note": "value only for non-secret entries (URLs, switches, numbers); …"},
 "warnings": []}
```

`env check` vergleicht die `.env` mit dem, was die App braucht: `[env] required` und `ask` aus der App-Datei, die Schlüssel aus `.env.example` im Repository und das Passwort einer Datenbank-Engine. Vor dem ersten Deploy holt es das Repository, um `.env.example` zu lesen.

```json
{"ok": true, "command": "env.check", "node": "web-1",
 "data": {"app": "shop", "complete": false, "missing": ["DATABASE_URL", "STRIPE_KEY"], "empty": [], "extra": [],
          "generated_on_apply": ["SESSION_SECRET"], "ask_human": ["STRIPE_KEY"], "next": ["env link shop STRIPE_KEY"],
          "required_from": {"app_file": ["DATABASE_URL"], "engine": [], "env_example": null}},
 "warnings": []}
```

`generated_on_apply` nennt Schlüssel aus `[env] generate`, die beim nächsten `apply` oder `deploy` einen Wert bekommen. `ask_human` nennt Schlüssel, die ein Mensch eingibt, mit dem passenden `env link` unter `next`. Solange Schlüssel fehlen, warnt `plan` mit `ENV_INCOMPLETE`. Über MCP: `app_env` mit `op="keys"` und `op="check"`.

## Einmal-Links

Ein Einmal-Link öffnet für ein paar Minuten ein kleines Formular auf dem Knoten, über HTTPS. Er geht an einen Menschen, nie in einen Chat. Was dort eingegeben wird, landet direkt in der `.env`.

| Befehl | Was der Mensch bekommt | Verbraucht |
|---|---|---|
| `env link shop STRIPE_KEY` | ein Passwortfeld für einen Schlüssel | beim Absenden |
| `env link shop` | ein Textfeld für eine ganze `.env`: neue Schlüssel kommen hinzu, vorhandene werden überschrieben, andere bleiben; mit `--replace` ersetzt die eingefügte Datei alles | beim Absenden |
| `env link shop --view --confirm shop` | alle Werte der `.env`, einmal angezeigt | beim ersten Öffnen |
| `env link shop --edit --confirm shop` | die aktuelle `.env` in einem Textfeld; gespeichert wird genau, was im Feld steht | beim Absenden |

Ein Link hält 15 Minuten (`--ttl` nimmt 1 bis 60) und funktioniert nach fünfmal Öffnen nicht mehr. Bis er benutzt ist, ist er so geheim wie der Wert selbst. Er läuft in einem kurzlebigen Container, der endet, wenn der Link benutzt wird oder abläuft. Nach dem Absenden zeigt `env ls` die neuen Fingerabdrücke, und `apply shop` gibt die Werte an den Container.

Über MCP: `app_env` mit `op="link"` und `link_mode` `set`, `file`, `view` oder `edit`. `view` und `edit` zeigen gespeicherte Werte und brauchen deshalb zwei Schritte: eine Vorschau mit einem `confirm_token`, dann das Ja des Menschen.

## Zufallswerte erzeugen

```bash
nodusctl web-1 env generate shop JWT_SECRET
nodusctl web-1 env generate db POSTGRES_PASSWORD --format alnum --length 32
nodusctl web-1 env generate shop API_TOKEN --prefix sk_
```

Der Knoten erzeugt den Wert und antwortet nur mit seinem Fingerabdruck.

| `--format` | Wert | `--length` zählt |
|---|---|---|
| `base64url` | URL-sicheres Base64, der Standard | Bytes, Standard 32 |
| `base64` | Base64 | Bytes, Standard 32 |
| `hex` | hexadezimal | Bytes, Standard 32 |
| `alnum` | Buchstaben und Ziffern | Zeichen, Standard 40 |
| `uuid` | eine zufällige UUID | — |

`--length` nimmt 8 bis 256; `--prefix` setzt bis zu 24 Zeichen davor. Ein vorhandener Schlüssel bleibt, außer du gibst `--force` an. Werte, die die App von Anfang an braucht, gehören in die App-Datei, `generate = { SESSION_SECRET = "hex:32" }` unter `[env]`: Fehlende werden bei jedem `apply` und `deploy` erzeugt. Über MCP: `app_env` mit `op="generate"`, `format`, `length_bytes` und `prefix`.

## Einfache Werte setzen

Werte kommen nie auf die Kommandozeile, nur über stdin. Ein Wert für einen Schlüssel oder Zeilen mit `KEY=VALUE`:

```bash
printf 'https://shop.example.com' | nodusctl web-1 env set shop APP_URL
printf 'LOG_LEVEL=info\nSIGNUP_ENABLED=true\n' | nodusctl web-1 env set shop
```

Ein Wert, der wie ein Geheimnis aussieht, bekommt die Warnung `SECRET_LIKE_VALUE`. Mit `--public-only` lehnt der Knoten ihn stattdessen mit `SECRET_IN_CHAT` ab; das ist das Flag für Agenten. Über MCP arbeitet `app_env` mit `op="set"` und `values` immer so. `--allow-empty` nimmt einen leeren Wert an.

## Eine ganze .env importieren

Zieht eine App von anderswo ein, liest `env import` eine vollständige `.env` über stdin, in deinem eigenen Terminal:

```bash
nodusctl web-1 env import shop --dry-run < .env
nodusctl web-1 env import shop < .env
```

Neue Schlüssel kommen hinzu, geänderte werden überschrieben; Schlüssel, die nicht in der Datei stehen, bleiben. Mit `--replace` wird die Datei zur ganzen `.env`. Die Antwort nennt `added`, `changed`, `removed` und `unchanged`, die Fingerabdrücke und `still_missing`. `--dry-run` zeigt all das, ohne zu schreiben.

## Werte kopieren

Innerhalb eines Knotens kopiert `env copy` einen Wert zu einer anderen App oder einem anderen Schlüssel und kann ihn in eine Vorlage setzen:

```bash
nodusctl web-1 env copy db POSTGRES_PASSWORD shop DATABASE_URL \
  --template 'postgres://postgres:{url}@nc-db:5432/postgres'
```

`{}` steht für den Wert, wie er ist, `{url}` für den URL-kodierten Wert, passend für ein Passwort in einer Verbindungs-URL. Zwischen Knoten liest `nodusctl` den Wert auf dem einen Knoten und schreibt ihn auf dem anderen, im Speicher und nie ausgegeben:

```bash
nodusctl env copy web-1/api/JWT_SECRET web-2/shop/JWT_SECRET
```

Hat das Ziel schon einen anderen Wert, stoppt die Kopie mit `CONFLICT`; `--force` überschreibt ihn. Die Antwort zeigt beide Fingerabdrücke. Danach `apply` für die Ziel-App. Über MCP: `app_env` mit `op="copy"`, `to_app` und bei Bedarf `to_node`, `to_key` und `template`.

## Einen Schlüssel entfernen

```bash
nodusctl web-1 env rm shop LOG_LEVEL --confirm shop
```

Ohne `--confirm` stoppt `env rm` mit `CONFIRM_REQUIRED`. Danach `apply shop`. Über MCP gibt `app_env` mit `op="rm"` zuerst eine Vorschau mit dem Fingerabdruck des Schlüssels und der Angabe, ob die App ihn braucht oder erzeugt; mit dem `confirm_token` löscht es ihn.

Im Notfall kann ein Mensch einen Wert in seinem eigenen Terminal lesen, mit `nodusctl web-1 env get shop STRIPE_KEY --reveal --confirm shop`; die Antwort trägt die Warnung `SECRET_REVEALED`. Meist ist ein `--view`-Link der bessere Weg.

## Öffentliche und geheime Schlüssel

`nodectl` schätzt, welche Werte einfache Einstellungen sind. Ein Wert gilt als geheim, wenn sein Name ein Wort wie `SECRET`, `TOKEN`, `PASSWORD`, `AUTH` oder `SESSION` enthält oder auf `_KEY` endet, wenn er länger als 200 Zeichen ist, wenn eine URL darin ein Passwort trägt oder wenn er wie eine lange Zufallsfolge aussieht. Schalter und Zahlen bleiben einfach bei Schlüsseln, die auf `_ENABLED`, `_TIMEOUT`, `_PORT` und Ähnliches enden. Einfache Werte zeigt `env ls`, und sie dürfen aus einem Chat gesetzt werden; Geheimnisse erscheinen nur mit Länge und Fingerabdruck. Liegt die Schätzung daneben, korrigierst du sie in der App-Datei:

```toml
[env]
public = ["SESSION_COOKIE_NAME"]
secret = ["SUPPORT_EMAIL"]
```

`[env] public` zählt nur in der Datei auf dem Knoten: Eine App-Datei im Repository kann keinen Schlüssel öffentlich machen.

## Die Link-Domain

Einmal-Links und Webhooks brauchen eine Domain, die auf den Knoten zeigt, die **Link-Domain**. `node init` setzt sie, wenn der Name des Knotens auf ihn zeigt. Sonst lässt du einen DNS-Eintrag wie `web-1.example.com` auf den Knoten zeigen und setzt sie:

```bash
nodusctl web-1 config set link_domain web-1.example.com
```

`auto` lässt den Knoten nach einem eigenen Namen suchen, der auf ihn zeigt; `off` entfernt die Einstellung. Ohne Link-Domain stoppt `env link` mit `NOT_CONFIGURED` und nennt die geprüften Domains. Links liegen dann unter `https://web-1.example.com/l/<token>`. Über MCP: `node_settings` mit `key="link_domain"`.

## Was ein Agent darf

Ein Agent darf:

- Schlüssel, Fingerabdrücke und einfache Einstellungen auflisten und prüfen, was fehlt;
- Zufallswerte erzeugen und Werte kopieren, auch in Vorlagen und auf andere Knoten;
- einfache Einstellungen wie URLs und Schalter setzen;
- Einmal-Links erzeugen und dem Menschen geben;
- Schlüssel entfernen.

Ein Agent darf nicht:

- ein Geheimnis lesen: `env get` ist kein MCP-Werkzeug und braucht den Scope `full` des Gateway-Schlüssels;
- ein Geheimnis über den Chat entgegennehmen: `SECRET_IN_CHAT` stoppt das;
- einen `--view`- oder `--edit`-Link ohne das Ja des Menschen erzeugen;
- einen Einmal-Link an jemand anderen geben als den Menschen, für den er gedacht ist.

## Weiter

- [Deploy aus GitHub](deploy-from-github.md) — deployen, sobald die `.env` vollständig ist.
- [Die App-Datei](app-file.md) — `[env]` mit `required`, `ask` und `generate`.
- [Apps umziehen](moving-apps.md) — die `.env` zieht mit.
