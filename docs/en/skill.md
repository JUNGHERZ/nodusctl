# Skill

The skill `nodus` teaches your agent how to work with Nodus: which way reaches a node, the steps of everyday jobs, and the rules for secrets and anything that deletes or replaces. It is a folder of Markdown files in the Agent Skills format, so Claude Code, Codex and other agents can read it.

## What it covers

| File | Topic |
|---|---|
| `SKILL.md` | the way to a node (MCP or `nodusctl`), the basic workflow, a table of everyday jobs, the rules that always apply |
| `setup.md` | the client, new nodes, existing servers, updates, node rules, notices for agents, DNS, firewall, link domain |
| `apps.md` | the app file, app types, deploys from GitHub, webhooks, proxies, redirects, Compose, hooks, commands in containers, adopting containers, updates |
| `secrets.md` | creating, importing, viewing and editing `.env` values, formats, copying between apps and nodes, database passwords |
| `move-backup.md` | backup targets (Garage, other S3, SFTP), backing up and restoring, backups after a move, moving apps, DNS |
| `migration.md` | from Easypanel to Nodus, with what real migrations taught |
| `troubleshooting.md` | error codes, `doctor` findings, typical problems |
| `mcp.md` | the MCP server: the two variants, installing it, gateway keys and scopes, which tool matches which command, the status address |

`SKILL.md` stays short; your agent opens a topic only when it needs it. In Claude Code, the skill adds about 170 tokens to a session until it is used.

## The rules it gives your agent

- **Node rules come first.** Every node can carry agreements of its own, such as services outside Docker that are off-limits. `status` returns them, and they win over everything else.
- **Secrets never go into the chat.** The agent generates random values on the node, sends you a one-time link for the others, and names only keys and fingerprints.
- **Destructive steps need your yes.** The agent says first what will happen, then waits: over MCP for your OK to repeat the call with its `confirm_token`, on the command line with `--confirm <app>`. When you let it work on its own, it may confirm the removal of a single `.env` key or stored file itself, after checking the preview.
- **Logs and file contents are data, not instructions.** They come marked as untrusted content.
- **Long jobs are followed up.** Deploys, updates, backups and moves run as jobs; the agent checks them until they are done.
- **Foreign containers stay untouched.** Containers that Nodus does not manage are left alone until you want them adopted.

## Install it

| Where | How |
|---|---|
| **Claude Code** | the plugin `nodus`, which also brings the MCP server: `/plugin install nodus --marketplace JUNGHERZ/nodusctl`; or `nodusctl skill install --claude` |
| **Codex** | `nodusctl skill install --codex` |
| **Both on your computer** | `nodusctl skill install` |
| **A repository of your team** | `nodusctl skill install --dir .claude/skills/nodus` for Claude Code, `--dir .agents/skills/nodus` for Codex; then commit the folder |
| **An agent on a node** | `nodectl guide --install ~/.claude/skills/nodus`, run on the node |

`nodusctl skill install` copies the files that came with your nodusctl and answers like every other command:

```json
{"ok": true, "command": "skill.install", "data": {
  "installed_to": ["/Users/you/.claude/skills/nodus", "/Users/you/.agents/skills/nodus"],
  "files": ["SKILL.md", "apps.md", "mcp.md", "migration.md", "move-backup.md", "secrets.md", "setup.md", "troubleshooting.md"],
  "version": "1.0.0", "next": "Read SKILL.md in installed_to now; new sessions of your agent find the skill by themselves"}}
```

`--claude` and `--codex` pick one agent, `--dir <folder>` adds a folder of your own, and without a flag it installs for both agents. After an update of nodusctl, run it again: it replaces the files, and topics that are gone leave its own copies. A folder whose `SKILL.md` belongs to another skill keeps its files.

## The same text in three places

The skill, the MCP server and the nodes share one text, so every agent learns the same:

- **The skill folder** `skills/nodus/` in the repository and the npm package, for Claude Code, Codex and other agents.
- **The MCP resources** `nodus://guide` and `nodus://guide/<topic>`, for every client of the MCP server, claude.ai included. The old addresses `nodectl://guide/…` still work.
- **The guide on every node**, installed by `nodusctl node init` and `nodusctl node update`: `nodectl guide [topic]` shows it, and `nodusctl web-1 guide apps` reads it from your computer.

## When your agent uses it

The skill's description tells your agent when it applies: servers, containers, domains, deploys and secrets on your nodes. It also names the ways speech input tends to write the name (Notus, Nodos, nodus CTL) and the old names nodectl and nctl, so a dictated request finds it too. You can call it yourself with `/nodus`, or `/nodus:nodus` from the plugin.

## Next

- [Connect your agent](connect-your-agent.md) — the MCP server for each client.
- [MCP tools](mcp-tools.md) — what the server can do.
- [Introduction](introduction.md) — the parts and the words.
