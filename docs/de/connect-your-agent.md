# Agenten anbinden

Dein Agent arbeitet über zwei Teile mit Nodus: den MCP-Server, der ihm Werkzeuge für jeden Knoten gibt, und den Skill, der ihm die Abläufe und die Regeln beibringt. Diese Seite zeigt, wie du Claude Code, Codex, Claude Desktop, claude.ai und andere MCP-Clients anbindest.

## Server und Skill

| Teil | Was er deinem Agenten gibt | Woher er kommt |
|---|---|---|
| **MCP-Server** | Werkzeuge wie `node_status`, `app_define`, `app_run`, `app_env`, `backups`; eigene Regeln; die Anleitung als Ressourcen (`nodus://guide/<topic>`) | `nodusctl mcp` auf deinem Rechner oder ein Container auf einem deiner Knoten |
| **Skill `nodus`** | die Abläufe: Knoten einrichten, Apps, Geheimnisse, Backups, Umzüge, Umstieg von Easypanel, Fehlersuche | `skills/nodus/` im Repository und im npm-Paket |

Der Server funktioniert auch ohne den Skill: Er bringt seine Regeln und dieselbe Anleitung mit. Der Skill macht deinen Agenten besser bei der Arbeit, und er hilft auch einem Agenten, der nur eine Shell mit `nodusctl` hat.

## Welcher Weg passt

| Du nutzt | MCP-Server | Skill |
|---|---|---|
| **Claude Code** | das Plugin `nodus` oder `claude mcp add` | kommt mit dem Plugin oder mit `nodusctl skill install --claude` |
| **Codex** | `[mcp_servers.nodus]` in `~/.codex/config.toml` | `nodusctl skill install --codex` |
| **Claude Desktop** | ein Eintrag in `claude_desktop_config.json` | die Anleitung kommt über den Server |
| **claude.ai, dein Handy, ein Team** | der Server in einem Container auf einem Knoten, als eigener Konnektor | die Anleitung kommt über den Server |
| **Open WebUI und andere MCP-Clients** | der Server auf einem Knoten über HTTP oder `nodusctl mcp` über stdio | die Anleitung kommt über den Server |

Bei den ersten drei läuft der Server auf deinem Rechner (über stdio). Er nutzt deine Knotenliste und deinen eigenen SSH-Zugang und braucht Python 3.10 oder neuer. Die anderen erreichen einen Server auf einem deiner Knoten (über HTTPS), der eigene Gateway-Schlüssel nutzt.

## Claude Code

Das Plugin bringt den Skill und den Server in einem Schritt:

```text
/plugin install nodus --marketplace JUNGHERZ/nodusctl
```

Das geht ab Claude Code 2.1.275. Mit einer älteren Version fügst du zuerst den Marketplace hinzu:

```text
/plugin marketplace add JUNGHERZ/nodusctl
/plugin install nodus@nodusctl
```

Das Plugin startet `nodusctl mcp` aus deinem PATH, installiere also zuerst nodusctl (`npm install -g @jungherz-de/nodusctl`). In einer neuen Sitzung zeigt `/mcp` den Server als `plugin:nodus:nodus`, seine Werkzeuge heißen `mcp__plugin_nodus_nodus__<tool>` und der Skill `/nodus:nodus`. Plugins aus fremden Marketplaces aktualisiert Claude Code nicht von selbst: Schalte das unter `/plugin` ein oder führe `claude plugin marketplace update nodusctl` aus.

Ohne Plugin:

```bash
nodusctl mcp setup                     # richtet den Server ein und prüft deine Knoten
claude mcp add nodus -- nodusctl mcp   # die Werkzeuge heißen mcp__nodus__<tool>
nodusctl skill install --claude        # der Skill in ~/.claude/skills/nodus
```

Nimm einen der beiden Wege, nicht beide: Sonst hat Claude Code zwei Server mit denselben Werkzeugen.

## Codex

```bash
nodusctl mcp setup               # zeigt die Zeilen für ~/.codex/config.toml
nodusctl skill install --codex   # der Skill in ~/.agents/skills/nodus
```

Trag den Server in `~/.codex/config.toml` ein:

```toml
[mcp_servers.nodus]
command = "nodusctl"
args = ["mcp"]
```

