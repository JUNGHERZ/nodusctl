# Prepare a node

A node is an Ubuntu server that runs your apps. This page shows how to install `nodusctl` on your computer, set up a server once with `nodusctl node init`, and keep it up to date. You need root access to the server for this; afterwards your agent can take over.

## What a node needs

| Need | Why |
|---|---|
| A fresh server with Ubuntu 22.04 or 24.04 | the versions Nodus is tested on; `init` refuses systems other than Ubuntu. The Python that comes with Ubuntu (3.10 or 3.12) is enough. |
| Root access by SSH key from your computer | `init` and `node update` log in as root; `nodusctl` never asks for a password. |
| Ports 22, 80 and 443 reachable from outside | SSH; port 80 for Let's Encrypt and the redirect to HTTPS; port 443 for your apps. |
| A DNS name for the server, if you like | for example `web-1.example.com`; it becomes the node's link domain. |

A server that already runs other containers or services can become a node too: `init` checks it first and changes nothing when it finds a conflict. For a server with Easypanel, see [Migrate from Easypanel](migrate-from-easypanel.md).

## Install nodusctl

```bash
npm install -g @jungherz-de/nodusctl
nodusctl version
```

Your computer needs macOS or Linux with Node.js 20 or later, Python 3.9 or later, `ssh` and `scp`. The package brings `nodusctl` and its short form `nodus`, the program for the nodes, the MCP server and the skill. Your list of nodes is kept in `~/.config/nodectl/nodes.json`; the variable `NCTL_CONFIG` points to another file.

## Add the node

```bash
nodusctl node add web-1 --host 203.0.113.10 --email you@example.com
```

| Flag | Meaning |
|---|---|
| `--host` | IP address or DNS name of the server; required. A DNS name that points to the server becomes the link domain. |
| `--port` | SSH port as your computer reaches it, default `22` |
| `--user` | user for everyday commands, default `nodectl`, which `init` creates |
| `--email` | e-mail for your Let's Encrypt account; `init` needs it |

You choose the name, with one rule: it must not be a command of `nodusctl`, or `nodusctl <name> …` could not reach the node. `node`, `app`, `env`, `github`, `github-key`, `garage-connect`, `dns-node`, `dns-ensure`, `all`, `mcp`, `skill`, `version` and `help` are refused with `USAGE`, and so is a name that starts with `-`. Adding a name again replaces its entry. `nodusctl node ls` lists your nodes; `nodusctl node rm web-1` removes one from the list and leaves the server alone.

## Set up the server

```bash
nodusctl node init web-1
```

`init` copies `nodectl` and its setup script to the server and runs them as root. It is safe to run again. Installing Docker takes a while; with `--async` the step goes on in the background, and you follow it with the job ID from the answer:

```bash
nodusctl node init web-1 --async
nodusctl node job web-1 20261220-101500-3f9a1c
```

`node job` waits up to 150 seconds per call (`--wait`) and reports `running`, `done`, `failed` or `lost`, with the answer of `init` in `result`.

### What init sets up

