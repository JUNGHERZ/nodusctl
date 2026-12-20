# Introduction

Nodus runs Docker apps on plain Ubuntu servers, for AI agents and the people they work for. This page names the parts and the words the other pages use, and shows what a call looks like.

## What Nodus does

- **Runs apps** — from a GitHub repository with a Dockerfile, an image, a Compose file, a database, a proxy or a redirect, each behind Traefik with SSL from Let's Encrypt.
- **Deploys on every push** — through a webhook on the app's own domain, with a check every 15 minutes as a safety net, and rolls back to an earlier image in one step.
- **Keeps secrets out of the chat** — people enter values through one-time links; agents see keys and fingerprints.
- **Backs up and moves** — backups with restic or rsync, to S3, SFTP or Garage on another node; an app moves to another node with its data, backups, DNS records and webhook.
- **Watches** — status, `doctor`, metrics with history, a watchdog, and a status address for monitoring services.

There is no panel. Your agent is the interface, and the command line is there for you.

## The parts

| Part | Where | What it does |
|---|---|---|
| **Node** | a server with Ubuntu 22.04 or 24.04 | runs your apps; prepared once with `nodusctl node init` |
| **`nodectl`** | on every node, in `/opt/nodectl` | the only program with logic: app files, `.env` files, deploys, backups, metrics, rules |
| **`nodusctl`** | on your computer | keeps the list of nodes, runs the root steps and the work across nodes, passes every other command on to `nodectl` |
| **MCP server** | on your computer or in a container on a node | one connector for all nodes, for Claude Code, Codex, claude.ai, Open WebUI and other MCP clients |
| **Skill** | `skills/nodus/` in the repository and the npm package, also a Claude Code plugin | teaches your agent the workflows and the rules |

`nodusctl` reaches a node over SSH with your own key. The MCP server reaches it with a **gateway key**: an SSH key that may run nothing but `nodectl` commands of its **scope**, `read`, `operate` or `full`.

## The words

| Word | Meaning |
|---|---|
| **App** | one service on a node, a Docker Compose project of its own |
| **App file** | the TOML file that describes an app; on the node in `/opt/nodectl/apps/<app>.toml`, optionally in the app's repository |
| **Plan** | what a deploy would change, shown before anything changes |
| **Job** | a long step (deploy, backup, move) that runs in the background; you follow it with `job wait` |
| **One-time link** | an HTTPS link that opens once, for a few minutes, to enter or show a value; it goes to a person, never into a chat |
| **Fingerprint** | a short hash of a value (`sha256:…`), enough to compare two values without showing them |
| **Node rules** | what you agree for a node, in your words; agents read them first and give them precedence |
| **Link domain** | the domain under which a node serves one-time links and webhooks, when its own name does not point to it |

## What a call looks like

Every command answers with exactly one JSON object.

```bash
nodusctl web-1 version
```

```json
{"ok": true, "command": "version", "node": "web-1", "data": {"version": "1.0.0"}, "warnings": []}
```

When something fails, `ok` is `false`, and `error` says what happened and what to do:

```json
{"ok": false, "command": "app.show", "node": "web-1",
 "error": {"code": "NOT_FOUND", "message": "App 'shop' is not defined.", "hint": "… or use `app add`"}}
```

The exit code says the same: `0` ok, `1` error, `2` wrong usage, `3` confirmation required. A destructive command without its confirmation stops with `CONFIRM_REQUIRED` and tells you the flag it needs, for example `--confirm shop`. The whole contract is in [JSON contract and errors](json-contract.md).

## What you need

- **Your computer:** macOS or Linux with Node.js 20 or later, Python 3.9 or later and `ssh`.
- **A node:** a fresh server with Ubuntu 22.04 or 24.04, root access by SSH key, and the ports 22, 80 and 443 reachable.
- **An agent, if you like:** Claude Code, Codex, claude.ai, Open WebUI or any other MCP client. Everything works from a terminal too.

## Next

- [Prepare a node](prepare-a-node.md) — install `nodusctl` and set up your first server.
- [Connect your agent](connect-your-agent.md) — the MCP server and the skill.
- [The app file](app-file.md) — describe your first app.
