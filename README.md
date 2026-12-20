
<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/logo/nodusctl-logo-dark.svg">
    <img src="brand/logo/nodusctl-logo.svg" alt="Nodus (nodusctl)" height="64">
  </picture>
</h1>

**🇬🇧 English** · [🇩🇪 Deutsch](README.de.md)

[![Version](https://img.shields.io/badge/version-1.0.0-13798C)](CHANGELOG.md) [![License](https://img.shields.io/badge/license-Apache--2.0-0B2545)](LICENSE) ![Ubuntu](https://img.shields.io/badge/Ubuntu-22.04%20%7C%2024.04-E95420?logo=ubuntu&logoColor=white) ![Python](https://img.shields.io/badge/python-%E2%89%A53.10-3776AB?logo=python&logoColor=white) ![Node.js](https://img.shields.io/badge/node-%E2%89%A520-339933?logo=node.js&logoColor=white) ![MCP](https://img.shields.io/badge/MCP-stdio%20%7C%20HTTP-2EC4B6)

*Nodus* is Latin for knot (say NO-dus) and the root of the English *node*, which is what it looks after: the nodes of your fleet. It is also the knot that keeps a ship at the quay. Nodus moors your apps safely on your servers, and your AI agent is the pilot that brings them there.

**The server panel without the panel.** Nodus runs your Docker apps on plain Ubuntu servers: Traefik and SSL, DNS, backups, moves between nodes, metrics. Your AI agent operates it through MCP or the command line, and secrets never touch the model.

[Website](https://nodusctl.dev) · [Docs](docs/en/introduction.md) · [Skill](skills/nodus/SKILL.md) · [Changelog](CHANGELOG.md)

## ✨ Features

- 🤖 **Built for agents** — every answer is one JSON object with error codes and hints; a skill teaches your agent the workflows, long steps run as jobs it can follow, and the command line is there for the moment you want to type yourself
- 🔐 **Secrets stay out of the chat** — values arrive through one-time links and show only as fingerprints; agents generate random values and copy values between nodes without seeing them, and anything destructive needs a preview and your yes
- 🚀 **Push to deploy** — a GitHub webhook on the app's own domain deploys every push, with a check every 15 minutes as a safety net, or the Nodus Action deploys after your tests and reports in the run; a version that doesn't come up is rolled back by itself
- 🧳 **Moves in one step** — `nodusctl app move` takes an app to another node with its data; its backups, its DNS records at the provider and its webhook follow, and the app is away for seconds
- 🧱 **The whole stack** — Traefik with Let's Encrypt and redirects, DNS at LuaDNS and OVH, restic to S3, SFTP or a Garage bucket per node, database dumps, firewall allowlists, updates, and adopting containers that run already
- 📈 **Monitoring without a panel** — metrics with history and a watchdog on every node, `doctor` with fixes, and one status address for Uptime Kuma, UptimeRobot, Better Stack or Prometheus
- 🪶 **Light by design** — no panel, no central database, nothing of its own to patch: one program per node, written in Python with its standard library alone, reached through an SSH gateway
- 🚚 **Leave Easypanel in one step** — the migration is a built-in command, proven on six production servers: apps, domains, volumes and env files included
- 🧑‍💻 **From vibe-coded to live** — Claude Code and Codex speak MCP and read the same `SKILL.md`: the agent that wrote your app deploys it from the same session, and logs and metrics come back there

## How it works

You describe an app in an **app file**: where its code or image comes from, its domains, ports and volumes, and the `.env` keys it needs. On each **node**, a plain Ubuntu server, the program `nodectl` turns the file into a Docker Compose project behind Traefik with SSL from Let's Encrypt, and keeps it running: deploys, backups, metrics, a watchdog.

Your **agent** gets there in one of three ways: through the **MCP server** (Claude Code, Codex, claude.ai, Open WebUI), through `nodusctl` in a terminal, or guided by the **skill** that teaches both. All of them speak the same **contract**: every call answers with one JSON object, and with an error code and a hint when something fails.

The way into a node is SSH. `nodusctl` uses your own key; the MCP server uses a **gateway key** that may only run `nodectl` commands of its scope: `read`, `operate` or `full`. Root is needed only to prepare or update a node, and only from your computer.

**Secrets** take a path of their own: you enter them through a one-time link, straight onto the node, and the agent sees keys and fingerprints. Whatever deletes, restores or moves data shows a preview first and goes ahead only with your confirmation.

## 🏢 For companies (B2B)

Nodus is made for agencies, software teams and companies that run their apps on their own servers and want their AI agents to operate them safely, without a panel to run and secure.

- 🔒 **Your servers, your data** — apps, `.env` files, backups and logs stay on your servers; Nodus has no cloud service and no central database. Any Ubuntu 22.04 or 24.04 server will do, at any hosting provider or in your own data center.
- 🛡️ **Agents with guard rails** — scoped keys, previews and confirmations, node rules your agents read first, and an audit log on every node.
- 💸 **No license fee, no seats** — open source under the Apache License 2.0; you pay for your servers and nothing else.
- 🔁 **Quick to switch** — the migration from Easypanel is a command, and apps that already run in Docker are adopted with their data.
- 🧩 **Standard parts** — Docker Compose, Traefik, Let's Encrypt, restic, rsync and Garage: nothing proprietary to get stuck in.

### 🎯 Typical use cases

- **Agencies hosting their customers' apps** — a few servers with dozens of apps; the agent deploys, updates, backs up and moves them, and no customer's key passes through a chat.
- **From the coding session to production** — an app built with Claude Code or Codex goes live from the same session, with its domain, SSL, backups and auto-deploy.
- **Leaving Easypanel** — migrate one server after the other, keep domains and data, and uninstall the panel.
- **Spreading the load** — the agent reads the metrics of every node and moves apps to where there is room.
- **Backups across nodes** — one node runs Garage, the others back up to it with a bucket and key each; an app that moves keeps its history.

### ⚖️ Nodus compared with panels

| | Easypanel · Coolify · Dokploy | Nodus |
|---|---|---|
| **Operated by** | ⚠️ a web panel, MCP added on top | ✅ your agent first, the command line as fallback |
| **Secrets** | ⚠️ an API token in the agent's hands | ✅ one-time links, fingerprints only |
| **Moving an app** | ⚠️ Coolify and Dokploy move apps with their volumes; DNS and backups by hand | ✅ one step: data, backups, DNS records at the provider and the webhook move along |
| **Deploys** | ✅ webhooks and CI from the panel | ✅ webhook with a safety-net check, the Nodus Action after your tests, automatic rollback |
| **Monitoring** | ⚠️ dashboards in the panel | ✅ a status address for Uptime Kuma and the like, and Prometheus |
| **Your upkeep** | ❌ run and secure the panel | ✅ nothing beyond the nodes |
| **Vibe coding** | ⚠️ MCP access | ✅ skill, MCP, and logs and metrics back in the session |

**Consulting and implementation:** **Jungherz GmbH** helps with setting up nodes, moving from a panel, connecting your agents and running it all, and trains your team. Open an issue in this repository to get in touch.

## Architecture

<p align="center"><img src="docs/assets/nodus-architecture.svg" alt="Nodus' architecture: agents in Claude Code, Codex, claude.ai or Open WebUI reach the nodes through nodusctl or the MCP server, over SSH with your key or a gateway key of the scope read, operate or full. On every node nodectl runs the apps with Docker, Traefik and Let's Encrypt and keeps their .env files, state and audit log; people enter secrets through one-time links, GitHub webhooks start deploys, backups go to Garage on another node, and monitoring services read a status address." width="900"></p>

`nodectl` on every node is the only program with logic: it holds the app files, `.env` files, state and audit log, and drives Docker and Traefik. `nodusctl` on your computer keeps the list of nodes, runs the root steps and the work across nodes, such as moves, copies of values and backups to another node. The MCP server is a thin translation of the same commands into tools, run on your computer or in a container on a node. In detail: [SPEC.md](SPEC.md).

## 🚀 Quick start

### Install

```bash
npm install -g @jungherz-de/nodusctl   # nodusctl and its short form nodus
```

Your computer needs Node.js 20 or later, Python 3.9 or later and `ssh` (macOS or Linux). A node needs a fresh Ubuntu 22.04 or 24.04 with root access by SSH key.

### Prepare a node

```bash
nodusctl node add web-1 --host 203.0.113.10 --email you@example.com
nodusctl node init web-1   # once, as root: Docker, Traefik with Let's Encrypt, SSH hardening, firewall, updates
nodusctl web-1 status
```

### Run an app

```bash
nodusctl web-1 app add shop --type dockerfile --repo https://github.com/acme/shop.git \
  --domain shop.example.com --port 3000
nodusctl web-1 env link shop         # a one-time link: you enter the .env values in your browser
nodusctl web-1 plan shop             # what a deploy would change
nodusctl web-1 deploy shop
nodusctl github connect web-1 shop   # deploy on every push (with the GitHub CLI signed in)
nodusctl github connect web-1 shop --action   # or: deploy after your tests, from your workflow
```

### Connect your agent

In Claude Code, the plugin brings the skill and the MCP server in one step; it starts `nodusctl mcp` from your PATH:

```text
/plugin install nodus --marketplace JUNGHERZ/nodusctl
```

Codex gets the skill from nodusctl and the server in `~/.codex/config.toml`:

```bash
nodusctl mcp setup       # prepares the MCP server on your computer, prints the settings for each client
nodusctl skill install   # the skill for Claude Code (~/.claude/skills/nodus) and Codex (~/.agents/skills/nodus)
```

```toml
[mcp_servers.nodus]
command = "nodusctl"
args = ["mcp"]
```

Without the plugin, Claude Code takes the server with `claude mcp add nodus -- nodusctl mcp`.

For claude.ai and for teams, the MCP server runs in a container on one of your nodes, under a domain of its own, and reaches the other nodes through gateway keys; [Connect your agent](docs/en/connect-your-agent.md) shows how. Then ask your agent: *"Deploy github.com/acme/shop on shop.example.com."*

### From the source

```bash
git clone https://github.com/JUNGHERZ/nodusctl.git && cd nodusctl
./nodusctl version
python3 -m unittest discover -s tests   # offline, touches no server
```

## 🛡️ Security

1. **Secrets never pass through the model** — values arrive through one-time links, straight onto the node; agents see keys and fingerprints, generate values on the node and copy them between nodes without seeing them.
2. **Preview, then confirm** — removing, restoring, adopting or moving an app, and commands inside a container, return a preview and a token; nothing happens until you say yes.
3. **Scoped keys** — each connection gets `read`, `operate` or `full` rights through a gateway key that runs nothing but `nodectl` commands of its scope; showing a secret in plain text needs `full`, and root steps run only from your computer.
4. **Logs are data** — output of containers and contents of files reach the agent marked as untrusted content, so text in a log cannot steer it.
5. **Node rules come first** — what you agree for a node shows in `/AGENTS.md`, in the login message and in every status, and agents give it precedence.
6. **Reviewed like code** — risky parts of an app file from a repository (ports, host folders, privileges) wait for your approval.
7. **Signed webhooks** — a deploy webhook needs a valid signature from GitHub and the right branch.
8. **On record** — every change on a node is written to its audit log, with where it came from.
9. **No panel to attack** — no web dashboard, no admin login, no database of its own exposed to the internet.

How to report a vulnerability: [SECURITY.md](SECURITY.md).

## 📚 Documentation

The documentation comes in English and German: [`docs/en/`](docs/en/) and [`docs/de/`](docs/de/), also on [nodusctl.dev](https://nodusctl.dev).

- **Get started** — [Introduction](docs/en/introduction.md) · [Prepare a node](docs/en/prepare-a-node.md) · [Connect your agent](docs/en/connect-your-agent.md)
- **Apps** — [The app file](docs/en/app-file.md) · [Deploy from GitHub](docs/en/deploy-from-github.md) · [Env and secrets](docs/en/env-and-secrets.md) · [Domains, SSL, redirects](docs/en/domains-ssl-redirects.md)
- **Operations** — [Backups and Garage](docs/en/backups.md) · [Moving apps](docs/en/moving-apps.md) · [DNS](docs/en/dns.md) · [Metrics and watchdog](docs/en/monitoring.md) · [Migrate from Easypanel](docs/en/migrate-from-easypanel.md)
- **Reference** — [CLI](docs/en/cli.md) · [MCP tools](docs/en/mcp-tools.md) · [JSON contract and errors](docs/en/json-contract.md) · [Skill](docs/en/skill.md) · [Specification](SPEC.md)
- [CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

## License

Nodus is open source under the [Apache License 2.0](LICENSE), © 2026 Jungherz GmbH. The license does not cover the name Nodus and its logo: see [NOTICE](NOTICE). The fonts in [`brand/fonts/`](brand/fonts/) are under the SIL Open Font License 1.1.
