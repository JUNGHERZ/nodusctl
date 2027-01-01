# Changelog

All notable changes to Nodus are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.1.3] – 2027-01-01

### Fixed

- **Build cache cleanup** no longer waits for builds that do not exist. A cleanup that was cut off leaves layers marked as in use until Docker restarts; the next ones took that for a running build, waited 30 minutes and gave up. Asked to end, the cleanup now finishes its portion first, so that no such marks are left.
- `doctor` no longer reports every app as `Container missing` when Docker does not list its containers for a moment; it says just that.
- `metrics` and `doctor` no longer call a stopped container unhealthy.

## [1.1.2] – 2027-01-01

### Fixed

- **Build cache cleanup** no longer holds up deploys. Docker locks its build cache while it deletes; on a node with 200 GB of cache, 1.1.1 would have kept every new build waiting for an hour or more. The cleanup now deletes in small portions and pauses while an app is being deployed, backed up or moved.

## [1.1.1] – 2027-01-01

### Fixed

- **Build cache cleanup** removed almost nothing on nodes where Docker had been restarted since the builds: of each old build only the top layer went, and the rest counted as fresh again. `nodectl` now picks the unused layers itself and deletes exactly these, so a whole old build goes at once, and `--dry-run` shows the same selection. 1.1.0 also overstated the preview, because it did not see which layers build on which. Update nodes that run 1.1.0.

### Changed

- **One-time links reach the person:** answers with a one-time link now say that the person does not see the output and that the link belongs in the agent's reply, in full, with its purpose and how long it works (`reply_must_contain`). The same goes for previews before a confirmation. This holds for `nodectl`, the MCP server, the skill and the rules for agents on the node.

## [1.1.0] – 2027-01-01

Two things from the first weeks of use: nodes clean up Docker's build cache by themselves, and uploads over slow lines get through.

### Added

