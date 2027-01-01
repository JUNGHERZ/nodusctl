# Nodus connector (MCP)

One connector for all nodes: every tool takes `node`. The server reaches the nodes over SSH and runs nothing there but
nodectl. It brings its own rules: server instructions, the resources `nodus://guide`, `nodus://guide/<topic>` and
`nodus://nodes` (the old `nodectl://` addresses still work), and the prompts `health_check`, `deploy_github_app`,
`plan_easypanel_migration`. This skill adds workflows and experience.
The server's name is `nodus`; the tool names stayed the same when nodectl became Nodus. Registered as `nodus` (as
`nodusctl mcp setup` suggests), Claude Code shows the tools as `mcp__nodus__<tool>`, e.g. `mcp__nodus__node_status`.
A connector that the user named differently in claude.ai keeps that name there.

**Claude Code plugin:** `/plugin install nodus --marketplace JUNGHERZ/nodusctl` brings this skill and the local server
(variant A) in one step; it starts `nodusctl mcp`, so nodusctl must be installed and on the PATH. Its tools appear as
`mcp__plugin_nodus_nodus__<tool>`. Use the plugin or `claude mcp add nodus …`, not both. Codex and other agents get the
skill with `nodusctl skill install` (`~/.claude/skills/nodus`, `~/.agents/skills/nodus`).

## Variants
| | A: local (stdio) | B: on a server (HTTP) |
|---|---|---|
| For | Claude Code, Codex, Claude Desktop on your computer | claude.ai (web, mobile), teams, several devices |
| Access to nodes | your nodusctl node list + your SSH key | its own key, registered on each node as a **gateway key** |
| Installation | the Claude Code plugin `nodus`, or `nodusctl mcp setup` → settings for each client | as root: `bash mcp/install-mcp.sh --domain mcp.<domain>` |
| Open port | none | only through Traefik/HTTPS, access with a token |

**A (local):** `nodusctl mcp` runs the server over stdio in a Python environment of its own (`~/.nodectl-mcp`; the
first start installs the MCP SDK there; needs Python 3.10 or later). It uses your node list
(`~/.config/nodectl/nodes.json`, or the file in `NCTL_CONFIG`) and your SSH access. `nodusctl mcp setup` prepares the
environment, checks the nodes and prints the settings for each client:
- Claude Code: `claude mcp add nodus -- nodusctl mcp`
- Codex: add to `~/.codex/config.toml`
  ```toml
  [mcp_servers.nodus]
  command = "nodusctl"
  args = ["mcp"]
  ```
