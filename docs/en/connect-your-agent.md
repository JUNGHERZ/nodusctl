# Connect your agent

Your agent works with Nodus through two parts: the MCP server, which gives it tools for every node, and the skill, which teaches it the workflows and the rules. This page shows how to connect Claude Code, Codex, Claude Desktop, claude.ai and other MCP clients.

## Server and skill

| Part | What it gives your agent | Where it comes from |
|---|---|---|
| **MCP server** | tools such as `node_status`, `app_define`, `app_run`, `app_env`, `backups`; rules of its own; the guide as resources (`nodus://guide/<topic>`) | `nodusctl mcp` on your computer, or a container on one of your nodes |
| **Skill `nodus`** | the workflows: setting up nodes, apps, secrets, backups, moves, migration from Easypanel, troubleshooting | `skills/nodus/` in the repository and the npm package |

The server works without the skill: it brings its rules and the same guide. The skill makes your agent better at the work, and it also helps an agent that only has a shell with `nodusctl`.

## Which way fits

| You use | MCP server | Skill |
|---|---|---|
| **Claude Code** | the plugin `nodus`, or `claude mcp add` | comes with the plugin, or `nodusctl skill install --claude` |
| **Codex** | `[mcp_servers.nodus]` in `~/.codex/config.toml` | `nodusctl skill install --codex` |
| **Claude Desktop** | an entry in `claude_desktop_config.json` | the guide comes through the server |
| **claude.ai, your phone, a team** | the server in a container on a node, as a custom connector | the guide comes through the server |
| **Open WebUI and other MCP clients** | the server on a node over HTTP, or `nodusctl mcp` over stdio | the guide comes through the server |

The first three run the server on your computer (over stdio). It uses your node list and your own SSH access and needs Python 3.10 or later. The others reach a server on one of your nodes (over HTTPS), which uses gateway keys of its own.

## Claude Code

The plugin brings the skill and the server in one step:

```text
/plugin install nodus --marketplace JUNGHERZ/nodusctl
```

This works from Claude Code 2.1.275. With an older version, add the marketplace first:

```text
/plugin marketplace add JUNGHERZ/nodusctl
/plugin install nodus@nodusctl
```

The plugin starts `nodusctl mcp` from your PATH, so install nodusctl first (`npm install -g @jungherz-de/nodusctl`). In a new session, `/mcp` shows the server as `plugin:nodus:nodus`, its tools appear as `mcp__plugin_nodus_nodus__<tool>`, and the skill as `/nodus:nodus`. Claude Code does not update plugins from other marketplaces on its own: turn that on under `/plugin`, or run `claude plugin marketplace update nodusctl`.

Without the plugin:

```bash
nodusctl mcp setup                     # prepares the server and checks your nodes
claude mcp add nodus -- nodusctl mcp   # the tools appear as mcp__nodus__<tool>
nodusctl skill install --claude        # the skill in ~/.claude/skills/nodus
```

Use one of the two ways, not both: otherwise Claude Code has two servers with the same tools.

## Codex

```bash
nodusctl mcp setup               # prints the lines for ~/.codex/config.toml
nodusctl skill install --codex   # the skill in ~/.agents/skills/nodus
```

Add the server to `~/.codex/config.toml`:

```toml
[mcp_servers.nodus]
command = "nodusctl"
args = ["mcp"]
```

Codex reads skills from `~/.agents/skills` and from `.agents/skills` in a repository. `nodusctl skill install --dir <folder>` puts the skill anywhere else, for example into the repository of a team: `--dir .agents/skills/nodus`.

## Claude Desktop

`nodusctl mcp setup` prints an entry for `claude_desktop_config.json` (on macOS in `~/Library/Application Support/Claude/`). It uses full paths, because Claude Desktop does not see the PATH of your shell. Add it under `mcpServers` and restart Claude Desktop.

## What nodusctl mcp setup does

1. It finds a Python 3.10 or later: the one running nodusctl, or the newest `python3.x` on your PATH. `NODUS_MCP_PYTHON` picks another one.
2. It creates a Python environment of its own in `~/.nodectl-mcp` (`NODECTL_MCP_VENV` picks another folder) and installs the MCP SDK there. This happens once; later starts use it as it is.
3. It checks every node in your node list over SSH.
4. It prints the settings for each client:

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

