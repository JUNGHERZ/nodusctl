# Nodus – Specification (1.1.3)

A lightweight tool to run Ubuntu nodes with Docker – built to be operated by AI agents (and by humans through an
agent), not by humans at a terminal.

Nodus consists of the client `nodusctl` on your computer, the agent `nodectl` on every node, the MCP server
`nodectl-mcp` and the skill `nodus`. On the nodes, the names stay `nodectl` (program, user, paths, labels, systemd
units, webhook path, metrics schema): they are a stable interface.

## 1. Design principles

| Principle | Implementation |
|---|---|
| JSON contract | Every output is exactly one JSON object on stdout. No colors, no prompts, no progress bars. |
| Declarative | Every app is a file `apps/<name>.toml` (desired state). `plan` shows the difference, `apply` makes it real. |
| Idempotent | Every command may be repeated as often as needed. |
| Self-describing | `nodectl describe` returns all commands with their arguments as JSON. The skill and the MCP server stay thin. |
| Guard rails | Destructive commands require `--confirm <app>`. Every change goes into the audit log. |
| No secrets in plain text | Values only via stdin or a one-time link, output only as fingerprints (see section 6). |

## 2. Architecture

```
Human/agent ──► skill ──► nodusctl (local) ──────────────SSH──────────────┬──► nodectl (node) ──► Docker / Traefik
Human/agent ──► MCP connector ──► nodectl-mcp ──SSH (own or gateway key)──┤
GitHub Action ────────────────────SSH (forced command)────────────────────┘
```

- **nodusctl** (local): keeps the node list (`~/.config/nodectl/nodes.json`; `NCTL_CONFIG` sets another file), runs
  the root steps (`node init`, `node update`, `node migrate`) and the work across nodes (`app move`, `env copy`,
  `garage-connect`, `backup restore --from-node`), and passes every other command to `nodectl` via SSH.
  Install it with `npm install -g @jungherz-de/nodusctl` (needs Node.js 20+, Python 3.9+ and `ssh`/`scp`;
  commands `nodusctl` and `nodus`), or run `./nodusctl` from a repo checkout, where `nctl` still works as an alias.
  `nodusctl node add` refuses node names that are nodusctl commands (`node`, `mcp`, `all`, `app`, `env`, `github`,
  `version`, `help`, …).
- **nodectl-mcp** (locally over stdio with `nodusctl mcp`, or on a server over HTTP): one connector for all nodes,
  see section 14.
- **nodectl** (node): a single Python program, standard library only (Python 3.10 or later, on 3.10 also
  `python3-tomli`; Ubuntu 22.04 or 24.04).
- **Skill `nodus`** (`skills/nodus/`): working rules and workflows for agents; the same text is the MCP resource
  `nodus://guide` and `nodectl guide` on every node. `nodusctl skill install` copies it for Claude Code
  (`~/.claude/skills/nodus`) and Codex (`~/.agents/skills/nodus`). The folder is also the Claude Code plugin `nodus`
  (`.claude-plugin/plugin.json`, with the local MCP server), listed in the marketplace `nodusctl` of the repository
  (`.claude-plugin/marketplace.json`).

## 3. Layout on the node

```
/opt/nodectl/
  apps/<app>.toml        desired state per app (can be versioned with git)
  env/<app>.env          secrets per app, mode 600, owned by user nodectl
  state/<app>.json       actual state: deployed ref, restart required, last errors
  src/<app>/             git checkout (build context) or Compose project
  run/<app>/             generated compose.json / override.json, applied.json (for plan)
  keys/                  read keys for private repos (only the public part is printed), dns.json
  files/<app>/           files for bind mounts (file put: start scripts, configs; Easypanel migration)
  links/                 open one-time links (token, app, mode, expiry)
  hooks/                 webhook receiver: conf/ (secret and branch per app), spool/, pending/
  backup/                secrets.env (restic password, S3 keys), ssh/ (backup key), cache/, work/ (staging, restore and move data)
  node.toml              node settings: link_domain, alerts, [backup], …
  traefik/               compose.yml, acme.json, dynamic/ (file provider)
  notice/                AGENTS.md, login message, SSH banner, node rules
  skill/                 the guide (nodectl guide)
  audit.log              JSON lines: who, when, what (never values)
```

System user `nodectl` (group `docker`), login only with an SSH key. Docker network `edge` for everything Traefik
reaches. `NODECTL_ROOT` sets another root directory (for tests).

## 4. App file

```toml
name   = "shop"
type   = "dockerfile"          # dockerfile | image | compose | database | proxy | redirect
aliases = ["shop_web"]         # extra host names in the network edge (default: nc-<app>)
restart = "unless-stopped"     # default; starts again after a reboot
command = ["npm", "start"]     # optional, as are entrypoint, user, working_dir

[source]                        # type = dockerfile | compose
repo   = "git@github.com:acme/shop.git"
branch = "main"
path   = "."                    # build context / Compose folder in the repo
dockerfile = "Dockerfile"
# compose_file = "docker-compose.yml"     # type = compose
# compose_project = "old_name"            # type = compose: old project name, so that the volumes match
# app_file = "nodectl.toml"               # app file in the repo (section 16)

# image  = "ghcr.io/acme/shop:latest"   # type = image
# engine = "postgres:16"                  # type = database (volume "data" + required env added automatically)

[http]
domains = ["shop.example.com", "www.shop.example.com"]   # or domain = "…"
port    = 3000                  # port in the container
# path  = "/api"                # optional PathPrefix
# service = "web"               # type = compose: the service that gets the domain

[env]
required = ["DATABASE_URL", "STRIPE_KEY"]   # in addition to .env.example in the repo

[[volume]]
name   = "uploads"
mount  = "/app/uploads"
backup = true
# type = "bind", source = "/srv/data"     # bind mount instead of a Docker volume
# docker_name = "old_name", external = true

[[port]]                        # directly published port (not HTTP – use [http] for that)
published = 5432
target    = 5432
protocol  = "tcp"
host_ip   = "127.0.0.1"         # default 0.0.0.0 = public (Docker bypasses ufw!)
# allow_from = ["198.51.100.0/24"]   # only these senders, IPv4 (section 16)

[resources]
memory = "512m"
cpus   = 1.5

[healthcheck]
test = ["CMD", "wget", "-qO-", "http://localhost:3000/health"]
interval = "30s"

[deploy]
keep_images = 5                 # for rollback
health_timeout = 120            # seconds until the new container runs steadily; 0 = no check (section 8)
rollback = true                 # the version before starts again if the new one doesn't come up
# trigger = "webhook"           # webhook | poll | manual (section 16)

# Docker options (passed on to Compose; mainly for adopted containers such as Home Assistant/Z-Wave)
# container_name = "homeassistant"        # default nc-<app>; with adopt the old name
# network_mode = "host"                   # host | none | bridge | container:<name>  (then no edge network, [[port]] ignored;
#                                         #  a domain is routed via host.docker.internal:<http.port>)
# networks = ["my-network"]               # extra external Docker networks
# devices = ["/dev/ttyUSB0:/dev/zwave"]   # pass devices through
# privileged = true
# cap_add = ["NET_ADMIN"]; cap_drop = […]; security_opt = […]; extra_hosts = ["x:192.0.2.10"]
# shm_size = "256m"; sysctls = {…}; tmpfs = ["/run"]; group_add = […]; hostname = "…"; init = true; dns = […]
# ulimits = {…}; stop_signal = "…"; stop_grace_period = "…"
# [environment]  TZ = "Europe/Berlin"     # variables that are not secret; secrets belong in .env
# [extra_labels] "com.example.x" = "y"
# [watchdog]     enabled = false          # watchdog off for this app

[hooks]                         # run only for a new version (deploy/apply with a new image/commit)
pre_deploy  = ["npm run migrate"]   # one-off container with the NEW image; error → the old version stays online
post_deploy = "php artisan cache:clear"   # in the freshly started container; error → warning
# service = "web"               # type = compose: the service the hooks run in
# timeout = 900

[[file]]                        # created with `file put`; mounted read-only
name  = "start.sh"
mount = "/nodectl/start.sh"
mode  = "755"
# + entrypoint = ["/nodectl/start.sh"] → own start script; the image's CMD is kept automatically
```

