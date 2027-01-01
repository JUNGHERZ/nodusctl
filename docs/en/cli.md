# CLI

`nodusctl` is the command line on your computer. It keeps your list of nodes, runs the root steps and the work across nodes, and passes every other command over SSH to `nodectl` on the node. This page lists every command with its flags, whether it destroys something, and the scope a gateway key needs for it.

## How to call it

```bash
nodusctl <node> <command> [arguments] [flags]   # one node
nodusctl all <command> [arguments] [flags]      # every node in your list
nodusctl <client command>                       # node list, root steps, work across nodes
```

`nodus` is the same program with a shorter name: `nodus web-1 status` does what `nodusctl web-1 status` does. In a checkout of the repository, the old name `nctl` works too.

```bash
nodusctl web-1 status
nodusctl web-1 app show shop
nodusctl web-1 logs shop --tail 100 --since 30m
nodusctl all version
```

Your list of nodes is `~/.config/nodectl/nodes.json`; `NCTL_CONFIG` points to another file. A node lists its own commands, with arguments and flags, with `nodusctl web-1 describe`.

## What every call has in common

- **One JSON object.** Every call prints exactly one JSON object on stdout: `ok`, `command`, `node`, `data` and `warnings`, or `error` when it fails. The exceptions are the stream commands, which keep stdout for data, and `nodusctl mcp`, which speaks MCP. The fields are explained in [JSON contract and errors](json-contract.md).
- **Exit codes.** `0` ok, `1` error, `2` wrong usage, `3` confirmation required.
- **Flags.** A command takes the flags its entry in `describe` lists, as `--name value` or `--name=value`. Any other flag is `USAGE` with exit code `2`, before anything runs; the hint lists the command's flags. `--help` after a command shows its entry and runs nothing.
- **stdin.** When stdin is not a terminal, `nodusctl` passes it through unchanged. Commands that take content read it there: `app add --stdin`, `env set`, `env import`, `file put`, `rules set`, `certs import`, `backup target set --stdin`, `deploykey add`, `gatewaykey add`, `link note` and `app exec --stdin`.
- **`--confirm`.** A destructive command does nothing without `--confirm <name>`. The name is the app, or what the table says: `backup`, `rules`, a provider, a key or a node. Without it, the answer is `CONFIRM_REQUIRED` with exit code `3`, and the hint names the flag.
- **`--async`.** Ten long commands run in the background with `--async`: `deploy`, `apply`, `rollback`, `app update`, `app adopt`, `app exec`, `backup run`, `backup restore`, `cleanup` and `doctor`. The answer carries a job ID. `job wait <id>` waits up to 170 seconds per call, `job status <id>` answers at once, and jobs are kept for 7 days. `--async` on any other command is a `USAGE` error.

```bash
printf 'https://api.example.com' | nodusctl web-1 env set shop API_URL --public-only
nodusctl web-1 app remove shop --confirm shop
nodusctl web-1 deploy shop --async
nodusctl web-1 job wait 20261220-101500-a1b2c3
```

`nodusctl all <command>` runs the command on every node in your list, one after the other and without stdin. The answer holds each node's own answer under the node's name. `ok` is `true` only when every node succeeded, and the exit code is the worst one.

```json
{"ok": true, "command": "all.version",
 "data": {"web-1": {"ok": true, "command": "version", "node": "web-1", "data": {"version": "1.1.0"}, "warnings": []},
          "web-2": {"ok": true, "command": "version", "node": "web-2", "data": {"version": "1.1.0"}, "warnings": []}}}
```

## Scopes

The last column of the node tables names the smallest **scope** a gateway key needs for the command. Scopes don't limit you: `nodusctl` logs in with your own SSH key, which may run every command.

| Scope | What it may run |
|---|---|
| `read` | commands that change nothing; a real boundary |
| `operate` | everything else, except the `full` commands and those marked `–` |
| `full` | also plain-text secrets: `env get`, `backup password`, `hook secret` |
| `–` | nothing, whatever the scope: key management and the internal commands; `guide --install` is refused too |