Codex liest Skills aus `~/.agents/skills` und aus `.agents/skills` in einem Repository. `nodusctl skill install --dir <ordner>` legt den Skill überall sonst ab, zum Beispiel im Repository eines Teams: `--dir .agents/skills/nodus`.

## Claude Desktop

`nodusctl mcp setup` zeigt einen Eintrag für `claude_desktop_config.json` (unter macOS in `~/Library/Application Support/Claude/`). Er nutzt volle Pfade, weil Claude Desktop den PATH deiner Shell nicht sieht. Füge ihn unter `mcpServers` ein und starte Claude Desktop neu.

## Was nodusctl mcp setup macht

1. Es sucht ein Python 3.10 oder neuer: das, mit dem nodusctl läuft, oder das neueste `python3.x` in deinem PATH. `NODUS_MCP_PYTHON` wählt ein anderes.
2. Es legt eine eigene Python-Umgebung in `~/.nodectl-mcp` an (`NODECTL_MCP_VENV` wählt einen anderen Ordner) und installiert dort das MCP-SDK. Das passiert einmal; spätere Starts nutzen sie so, wie sie ist.
3. Es prüft jeden Knoten deiner Knotenliste über SSH.
4. Es zeigt die Einstellungen für jeden Client:

```json
{"ok": true, "command": "mcp.setup", "data": {
  "python": "/Users/you/.nodectl-mcp/bin/python", "server": "/opt/homebrew/lib/node_modules/@jungherz-de/nodusctl/mcp/nodectl_mcp.py",
  "nodes_config": "/Users/you/.config/nodectl/nodes.json",
  "all_nodes_reachable": true,
  "claude_code": "claude mcp add nodus -- nodusctl mcp",
  "codex": {"file": "~/.codex/config.toml", "add": "[mcp_servers.nodus]\ncommand = \"nodusctl\"\nargs = [\"mcp\"]"},
  "claude_desktop": {"file": "~/Library/Application Support/Claude/claude_desktop_config.json (macOS)", "merge": {"mcpServers": {"nodus": {"…": "…"}}}},
  "check": "nodusctl mcp check"}}
```

`nodusctl mcp check` prüft die Knoten jederzeit erneut, und `nodusctl mcp version` zeigt die Versionen von Server und SDK.

## claude.ai, dein Handy und Teams

Für Clients, die kein Programm auf deinem Rechner starten können, läuft der Server auf einem deiner Knoten unter einer eigenen Domain, hinter Traefik mit HTTPS und einem Token. Seinen eigenen Knoten und deine anderen Knoten erreicht er über Gateway-Schlüssel. Die Einrichtung ist ein Root-Schritt auf dem Knoten.

1. Richte einen DNS-Eintrag wie `mcp.example.com` auf den Knoten.
2. Kopiere die Ordner `mcp/` und `skills/` des Repositorys auf den Knoten und führe als root aus:

   ```bash
   bash mcp/install-mcp.sh --domain mcp.example.com            # ein systemd-Dienst
   bash mcp/install-mcp.sh --domain mcp.example.com --docker   # oder ein Container im Netz edge
   ```

3. Lies die Konnektor-Adresse auf dem Knoten selbst aus: `cat /etc/nodectl-mcp/connector-url`. Sie enthält das Token und gehört deshalb nie in einen Chat. In claude.ai fügst du sie unter Einstellungen → Konnektoren als eigenen Konnektor hinzu.
4. Clients, die Header senden können, nutzen die Adresse ohne Token und schicken es als Bearer-Header. Setz `NODUS_MCP_TOKEN` in deiner eigenen Shell (das Token steht auf dem Knoten in `/etc/nodectl-mcp/token`) und dann:

   ```bash
   claude mcp add --transport http nodus https://mcp.example.com/mcp --header "Authorization: Bearer $NODUS_MCP_TOKEN"
   ```

5. Binde deine anderen Knoten einzeln an. Auf dem Knoten mit dem Server:

   ```bash
   bash mcp/install-mcp.sh --add-node web-2 --host 203.0.113.20
   ```

   Das zeigt den öffentlichen Schlüssel des Servers und den Befehl für deinen Rechner, zum Beispiel `echo '<öffentlicher Schlüssel>' | nodusctl web-2 gatewaykey add mcp-web-1 --scope operate --from 198.51.100.10`.
