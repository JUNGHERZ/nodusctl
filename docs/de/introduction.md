# Einführung

Nodus betreibt Docker-Apps auf einfachen Ubuntu-Servern, für KI-Agenten und die Menschen, für die sie arbeiten. Diese Seite nennt die Bausteine und die Begriffe, die die anderen Seiten verwenden, und zeigt, wie ein Aufruf aussieht.

## Was Nodus tut

- **Betreibt Apps** — aus einem GitHub-Repository mit Dockerfile, aus einem Image, einer Compose-Datei, als Datenbank, Proxy oder Umleitung, jede hinter Traefik mit SSL von Let's Encrypt.
- **Deployt bei jedem Push** — über einen Webhook auf der eigenen Domain der App, mit einem Nachschauen alle 15 Minuten als Netz, und rollt in einem Schritt auf ein früheres Image zurück.
- **Hält Geheimnisse aus dem Chat** — Menschen geben Werte über Einmal-Links ein; Agenten sehen Schlüssel und Fingerabdrücke.
- **Sichert und zieht um** — Backups mit restic oder rsync nach S3, SFTP oder zu Garage auf einem anderen Knoten; eine App zieht mit Daten, Backups, DNS-Einträgen und Webhook auf einen anderen Knoten um.
- **Wacht** — Status, `doctor`, Metriken mit Verlauf, ein Watchdog und eine Statusadresse für Überwachungsdienste.

Ein Panel gibt es nicht. Dein Agent ist die Oberfläche, und die Kommandozeile ist für dich da.

## Die Bausteine

| Baustein | Wo | Was er tut |
|---|---|---|
| **Knoten** | ein Server mit Ubuntu 22.04 oder 24.04 | betreibt deine Apps; einmal eingerichtet mit `nodusctl node init` |
| **`nodectl`** | auf jedem Knoten, in `/opt/nodectl` | das einzige Programm mit Logik: App-Dateien, `.env`-Dateien, Deploys, Backups, Metriken, Regeln |
| **`nodusctl`** | auf deinem Rechner | führt die Liste der Knoten, erledigt die Root-Schritte und die Arbeit über Knoten hinweg und reicht jeden anderen Befehl an `nodectl` weiter |
| **MCP-Server** | auf deinem Rechner oder in einem Container auf einem Knoten | ein Konnektor für alle Knoten, für Claude Code, Codex, claude.ai, Open WebUI und andere MCP-Clients |
| **Skill** | `skills/nodus/` im Repository und im npm-Paket, auch als Claude-Code-Plugin | bringt deinem Agenten die Abläufe und die Regeln bei |

`nodusctl` erreicht einen Knoten per SSH mit deinem eigenen Schlüssel. Der MCP-Server erreicht ihn mit einem **Gateway-Schlüssel**: einem SSH-Schlüssel, der nichts als `nodectl`-Befehle seines **Scopes** ausführen darf, `read`, `operate` oder `full`.

## Die Begriffe

| Begriff | Bedeutung |
|---|---|
| **App** | ein Dienst auf einem Knoten, ein eigenes Docker-Compose-Projekt |
| **App-Datei** | die TOML-Datei, die eine App beschreibt; auf dem Knoten in `/opt/nodectl/apps/<app>.toml`, wahlweise im Repository der App |
| **Plan** | was ein Deploy ändern würde, gezeigt, bevor sich etwas ändert |
| **Job** | ein langer Schritt (Deploy, Backup, Umzug), der im Hintergrund läuft; du verfolgst ihn mit `job wait` |
| **Einmal-Link** | ein HTTPS-Link, der sich einmal und für ein paar Minuten öffnet, um einen Wert einzugeben oder anzuzeigen; er geht an einen Menschen, nie in einen Chat |
| **Fingerabdruck** | ein kurzer Hash eines Werts (`sha256:…`), genug, um zwei Werte zu vergleichen, ohne sie zu zeigen |
| **Knotenregeln** | was du für einen Knoten vereinbarst, in deinen Worten; Agenten lesen sie zuerst und geben ihnen Vorrang |
| **Link-Domain** | die Domain, unter der ein Knoten Einmal-Links und Webhooks anbietet, wenn sein eigener Name nicht auf ihn zeigt |

## So sieht ein Aufruf aus

Jeder Befehl antwortet mit genau einem JSON-Objekt.

```bash
nodusctl web-1 version
```

```json
{"ok": true, "command": "version", "node": "web-1", "data": {"version": "1.0.0"}, "warnings": []}
```

Geht etwas schief, ist `ok` gleich `false`, und `error` sagt, was passiert ist und was zu tun ist:

```json
{"ok": false, "command": "app.show", "node": "web-1",
 "error": {"code": "NOT_FOUND", "message": "App 'shop' is not defined.", "hint": "… or use `app add`"}}
```

Die Antworten sind auf Englisch, damit Agenten sie überall gleich lesen. Der Exit-Code sagt dasselbe: `0` ok, `1` Fehler, `2` falscher Aufruf, `3` Bestätigung nötig. Ein destruktiver Befehl ohne Bestätigung stoppt mit `CONFIRM_REQUIRED` und nennt das Flag, das er braucht, zum Beispiel `--confirm shop`. Den ganzen Vertrag beschreibt [JSON-Vertrag und Fehler](json-contract.md).

## Was du brauchst

- **Deinen Rechner:** macOS oder Linux mit Node.js 20 oder neuer, Python 3.9 oder neuer und `ssh`.
- **Einen Knoten:** einen frischen Server mit Ubuntu 22.04 oder 24.04, Root-Zugang per SSH-Schlüssel und erreichbaren Ports 22, 80 und 443.
- **Einen Agenten, wenn du magst:** Claude Code, Codex, claude.ai, Open WebUI oder einen anderen MCP-Client. Alles geht auch im Terminal.

## Weiter

- [Einen Knoten einrichten](prepare-a-node.md) — `nodusctl` installieren und den ersten Server einrichten.
- [Agenten anbinden](connect-your-agent.md) — der MCP-Server und der Skill.
- [Die App-Datei](app-file.md) — deine erste App beschreiben.