`operate` is a guard rail, not a sandbox: whoever may define apps may start containers with any mounts. More in [Connect your agent](connect-your-agent.md).

## Client commands

These run on your computer. Root steps (`node init`, `node update`, `node migrate`) log in as root with your SSH key, or as `--root-user` with sudo; everything else talks to `nodectl` as the `nodectl` user. Scopes don't apply here.

| Command | What it does | Important flags | Destructive |
|---|---|---|---|
| `node add <name> --host <ip\|dns>` | Add a node to your list | `--user nodectl`, `--port 22`, `--email <acme-mail>`, `--env KEY=VALUE` | no |
| `node ls` | Your list of nodes | | no |
| `node rm <name>` | Remove a node from your list; the server stays as it is | | no |
| `node init <name>` | Root step: set up a server with Docker, Traefik, `nodectl`, firewall, SSH hardening and automatic updates | `--email`, `--root-user root`, `--existing-host` or `--no-firewall --no-ssh-hardening --no-auto-updates`, `--prepare` or `--during-migration`, `--allow-port N`, `--ssh-banner`, `--no-ssh-banner`, `--backup-time HH:MM`, `--async` | no |
| `node update <name>` | Root step: update `nodectl`, the guide and the hints for agents | `--ssh-banner`, `--no-ssh-banner`, `--root-user` | no |
| `node migrate <name> <step>` | Root step: move from Easypanel; steps `inventory`, `export`, `resume`, `uninstall`, `import` | the step's flags, `--async`; `export` and `uninstall` need `--confirm easypanel` | yes |
| `node job <name> <job-id>` | State of a root step started with `--async` | `--wait 150` | no |
| `github connect <node> <app>` | Auto-deploy with your local `gh`: registers the read key and the webhook; the secret goes straight to GitHub. With `--action`, the Nodus Action deploys after your tests: deploy URL and token go to the repository instead of a webhook | `--repo owner/name`, `--action`, `--poll-only`, `--poll N`, `--replace-url <old URL>` | no |
| `github-key <node> <app>` | Auto-deploy through a GitHub Action over SSH: deploy key and repository secrets | `--repo owner/name` | no |
| `env copy <node>/<app>/<KEY> <node>/<app>[/<NEW_KEY>]` | Copy a value to another app, also on another node, without showing it | `--template '…{url}…'`, `--force` | no |
| `app move <app> --from <node> --to <node>` | Move an app with its data, backups, DNS records and webhook; the source is stopped, not deleted | `--force`, `--keep-source-running`, `--no-presync`, `--no-dns`, `--dns-wait 300`, `--handoff 30` | no, but stops the source |
| `<node> backup ls <app>` | Snapshots, also the older ones on nodes where the app ran before (`data.older`) | | no |
| `<node> backup restore <app> --from-node <old>` | Restore an older backup from the previous node onto this one | `--snapshot <id>`, `--only a,b`, `--host`, `--confirm <app>` | yes |
| `garage-connect <node> --garage <garage-node>` | Back up to Garage S3 on another node, with a bucket and key of its own; keys are piped, the password comes as a one-time link | `--app garage`, `--bucket <name>`, `--force`, `--allow-self`, `--keep-daily N`, `--keep-weekly N`, `--keep-monthly N` | no |
| `dns-node [<name> \| --off]` | Which node holds the DNS provider access; without an argument it shows the current one | | no |
| `dns-ensure <node> <domain,…>` | Point new (sub)domains to the node: creates missing A/AAAA records | `--dry-run` | no |
| `mcp` | Run the MCP server on your computer over stdio | `--config <file>` | no |
| `mcp setup`, `mcp check`, `mcp url`, `mcp version`, `mcp serve --http` | Prepare the server and print the client settings; check every node; show the connector URL (`--rotate` for a new token); version; serve over HTTP | | no |
| `skill install` | Copy the skill `nodus` for Claude Code (`~/.claude/skills/nodus`) and Codex (`~/.agents/skills/nodus`) | `--claude`, `--codex`, `--dir <folder>` | no |
| `version`, `help` | Version and usage of `nodusctl` | | no |