| Part | What happens |
|---|---|
| Packages | installs only what is missing (among them curl, git, ufw, unattended-upgrades, and python3-tomli on 22.04), never upgrades existing packages, and keeps `needrestart` from restarting services |
| Docker | Docker Engine with Compose from Docker's repository, if it is missing |
| User `nodectl` | in the `docker` group, with root's SSH keys; `nodusctl` logs in as this user from now on |
| `/opt/nodectl` | app files, `.env` files, state and the audit log; the program itself in `/usr/local/bin/nodectl` |
| SSH hardening | no passwords, root only with a key (`/etc/ssh/sshd_config.d/10-nodectl.conf`) |
| Firewall | ufw with the SSH ports of the running sshd, 80, 443 and every `--allow-port` |
| Automatic updates | security updates every day with unattended-upgrades |
| Traefik | Traefik v3.6 on ports 80 and 443 in the Docker network `edge`, HTTP redirected to HTTPS, certificates from Let's Encrypt, 10 minutes for a request to arrive ([long uploads](domains-ssl-redirects.md#long-uploads)) |
| Timers | backup every day at 03:15 (inactive until you set a target), cleanup of unused [build cache](monitoring.md#build-cache) two hours earlier, metrics every 5 minutes with 7 days of history, watchdog every 2 minutes |
| Helpers | an image for backups and one-time links; the systemd units `nodectl-hooks` for webhooks and `nodectl-firewall` for sender allowlists |
| Guide and notices | the guide in `/opt/nodectl/skill` (`nodectl guide [topic]`), plus `/AGENTS.md`, a login message and an SSH banner that tell agents on the server to use `nodectl` |
| Link domain | the node's name, if its DNS points to the server |

### Options

| Flag | Effect |
|---|---|
| `--email <address>` | e-mail for Let's Encrypt, if `node add` had none |
| `--existing-host` | for a server that runs other things: leaves the firewall, the SSH configuration and the update settings as they are, and sets no SSH banner |
| `--no-firewall`, `--no-ssh-hardening`, `--no-auto-updates` | leave out one of these parts; `--existing-host` means all three |
| `--allow-port <port>` | keeps a port open in ufw for a service outside Docker, for example `--allow-port 8420`; repeat it for more ports |
| `--ssh-banner`, `--no-ssh-banner` | set or remove the SSH banner; it is on by default unless you use `--existing-host` or `--no-ssh-hardening` |
| `--backup-time <HH:MM>` | time of the daily backup, default `03:15` |
| `--root-user <user>` | log in as this user instead of root and run the steps with `sudo`, which must not ask for a password |
| `--async` | run in the background; follow with `nodusctl node job` |
| `--prepare`, `--during-migration` | only with `--existing-host`, for the [migration from Easypanel](migrate-from-easypanel.md) |

### When init stops

`init` looks at the server first. When it finds one of these, it stops and changes nothing:

| Code | Found | What to do |
|---|---|---|
| `EASYPANEL_DETECTED` | Easypanel runs on the server | [migrate from Easypanel](migrate-from-easypanel.md) first |
| `EXISTING_WORKLOAD` | containers that nodectl does not manage | run with `--existing-host`; those containers stay untouched |
| `NAME_CONFLICT` | a container named `traefik` that nodectl does not manage | rename or remove it |
| `PORT_IN_USE` | port 80 or 443 is taken | on the server, `sudo ss -ltnp` shows the process |
| `HOST_SERVICES_EXPOSED` | services outside Docker listen publicly, and ufw would block them | `--allow-port <port>` for each that must stay reachable, or `--existing-host` or `--no-firewall` |

## Check the node

```bash
nodusctl web-1 status
nodusctl web-1 doctor
```

`status` shows the node (host name, rules, memory, disk, version of `nodectl`), the state of Traefik, the apps, and containers that nodectl does not manage. `doctor` checks Docker, Traefik, certificates, DNS, one-time links, resources, apps and backups, and gives each finding a fix. It changes nothing. On a fresh node without a link domain, the answer looks like this:

```json
{"ok": true, "command": "doctor", "node": "web-1", "data": {"summary": {"fail": 0, "warn": 1, "ok": 4}, "healthy": true,
 "findings": [{"check": "links", "status": "warn", "message": "No domain for one-time links (.env links do not work)",
               "fix": "nodectl config set link_domain auto – or set a DNS record and config set link_domain <domain>"}, …]}, "warnings": []}
```

Over MCP, `node_status` and `node_doctor`. `nodusctl all status` asks every node at once.

## Node rules

Node rules are what you agree for a node, in your words: a service outside Docker that nobody may touch, times for deploys, who to ask. Agents read them first and give them precedence. They appear in `/AGENTS.md`, in the login message, in `status` (`node.rules`) and in `describe`.

```markdown
- Port 8420 belongs to a service outside Docker. Do not touch it.
- Deploy only between 18:00 and 22:00.
```

```bash
nodusctl web-1 rules set < rules.md         # Markdown, at most 4000 characters
nodusctl web-1 rules show
nodusctl web-1 rules clear --confirm rules
```

Over MCP, `node_rules`.

## The link domain

One-time links, and the webhooks of apps without a domain of their own, need a domain that points to the node. `init` and `node update` take the node's name when its DNS points to the server: the `--host` of `node add` if it is a DNS name, otherwise the server's host name. If there is none, `doctor` warns, and you set the domain yourself:

```bash
nodusctl web-1 config set link_domain web-1.example.com   # a name whose DNS points to the node
nodusctl web-1 config set link_domain auto                # try the node's own names again
nodusctl web-1 config set link_domain off
```

If the name does not point to the node yet, the answer carries the warning `LINK_DOMAIN_DNS`. `nodusctl web-1 config show` lists the settings. Over MCP, `node_settings`.

## Update a node

Update `nodusctl` first, then each node:

```bash
npm install -g @jungherz-de/nodusctl
nodusctl node update web-1
nodusctl all version
```

`node update` runs as root. It installs the new `nodectl` and keeps the previous one as `/usr/local/bin/nodectl.prev`, renews the guide, the notices and the systemd units for webhooks, sender allowlists and the build cache cleanup, and checks the link domain. It does not touch Docker, Traefik, ufw or your apps. The SSH banner stays as it is unless you add `--ssh-banner` or `--no-ssh-banner`. Nodes set up with nodectl 0.12 are updated the same way. Over MCP, `nodes_list` with `check=true` shows the version of every node.

## Gateway keys

`nodusctl` reaches a node with your own key, as the user `nodectl`. An MCP server on a node, or another automation, uses a gateway key instead: an SSH key that may run nothing but `nodectl` commands of its scope.

| Scope | May run |
|---|---|
| `read` | commands that only read, such as `status`, `doctor`, `logs`, `app show`, `plan` and `metrics` |
| `operate` | everything except the three commands that show a secret in plain text: `env get`, `backup password`, `hook secret`; the default |
| `full` | those three as well |

No gateway key may manage gateway keys or run a root step such as `node init`, `node update` or `node migrate`.

```bash
nodusctl web-1 gatewaykey add mcp-web-2 --scope operate --from 198.51.100.20 < mcp-web-2.pub
nodusctl web-1 gatewaykey ls
nodusctl web-1 gatewaykey rm mcp-web-2 --confirm mcp-web-2
```

[Connect your agent](connect-your-agent.md) shows how the MCP server gets its keys.

## Next

- [Connect your agent](connect-your-agent.md) — the MCP server and the skill.
- [The app file](app-file.md) — describe your first app.
- [Backups and Garage](backups.md) — give the node a backup target.