**Redirects:** `[http] redirect_www = true` and `[[redirect]] from = [..], to = "https://target[/path]", permanent = true,
keep_path = true` in any app; `type = "redirect"` for apps that consist of redirects only. Implemented as one Traefik
router per redirect (`redirectRegex` `^https?://[^/]+(.*)` → `target${1}`, service `noop@internal`, resolver `le`) via
the file provider: container apps in `nc-<app>-redirects.yaml` (changes without a restart, `plan`: `update_redirects`),
proxy/redirect apps in `nc-<app>.yaml`. Source domains count for the DNS check and the certificate takeover.

**Proxy apps** forward a domain to a target outside Docker (a device in the LAN, a service on the host, another server):

```toml
name = "home"
type = "proxy"
[http]
domains = ["home.example.com"]
url = "http://192.168.1.10:8123"     # or http://host.docker.internal:8123 for services on this host
# tls_skip_verify = true                # for https targets with a self-signed certificate
```
Implemented via Traefik's file provider (`traefik/dynamic/nc-<app>.yaml`), certificate from Let's Encrypt as for
container apps. `status` checks whether the target answers (`PROXY_TARGET_UNREACHABLE`). Can also be created with
`app add <name> --type proxy --domain … --url …`.

From the app file, nodectl generates one Compose project `nc-<app>` per app (`run/<app>/compose.json`), container
`nc-<app>`, labels `nodectl.app`, `nodectl.ref` and the Traefik labels. With `type = compose` the project's own file stays
unchanged; nodectl lays an override over it (labels, network `edge`, Traefik, autostart for services without a `restart`
rule of their own).

`$` in `command`, `entrypoint`, `healthcheck` is escaped for Compose – the shell in the container sees `$VAR`.
Rules: ports 80/443 belong to Traefik. A published port may be used only once on a node.

**Request timeout:** Traefik cuts off a request that takes longer to arrive, body included, than
`entrypoints.websecure.transport.respondingTimeouts.readTimeout`. The node setting `request_timeout` (10–3600 s, in
`node.toml`) sets it: `init.sh` writes it into `traefik/compose.yml`, 600 on a new node; a node set up before 1.1 has no
value and keeps Traefik's 60 s. `config set request_timeout <s> --confirm traefik` changes the file and re-creates Traefik;
if it does not start, the old file comes back (`APPLY_FAILED`). It refuses (`CONFLICT`) when the file holds options the
running Traefik does not have, because they would go live as well. There is no "never", so that a slow client cannot hold
a connection forever. `status` and `config show` show the value, `doctor` warns when the running Traefik has another one.
All apps are in the network `edge` and reach each other via `nc-<app>` and their `aliases`.

## 5. JSON contract

Success:
```json
{"ok": true, "command": "env.ls", "node": "web-1", "data": { ... }, "warnings": []}
```
Error (exit code ≠ 0):
```json
{"ok": false, "command": "env.rm", "node": "web-1", "error": {"code": "CONFIRM_REQUIRED", "message": "…", "hint": "--confirm shop"}}
```
Exit codes: `0` ok, `1` error, `2` wrong usage, `3` confirmation missing.

Fixed error codes: `USAGE`, `NOT_FOUND`, `CONFIRM_REQUIRED`, `INVALID_KEY`, `DOCKER_UNAVAILABLE`, `CONFLICT`, `INTERNAL`.
Commands add codes of their own (for example `TIMEOUT`, `APPROVAL_REQUIRED`, `BACKUP_FAILED`); `message` and `hint`
say what to do.

Input is validated strictly: app names `[a-z0-9][a-z0-9-]{0,39}`, env keys `[A-Za-z_][A-Za-z0-9_]{0,127}`, domains and
paths against fixed patterns. A trailing newline is rejected.

Flags are checked before anything runs: a command takes the flags its `COMMANDS_TABLE` entry shows (plus `--async` for
the commands in `ASYNC_COMMANDS` and a few in `HIDDEN_OPTIONS`: `backup run --scheduled` of the systemd timer,
`cleanup --scheduled` and `--disk-full` of the timer and the watchdog, `ssh-gateway --scope` of a gateway key's forced
command, `env generate --bytes` as the 0.12 name of `--length`). Any other flag, or a value for a switch (`--force=no`),
is `USAGE`; nothing after `--` is checked (`app exec`). `--help` shows the command's entry from `describe` and runs
nothing. nodusctl checks its own commands the same way (`OWN_OPTIONS`), and so does `migrate-easypanel`. Tests in `tests/test_contract.py` compare the flags the code reads, and the flags nodusctl, the
MCP server and init.sh pass, with what each command takes.

## 6. Secrets (.env)

| Command | Purpose | Output |
|---|---|---|
| `env ls <app>` | show keys | name, length, fingerprint, changed at – **no secret values** (section 13) |
| `env set <app> [KEY]` | set value(s), **only via stdin** | fingerprints |
| `env import <app> [--replace] [--dry-run]` | whole `.env` via stdin: merge (default) or replace | added / changed / removed / still_missing |
| `env generate <app> KEY [--format …] [--length N]` | create a random value without printing it | fingerprint |
| `env check <app>` | compare with `.env.example`, `[env].required`, database engine | `missing`, `extra` |
| `env rm <app> KEY --confirm <app>` | delete a key | – |
| `env get <app> KEY --reveal --confirm <app>` | plain text (emergency, audited) | value |
| `env link <app> …` | one-time link, see below | URL |

**One-time links** use `link_domain`: by default the node's name (`node_domain`, set by nodusctl) if its DNS points to
an address of the node itself, or to the same address as a domain with a certificate on the node (NAT); otherwise
`config set link_domain <domain>|auto|off`. A fixed router `nodectl-links` (`/l/`, noop) lets Traefik fetch the
certificate right away, not only for the first link.

| Call | Form | Used up |
|---|---|---|
| `env link <app> KEY` | one value (password field) | when submitted |
| `env link <app> [--replace]` | paste a whole `.env`: add new keys, overwrite the given ones (with `--replace`: replace the file) | when submitted |
| `env link <app> --view --confirm <app>` | shows all values once | when first opened |
| `env link <app> --edit --confirm <app>` | text field with the current `.env`: change, add, delete | when submitted (opens at most 5 times) |

Technique: a short-lived container (`nodectl/helper`, read-only, without capabilities) behind Traefik at
`https://<link_domain>/l/<token>` (192 bits), expiry `--ttl` 1–60 min (default 15); then it ends by itself.
Values go straight to the node, never through the chat or the model. Audit log entry with `via: link`.
The same mechanism serves `hook link`, `backup target link`, `backup password-link`, `dns provider add` and `link note`.

Fingerprint = `sha256:` + the first 12 hex characters. Every change sets `restart_required`; `apply` puts it into effect.

## 7. Command reference

`nodectl describe` is authoritative. Status 1.1.3:

| Group | Commands | Status |
|---|---|---|
| Meta | `describe`, `version`, `audit` | ✅ |
| Nodes | `nodusctl node add / ls / rm / init`, `nodusctl all …`, `status` | ✅ |
| Apps | `app ls / show / add / remove / stop / start`, `plan`, `apply` | ✅ |
| Deploy | `deploy [--ref] [--skip-hooks]`, `rollback [--to]`, `logs [--tail --since]`, hooks | ✅ |
| Auto-deploy | `hook show / enable / disable / link / secret / rotate`, `app approve`, `nodusctl github connect` | ✅ |
| Configuration | `env ls / set / import / generate / check / copy / rm / get / link`, `config show / set`, `link note` | ✅ |
| Files | `file put / ls / get / rm` | ✅ |
| Volumes | `volume ls / add / rm [--purge]` | ✅ |
| Ports | `port ls / add / rm`, `firewall show`; internal `firewall sync` (root) | ✅ |
| Keys | `repokey`, `deploykey add / ls / rm`, `nodusctl github-key` | ✅ |
| Migration | `nodusctl node migrate <node> inventory / export / resume / uninstall / import` | ✅ |
| Backup | `backup target set / link / show / test`, `backup password`, `backup password-link`, `backup run / ls / status / restore`, `backup origin`, `backup export --stream`, `garage info / grant / revoke`, `nodusctl garage-connect` | ✅ |
| Metrics | `metrics [app] [--volumes]`, `metrics history [app] --since 6h`, `metrics record` (timer) | ✅ |
| Adoption | `app adopt <container> [--name] [--dry-run] --confirm <app>`, `app adopt-cleanup <app>` | ✅ |
| Updates | `app outdated [app]`, `app update <app> [--tag] [--no-backup] [--force] [--skip-hooks]` | ✅ |
| Certificates | `certs ls`, `certs import` (stdin) | ✅ |
| Move | `nodusctl app move <app> --from <a> --to <b> [--force] [--keep-source-running] [--no-presync] [--no-dns] [--dns-wait 300] [--handoff 30]`, `app handoff`; internal `app sync-plan / -send / -recv / -start / -abort`, `app export --stream`, `app import --stream` | ✅ |
| DNS | `dns provider add / ls / rm`, `dns show / switch / ensure / ttl`, `ips`, `nodusctl dns-node`, `nodusctl dns-ensure` | ✅ |
| Diagnosis | `doctor`, `watchdog` (timer), `cleanup [--dry-run]` (timer) | ✅ |
| Gateway | `gatewaykey add <name> --scope read\|operate\|full [--from …] / ls / rm`; internal `ssh-gateway` | ✅ |
| Rename | `app rename <old> <new> --confirm <old>` (volumes reused via `docker_name`, alias `nc-<old>`, rollback on error) | ✅ |
| Container | `app exec <app> --confirm <app> [--service] [--user] [--workdir] [--oneoff] [--timeout] [--stdin] [--async] -- <command>` | ✅ |
| Notices | `rules show / set / clear`, `guide [topic] [--install DIR]`, internal `notice`; `nodusctl node update <node> [--ssh-banner\|--no-ssh-banner]` | ✅ |
| Jobs | `--async` for `deploy, apply, rollback, backup run/restore, app adopt, app update, app exec, cleanup, doctor` → `job status / wait / ls`; root steps: `nodusctl node init/migrate … --async` → `nodusctl node job <node> <id>` | ✅ |
| MCP | `nodusctl mcp [setup / check / url / version / serve --http]` (section 14) | ✅ |

`plan` changes nothing and shows `actions` (build/create/recreate), `changes` (field by field) and warnings
(for example `PORT_PUBLIC`, `ENV_INCOMPLETE`). `apply` establishes the desired state and builds only if no image exists
yet; `deploy` always fetches the latest version. A lock per app prevents parallel operations (`CONFLICT`).

## 8. Auto-deploy via GitHub

There are three ways: a webhook on the node (`nodusctl github connect`, section 16), the Nodus Action over HTTPS after
the repository's tests (`nodusctl github connect --action`, below) or a GitHub Action with a deploy key over SSH:

1. `nodusctl github-key <node> <app> --repo owner/name` creates a key pair locally, registers the public part on the
   node and – with `gh` – creates the secrets `NODECTL_SSH_KEY`, `NODECTL_HOST`, `NODECTL_KNOWN_HOSTS`.
   The private key leaves the computer only towards GitHub.
2. On the node, the key is in `authorized_keys` with
   `command="nodectl ssh-deploy <app>",no-pty,no-port-forwarding,…`.
3. Workflow template: `github/deploy.yml`. The action sends only the commit SHA; everything else is refused.
4. Private repos: `nodectl repokey <app>` returns a public key for GitHub's "Deploy keys" (read only).

**Nodus Action** (`deploy/`: `action.yml` and `index.js`, JavaScript without dependencies, `runs.using: node24`;
template `github/nodus-deploy.yml`, used as `JUNGHERZ/nodusctl/deploy@v<VERSION>`). It POSTs `{"ref": <sha>}` with
`Authorization: Bearer <secret>` to the app's hook URL (only https, except localhost; no redirects followed; four
tries on network errors, 429 and 5xx), then asks `GET <hook URL>/requests/<request>` every `interval` seconds until
a final state or `timeout` (900 s). `done` sets the outputs `state, request, job, ref, image, url, urls` and the step
summary; `failed` and `skipped` fail the step with code, message and hint; `superseded` is a notice. A node older than
1.0 answers without `request`: a warning, the step succeeds. `nodusctl github connect --action` registers the read
key, enables the hook with `--poll 0` (unless `--poll` is given), stores the variable `NODUS_DEPLOY_URL` and the
secret `NODUS_DEPLOY_TOKEN` (`hook secret --reveal` → `gh secret set` via stdin) and turns off active webhooks at
GitHub that point to the same URL (`WEBHOOK_STILL_ACTIVE` if that fails).

**Health check and rollback** (every deploy of a `dockerfile` or `image` app, whatever started it). After `_apply`,
`wait_healthy` reads `docker inspect` every 2 s: `healthy`, or without a health check 10 s running without a restart,
passes; exited or dead, two restarts or `unhealthy` fail with `NOT_RUNNING`; a container not recreated by the deploy
passes at once. `[deploy] health_timeout` (120, 0–3600, 0 = off); still `starting` at the end is the warning
`HEALTH_PENDING`. On failure, with an earlier image that differs (for `dockerfile` still on the node) and
`[deploy] rollback` not `false`: like `rollback` (pin the image and ref, `_apply` without build and hooks), check again,
then `ROLLED_BACK` with `data.rolled_back_to` and `data.failed_version` next to `error`, `state.last_error` and the
audit event `deploy.rolled_back`. If the old version fails too: `NOT_RUNNING` ("failed too"). A `pre_deploy`
migration is not undone. `compose` and `database` apps are not checked.

## 9. Backups

One target per node (`node.toml [backup]`, credentials in `backup/secrets.env` – via `--stdin`, via the one-time link
`backup target link` or piped from a Garage with `garage grant`):

| Type | Example | Versions | Encrypted |
|---|---|---|---|
| `s3` | `--repository s3:https://s3.eu-central-1.amazonaws.com/bucket/node1` + `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` | ✅ restic | ✅ |
| `sftp` | `--repository sftp:u123@u123.your-storagebox.de:/backups/node1 --port 23` | ✅ restic | ✅ |
| `local` | `--repository local:/mnt/backup/restic` | ✅ restic | ✅ |
| `rsync` | `--target u123@host:/backups --port 23` | ❌ latest state only | ❌ (.env only with `--include-env`) |