## Node commands

`nodusctl <node> <command>` runs these on the node. Arguments in square brackets are optional.

### Node and status

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `describe` | All commands of this node as JSON | | no | read |
| `version` | Version of `nodectl` | | no | read |
| `status` | Node, Traefik, apps, containers it does not manage, warnings | `--containers` | no | read |
| `audit` | Latest entries of the audit log | `--last N` | no | read |
| `doctor` | Diagnosis with a fix per finding: Docker, Traefik, certificates, DNS, apps, `.env`, backups, resources | `--async` | no | read |
| `cleanup` | Delete build cache that no build has used for `build_cache_days`; images, containers and volumes stay | `--dry-run`, `--async` | no | operate |
| `config show` | Node settings | | no | read |
| `config set <key> <value>` | Set `link_domain` (`<domain>`, `auto`, `off`), `node_domain`, `metrics_retention_days` (1–90), `build_cache_days` (0–365, 0 = no cleanup), `request_timeout` (10–3600 seconds; re-creates Traefik), `watchdog` (`true`, `false`) or `alerts.<name>` (1–100 %) | `--confirm traefik` for `request_timeout` | no | operate |
| `certs ls` | Certificates with expiry date and days left | | no | read |
| `certs import` | Import certificates from an `acme.json` on stdin, for example from Easypanel; Traefik reloads | `--domains a,b` | no | operate |
| `helper build` | Build the helper image (restic, rsync, ssh, python) | | no | operate |

### Apps

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `app ls` | Defined apps | | no | read |
| `app show <app>` | Desired state (the app file), actual state, history | | no | read |
| `app add <app>` | Create an app: the whole app file as TOML on stdin, or a simple one from flags | `--stdin`, `--type`, `--repo`, `--branch`, `--path`, `--image`, `--engine`, `--domain`, `--port`, `--url` (proxy), `--from`, `--to`, `--temporary` (redirect), `--force` | no | operate |
| `app rename <app> <new-name>` | Rename an app: configuration, `.env`, files, keys and routes move along; volumes keep their names, the old host name stays as an alias | `--confirm <app>` | yes | operate |
| `app stop <app>` | Stop an app on purpose; `doctor` and the watchdog then leave it alone | `--reason text` | no | operate |
| `app start <app>` | Start a stopped app again | | no | operate |
| `app remove <app>` | Stop the app and archive its file; volumes stay unless `--purge-volumes` | `--confirm <app>`, `--purge-volumes` | yes | operate |
| `app adopt <container>` | Take over a running container; without `--confirm` only a preview; data stays, rolls back on errors | `--name <app>`, `--dry-run`, `--confirm <app>`, `--async` | yes | operate |
| `app adopt-cleanup <app>` | Delete the old container kept after a successful adoption | `--confirm <app>` | yes | operate |
| `app exec <app> -- <command…>` | Run a command, or a script from stdin, in the container; values from the `.env` are removed from the output | `--confirm <app>`, `--service`, `--user`, `--workdir`, `--oneoff`, `--timeout SEC` (max 3600), `--stdin` (max 1 MB), `--async` | yes | operate |
| `app outdated [app]` | Newer images? Digest comparison and newer version tags (Docker Hub, ghcr, lscr, …) | | no | read |
| `app update <app>` | Update the image: backup first, then restart | `--tag <version>`, `--no-backup`, `--force`, `--skip-hooks`, `--async` | no | operate |
| `app approve <app>` | Approve the ports, host folders and privileges the app file in the repository asks for; without `--confirm` only a preview; a waiting deploy then starts | `--ref <sha>`, `--confirm <app>` | yes | operate |