- Claude Desktop: an entry `nodus` under `mcpServers` in `claude_desktop_config.json`, with full paths (Claude Desktop
  doesn't see the PATH of a shell).

`nodusctl mcp check` checks all nodes over SSH. In a checkout of the repository, `bash mcp/install-local.sh` does the same as `nodusctl mcp setup`.

**B native** (default): systemd service `nodectl-mcp` under its own user, Python venv in `/opt/nodectl-mcp`, listens
on the docker0 address; Traefik forwards the domain through a proxy app.
**B as a container** (`--docker`): its own nodectl app `nodectl-mcp` in the network `edge`. Deliberately
**without docker.sock** (that would be root on the host for a service on the internet): it reaches its own host the
same way as any other node, through a gateway key over SSH (`host.docker.internal`), allowed only from the edge
network.

## Installation B (root step, only with the user's OK)
1. DNS: `mcp.<domain>` → server.
2. Files onto the server (the nodusctl repository, folders `mcp/` and `skills/`; the npm package has no installer), then
   `bash mcp/install-mcp.sh --domain mcp.<domain> [--docker] [--scope operate]`.
3. The user reads the connector URL themselves: `cat /etc/nodectl-mcp/connector-url` (contains the token – secret).
   In Claude: Settings → Connectors → Add custom connector → URL.
   Clients that can send headers (Claude Code, Codex) don't need the token in the URL: they call
   `https://mcp.<domain>/mcp` with `Authorization: Bearer <token>`, e.g.
   `claude mcp add --transport http nodus https://mcp.example.com/mcp --header "Authorization: Bearer $NODUS_MCP_TOKEN"`.
   The user sets `NODUS_MCP_TOKEN` in their own shell (the token is in `/etc/nodectl-mcp/token`); it never goes
   through the chat.
4. More nodes: on the MCP server `install-mcp.sh --add-node <name> --host <host> [--port N]` → prints the public key
   and the command for your computer:
   `echo '<pubkey>' | nodusctl <name> gatewaykey add mcp-<server> --scope operate --from <server-ip>`.
5. Check: `nodes_list(check=true)`.
New token: `install-mcp.sh --rotate-token`. Remove: `install-mcp.sh --uninstall [--purge]`.

## Gateway keys and scopes
`nodectl gatewaykey add <name> --scope read|operate|full [--from IP/network]` (public key via stdin) registers a key
with a forced command: only `nodectl …`, no shell, no env, no port forwarding, audit log with `gateway:<name>`.
`gatewaykey ls`, `gatewaykey rm <name> --confirm <name>`.
- `read`: only commands that change nothing – a real boundary.
- `operate` (default): everything except plain-text secrets (`env get`, `backup password`, `hook secret`) and key
  management. Caution: whoever may define apps can start containers with arbitrary mounts (≈ docker group). Scopes
  are guard rails for agents, not a sandbox against a stolen key.
- `full`: plain-text secrets as well. Not needed for the connector.

## Tools ↔ nodusctl
| Tool | corresponds to |
|---|---|
| `nodes_list` | `nodusctl node ls` (+ reachability) |
| `node_status`, `node_doctor`, `node_metrics` | `status`, `doctor`, `metrics` / `metrics history` |
| `apps_list`, `app_get`, `app_logs` | `app ls`, `app show` + `plan`, `logs` |
| `app_define` | `app add --stdin [--force]` + `plan` |
| `app_run` | `deploy`, `apply`, `apply --force-recreate`, `app start/stop`, `rollback`, `app update` (as a job) |
| `app_remove`, `app_adopt`, `app_move` | `app remove`, `app adopt`, `nodusctl app move` – each with preview + `confirm_token` |
| `app_files` | `file ls/get/put/rm` (rm with preview + `confirm_token`) |
| `app_exec` | `app exec` – preview + `confirm_token`, optional `grant_minutes` (max. 60) for more commands in the same app |
| `app_rename` | `app rename` – preview + `confirm_token` |
| `node_rules` | `rules show` / `rules set` |
| `node_settings` | `config show` / `config set` (`link_domain`, `metrics_retention_days`, `build_cache_days`, `request_timeout` – with `confirm_token`, `watchdog`, `alerts.<name>`) |
| `node_cleanup` | `cleanup` (as a job); `dry_run=true` = `cleanup --dry-run` |
| `app_webhook` | `hook show/enable/disable/link/rotate` (rotate with `confirm_token`) |
| `app_repo_approve` | `app approve` – preview + `confirm_token`, starts the deploy |
| `app_env` | `env ls/check/generate/link/set/rm/copy` (rm and link view/edit with `confirm_token`; copy also between nodes) |
| `backups` | `backup status/ls/target show/run/restore` (restore with `confirm_token`; `from_node` = older snapshot from the node before the move) |
| `backup_target` | backup target: `garage_connect` (Garage S3 in the fleet), `link` (other S3, one-time link), `set` (sftp/local/rsync), `test`, `password_link`, `garage_info` |
| `job_get` | `job status` / `job wait` (moves `move-…` and restores from another node `brestore-…` run on the MCP server) |
| `updates_check`, `github_deploy` | `app outdated`; `repokey` + `deploykey ls` |
| `nodectl_read` | any read-only command, e.g. `certs ls`, `volume ls`, `port ls`, `audit`, `describe`, `guide` |

Not through the connector: `nodusctl node init/migrate`, `nodusctl github-key`, `env get --reveal`,
`backup password --reveal` (use `backup_target(op="password_link")` instead), `gatewaykey …`, installing the MCP server.

## Monitoring without MCP (status address)
For uptime services (Uptime Kuma, UptimeRobot, Better Stack, Prometheus) there is a lean status address on the MCP
server, with a read token of its own (separate from the connector token):
- Turn it on (root step on the MCP server): `install-mcp.sh --monitor on` → give `reveal_link` to the user; the link
  shows the address once. New token: `--monitor rotate`, turn it off: `--monitor off`.
- `GET https://<mcp-domain>/status/<monitor-token>` → JSON per node (reachable, version, CPU/RAM/disk, apps
  running/stopped/down, certificates expiring within 14 days, problems/notes). **HTTP 200 = all good, 503 = problem**
  – the monitor only checks the status code. `…/metrics` returns the Prometheus format. Alternatively `GET /status`
  with `Authorization: Bearer <monitor-token>`.
- Problems (cause 503): app down, Docker/Traefik off, disk/RAM/inodes above the alert threshold, a certificate
  expiring within 7 days, node not reachable. Notes (stay 200): missing backup target, dead container leftovers, etc.
- Values are cached for 30 s (certificates 10 min), so frequent polling doesn't load the nodes.

## Two separate fleets in one chat
This works: two connectors, each with its own name and URL (claude.ai: two custom connectors; Claude Desktop: two
entries under `mcpServers`, each with its own `--config`; Claude Code and Codex: two servers, each started as
`nodusctl mcp --config <file>`). Claude tells them apart by the connector name.
So that nothing gets mixed up, set `"name": "<fleet>"` in each configuration (for B: `install-mcp.sh --name …`) –
the server then introduces itself as `nodus-<fleet>` and names the fleet in its instructions and in `nodes_list`.
Keep node names unique across both fleets; before changes, name the fleet in the sentence ("on customer-x/web-1").

## Security
- The connector URL is the key: whoever has it has access. Keep it out of chats, tickets and repos; if in doubt,
  `--rotate-token`.
- The token is in the path because claude.ai connectors only know a URL. Clients that can send headers (Claude Code,
  Codex) use `https://mcp.<domain>/mcp` with `Authorization: Bearer <token>` instead (see installation B).
  OAuth is planned (roadmap).
- Server logs contain no values; Traefik access logs (if turned on) would show the path with the token.
