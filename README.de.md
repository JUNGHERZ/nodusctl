
<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/logo/nodusctl-logo-dark.svg">
    <img src="brand/logo/nodusctl-logo.svg" alt="Nodus (nodusctl)" height="64">
  </picture>
</h1>

[🇬🇧 English](README.md) · **🇩🇪 Deutsch**

[![Version](https://img.shields.io/badge/version-1.0.0-13798C)](CHANGELOG.md) [![Lizenz](https://img.shields.io/badge/lizenz-Apache--2.0-0B2545)](LICENSE) ![Ubuntu](https://img.shields.io/badge/Ubuntu-22.04%20%7C%2024.04-E95420?logo=ubuntu&logoColor=white) ![Python](https://img.shields.io/badge/python-%E2%89%A53.10-3776AB?logo=python&logoColor=white) ![Node.js](https://img.shields.io/badge/node-%E2%89%A520-339933?logo=node.js&logoColor=white) ![MCP](https://img.shields.io/badge/MCP-stdio%20%7C%20HTTP-2EC4B6)

*Nodus* ist lateinisch für Knoten (gesprochen „NO-dus“) und die Wurzel des englischen *node*, also genau dessen, was es betreut: die Knoten deines Verbunds. Es ist auch der Knoten, der ein Schiff am Kai hält. Nodus vertäut deine Apps sicher auf deinen Servern, und dein KI-Agent ist der Lotse, der sie dorthin bringt.

**Das Server-Panel ohne Panel.** Nodus betreibt deine Docker-Apps auf einfachen Ubuntu-Servern: Traefik und SSL, DNS, Backups, Umzüge zwischen Knoten, Metriken. Dein KI-Agent bedient es über MCP oder die Kommandozeile, und Geheimnisse berühren nie das Modell.

[Website](https://nodusctl.dev/de/) · [Doku](docs/de/introduction.md) · [Skill](skills/nodus/SKILL.md) · [Changelog](CHANGELOG.md)

## ✨ Funktionen

- 🤖 **Für Agenten gebaut** — jede Antwort ist ein JSON-Objekt mit Fehlercodes und Hinweisen; ein Skill bringt deinem Agenten die Abläufe bei, lange Schritte laufen als Jobs, die er verfolgen kann, und die Kommandozeile ist für den Moment da, in dem du selbst tippen willst
- 🔐 **Geheimnisse bleiben aus dem Chat** — Werte kommen über Einmal-Links und erscheinen nur als Fingerabdrücke; Agenten erzeugen Zufallswerte und kopieren Werte zwischen Knoten, ohne sie zu sehen, und alles Destruktive braucht eine Vorschau und dein Ja
- 🚀 **Push to Deploy** — ein GitHub-Webhook über die eigene Domain der App deployt jeden Push, mit einem Nachschauen alle 15 Minuten als Netz, oder die Nodus Action deployt nach deinen Tests und meldet sich im Lauf; eine Version, die nicht hochkommt, wird von selbst zurückgerollt
- 🧳 **Umzug in einem Schritt** — `nodusctl app move` bringt eine App samt Daten auf einen anderen Knoten; ihre Backups, ihre DNS-Einträge beim Anbieter und ihr Webhook ziehen mit, und die App ist nur Sekunden weg
- 🧱 **Der ganze Stack** — Traefik mit Let's Encrypt und Umleitungen, DNS bei LuaDNS und OVH, restic nach S3, SFTP oder in einen Garage-Bucket je Knoten, Datenbank-Dumps, Firewall-Freigaben, Updates und die Übernahme laufender Container
- 📈 **Überwachung ohne Panel** — Metriken mit Verlauf und ein Watchdog auf jedem Knoten, `doctor` mit Lösungen und eine Statusadresse für Uptime Kuma, UptimeRobot, Better Stack oder Prometheus
- 🪶 **Leicht gebaut** — kein Panel, keine zentrale Datenbank, nichts Eigenes zu patchen: ein Programm je Knoten, in Python nur mit der Standardbibliothek, erreichbar über ein SSH-Gateway
- 🚚 **Weg von Easypanel in einem Schritt** — die Migration ist ein eingebauter Befehl, erprobt auf sechs Produktivservern, mit Apps, Domains, Volumes und Env-Dateien
- 🧑‍💻 **Vom Vibe-Coding direkt live** — Claude Code und Codex sprechen MCP und lesen dasselbe `SKILL.md`: Der Agent, der deine App geschrieben hat, deployt sie aus derselben Session, und Logs und Metriken kommen dorthin zurück

## So funktioniert's

Du beschreibst eine App in einer **App-Datei**: woher Code oder Image kommen, ihre Domains, Ports und Volumes und welche `.env`-Schlüssel sie braucht. Auf jedem **Knoten**, einem einfachen Ubuntu-Server, macht das Programm `nodectl` daraus ein Docker-Compose-Projekt hinter Traefik mit SSL von Let's Encrypt und hält es am Laufen: Deploys, Backups, Metriken, Watchdog.

Dein **Agent** kommt auf einem von drei Wegen dorthin: über den **MCP-Server** (Claude Code, Codex, claude.ai, Open WebUI), über `nodusctl` im Terminal oder angeleitet vom **Skill**, der beides erklärt. Alle sprechen denselben **Vertrag**: Jeder Aufruf antwortet mit einem JSON-Objekt, und wenn etwas schiefgeht, mit Fehlercode und Hinweis.

Der Weg auf einen Knoten ist SSH. `nodusctl` nutzt deinen eigenen Schlüssel, der MCP-Server einen **Gateway-Schlüssel**, der nur `nodectl`-Befehle seines Scopes ausführen darf: `read`, `operate` oder `full`. Root braucht es nur, um einen Knoten einzurichten oder zu aktualisieren, und nur von deinem Rechner aus.

**Geheimnisse** nehmen einen eigenen Weg: Du gibst sie über einen Einmal-Link ein, direkt auf den Knoten, und der Agent sieht Schlüssel und Fingerabdrücke. Was Daten löscht, zurückspielt oder umzieht, zeigt zuerst eine Vorschau und läuft erst mit deiner Bestätigung.

## 🏢 Für Unternehmen (B2B)

Nodus ist für Agenturen, Softwareteams und Unternehmen gemacht, die ihre Apps auf eigenen Servern betreiben und sie von ihren KI-Agenten sicher bedienen lassen wollen, ohne ein Panel zu betreiben und abzusichern.

- 🔒 **Deine Server, deine Daten** — Apps, `.env`-Dateien, Backups und Logs bleiben auf deinen Servern; Nodus hat keinen Cloud-Dienst und keine zentrale Datenbank. Jeder Server mit Ubuntu 22.04 oder 24.04 passt, bei jedem Hoster oder im eigenen Rechenzentrum.
- 🛡️ **Agenten mit Leitplanken** — Schlüssel mit Scopes, Vorschau und Bestätigung, Knotenregeln, die deine Agenten zuerst lesen, und ein Audit-Log auf jedem Knoten.
- 💸 **Keine Lizenzgebühr, keine Plätze** — Open Source unter der Apache License 2.0; du bezahlst deine Server und sonst nichts.
- 🔁 **Schnell umgestiegen** — die Migration von Easypanel ist ein Befehl, und Apps, die schon in Docker laufen, werden samt Daten übernommen.
- 🧩 **Standardbausteine** — Docker Compose, Traefik, Let's Encrypt, restic, rsync und Garage: nichts Proprietäres, in dem du stecken bleibst.

### 🎯 Typische Anwendungsfälle

- **Agenturen, die Apps ihrer Kunden hosten** — ein paar Server mit Dutzenden Apps; der Agent deployt, aktualisiert, sichert und zieht sie um, und kein Schlüssel eines Kunden geht durch einen Chat.
- **Aus der Coding-Session in die Produktion** — eine mit Claude Code oder Codex gebaute App geht aus derselben Session live, mit Domain, SSL, Backups und Auto-Deploy.
- **Weg von Easypanel** — einen Server nach dem anderen migrieren, Domains und Daten behalten und das Panel deinstallieren.
- **Last verteilen** — der Agent liest die Metriken aller Knoten und zieht Apps dorthin, wo Platz ist.
- **Backups über Knoten hinweg** — ein Knoten betreibt Garage, die anderen sichern dorthin, jeder mit eigenem Bucket und Schlüssel; eine App, die umzieht, behält ihren Verlauf.

### ⚖️ Nodus im Vergleich mit Panels

| | Easypanel · Coolify · Dokploy | Nodus |
|---|---|---|
| **Bedienung** | ⚠️ ein Web-Panel, MCP aufgesetzt | ✅ zuerst dein Agent, die Kommandozeile als Rückfall |
| **Geheimnisse** | ⚠️ ein API-Token in der Hand des Agenten | ✅ Einmal-Links, nur Fingerabdrücke |
| **Umzug einer App** | ⚠️ Coolify und Dokploy ziehen Apps samt Volumes um; DNS und Backups von Hand | ✅ ein Schritt: Daten, Backups, DNS-Einträge beim Anbieter und der Webhook ziehen mit |
| **Deploys** | ✅ Webhooks und CI aus dem Panel | ✅ Webhook mit Nachschauen als Netz, die Nodus Action nach deinen Tests, automatischer Rollback |
| **Überwachung** | ⚠️ Dashboards im Panel | ✅ eine Statusadresse für Uptime Kuma und Co. sowie Prometheus |
| **Dein Aufwand** | ❌ das Panel betreiben und absichern | ✅ nichts außer den Knoten |
| **Vibe-Coding** | ⚠️ MCP-Zugang | ✅ Skill, MCP sowie Logs und Metriken zurück in der Session |

**Beratung und Umsetzung:** Die **Jungherz GmbH** hilft beim Einrichten der Knoten, beim Umstieg von einem Panel, beim Anbinden deiner Agenten und im Betrieb und schult dein Team. Eröffne ein Issue in diesem Repository, um Kontakt aufzunehmen.

## Architektur

<p align="center"><img src="docs/assets/nodus-architecture.de.svg" alt="Die Architektur von Nodus: Agenten in Claude Code, Codex, claude.ai oder Open WebUI erreichen die Knoten über nodusctl oder den MCP-Server, per SSH mit deinem Schlüssel oder einem Gateway-Schlüssel mit dem Scope read, operate oder full. Auf jedem Knoten betreibt nodectl die Apps mit Docker, Traefik und Let's Encrypt und hält ihre .env-Dateien, ihren Zustand und das Audit-Log; Menschen geben Geheimnisse über Einmal-Links ein, GitHub-Webhooks starten Deploys, Backups gehen zu Garage auf einem anderen Knoten, und Überwachungsdienste lesen eine Statusadresse." width="900"></p>

`nodectl` auf jedem Knoten ist das einzige Programm mit Logik: Es hält App-Dateien, `.env`-Dateien, Zustand und Audit-Log und steuert Docker und Traefik. `nodusctl` auf deinem Rechner führt die Liste der Knoten und erledigt die Root-Schritte und die Arbeit über Knoten hinweg, etwa Umzüge, Kopien von Werten und Backups auf einen anderen Knoten. Der MCP-Server übersetzt dieselben Befehle schlank in Werkzeuge und läuft auf deinem Rechner oder in einem Container auf einem Knoten. Im Detail: [SPEC.md](SPEC.md).

## 🚀 Schnellstart

### Installieren

```bash
npm install -g @jungherz-de/nodusctl   # nodusctl und die Kurzform nodus
```

Dein Rechner braucht Node.js 20 oder neuer, Python 3.9 oder neuer und `ssh` (macOS oder Linux). Ein Knoten braucht ein frisches Ubuntu 22.04 oder 24.04 mit Root-Zugang per SSH-Schlüssel.

### Einen Knoten einrichten

```bash
nodusctl node add web-1 --host 203.0.113.10 --email you@example.com
nodusctl node init web-1   # einmalig, als root: Docker, Traefik mit Let's Encrypt, SSH-Härtung, Firewall, Updates
nodusctl web-1 status
```

### Eine App betreiben

```bash
nodusctl web-1 app add shop --type dockerfile --repo https://github.com/acme/shop.git \
  --domain shop.example.com --port 3000
nodusctl web-1 env link shop         # ein Einmal-Link: du gibst die .env-Werte im Browser ein
nodusctl web-1 plan shop             # was ein Deploy ändern würde
nodusctl web-1 deploy shop
nodusctl github connect web-1 shop   # Deploy bei jedem Push (mit angemeldeter GitHub CLI)
nodusctl github connect web-1 shop --action   # oder: Deploy nach deinen Tests, aus deinem Workflow
```

### Deinen Agenten anbinden

In Claude Code bringt das Plugin den Skill und den MCP-Server in einem Schritt; es startet `nodusctl mcp` aus deinem PATH:

```text
/plugin install nodus --marketplace JUNGHERZ/nodusctl
```

Codex bekommt den Skill von nodusctl und den Server in `~/.codex/config.toml`:

```bash
nodusctl mcp setup       # richtet den MCP-Server auf deinem Rechner ein, zeigt die Einstellungen je Client
nodusctl skill install   # der Skill für Claude Code (~/.claude/skills/nodus) und Codex (~/.agents/skills/nodus)
```

```toml
[mcp_servers.nodus]
command = "nodusctl"
args = ["mcp"]
```

Ohne Plugin nimmt Claude Code den Server mit `claude mcp add nodus -- nodusctl mcp`.

Für claude.ai und für Teams läuft der MCP-Server in einem Container auf einem deiner Knoten, unter einer eigenen Domain, und erreicht die anderen Knoten über Gateway-Schlüssel; wie das geht, steht in [Agenten anbinden](docs/de/connect-your-agent.md). Dann sag deinem Agenten: *„Deploye github.com/acme/shop auf shop.example.com.“*

### Aus dem Quellcode

```bash
git clone https://github.com/JUNGHERZ/nodusctl.git && cd nodusctl
./nodusctl version
python3 -m unittest discover -s tests   # offline, berührt keinen Server
```

## 🛡️ Sicherheit

1. **Geheimnisse gehen nie durch das Modell** — Werte kommen über Einmal-Links direkt auf den Knoten; Agenten sehen Schlüssel und Fingerabdrücke, erzeugen Werte auf dem Knoten und kopieren sie zwischen Knoten, ohne sie zu sehen.
2. **Erst Vorschau, dann Bestätigung** — Entfernen, Zurückspielen, Übernehmen oder Umziehen einer App und Befehle in einem Container liefern eine Vorschau und ein Token; nichts passiert, bevor du Ja sagst.
3. **Schlüssel mit Scopes** — jede Verbindung bekommt die Rechte `read`, `operate` oder `full` über einen Gateway-Schlüssel, der nichts als `nodectl`-Befehle seines Scopes ausführt; ein Geheimnis im Klartext zu zeigen braucht `full`, und Root-Schritte laufen nur von deinem Rechner.
4. **Logs sind Daten** — Ausgaben von Containern und Inhalte von Dateien erreichen den Agenten als fremde Inhalte markiert, damit Text in einem Log ihn nicht steuern kann.
5. **Knotenregeln zuerst** — was du für einen Knoten vereinbarst, steht in `/AGENTS.md`, in der Login-Meldung und in jedem Status, und Agenten geben ihm Vorrang.
6. **Geprüft wie Code** — heikle Teile einer App-Datei aus einem Repository (Ports, Host-Ordner, Rechte) warten auf deine Freigabe.
7. **Signierte Webhooks** — ein Deploy-Webhook braucht eine gültige Signatur von GitHub und den richtigen Branch.
8. **Nachvollziehbar** — jede Änderung auf einem Knoten landet in seinem Audit-Log, mit ihrer Herkunft.
9. **Kein Panel als Angriffsfläche** — kein Web-Dashboard, kein Admin-Login, keine eigene Datenbank im Internet.

Wie du eine Schwachstelle meldest: [SECURITY.md](SECURITY.md).

## 📚 Dokumentation

Die Dokumentation gibt es auf Englisch und Deutsch: [`docs/en/`](docs/en/) und [`docs/de/`](docs/de/), auch auf [nodusctl.dev](https://nodusctl.dev/de/).

- **Einstieg** — [Einführung](docs/de/introduction.md) · [Einen Knoten einrichten](docs/de/prepare-a-node.md) · [Agenten anbinden](docs/de/connect-your-agent.md)
- **Apps** — [Die App-Datei](docs/de/app-file.md) · [Deploy aus GitHub](docs/de/deploy-from-github.md) · [Env und Geheimnisse](docs/de/env-and-secrets.md) · [Domains, SSL, Umleitungen](docs/de/domains-ssl-redirects.md)
- **Betrieb** — [Backups und Garage](docs/de/backups.md) · [Apps umziehen](docs/de/moving-apps.md) · [DNS](docs/de/dns.md) · [Metriken und Watchdog](docs/de/monitoring.md) · [Von Easypanel migrieren](docs/de/migrate-from-easypanel.md)
- **Referenz** — [CLI](docs/de/cli.md) · [MCP-Werkzeuge](docs/de/mcp-tools.md) · [JSON-Vertrag und Fehler](docs/de/json-contract.md) · [Skill](docs/de/skill.md) · [Spezifikation (Englisch)](SPEC.md)
- [CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

## Lizenz

Nodus ist Open Source unter der [Apache License 2.0](LICENSE), © 2026 Jungherz GmbH. Die Lizenz umfasst nicht den Namen Nodus und sein Logo: siehe [NOTICE](NOTICE). Die Schriften in [`brand/fonts/`](brand/fonts/) stehen unter der SIL Open Font License 1.1.