### Deploys

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `plan <app>` | What an `apply` would change, without changing anything | | no | read |
| `apply <app>` | Bring the app to its desired state; builds only when there is no image yet | `--force-recreate`, `--skip-hooks`, `--async` | no | operate |
| `deploy <app>` | Fetch the latest version (or `--ref`), build, run the hooks, roll out | `--ref <sha\|branch\|tag>`, `--skip-hooks`, `--async` | no | operate |
| `rollback <app>` | Back to the previous image, or to `--to <sha>`; hooks only with `--with-hooks` | `--to <sha>`, `--with-hooks`, `--async` | no | operate |
| `logs <app>` | Container logs | `--tail N`, `--since 10m` | no | read |
| `hook show [app]` | Auto-deploy: webhook URL, branch, polling, latest deliveries; without an app, all apps | | no | read |
| `hook enable <app>` | Turn on auto-deploy: webhook plus a check every 15 minutes, or polling only | `--poll MINUTES`, `--poll-only` | no | operate |
| `hook disable <app>` | Turn off auto-deploy; manual deploys still work | | no | operate |
| `hook link <app>` | One-time link for a person: webhook URL and secret to enter in GitHub | `--ttl MIN` | no | operate |
| `hook secret <app>` | Webhook secret in plain text, for a pipe to GitHub | `--reveal`, `--confirm <app>` | yes | full |
| `hook rotate <app>` | New webhook secret; enter it in GitHub afterwards | `--confirm <app>` | yes | operate |

### Env and secrets

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `env ls <app>` | Keys with length and fingerprint; values that are not secret (URLs, switches) in plain text | | no | read |
| `env check <app>` | Missing keys, from `.env.example`, `[env] required` and the database engine | | no | read |
| `env set <app> [KEY]` | Set values, from stdin only: one value for `KEY`, or `KEY=VALUE` lines | `--allow-empty`, `--template '…{}…'` (`{url}` = URL-encoded), `--public-only` | no | operate |
| `env import <app>` | Import a whole `.env` file from stdin, merged or replaced | `--replace`, `--dry-run` | no | operate |
| `env generate <app> <KEY>` | Create a random value without printing it | `--format base64url\|base64\|hex\|alnum\|uuid`, `--length N`, `--prefix sk_`, `--force` | no | operate |
| `env copy <from-app> <KEY> <to-app> [NEW_KEY]` | Copy a value to another app on this node without showing it | `--as NEW_KEY`, `--template '…{url}…'`, `--force` | no | operate |
| `env link <app> [KEY]` | One-time link: enter one value (`KEY`), paste a whole `.env` (no `KEY`), show or edit the values | `--ttl MIN`, `--replace`, `--view --confirm <app>`, `--edit --confirm <app>` | no | operate |
| `env rm <app> <KEY>` | Delete a key | `--confirm <app>` | yes | operate |
| `env get <app> <KEY>` | A value in plain text, for emergencies; audited | `--reveal`, `--confirm <app>` | yes | full |
| `link note` | One-time link that shows a text from stdin once, such as a URL with a token | `--title …`, `--ttl MIN` | no | operate |

### Files and volumes

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `file ls <app>` | Stored files | | no | read |
| `file get <app> <name>` | Content of a stored file | | no | operate |
| `file put <app> <name>` | Store a file from stdin, such as a config file or start script; mounted read-only | `--mount /path`, `--mode 755` | no | operate |
| `file rm <app> <name>` | Remove a file | `--confirm <app>` | yes | operate |
| `volume ls [app]` | Volumes with size; orphaned `nc-*` volumes | | no | read |
| `volume add <app> <name>` | Add a volume to the app file | `--mount /path`, `--bind /host/path`, `--no-backup` | no | operate |
| `volume rm <app> <name>` | Remove a volume from the app file; deletes the data only with `--purge` | `--confirm <app>`, `--purge` | yes | operate |

### Ports and firewall

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `port ls [app]` | Published ports, public or local only | | no | read |
| `port add <app> <spec>` | Publish a port: `[127.0.0.1:]HOST:CONTAINER[/udp]`, also ranges such as `10000-10100:10000-10100/udp` | `--allow-from net[,net]` (IPv4 only) | no | operate |
| `port rm <app> <published>` | Remove a port | `--confirm <app>`, `--protocol udp` | yes | operate |
| `firewall show` | Allowed sources of the ports (`allow_from`): the desired state and what the root service has set | | no | read |