Flow: `backup target set …` → for SFTP/rsync, register the printed public key at the target →
`backup target test` (creates the restic repository) → **store the password in a password manager**
(`backup password-link` = one-time link, or `backup password --reveal --confirm backup` in a terminal).

**Garage as the target:** Garage (S3, image `dxflrs/garage`) runs as an app on a node, with its admin token as
`GARAGE_ADMIN_TOKEN` in its `.env`. `garage info` (endpoint, region, buckets) and `garage grant <node> --stream`
(creates through the admin API v2 the bucket `nodectl-<node>` and a key for this bucket only – read/write, not
owner – and prints `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION` as KEY=VALUE on stdout;
repeatable). `nodusctl garage-connect <node> --garage <g>` or MCP `backup_target(op="garage_connect")` pipes that into
`backup target set --stdin` on `<node>`, runs `backup target test` and returns a one-time link if a new password was
created. A node is not connected to the Garage on itself (`--allow-self` only on purpose). `--bucket` picks an existing
bucket; `garage revoke <node> --confirm <node> [--delete-bucket]` deletes the key (and the empty bucket).

**Backups follow the app:** `state/backup.json` keeps `origins` per app (node, host name, until when) – written by
nodusctl or the MCP server after `app move` (`backup origin <app> --stdin`, the chain is passed on); right after that,
`backup run <app> --async` runs on the target. `backup ls <app>` returns `origins`; nodusctl and the MCP server query
`backup ls <app> --host <h> --until <t>` there (`data.older`). Restoring from there: `backup export <app> --stream
--host <h> --until <t> [--snapshot <id>]` (old node, tar on stdout) → `backup restore <app> --stream --confirm <app>`
(new node), relayed by nodusctl (`nodusctl <node> backup restore <app> --from-node <old> --confirm <app>`) or by the
MCP server (`backups(op="restore", from_node=…)`). When an app leaves a node (move with `--stop`, `app remove`),
`departed_at` is set; the stopped copy a move leaves behind is no longer backed up; after the retention time (the
longest of keep-daily days, keep-weekly weeks, keep-monthly·31 days), `backup run --all` forgets its snapshots
(`expired`). If the app comes back, this no longer applies. A stopped database: no dump, the volume files raw
(consistent).

**Database inside the app container:** `[backup] dump = "mongo"|"postgres"|"mysql"|"mariadb"` (+ `data_dir`, `port`,
`user`, `password_env`, `uri_env`, `tools_image`, `service`, `keep_raw`). Independent of that, `[backup] exclude =
["/path", …]`: folders in volumes that are never backed up and not touched on restore. `backup run` starts a tools
container with `--network container:<app-container>` (access via 127.0.0.1, credentials from the .env as environment
variables), puts the dump under `meta/dump/` and excludes `data_dir` (restic `--exclude`, rsync `--exclude`).
Restore: volume back without `data_dir` → app starts → wait until writable → load the dump. If the restore leaves out
the dump (`--only`), `data_dir` stays as it is. Not with `network_mode = "host"`. `doctor`: hint `app.<x>.backup`.

`backup run [app…|--all]` backs up one snapshot per app (tags `nodectl`, `app:<app>`, host = node):
app file, `.env`, files, state; volumes with `backup = true`; databases as a dump (`pg_dumpall`, `mysqldump`/`mariadb-dump`,
`mongodump`; Redis raw after `SAVE`) instead of raw files (with `backup_raw = true` raw files as well). With rsync,
owners and permissions are saved in a list and set again on restore. Then retention (`--keep-daily 7 --keep-weekly 4 --keep-monthly 6`).
Systemd timer `nodectl-backup.timer` daily (`init.sh --backup-time 03:15`); without a target it does nothing.
`status` warns with `BACKUP_NOT_CONFIGURED`, `BACKUP_NEVER`, `BACKUP_STALE` (> 26 h), `BACKUP_FAILED`.

`backup restore <app> --confirm <app> [--snapshot <id>] [--only uploads,dump]`: stop the app, empty and refill the
volumes, initialize the database fresh and load the dump, start the app (without hooks).
Everything runs in the helper container (`alpine` + restic, rsync, openssh, python3), so the user `nodectl` needs no root rights.

## 10. Migration from Easypanel

Script `node/migrate-easypanel` (as root, one JSON per call). Flow in place:

| Step | Command | Effect |
|---|---|---|
| 1 | `inventory` | read only: services, domains, ports, volumes, env keys, amount of data |
| 2 | `export --out DIR --confirm easypanel` | DB dumps, stop services (downtime starts), save data + config, write app files |
| ↺ | `resume --bundle DIR` | abort: start the Easypanel services again |
| 3 | `uninstall --bundle DIR --confirm easypanel` | checks checksums, removes services, leaves the swarm, moves `/etc/easypanel` aside – **no** prune |
| 4 | `init.sh` / `nodusctl node init` | Traefik + nodectl |
| 5 | `import --bundle DIR --apply` | restore volumes, start apps (databases first) |