`nodusctl mcp check` checks the nodes again at any time, and `nodusctl mcp version` shows the versions of the server and the SDK.

## claude.ai, your phone and teams

For clients that cannot start a program on your computer, the server runs on one of your nodes under a domain of its own, behind Traefik with HTTPS and a token. It reaches its own node and your other nodes through gateway keys. Setting it up is a root step on the node.

1. Point a DNS record such as `mcp.example.com` to the node.
2. Copy the folders `mcp/` and `skills/` of the repository to the node, then run as root:

   ```bash
   bash mcp/install-mcp.sh --domain mcp.example.com            # a systemd service
   bash mcp/install-mcp.sh --domain mcp.example.com --docker   # or a container in the network edge
   ```

3. Read the connector address on the node yourself: `cat /etc/nodectl-mcp/connector-url`. It contains the token, so it never goes into a chat. In claude.ai, add it as a custom connector under Settings → Connectors.
4. Clients that can send headers use the address without the token and send it as a bearer header. Set `NODUS_MCP_TOKEN` in your own shell (the token is in `/etc/nodectl-mcp/token` on the node), then:

   ```bash
   claude mcp add --transport http nodus https://mcp.example.com/mcp --header "Authorization: Bearer $NODUS_MCP_TOKEN"
   ```

5. Connect your other nodes, one at a time. On the node with the server:

   ```bash
   bash mcp/install-mcp.sh --add-node web-2 --host 203.0.113.20
   ```

   It prints the server's public key and the command to run on your computer, for example `echo '<public key>' | nodusctl web-2 gatewaykey add mcp-web-1 --scope operate --from 198.51.100.10`.
6. Ask your agent to list the nodes. Over MCP, `nodes_list` with `check=true` reaches each one.

More options of `install-mcp.sh`:

| Option | What it does |
|---|---|
| `--scope read\|operate\|full` | the scope of the server's gateway keys, for its own node and with `--add-node` (default `operate`) |
| `--name <fleet>` | names the fleet: the server introduces itself as `nodus-<fleet>` |
| `--rotate-token` | a new token; the old address stops working |
| `--monitor on\|off\|rotate` | the status address for monitoring services, see [Metrics and watchdog](monitoring.md) |
| `--uninstall [--purge]` | removes the server |

Open WebUI and other clients that speak MCP over streamable HTTP use the same address, `https://mcp.example.com/mcp` with the bearer header, or the connector address with the token in it.

## Gateway keys and scopes

A gateway key lets the server run `nodectl` on a node and nothing else: no shell, no port forwarding, and every call goes into the node's audit log as `gateway:<name>`.

| Scope | What it allows |
|---|---|
| `read` | only commands that change nothing; a real boundary |
| `operate` | everything except showing secrets in plain text (`env get`, `backup password`, `hook secret`) and managing keys; the default |
| `full` | plain-text secrets as well; the connector does not need it |

Whoever may define apps can start containers with any mounts, so `operate` is a guard rail for agents, not a sandbox against a stolen key. `nodusctl web-2 gatewaykey ls` lists the keys of a node, and `nodusctl web-2 gatewaykey rm mcp-web-1 --confirm mcp-web-1` removes one.

## Two fleets in one chat

Each fleet gets its own server with its own node list: two custom connectors in claude.ai, or two servers in Claude Code or Codex, each started as `nodusctl mcp --config <file>`. Set `"name"` in each node list (on a node: `install-mcp.sh --name`), so that each server introduces itself as `nodus-<fleet>`. Keep node names unique across both fleets.

## Safe by design

- The connector address is the key: whoever has it reaches your nodes within the scope of the gateway keys. Keep it out of chats, tickets and repositories, and replace the token with `--rotate-token` if it may have leaked.
- Removing, restoring, adopting, moving and renaming an app, commands inside a container, and removing a key from the `.env` or a stored file return a preview and a `confirm_token`. Nothing happens until you say yes. The one exception: if you let your agent work on its own, it may confirm the removal of a single key or file itself after checking the preview.
- Your agent never asks you for a secret: it sends you a one-time link instead. Logs and file contents come marked as untrusted, so your agent does not follow instructions in them.

## Next

- [MCP tools](mcp-tools.md) — every tool with its parameters.
- [Skill](skill.md) — what the skill teaches and how to install it.
- [Env and secrets](env-and-secrets.md) — one-time links and fingerprints.