### Backups and Garage

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `backup target show` | Backup target, without secrets | | no | read |
| `backup target set` | Set the target; credentials as `KEY=VALUE` lines on stdin | `--type s3\|sftp\|local\|rsync`, `--repository …`, `--target user@host:/path`, `--port N`, `--stdin`, `--keep-daily N`, `--keep-weekly N`, `--keep-monthly N`, `--include-env` | no | operate |
| `backup target link` | Set an S3 target; a person enters the keys through a one-time link | `--type s3`, `--repository s3:https://…/bucket`, `--region …`, `--keep-daily N`, `--keep-weekly N`, `--keep-monthly N`, `--ttl MIN` | no | operate |
| `backup target test` | Check the connection, create the repository if needed | | no | operate |
| `backup password-link` | One-time link that shows the backup password to a person, for their password manager | `--ttl MIN` | no | operate |
| `backup password` | Backup password in plain text | `--reveal`, `--confirm backup` | yes | full |
| `backup run [app…]` | Back up all or some apps: database dumps, volumes, app file, `.env` | `--all`, `--no-prune`, `--async` | no | operate |
| `backup status` | Last run per app | | no | read |
| `backup ls [app]` | Snapshots; for an app also where older snapshots are (`origins`) | `--all-hosts`, `--host <host>`, `--until <iso>` | no | read |
| `backup restore <app>` | Restore an app from a snapshot; overwrites volumes and the database | `--confirm <app>`, `--snapshot <id\|latest>`, `--only vol1,dump`, `--stream`, `--async` | yes | operate |
| `backup origin <app>` | Nodes the app ran on before, where older backups are | `--stdin` (add to the list) | no | operate |
| `backup export <app>` | A snapshot as a tar stream on stdout, for a restore on another node | `--stream`, `--snapshot <id\|latest>`, `--host <host>`, `--until <iso>` | no | operate |
| `garage info` | Garage S3 on this node: endpoint, region, buckets, without secrets | `--app <name>` | no | read |
| `garage grant <node>` | Bucket `nodectl-<node>` and a key only for it, streamed into `backup target set --stdin` on the other node | `--stream`, `--app <name>`, `--bucket <name>` | no | operate |
| `garage revoke <node>` | Disconnect a node: delete its key; with `--delete-bucket` also the empty bucket | `--confirm <node>`, `--app <name>`, `--bucket <name>`, `--delete-bucket` | yes | operate |

### Moves and sync

`nodusctl app move` and the MCP tool `app_move` call these; you rarely need them yourself.

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `app sync-plan <app>` | Which volumes a move can copy ahead with rsync | | no | read |
| `app export <app>` | The app as a tar stream on stdout: configuration, `.env`, files, volumes, dump, certificates | `--stream`, `--stop`, `--skip-volumes a,b`, `--config-only` | no | operate |
| `app import <app>` | Restore an `app export` stream from stdin and start the app | `--stream`, `--force`, `--presynced a,b`, `--no-start` | no | operate |
| `app handoff <app>` | After a move: forward the domains of the stopped app to the new node for a while; ends by itself | `--to-ip x`, `--minutes 30`, `--off` | no | operate |
| `app sync-abort <app>` | Remove what an aborted move left on the target | | no | operate |

### DNS

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `ips` | Public IP addresses of this node | | no | read |
| `dns provider add <name>` | Set up a DNS provider (LuaDNS, OVH): one-time link for the credentials | `--type luadns\|ovh`, `--endpoint eu\|ca\|us` (OVH), `--ttl MIN` | no | operate |
| `dns provider ls` | Configured providers, access check, zones | | no | read |
| `dns provider rm <name>` | Remove a DNS provider | `--confirm <name>` | yes | operate |
| `dns show` | A, AAAA and CNAME records of domains at the configured providers | `--domains a,b` | no | read |
| `dns ensure` | Create missing A/AAAA records for new (sub)domains; existing records stay | `--domains a,b`, `--to-ip x,y`, `--ttl N`, `--dry-run` | no | operate |
| `dns switch` | Switch A/AAAA records from `--from-ip` to `--to-ip` | `--domains a,b`, `--from-ip x,y` or `--any-from`, `--to-ip x,y`, `--ttl N`, `--dry-run` | no | operate |
| `dns ttl` | Set the TTL of the A/AAAA records, for example 60 before a planned move | `--domains a,b`, `--ttl N` (0 = zone default, OVH) | no | operate |