Easypanel's Traefik is called `traefik` or `easypanel-traefik`, depending on the version; both count as Easypanel
system services. Easypanel's own forwards ("Custom" routes to a URL) become `type = "proxy"` apps. Domains of stopped
services (the router then points to Easypanel's error page) are matched by the router name; the port is then a comment
in the app file, because it exists only in Easypanel's database.

Mapping: Swarm service `project_service` → app `project-service` with the alias `project_service` (old host names in
`DATABASE_URL` and the like keep working). Images, env, command, mounts, published ports, memory/CPU limits,
health checks and domains (from `/etc/easypanel/traefik/config`) are taken over. Postgres/MySQL/MariaDB → `type = database`,
Compose services → `type = compose` with the old project name. Images built by Easypanel keep running as `type = image`;
with `--api-url … --api-key-stdin` the export writes the GitHub source into the app file as a commented suggestion.
Easypanel volumes of type local/bind (data under `/etc/easypanel/projects/…/volumes`) are copied via their folder;
the export aborts with `DATA_VANISHED` (and starts the services again) if the amount of data no longer matches the
inventory after the stop; `uninstall` moves `/etc/easypanel` to `/root/easypanel-etc.removed-<time>`.
Domain redirects from `custom.yaml` (`redirectRegex` + `noop@internal`) become `[[redirect]]` entries on the app of the
target domain, or `type = redirect` apps; other custom rules are reported by `CUSTOM_ROUTES_UNMAPPED`. Router rules are
read with backticks and with quotes (newer Easypanel versions); Compose services as `<project>_<service>`.
Easypanel's own GitHub access (token/GitHub app) is deliberately not taken over (warning `EASYPANEL_GIT_BUILDS`):
auto-deploy afterwards via `type = dockerfile` + `repokey` + `nodusctl github-key` (or `nodusctl github connect`,
section 16); remove Easypanel's webhook/app at GitHub.
To a new node: export with `--save-images`, copy the folder, run `import` there.
Not taken over: Docker secrets/configs, replicas > 1, Easypanel backups and cron jobs.

**Servers with foreign containers:** the migration touches only Swarm services whose project folder is under
`/etc/easypanel/projects/`. Everything else is listed in `inventory.untouched` (foreign Swarm services, plain containers,
foreign domains on Easypanel's Traefik) with the warnings `FOREIGN_SWARM_SERVICES`, `FOREIGN_ROUTES`, `FOREIGN_ON_EASYPANEL_NETWORK`.
`uninstall` refuses if there are foreign Swarm services (`swarm leave` would remove them) – with `--keep-swarm` it
removes only Easypanel and leaves the swarm in place; afterwards it checks that all foreign containers that ran before
still run. `init.sh` aborts with `EXISTING_WORKLOAD` if foreign containers exist, and with `HOST_SERVICES_EXPOSED` if
services outside Docker listen publicly that ufw would block (`--allow-port <port>` keeps them open); `--existing-host`
leaves the firewall, SSH configuration and update settings unchanged (one at a time: `--no-firewall`,
`--no-ssh-hardening`, `--no-auto-updates`).

**Detection at `init`:** if Easypanel runs (`/etc/easypanel` or the Swarm service `easypanel`) or port 80/443 is taken
otherwise, `init.sh` aborts **before** it changes anything (`EASYPANEL_DETECTED`, `PORT_IN_USE`; the fast path in
section 16 is the exception). Running both side by side is not supported (yet) – see the roadmap, "coexistence mode".

## 11. Why not Swarm

One Compose project per app instead of Swarm services: images can be built directly, all Compose features are available,
there are fewer moving parts (no Raft, overlay, ingress mesh), and apps are independent of each other.
What Swarm does better comes as a feature of its own:
- **Deploy without downtime** (Swarm `start-first`): blue-green via Traefik: the new container starts, health check, then switch over. *(planned)*
- **Restart on "unhealthy"**: the watchdog timer (section 13).
- Moving apps automatically when a node fails needs shared storage and is deliberately not rebuilt; `app move` covers moves instead.

## 12. Metrics (monitoring contract)

`nodectl metrics` returns a snapshot in the versioned schema **`nodectl.metrics/v1`**. Field names and units
are stable: new fields may be added, existing ones change only with `v2`. Sizes always in bytes, shares in percent (0–100),
times in ISO 8601 UTC. Takes about 3–5 s (CPU sampling window `--interval 1`, `docker stats`).

```
data.schema / timestamp / node / uptime_seconds
data.host.cpu        cores, percent, user_percent, system_percent, iowait_percent, steal_percent, load[1,5,15], load_per_core
data.host.memory     total_bytes, available_bytes, used_bytes, percent, swap_total_bytes, swap_used_bytes, swap_percent
data.host.disks[]    mount, total_bytes, used_bytes, free_bytes, percent, inodes_percent   (/, Docker root, /opt/nodectl; no read-only mounts)
data.host.network    rx_bytes_total, tx_bytes_total, interfaces{}    (counters since boot → rate = difference of two samples)
data.docker.containers[]  name, app, state, cpu_percent (per core, Docker convention), cpu_percent_of_host,
                          memory_bytes, memory_limit_bytes, memory_percent_of_limit, memory_percent_of_host,
                          net_rx/tx_bytes, block_read/write_bytes, pids, restart_count, restart_policy, oom_killed, exit_code, health, started_at
data.docker.apps[]   app, containers, cpu_percent, cpu_percent_of_host, memory_bytes, restart_count [, volume_bytes{} with --volumes]
data.docker.disk     images / containers / volumes / build_cache: bytes, reclaimable_bytes, count
data.thresholds      active thresholds
warnings[]           code, message, value, threshold [, mount | container, app, hint]
```

Warning codes: `CPU_HIGH`, `CPU_STEAL_HIGH` (overcommitted VPS), `MEMORY_HIGH`, `SWAP_HIGH`, `DISK_HIGH`, `INODES_HIGH`,
`CONTAINER_MEMORY_NEAR_LIMIT`, `CONTAINER_OOM_KILLED`, `CONTAINER_RESTARTED` (restarted in the last 15 min),
`CONTAINER_NOT_RUNNING`, `CONTAINER_UNHEALTHY`.
Thresholds: `config set alerts.<name> <percent>` – `cpu_percent` 90, `memory_percent` 90, `swap_percent` 50,
`disk_percent` 85, `inode_percent` 90, `container_memory_percent` 90, `steal_percent` 10.

**History:** the timer `nodectl-metrics.timer` stores a compact sample every 5 min (`state/metrics/YYYY-MM-DD.jsonl`,
`config set metrics_retention_days 7`). `metrics history [app] --since 30m|6h|7d [--points 300]` returns time series
(`series.t`, `cpu_percent`, `memory_percent`, `disk_root_percent`, … or per app `cpu_percent`, `memory_bytes`, `restart_count`),
`summary` (min/max/avg) and `warning_counts`.

**Querying from outside:** `nodusctl all metrics` (all nodes, one JSON) or `nodectl metrics` via SSH. An external
monitoring system queries periodically, evaluates `warnings` and computes rates from the counters. For uptime services
and Prometheus, the MCP server on a node offers a status address with a read token of its own (section 14).

## 13. Adoption, updates, moves, diagnosis

**`app adopt`** reads an existing container (`docker inspect`) and describes it as an app: image, name (kept),
restart rule, network/host network, devices, privileged, capabilities, ports including the bind IP, volumes (existing
Docker volumes are mounted as `external`, bind mounts stay where they are; system binds such as `/etc/localtime`
without backup), health check, limits, own labels; environment variables (without the image defaults) move into `.env`.
Without `--confirm` only a preview (the app file as text). With `--confirm`: stop the old container → rename it to
`<name>-pre-nodectl` (autostart off) → new container with the same name → wait until it runs stably. If it does not
run (crash loops are detected at once as well): remove the new one, rename the old one back and start it (`ADOPT_FAILED`).
After checking: `app adopt-cleanup`.

**`app outdated`** (apps of `type = image` and `type = database`) asks the registry directly (Docker Hub, ghcr.io,
lscr.io …, anonymous token): a new image under the same tag (digest comparison) and newer version tags of the same
pattern. `update` = within the major version, `major_available` = a jump across a major version (warning
`MAJOR_VERSION_AVAILABLE`). **`app update`** optionally sets the tag in the app file, backs up first (if a target
exists) and restarts; databases jump across major versions only with `--force`.

**Certificates:** `merge_certs` takes certificates into the resolver `le` – never a foreign ACME account (a broken
account stops the resolver for all domains). `acme.json` is written in place while Traefik is stopped (bind mount of a
single file); if Traefik then reports a missing resolver, the old file is restored automatically (`CERTS_REJECTED`).
Used by the migration (Easypanel's `acme.json`) and by `app move`.

**`app move`** (in nodusctl): source `app export --stream --stop` (dump while the DB runs, then stop, then a tar of
meta + volumes + certificates) → through the local computer → target `app import --stream` (config files go to the
target's nodectl user, volume contents keep their numeric owners; DB initialized fresh + dump; certificates taken over;
start). The source stays stopped (`state.stopped = "move"`), nothing is deleted; on errors nodusctl starts the source
again. The output names the DNS switch, the check, the cleanup and the way back. Nodes need no access to each other.

**Pre-copy (default):** (1) `app sync-plan` (source) names the Docker volumes; `app sync-send` (source) and
`app sync-recv --plan` (target) run at the same time, nodusctl connects stdout↔stdin in both directions. On both sides,
rsync runs in the helper container without network; the receiver sends rsync's server command line as the first line,
the sender checks it (only `rsync --server --sender`, path `/x/volumes/`). Exit 24 (files vanished during the copy) is
allowed in round 1. The target remembers the volumes it created in `state/.presync-<app>.json`. (2) `app export --config-only` →
`app import --no-start`: configuration, `.env`, repo read key, webhook secret, certificates, commit; image
built (dockerfile, at the deployed commit) or pulled; state `stopped = "move in progress"` (watchdog and auto-deploy
ignore the app). (3) `sync-send --stop` / `sync-recv --final --force`: stop, copy only the changes. (4) `app export --stop
--skip-volumes …` → `app import --force --presynced …`: bind mounts, start. If nothing is left to stream (configuration
unchanged, no bind mounts, not a database or compose app), `app sync-start` starts the prepared app right after
step (3) instead. Webhooks to stopped apps are ignored (`hook.skipped`); `nodusctl github connect --replace-url`
switches the webhook URL at GitHub.
If a move fails, `app sync-abort` removes what it left on the target (only an app in state "move in progress" and the
pre-copied volumes), and the source starts again.

**DNS and handoff:** after the move, the A/AAAA records of the app's domains are switched at the DNS node (nodusctl:
`dns-node`; the MCP server: `dns_node` in its configuration, otherwise the node it runs on; `--no-dns` skips the
switch). Then the source forwards the domains to the new node over HTTPS for a while (`app handoff`; Host and SNI
kept, the certificate checked), for clients that still have the old address cached: `--handoff` minutes (default 30,
at least the old TTL + 5 min; without a DNS node 24 h). The route ends by itself (watchdog), or as soon as the app runs
on the source again. With `--handoff 0`, the move instead lowers the TTL to 60 s at the start and waits until the old TTL has
run out before it stops the source (at most `--dns-wait` seconds, default 300).

**Webhook via the app domain:** `hook_url` = `https://<first app domain>/.well-known/nodectl-hook/<app>`, without a
domain `https://<link_domain>/hook/<app>`. `hook_domain_routes()` writes `traefik/dynamic/nodectl-hooks.yaml`
(a router per webhook app: `(Host(d1) || …) && PathPrefix(/.well-known/nodectl-hook/<app>)`, priority 2000, service
`nodectlhooks@docker`; stopped apps get no router). The receiver accepts both paths; on the domain path, the host must
belong to the app's domains (`hooks/conf/<app>.json` → `domains`).

**DNS:** `dns provider add/ls/rm`, `dns show/switch/ensure/ttl`, `ips`. Credentials in `keys/dns.json` (0600), entered
through a one-time link (mode `dns`). LuaDNS: Basic Auth (e-mail + API key), names with a trailing dot. OVH: signed
(`$1$` + SHA-1 over secret+consumer+method+URL+body+time from `/auth/time`), the zone list from
`/auth/currentCredential` if needed, changes take effect only after `POST …/refresh`. `switch` changes only A/AAAA
records that point to `--from-ip`; AAAA without a target IPv6 is deleted; CNAME and foreign targets stay.
nodusctl: `dns-node`, `dns-ensure`; MCP: `dns_node` in its configuration, otherwise the node it runs on.

**Classifying .env values:** `env_is_public()` – name (SECRET/TOKEN/KEY/PASSWORD/AUTH/SESSION/PIN …), credentials in
URLs, long random values = secret; durations/limits with a number or a switch = public; `[env] public/secret` in the
app file on the node (`public` never from the repo). `env ls` shows public values; `env set --public-only` (connector)
rejects secrets (`SECRET_IN_CHAT`). `link note`: a one-time link for a text (for example a monitoring URL).

**`doctor`** checks Docker, Traefik (running, file provider, resolver since the last start), ACME errors per domain,
the network `edge`, resource warnings, the last build cache cleanup, Docker space that can be freed, the state of each app (with the last log lines),
config warnings, missing `.env` keys, pending changes, DNS, proxy targets, certificate lifetime, backups, the watchdog,
orphaned volumes, old adopt containers – each with a `fix`.

**`watchdog`** (timer every 2 min): starts Traefik if it is down; re-creates missing containers of applied apps;
restarts containers that are *unhealthy* in two runs in a row. At most 3 interventions per app and hour,
then `WATCHDOG_GAVE_UP` (in `status`/`doctor`), a new attempt after an hour. Apps stopped on purpose
(`app stop`, `app move`) stay untouched. Switch it off: `config set watchdog false` or `[watchdog] enabled = false`.
The same timer also runs auto-deploy (section 16), ends expired handoff routes and starts the cleanup on a full disk.

**`cleanup`** (timer `nodectl-cleanup.timer`, daily, two hours before the backup; `init.sh` and `node update` install it)
deletes the build cache that no build has used for `build_cache_days` (`config set`, 0–365, default 7, 0 = off): never
images, containers or volumes, never `docker system prune`, no restart or configuration of the Docker daemon.
- nodectl picks the records itself (`unused_cache`): unused for so long, not in use, not shared with an image, and nothing
  that stays builds on them. It deletes exactly these by id, children first, through `POST /build/prune` of the Engine API.
  Not with `docker builder prune --filter until=…`: after a restart of Docker, deleting a record marks the one below as used
  just now, so only the top layer of each old build would go and the rest would count as fresh for another week.
- Docker before 29.10 with the containerd image store marks cache as shared with an image as soon as its base image is on
  the node as an image. There, `cleanup` leaves the mark aside: images still stay, but the cache behind them goes too once
  unused for so long. The answer says so (`BUILD_CACHE_SHARED`), and its sizes include layers of images.
- It waits while an app operation (lock of the app) or any build (`InUse` in the Engine API) is running: the timer and jobs
  up to 30 min, then `skipped`; by hand without `--async` it is `CONFLICT`. BuildKit protects what a running build uses.
- A layer marked as in use counts as a running build only when it was begun in the last 6 h. A deletion that is cut off leaves
  such marks until Docker restarts; asked to end (`SIGTERM`), the cleanup therefore finishes its portion first.
- Docker locks its whole build cache while it deletes, about a second per record on a busy node, and builds wait for that. So
  records go in portions of ten, and before each portion the cleanup waits for running app operations: a deploy that starts
  meanwhile waits for one portion at most. After 5 h the run ends, and the next one goes on.
- Result: `cache_before_bytes`, `cache_after_bytes` (without layers that images use; Docker 29 counts them in),
  `deleted_records`, and `freed_bytes`, measured on the file systems of Docker's root directory and `/var/lib/containerd`.
- `--dry-run`: `cache_bytes` and `freeable_bytes_estimate`, the size of the same selection; builds in between change it.
- Full disk: when one of these file systems is at or above `alerts.disk_percent`, the watchdog starts one run with 24 h as a
  job, at most once in 24 hours (a run that had to be skipped does not count). Off with `build_cache_days = 0`.
- Audit entry per run: `trigger` (`timer`, `manual`, `disk_full`), `unused_for`, bytes, `error` or `skipped`. The last run is
  in `state/_cleanup.json`; `doctor` shows it (`docker.cleanup`) and warns when it failed or the last success is over 3 days old.

**Host routes behind ufw:** ufw blocks connections from containers to the host. For host-network apps with a domain
and proxy apps that point to `host.docker.internal`, `doctor` checks the route from inside the Traefik container
(`app.<app>.route`) and names the ufw rule for the bridge of the network `edge`.

## 14. MCP server (nodectl-mcp)

`mcp/nodectl_mcp.py` (Python 3.10 or later, MCP Python SDK `mcp` 1.x and 2.x): one connector for all nodes; every tool
takes `node`. The server's name is `nodus` (with a fleet name `"name"` in its configuration: `nodus-<fleet>`), so
Claude Code shows the tools as `mcp__nodus__<tool>` (from the plugin: `mcp__plugin_nodus_nodus__<tool>`). On the
nodes, the server only calls nodectl – locally (variant A)
with the nodusctl node list and your own SSH access, on a server (variant B) with gateway keys of its own.
Configuration: `--config <file>`, otherwise `$NODECTL_MCP_CONFIG`, `$NCTL_CONFIG` or `~/.config/nodectl/nodes.json`
(the nodusctl format, plus `identity`, `known_hosts`, `gateway`, `http` and an optional `name`).

**Gateway keys:** `gatewaykey add <name> --scope … [--from …]` writes
`command="nodectl ssh-gateway <name> --scope <s>",from="…",no-pty,no-port-forwarding,…` into `authorized_keys`.
`ssh-gateway` reads `SSH_ORIGINAL_COMMAND`, allows only `nodectl <command …>` (no shell, no `env` prefix, no control
characters), checks the command against the scope and logs it as `gateway:<name>` (refused commands as
`gateway.denied`). Without a command it answers with its scope and the allowed commands.
`read` = only commands that change nothing; `operate` = everything except `env get`, `backup password` and
`hook secret`; `full` = these as well (secrets in plain text). Never through a gateway: `gatewaykey …`, `ssh-deploy`,
`ssh-gateway`, `link-serve`, `hook-serve`, `hook run`, `firewall sync`, `watchdog`, `metrics record`, `notice`, and
`guide --install`. Note: `operate` can define apps with any mounts (≈ membership in the docker group) – scopes are
guard rails, not a sandbox.

**Tools:** `nodes_list`, `node_status`, `node_doctor`, `node_metrics`, `node_cleanup`, `node_rules`, `node_settings`,
`apps_list`, `app_get`, `app_logs`, `app_define`, `app_run`, `app_remove`, `app_rename`, `app_adopt`, `app_move`, `app_files`,
`app_env`, `app_exec`, `app_webhook`, `app_repo_approve`, `backups`, `backup_target`, `dns_settings`, `job_get`,
`updates_check`, `github_deploy`, `nodectl_read`. `app_exec` needs a confirmation per command; with `grant_minutes`
(max. 60) the human approves further commands for the same app. Annotations (`readOnlyHint`, `destructiveHint`, …) per
tool. Destructive actions, and `node_settings` with `request_timeout`, take two steps: a preview with `confirm_token` (single use, 10 min, bound to the parameters),
then the execution. Removing a single .env key or app file (`app_env`/`app_files` with `op="rm"`) takes these two steps
too; an agent that works on its own may send the second itself. Logs and file contents come as `untrusted_content`. No
secrets in plain text; the human sets values through one-time links. Long operations start as a nodectl job (`--async`)
and are awaited up to `wait_seconds`; moves run as a job in the MCP server (stream source → target). Resources:
`nodus://guide`, `nodus://guide/{topic}` (the skill's content), `nodus://nodes`; the old `nodectl://` addresses still
work. Prompts: `health_check`, `deploy_github_app`, `plan_easypanel_migration`.

**Transport:** stdio (`nodectl-mcp`, locally started by `nodusctl mcp`) or Streamable HTTP (`serve --http`, stateless,
JSON responses). Access by token: `/<token>/mcp` (for connectors that only accept a URL, such as claude.ai) or `/mcp`
with `Authorization: Bearer <token>` (clients that can send headers); everything else gets 404. `/healthz` answers `ok`.

**Variant A, local** (Claude Code, Codex, Claude Desktop): `nodusctl mcp` runs the server over stdio in a Python
environment of its own (`~/.nodectl-mcp`, another folder with `NODECTL_MCP_VENV`; the MCP SDK is installed on the
first start). `nodusctl mcp setup` prepares it and prints the settings for Claude Code
(`claude mcp add nodus -- nodusctl mcp`), Codex (`[mcp_servers.nodus]` in `~/.codex/config.toml` with
`command = "nodusctl"` and `args = ["mcp"]`) and Claude Desktop; `nodusctl mcp check` checks the nodes.
`bash mcp/install-local.sh` does the same as `nodusctl mcp setup`. No server, no open port. In Claude Code, the plugin
`nodus` (`/plugin install nodus --marketplace JUNGHERZ/nodusctl`) registers the same server together with the skill.

**Variant B, on a node** (claude.ai connector, teams): `bash mcp/install-mcp.sh …` as root: user `nodectl-mcp`, keys and
token under `/etc/nodectl-mcp`, a gateway key on its own node (`--from 127.0.0.1,::1`, or the subnet of `edge`), then
`--native` (venv `/opt/nodectl-mcp`, systemd `nodectl-mcp`, listens on the docker0 address, proxy app `nodectl-mcp`
for the domain, ufw rule for edge → port) or `--docker` (image `nodectl/mcp`, app `nodectl-mcp`, configuration via a
read-only bind mount, no docker.sock). `--add-node`, `--rotate-token`, `--monitor on|off|rotate`, `--name <fleet>`,
`--uninstall [--purge]`.

**Status address for monitoring** (variant B): `install-mcp.sh --monitor on` creates a read token of its own (file
`monitor-token` next to the connector token) and shows the address once through a one-time link; `rotate` creates a
new token, `off` removes it (the address then answers 404). `GET /status/<monitor-token>` returns JSON for all nodes
(reachable, version, CPU/RAM/disk, apps running/stopped/down, certificates that expire within 14 days, problems and
notes): HTTP 200 = all good, 503 = something needs attention. `/status/<monitor-token>/metrics` returns the Prometheus
text format. On `/status`, the token may also come as `Authorization: Bearer <monitor-token>`. Values are cached
for 30 s (certificates for 10 min).

## 15. Commands in containers and notices for agents

**`app exec`** runs a command (after `--`, never read as options) or a script (`--stdin`, max. 1 MB) in the
running container (`compose exec -T`), with `--oneoff` in a one-off container from the image (`compose run --rm`,
label `traefik.enable=false`, unique name, removed on timeout). `--timeout` default 120 s, max. 3600. Always
`--confirm <app>`. Output: `exit_code`, `stdout`, `stderr` (max. 60,000 characters each, the end), values of the app's
.env (6 characters or more) redacted as `[env:KEY]`. Audit: command, mode, exit code, script size. With `--async` as a
job (the script reaches the job through a private file that is deleted right away). Through gateway keys from scope
`operate` up.

**Notices:** `render_notices` writes `AGENTS.md`, `notice.txt` (login message via `/etc/update-motd.d/60-nodectl`)
and `banner.txt` (ASCII, without node rules; `sshd_config.d/60-nodectl-banner.conf`) to `/opt/nodectl/notice/` (owned
by nodectl, readable by all). New nodes get the SSH banner by default; with `--existing-host` or `--no-ssh-hardening`,
and on `node update`, it is set only with `--ssh-banner`; `--no-ssh-banner` removes it.
`init.sh` links `/AGENTS.md`, `/root/AGENTS.md`, `/home/nodectl/AGENTS.md` (only if free) and installs the
guide to `/opt/nodectl/skill` (`nodectl guide`). No `CLAUDE.md`. nodusctl, the MCP server and the GitHub Action
call ssh with `LogLevel=ERROR` and don't see the banner.
**Root protection:** if root calls `nodectl` (except `describe`, `version`, `guide`, `rules show`, `firewall sync`),
nodectl runs itself again via `runuser` as the owner of `/opt/nodectl/apps` (user nodectl).

## 16. Auto-deploy, app file in the repo, copying .env values

**Webhook with polling as a safety net.** `[deploy] trigger = "webhook" | "poll" | "manual"`, `poll_minutes`
(default 15 with webhook, 2 with poll; 0 = off). Flow: GitHub → the hook URL (section 13: app domain or
`https://<link_domain>/hook/<app>`) → container `nodectl-hooks` (helper image, no Docker access, `hooks/conf`
read-only and `hooks/spool` writable only) checks `X-Hub-Signature-256` (HMAC-SHA256, secret per app in
`hooks/conf/<app>.json`) and the branch, puts `hooks/spool/inbox/<app>.json` there (the newest push wins) → systemd
`nodectl-hooks.path` (DirectoryNotEmpty) → `nodectl hook run` starts `deploy <app> --ref <sha>` as a job; if an
operation is already running, the order waits in `hooks/pending` and the watchdog (every 2 min) picks it up. The
watchdog also checks with `git ls-remote` (safety net for lost webhooks) and keeps the receiver running. A failed
commit is not retried automatically (`state.last_auto`); a job that died without a result (for example in a reboot)
gets one more try. Other CI and the Nodus Action: `Authorization: Bearer <secret>`, optionally `{"ref": "<sha>"}`.
The answer (202) carries a `request` ID (16 hex). Its state lives in `hooks/spool/status/<app>/<request>.json`, written
before the order goes into the inbox: `queued` (receiver) → `waiting`, `running` with `job`, `superseded` with
`superseded_by`, `skipped` with `reason` (`hook run`) → `done` with `result` (ref, image, urls) or `failed` with `error`
(redacted with the app's `.env`, `rolled_back_to` after a rollback) (the deploy job, `NODECTL_HOOK_REQUEST`).
`GET …/requests/<request>` with the same token returns it (401 without, 404 unknown); the receiver allows 60 requests
per minute and address. `hook run` turns a `running` state whose job ended into `done`/`failed` (`JOB_LOST` for a job
without a result) and removes states after 7 days. At its end, a deploy moves a waiting order from `hooks/pending`
into the inbox at once, never over a newer push.
Commands: `hook show/enable/disable/link/secret/rotate`; `nodusctl github connect` sets up the read key and the webhook
with the local `gh` (secret: node → nodusctl → gh stdin).

**App file in the repo.** `[source] app_file = "nodectl.toml"` (only `type = dockerfile | compose`): its content is
merged with the app file on the node when loaded (the node wins; tables `http/env/deploy/hooks/environment/resources`
key by key; lists as a whole, except `[env] required/ask`, which are combined). Never from the repo: `name`, `type`,
`source`, domains, `aliases`, redirects (including `redirect_www`), `[http] url`, `container_name`, `networks`,
`extra_labels`, `trigger`, `poll_minutes`, `[env] public`. Needs approval: `port`, bind volumes, `privileged`,
`cap_add`, `devices`, `security_opt`, `sysctls`, `network_mode` – the hash of these parts must match
`state.repo_approved`; otherwise `load_app` leaves them out and `deploy` aborts after the checkout with
`APPROVAL_REQUIRED` (source back to the running commit). `app approve <app> [--ref] --confirm <app>`.
`[env] generate = { KEY = "hex:32" }` creates missing values on apply, `ask` = to be set by the human,
`from_example = false` ignores `.env.example`.

**.env.** `env generate --format base64url|base64|hex|alnum|uuid --length N --prefix P`; `env copy <from> KEY <to>
[NEW_KEY] [--template '…{url}…'] [--force]`; `env set … --template`; `env export` (internal, only into a pipe,
gateway scope operate) for `nodusctl env copy` and MCP `app_env(op="copy")` between nodes.

**Port ranges and sender allowlists.** `[[port]] published/target` as a number or a range `"10000-10100"` (same
length, max. 1000; Compose short form). `allow_from = ["NET/xx", …]` (IPv4): the port is published over IPv4 only;
nodectl writes the desired state to `run/firewall.json`, root (`nodectl-firewall.path/.timer/.service`) runs
`nodectl firewall sync`: per port `-i <WAN> -p <proto> -m conntrack --ctorigdstport <ports> --ctdir ORIGINAL`
with `-s NET -j RETURN` per network and a final `-j DROP`, marked with `--comment nodectl:<app>:…`, at the top of
`DOCKER-USER`; the applied state in `run/firewall.applied.json` (for `firewall show`/`doctor`). The migration merges
ports into ranges, takes over `! -s NET … --dport N -j DROP` rules as `allow_from` and reports host services that
use the Easypanel service by name.

**Migration, fast path.** `export --move-data [--dry-run]`: pre-check (same disk as Docker and the bundle, no
database services, Compose projects only with a project folder of up to 500 MiB and no bind mounts elsewhere in
Easypanel's directory, no foreign Swarm services; otherwise `MOVE_NOT_POSSIBLE`), then Easypanel's system services to 0
(state in `manifest.paused_system`), stop the apps, check that no running container uses the volume, `rename` the
folders to `<bundle>/data/<app>/<vol>.dir` (`mounts[].moved`). `import` renames them into the empty nodectl volume
(`moved.into`); `uninstall` refuses before that; `resume` parks the nodectl app file, removes its containers, stops
nodectl's Traefik, moves the data back and scales everything up again. `init --prepare` (without starting Traefik,
Easypanel may keep running) and `--during-migration` (Easypanel paused, ports free), both only with `--existing-host`.
Compose projects stay in place on the fast path (`volumes_in_place`; `uninstall` leaves their containers in place,
`resume` starts them from Easypanel's files). Certificates: `take_over_certs` already in the export (nodectl's
Traefik does not run yet) and in the import; errors become warnings.

## 17. Roadmap

- Deploy without downtime (blue-green via Traefik)
- Coexistence mode with Easypanel: nodectl without its own Traefik, routing via Easypanel's Traefik, migration app by app
- MCP: OAuth instead of a token URL
- Deploy status back to GitHub for webhook deploys (commit status); the Nodus Action shows it in its run already
- Builds without a Dockerfile (Nixpacks/Buildpacks), for Easypanel apps that were built that way
- Monitoring: notifications on warnings (e-mail/webhook); the status address with token, JSON and Prometheus format
  already exists in the MCP server (section 14)

### After the first release

Small gaps from the docs review for 1.0.0. The docs describe today's behavior; these get changed after the first
release.

- `app move`: MCP `app_move` has no counterpart to `--no-presync` and `--no-dns`, and only MCP waits up to 2 minutes
  for the app to answer on the target, `nodusctl app move` does not.
- A volume with `backup = false` does not move with its app.
- `config set watchdog false` also stops the watchdog from starting Traefik again.
- `dns switch` leaves an AAAA record in place when its address is not in `--from-ip`.

- `[deploy] keep_images` covers only `dockerfile` apps. A Compose app that builds its own images leaves the old ones behind
  as nameless images on overlay2 (Docker 28: three after four deploys); the containerd image store of Docker 29 drops them.

Small findings from the end-to-end test of 1.0.0 (`tests/smoke/e2e-checklist.md`):

- `node init --async` and its `next` hints show a literal `<node>` instead of the node's name.
- `doctor` does not mention an app whose deploy was rolled back and that stays on the old version; only `status`
  shows it in `last_error`.
- `volume add` still answers a bad volume name with a German message ("Volume-Name: a-z, …").
- MCP confirmation tokens live in the memory of the MCP server process. After a restart, for example
  `claude -p --resume`, they are unknown (`CONFIRM_INVALID`) and the agent has to fetch a new preview.
- The backup docs have no worked Garage example yet (app file with `[env] generate`, `garage.toml` through
  `file put`, `garage layout assign` and `apply`); the end-to-end checklist has a tested one.
- `node update` from an older checkout or package puts that older version on the node without a word; it should refuse
  unless told otherwise.
- `skills/nodus/setup.md` says `status` reports `BACKUP_NOT_CONFIGURED` without a backup target; it does so only once
  an app has data (volumes or a database), as `docs/en/json-contract.md` says.