6. Bitte deinen Agenten, die Knoten aufzulisten. Über MCP erreicht `nodes_list` mit `check=true` jeden einzelnen.

Weitere Optionen von `install-mcp.sh`:

| Option | Was sie macht |
|---|---|
| `--scope read\|operate\|full` | der Scope der Gateway-Schlüssel des Servers, für seinen eigenen Knoten und mit `--add-node` (Standard `operate`) |
| `--name <verbund>` | benennt den Verbund: Der Server stellt sich als `nodus-<verbund>` vor |
| `--rotate-token` | ein neues Token; die alte Adresse funktioniert nicht mehr |
| `--monitor on\|off\|rotate` | die Statusadresse für Monitoring-Dienste, siehe [Metriken und Watchdog](monitoring.md) |
| `--uninstall [--purge]` | entfernt den Server |

Open WebUI und andere Clients, die MCP über Streamable HTTP sprechen, nutzen dieselbe Adresse, `https://mcp.example.com/mcp` mit dem Bearer-Header, oder die Konnektor-Adresse mit dem Token darin.

## Gateway-Schlüssel und Scopes

Ein Gateway-Schlüssel lässt den Server auf einem Knoten `nodectl` ausführen und sonst nichts: keine Shell, keine Portweiterleitung, und jeder Aufruf landet im Audit-Log des Knotens als `gateway:<name>`.

| Scope | Was er erlaubt |
|---|---|
| `read` | nur Befehle, die nichts ändern; eine echte Grenze |
| `operate` | alles außer Geheimnissen im Klartext (`env get`, `backup password`, `hook secret`) und der Verwaltung von Schlüsseln; der Standard |
| `full` | auch Geheimnisse im Klartext; der Konnektor braucht das nicht |

Wer Apps definieren darf, kann Container mit beliebigen Mounts starten. `operate` ist deshalb eine Leitplanke für Agenten, keine Sandbox gegen einen gestohlenen Schlüssel. `nodusctl web-2 gatewaykey ls` listet die Schlüssel eines Knotens, und `nodusctl web-2 gatewaykey rm mcp-web-1 --confirm mcp-web-1` entfernt einen.

## Zwei Verbünde in einem Chat

Jeder Verbund bekommt einen eigenen Server mit eigener Knotenliste: zwei eigene Konnektoren in claude.ai oder zwei Server in Claude Code oder Codex, jeder gestartet als `nodusctl mcp --config <datei>`. Setz in jeder Knotenliste `"name"` (auf einem Knoten: `install-mcp.sh --name`), damit sich jeder Server als `nodus-<verbund>` vorstellt. Halte die Knotennamen über beide Verbünde hinweg eindeutig.

## Sicher gebaut

- Die Konnektor-Adresse ist der Schlüssel: Wer sie hat, erreicht deine Knoten im Rahmen der Scopes der Gateway-Schlüssel. Halte sie aus Chats, Tickets und Repositorys heraus und ersetze das Token mit `--rotate-token`, wenn es nach außen gelangt sein könnte.
- Entfernen, Zurückspielen, Übernehmen, Umziehen und Umbenennen einer App, Befehle in einem Container sowie das Entfernen eines Schlüssels aus der `.env` oder einer gespeicherten Datei liefern eine Vorschau und ein `confirm_token`. Nichts passiert, bevor du Ja sagst. Einzige Ausnahme: Lässt du deinen Agenten selbständig arbeiten, darf er das Entfernen eines einzelnen Schlüssels oder einer Datei nach Prüfung der Vorschau selbst bestätigen.
- Dein Agent fragt dich nie nach einem Geheimnis: Er schickt dir stattdessen einen Einmal-Link. Logs und Dateiinhalte kommen als nicht vertrauenswürdig markiert, damit dein Agent keinen Anweisungen darin folgt.

## Weiter

- [MCP-Werkzeuge](mcp-tools.md) — jedes Werkzeug mit seinen Parametern.
- [Skill](skill.md) — was der Skill beibringt und wie du ihn installierst.
- [Env und Geheimnisse](env-and-secrets.md) — Einmal-Links und Fingerabdrücke.