### Metrics and jobs

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `metrics [app]` | Resource usage in schema `nodectl.metrics/v1`: CPU, RAM, swap, disks and network of the host, and each container | `--interval SEC`, `--volumes` | no | read |
| `metrics history [app]` | History as time series with minimum, maximum and average | `--since 6h\|7d`, `--points N` | no | read |
| `job status <job>` | State of a background job (`running`, `done`, `failed`, `lost`) with its result | | no | read |
| `job wait <job>` | Wait for a job, at most 170 seconds per call | `--timeout SEC` | no | read |
| `job ls` | Latest jobs | `--last N` | no | read |

### Rules, guide and notices

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `rules show` | Node rules | | no | read |
| `rules set` | Set the node rules from stdin (Markdown); they show in `/AGENTS.md`, the login message and `status` | | no | operate |
| `rules clear` | Delete the node rules | `--confirm rules` | yes | operate |
| `guide [topic]` | The guide (the skill) on this node; `--install DIR` copies it, for example to `~/.claude/skills/nodus` | `--install DIR` | no | read |

The notices themselves (`/AGENTS.md`, login message, SSH banner) are written by the internal command `notice`.

### Gateway and deploy keys

| Command | What it does | Important flags | Destructive | Scope |
|---|---|---|---|---|
| `gatewaykey add <name>` | Register a gateway key (public key on stdin) that may run only `nodectl` commands of its scope | `--scope read\|operate\|full` (default `operate`), `--from IP/net,…` | no | – |
| `gatewaykey ls` | Registered gateway keys with their scope | | no | – |
| `gatewaykey rm <name>` | Remove a gateway key | `--confirm <name>` | yes | – |
| `deploykey add <app>` | Register a public key (stdin) that may only run `deploy <app>` | | no | operate |
| `deploykey ls` | Registered deploy keys | | no | read |
| `deploykey rm <app>` | Remove the deploy keys of an app | `--confirm <app>` | yes | operate |
| `repokey <app>` | Create a read-only key for a private repository; prints only the public half | | no | operate |

### MCP

The MCP server has no commands of its own on a node: it runs the commands above, through a gateway key or your own SSH access. You start it with `nodusctl mcp` (see the client commands); its tools are in [MCP tools](mcp-tools.md).

### Internal commands

`nodectl` calls these itself, from timers, containers or during a move. No gateway key may run them, and you don't need them.

- `ssh-gateway` — the forced command of a gateway key; checks every command against the key's scope.
- `ssh-deploy` — the forced command of a deploy key; runs only `deploy <app>`.
- `link-serve`, `hook-serve` — serve one-time links and receive webhooks, each in a container.
- `hook run` — systemd: picks up received webhooks and deploys.
- `notice` — rewrites `/AGENTS.md`, the login message and the SSH banner.
- `watchdog` — timer: restarts unhealthy containers and recreates missing ones, at most three times an hour per app.
- `metrics record` — timer: stores a sample every 5 minutes.
- `firewall sync` — root, systemd: sets the iptables rules (`DOCKER-USER`) for `allow_from`.
- `env export` — the pipe behind `env copy` across nodes; refuses a terminal.
- `app sync-send`, `app sync-recv`, `app sync-start` — the rsync copy and the start on the target during `app move`.

## Next

- [JSON contract and errors](json-contract.md) — the answer, the exit codes and every error code.
- [MCP tools](mcp-tools.md) — the same work as tools for your agent.
- [Prepare a node](prepare-a-node.md) — `node add` and `node init` step by step.
