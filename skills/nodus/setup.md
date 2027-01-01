# Setting up nodes

## The client on your computer
`npm install -g @jungherz-de/nodusctl` (Node.js 20 or later, Python 3.9 or later with `ssh` and `scp`) installs the
commands `nodusctl` and its short form `nodus`. Without npm: run `./nodusctl` from a checkout of the repository.
The node list is `~/.config/nodectl/nodes.json` (`NCTL_CONFIG` picks another file).
Python versions: the client needs 3.9 or later; `nodectl` on the node needs 3.10 or later (standard library only; on
3.10 also `python3-tomli`, which `init` installs); the local MCP server needs 3.10 or later (`mcp.md`).
This skill comes with the package: `nodusctl skill install` copies it for Claude Code (`~/.claude/skills/nodus`) and
Codex (`~/.agents/skills/nodus`), `--claude`, `--codex` or `--dir <folder>` for one place. In Claude Code, the plugin
`nodus` brings the skill and the MCP server in one step (`mcp.md`).

## New server (fresh Ubuntu 22.04 or 24.04)
1. The user needs root access with an SSH key. Different port (port forwarding, external firewall): give the port
   that is reachable **from outside**.
2. `nodusctl node add <name> --host <ip|dns> [--port 22] --email <email-for-lets-encrypt>`. Node names that are
   nodusctl commands (`node`, `mcp`, `all`, `app`, `env`, `github`, `version`, `help`, …) or start with `-` are
   refused.
3. `nodusctl node init <name> --async` → `nodusctl node job <name> <job-id>` until `state: done`.
4. `nodusctl <name> status` and `nodusctl <name> doctor`.

`init` (idempotent, may be repeated) installs only missing packages, upgrades no existing ones and prevents automatic
service restarts by `needrestart`. It sets up: Docker + Compose (only if missing), user `nodectl` (docker group, no
sudo), `/opt/nodectl`, Traefik v3.6 with Let's Encrypt (HTTP challenge), network `edge`, helper image, timers for
backup (daily, inactive without a target), metrics (5 min) and watchdog (2 min). Also – each can be switched off –
ufw (SSH ports from the running sshd configuration, 80, 443), SSH without password login, automatic security updates.
Options: `--backup-time 03:15`, `--no-firewall`, `--no-ssh-hardening`, `--no-auto-updates`, `--allow-port <port>`.

## Existing server with running containers
`init` stops **before** it changes anything when it sees problems:
- `EASYPANEL_DETECTED` → suggest a migration (`migration.md`).
- `EXISTING_WORKLOAD` (foreign containers) → clarify with the user; then `--existing-host`
  (= no changes to firewall, SSH or updates). Foreign containers stay untouched.
- `PORT_IN_USE` (80/443 taken) → who uses them? Only continue after that is clear.
- `NAME_CONFLICT` → a container named `traefik` that nodectl doesn't manage exists already (an existing network
  `edge` is reused).
- `HOST_SERVICES_EXPOSED` → services outside Docker (pm2/Node, NFS, databases …) listen publicly and would be blocked
  by ufw. Clarify with the user: `--allow-port <port>` for each service that must stay reachable, or
  `--existing-host` (the firewall stays as it is).

Afterwards the user can adopt existing containers one by one (`apps.md` → Adopting existing containers).

## Updating
`nodusctl node update <node> [--ssh-banner]` (root): new nodectl (the old one stays as `nodectl.prev`), guide and
notices – without touching Docker, Traefik or the firewall. On production nodes, compare `plan` for each app with the
new version first. Nodes set up with nodectl 0.12 are updated the same way.

## Notices for foreign agents and node rules
Every node points to itself, so that other AI chats or agents use nodectl instead of Docker directly:
- `/AGENTS.md` (also `/root/AGENTS.md`, `/home/nodectl/AGENTS.md`; the file is in `/opt/nodectl/notice/`): rules for
  agents + node rules.
- Login message (MOTD) with a summary and the node rules.
- Optional SSH banner (`--ssh-banner`): appears before the login, also for single SSH commands (stderr) – without the
  node rules, because everyone sees it. nodusctl and the connector hide it.
- `nodectl guide [topic]` returns the guide from the node itself; `nodectl guide --install ~/.claude/skills/nodus`
  installs it for Claude Code. `nodectl describe` contains `for_agents`.
- **Node rules:** `printf '…' | nodusctl <node> rules set` (Markdown, max. 4000 characters), `rules show`,
  `rules clear --confirm rules`. They appear in `/AGENTS.md`, the login message, `status` (`node.rules`) and in the
  connector. Example: "Port 8420 belongs to the release agent (pm2) – don't touch it; don't turn on ufw."
- If root calls `nodectl`, it runs as the user `nodectl` automatically (files keep the right owner).

## After setup
- **Link domain** for one-time links (needed for `.env` through the browser): sets itself up. `init`/`node update`
  take the name under which nodusctl reaches the node (e.g. `node-1.example.com`) if its DNS points to the server
  (with NAT: the same address as a domain for which the server already has a certificate). Otherwise set a DNS record
  and `config set link_domain <domain>` (MCP: `node_settings`); `config set link_domain auto` checks again, `off`
  turns it off.
- Set up a **backup target** (`move-backup.md`), otherwise `status` reports `BACKUP_NOT_CONFIGURED`.
- More settings: `config set alerts.<name> <percent>`, `config set metrics_retention_days 14`,
  `config set build_cache_days 3` (the nightly cleanup of unused build cache; default 7, 0 = off),
  `config set request_timeout 600 --confirm traefik` (long uploads, see `troubleshooting.md`),
  `config set watchdog false`.

## DNS and certificates
- Every domain of an app needs an A/AAAA record pointing to the node. Traefik gets the certificate on the first
  request; port 80 must be reachable from outside. `doctor` checks DNS for each domain.
- View certificates: `certs ls` (days left). If one runs out without being renewed: `doctor` → usually DNS or port 80.
- Let's Encrypt limits: when testing, don't create and delete new domains again and again.

## Firewall and services on the host
Docker ports (`[[port]]`) bypass ufw – that is why `plan` warns with `PORT_PUBLIC`; local only: `127.0.0.1:5432:5432`.
The other way round, ufw blocks connections **from containers to the host** (host-network apps with a domain, proxy
apps pointing to `host.docker.internal`). `doctor` reports this as `app.<app>.route` and names the matching ufw rule
for the edge network.

## Several nodes
`nodusctl node ls` shows all of them. `nodusctl all status` / `nodusctl all metrics` return one combined JSON.
Through the connector, the nodes have the names from its configuration (`nodes_list`); the user connects new nodes
there (`mcp.md`).