- **Build cache cleanup:** every node now deletes the Docker build cache that no build has used for 7 days, every night, two hours before the backup. Many rebuilds, by coding agents for example, had filled disks with it. Images, containers and volumes stay, so `rollback` keeps working. `nodectl cleanup` runs it by hand, `--dry-run` shows the size of the cache and an estimate first, and it waits for running deploys and builds. On Docker before 29.10 with the containerd image store it prunes with `--all`, because these versions wrongly take cache for shared with images and would keep it. When a disk Docker uses is above `alerts.disk_percent`, one cleanup of everything unused for 24 hours runs, at most once a day. The node setting `build_cache_days` changes the limit; 0 turns it off. Over MCP: `node_cleanup` and `node_settings`. Existing nodes get the timer with `nodusctl node update <node>`.
- **Time limit for requests:** `config set request_timeout <seconds>` (10–3600) says how long a client may take to send a request with its body through Traefik. Traefik's default of 60 seconds cut off uploads over slow lines with a `502`. New nodes allow 10 minutes; existing nodes keep their 60 seconds until you set a value. Changing it re-creates Traefik, which interrupts the node's websites for a few seconds, so the command asks for `--confirm traefik`, and the MCP tool `node_settings` shows a preview first. ([#1](https://github.com/JUNGHERZ/nodusctl/issues/1))

### Changed

- `doctor` shows the last build cache cleanup and no longer suggests `docker image prune -a`, which also deletes the images `rollback` needs. Space in images and in the build cache are separate findings.

## [1.0.0] – 2026-12-20

The first public release. Nodus runs Docker apps on Ubuntu servers for AI agents and the people they work for: one program on each node, a client on your computer, an MCP server and a skill. There is no panel: your agent is the interface, and secrets never pass through it.

### Added

- **One JSON object per call:** every command of `nodectl` on a node and of `nodusctl` on your computer answers with `ok`, `data` and `warnings`, or an `error` with a code, a message and a hint. Long steps run as jobs, destructive ones show a preview first and need a confirmation, and `describe` lists all commands with their flags.
- **Nodes:** `nodusctl node init` prepares a fresh Ubuntu 22.04 or 24.04 server with Docker, Traefik and Let's Encrypt, a user of its own, SSH hardening, a firewall and automatic updates. Node rules that agents read first, `status`, `doctor` with fixes, metrics with history and a watchdog.
- **Apps as a file:** each app is a TOML file on the node (or `nodectl.toml` in its repository) and becomes a Compose project: built from a GitHub repository with a Dockerfile, an image, a Compose file, a database, a proxy or a redirect. Domains with SSL, redirects, ports and port ranges, volumes, hooks, start scripts, updates, rollback to an earlier image, `app exec`, renaming, and adopting containers that run already.
- **Deploys from GitHub:** public repositories over HTTPS, private ones with a read-only deploy key. Auto-deploy through a webhook on the app's own domain, with a check every 15 minutes as a safety net, through the Nodus Action, or through a GitHub Action over SSH. Risky parts of an app file from a repository (ports, host folders, privileges) wait for approval.
- **Nodus Action:** `uses: JUNGHERZ/nodusctl/deploy@v1.0.0` deploys from a workflow after the tests it waits for: it sends the commit to the node over HTTPS, follows the deploy and fails the run with the deploy's error code. `nodusctl github connect <node> <app> --action` stores the deploy URL and token in the repository. Any other CI follows a deploy the same way: the node answers a deploy request with an ID, and `GET …/requests/<id>` returns its state.
- **Health check and rollback:** after a deploy of a `dockerfile` or `image` app, the node waits until the new container runs steadily (`[deploy] health_timeout`, 120 seconds). If it doesn't, the version before starts again and the deploy fails with `ROLLED_BACK`; `[deploy] rollback = false` turns this off.
- **Secrets that stay on the node:** people enter values through one-time links; agents see keys and fingerprints, generate random values on the node and copy values between nodes, even into a template such as a database URL, without seeing them.
- **Backups:** restic to S3, SFTP or a local folder, or rsync; database dumps from inside the app's container (MongoDB, PostgreSQL, MySQL, MariaDB); a Garage S3 store on one node as the target of the others, with a bucket and key per node. Backups follow an app to its new node, and older snapshots stay reachable.
- **Moving apps between nodes:** `nodusctl app move` copies the data in two rounds, stops the app briefly, starts it on the target, passes traffic on through the old node until DNS has switched, and switches the DNS records at LuaDNS or OVH. Webhook and backups move along.
- **DNS:** LuaDNS and OVH as providers; `nodusctl dns-ensure` creates the records of new subdomains.
- **Monitoring without a panel:** a status address for Uptime Kuma, UptimeRobot, Better Stack and others (JSON with HTTP 200 or 503) and the same figures for Prometheus.
- **Migration from Easypanel:** inventory, export, import and uninstall as commands, tried on production servers.
- **MCP server:** one connector for all nodes, over stdio on your computer (`nodusctl mcp`, set up with `nodusctl mcp setup` for Claude Code, Codex and Claude Desktop) or over HTTP in a container on a node for claude.ai and teams. It reaches the nodes through SSH gateway keys with the scopes `read`, `operate` and `full`, accepts its token as a bearer header, and offers the skill's topics as resources (`nodus://guide/<topic>`).
- **Skill and plugin:** the skill `nodus` (`skills/nodus/`) teaches Claude Code, Codex and other agents how to run nodes, apps and secrets with Nodus. `nodusctl skill install` copies it for Claude Code and Codex; in Claude Code, the plugin `nodus` brings the skill and the MCP server in one step (`/plugin install nodus --marketplace JUNGHERZ/nodusctl`).
- **npm package:** `npm install -g @jungherz-de/nodusctl` brings `nodusctl` (and its short form `nodus`) with the program for the nodes, the MCP server and the skill; it needs Node.js 20 or later and Python 3.9 or later.
- **Container image** of the MCP server for amd64 and arm64: `ghcr.io/jungherz/nodusctl-mcp`.

### Coming from nodectl

Nodus grew out of nodectl, an internal tool, and continues its version 0.12.

- The client on your computer is now `nodusctl`; in a checkout of the repository `nctl` still works as an alias. The node list stays in `~/.config/nodectl/nodes.json`.
- Every output is in English. Commands, flags, JSON fields and error codes are unchanged.
- On the node, the program, its user, its paths, labels and systemd units keep the name `nodectl`. Nodes set up with nodectl 0.12 keep running and are updated with `nodusctl node update <node>`.
- The MCP server introduces itself as `nodus`, and its resources moved to `nodus://`; the `nodectl://` addresses still work.
- One version for all parts, kept in the file `VERSION`.
- Names, keys and paths given to a command are checked more strictly: a trailing line break no longer passes, and `nodusctl node add` refuses node names that are commands of `nodusctl`, such as `mcp` or `all`.
- `nodusctl node init --existing-host` stops with `NAME_CONFLICT` when a container named `traefik` that Nodus does not manage exists on the server; in nodectl 0.12 this check never matched.
- Moving apps: `handoff_minutes=0` of the MCP tool `app_move` now turns the forwarding off, as `--handoff 0` of `nodusctl app move` does. When a domain has to be switched by hand (no DNS node, a zone the DNS node does not manage, or records it could not read), the old node forwards it for 24 hours instead of 30 minutes.
- The status address answers `/status/metrics` with the monitor token in an `Authorization: Bearer` header too, as `/status` did.
- Removing a key from the `.env` or a stored file over MCP (`app_env` and `app_files` with `op="rm"`) takes two steps now, like the other destructive tools: a preview with a `confirm_token` first, with the key's fingerprint and whether the app needs or generates it, or with the file's mount, size and checksum. In nodectl 0.12 both happened at once. An agent that works on its own may send the second call itself.
- A deploy of a `dockerfile` or `image` app now waits for the new container and rolls back when it doesn't come up; in nodectl 0.12 a deploy ended once Docker had started the container. A container whose health check reports `unhealthy` makes the deploy roll back now; `[deploy] health_timeout = 0` keeps the old behaviour.
- `USAGE` and `FORBIDDEN` always exit with code 2: `nodusctl github connect` without a known repository and `nodectl firewall sync` without root exited with 1.
- A flag a command does not take is `USAGE` before anything runs. nodectl 0.12 ignored it, so a typo such as `--no-firewal`, or `--plan` for `nodusctl app move` (which has no preview), went unnoticed and the command ran. This holds for `nodectl` on the node, the commands `nodusctl` runs itself, the Easypanel migration and the command line of the MCP server, which no longer takes `--rotat` for `--rotate` either. A switch with a value (`--force=no`) is refused too. `--help` after a command shows its entry from `describe` and runs nothing, and the commands of `nodusctl` take `--name=value` as well. The flags that nodectl 0.12 documented, including `env generate --bytes`, still work.

[Unreleased]: https://github.com/JUNGHERZ/nodusctl/compare/v1.1.3...HEAD
[1.1.3]: https://github.com/JUNGHERZ/nodusctl/compare/v1.1.2...v1.1.3
[1.1.2]: https://github.com/JUNGHERZ/nodusctl/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/JUNGHERZ/nodusctl/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/JUNGHERZ/nodusctl/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/JUNGHERZ/nodusctl/releases/tag/v1.0.0
