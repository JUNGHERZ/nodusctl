# Apps

An app = a file `apps/<app>.toml` on the node (desired state) + Compose project `nc-<app>`, container `nc-<app>`.
App names: `a-z`, `0-9`, `-`, at most 40 characters. Names, env keys, domains and paths are checked strictly: a
trailing newline makes them invalid. All apps are attached to the network `edge` and reach each other as `nc-<app>`.

## Types
| Type | Source | Typical use |
|---|---|---|
| `dockerfile` | GitHub repo with a Dockerfile (`[source]`) | your own applications, auto-deploy |
| `image` | ready-made image (`image = "…"`) | standard software, adopted containers |
| `compose` | Compose file in the repo (`[source] compose_file`) | multi-part stacks; nodectl only puts an override on top |
| `database` | `engine = "postgres:16"` (also mysql, mariadb, mongo, redis, valkey) | volume `data` and required env automatically |
| `proxy` | `[http] url = "http://192.168.1.10:8123"` | domain with SSL for a device in the LAN or a service on the host |
| `redirect` | only `[[redirect]]` blocks | old or secondary domains that redirect to another domain with 301/302 |

## App file (the most important fields)
```toml
type = "dockerfile"
command = ["npm", "start"]            # optional, likewise entrypoint, user, working_dir
restart = "unless-stopped"            # default = start automatically after a reboot

[source]
repo = "git@github.com:acme/shop.git" # private: read key via repokey
branch = "main"
path = "."                            # build context in the repo
# dockerfile = "Dockerfile"

[http]
domain = "shop.example.com"           # or domains = ["example.com", "www.example.com"]
port = 3000                           # port INSIDE the container
# path = "/api"                       # optional PathPrefix

[env]
required = ["STRIPE_KEY"]             # in addition to .env.example in the repo

[[volume]]
name = "uploads"
mount = "/app/uploads"
# backup = false
# type = "bind" + source = "/srv/data"   host path instead of a Docker volume
# readonly = true

[[port]]                              # only for non-HTTP; HTTP always through [http]
published = 5432
target = 5432
host_ip = "127.0.0.1"                 # without host_ip: public (IPv4 and IPv6)

[[port]]                              # range, e.g. RTP for Asterisk (max. 1000 ports)
published = "10000-10100"
target = "10000-10100"
protocol = "udp"

[[port]]                              # only certain senders (e.g. SIP only from the trunk provider)
published = 5060
target = 5060
protocol = "udp"
allow_from = ["198.51.100.0/24"]       # IPv4 networks; the port is then published over IPv4 only

[resources]
memory = "512m"
cpus = 1.5

[hooks]                               # only for a new version
pre_deploy = ["npm run migrate"]      # with the NEW image; on error the old version stays online
post_deploy = "php artisan cache:clear"

[environment]                         # non-secret values; secrets belong in .env
TZ = "Europe/Berlin"

[backup]
exclude = ["/data/backup"]            # folders in volumes that are not backed up (e.g. the app's own backups)
dump = "mongo"                        # only for a database INSIDE the app container: mongo | postgres | mysql | mariadb
# data_dir = "/data/db"               # raw files of the database (default per engine) – not copied
# port = 27017; user = "…"; password_env = "DB_PASSWORD"; uri_env = "MONGODB_URI"   access (values from the .env)
# tools_image = "mongo:8"             # tool image (default: mongo:8, postgres:17, mysql:8.4, mariadb:11)
# service = "db"                      # for Compose: the service with the database
# keep_raw = true                     # also back up the raw files
```
More Docker options are passed through: `container_name`, `network_mode` (`host` → the domain is routed to
`host.docker.internal:<port>`), `networks`, `devices`, `privileged`, `cap_add`/`cap_drop`, `security_opt`,
`extra_hosts`, `shm_size`, `sysctls`, `tmpfs`, `ulimits`, `group_add`, `hostname`, `init`, `dns`, `stop_signal`,
`stop_grace_period`, `healthcheck`, `[watchdog] enabled = false`.
Unknown fields in `[[volume]]` are rejected. No secrets in the app file.

## New app from GitHub
1. Derive the app name from the repo; clarify the domain and the internal port (Dockerfile `EXPOSE`, README).
2. Create the file: `app_define` or `nodusctl <node> app add <app> --stdin < app.toml` (or short:
   `app add <app> --type dockerfile --repo … --domain … --port …`).
3. Private repo: `github_deploy` or `repokey <app>` → give the public key to the user:
   GitHub → repo → Settings → Deploy keys, **without** write access.
4. `.env`: `env check` → generate missing values or have them entered through a link (`secrets.md`).
5. Show `plan`, then `deploy`. Success: `status`; if there are problems, `logs --tail 100`.
6. Give the DNS hint for the domain.

**Commit and build time in the app:** `[deploy] ref_env = true` sets `GIT_SHA` (deployed commit) and
`DEPLOY_TIMESTAMP` (build time of the image) in every container; other names:
`ref_env = { ref = "APP_VERSION", time = "BUILT_AT" }`. `GIT_SHA` is available as a build argument anyway.

## Auto-deploy on push
The default is the **webhook with polling as a safety net**:
- Locally with `gh` (installed and logged in on the user's computer), everything happens in one step:
  `nodusctl github connect <node> <app>` registers the read key, turns on the webhook and creates it on
  GitHub. The secret only travels node → nodusctl → gh, never into the chat.
- Without gh: `hook enable <app>` (MCP `app_webhook(op="enable")`), then `hook link <app>` (MCP `op="link"`) → the
  user sees the URL and secret once in the browser and enters them under Settings → Webhooks (application/json, push).
- `hook show <app>`: URL, branch, latest deliveries (ping 200 = arrived), last automatic deploy.
- **Webhook URL:** apps with a domain get `https://<app-domain>/.well-known/nodectl-hook/<app>` – Traefik routes only
  this path to the webhook receiver, the app never sees it; after `app move` the URL follows the DNS switch.
  Apps without a domain: `https://<link_domain>/hook/<app>` (bound to the node). The node URL stays valid for older
  webhooks; `nodusctl github connect <node> <app>` switches an existing webhook to the new URL.
- The node also polls every 15 min (`[deploy] poll_minutes`) in case a webhook got lost.
  Polling only, without a webhook: `hook enable <app> --poll-only` (default every 2 min; needs only the read key).
- Failed build: the old version keeps running, and the same commit isn't retried endlessly (next push or
  `deploy <app>`). A deploy is already running: the webhook waits and runs afterwards.
- After a deploy, a dockerfile or image app has to come up (health check, `[deploy] health_timeout`, 120 s). If it
  doesn't, the version before starts again and the deploy fails with `ROLLED_BACK` (`data.rolled_back_to`). The
  rollback doesn't undo a `pre_deploy` migration: if the old version can't run on the migrated database, set
  `[deploy] rollback = false`. `HEALTH_PENDING`: the health check still said starting, nothing was rolled back.
- **Deploy only after the tests: the Nodus Action.** Recommend it when the repo has tests.
  `nodusctl github connect <node> <app> --action` registers the read key, turns on auto-deploy without polling,
  stores the variable `NODUS_DEPLOY_URL` and the secret `NODUS_DEPLOY_TOKEN` in the repo (the token goes node →
  nodusctl → gh, never into the chat) and turns off a webhook to the same URL. Then copy the template named in
  `workflow_template` (`github/nodus-deploy.yml`) to `.github/workflows/deploy.yml`, put the tests into its `test`
  job, and push. The run waits for the deploy and fails with its error code; `superseded` (a newer push took over)
  is no failure.
- Other CI: `POST <url>` with `Authorization: Bearer <secret>`, optional JSON `{"ref": "<sha>"}` → `202` with
  `request`; `GET <url>/requests/<request>` with the same token → `state`: queued, waiting, running, done, failed,
  superseded, skipped (kept 7 days).
- Over SSH instead, when the node takes no requests from GitHub: an Action with
  `nodusctl github-key <node> <app> --repo owner/name` + `github/deploy.yml`; on the node, the key may only trigger
  `deploy <app>`.

App file entries for this (on the node, never from the repo):
```toml
[deploy]
trigger = "webhook"     # or "poll" or "manual" (default)
poll_minutes = 15       # safety net under the webhook; 0 = off
health_timeout = 120    # seconds until the new container has to run steadily; 0 = no check
rollback = true         # start the version before again if the new one doesn't come up
```

## App file in the repo (`nodectl.toml`)
What the app needs can live in the repo; where it runs is decided on the node. On the node:
```toml
[source]
repo = "git@github.com:acme/shop.git"
branch = "main"
app_file = "nodectl.toml"            # relative to [source].path
[http]
domains = ["shop.example.com"]
```
In the repo, e.g. `[http] port`, `[[port]]`, `[[volume]]`, `[env]`, `[hooks]`, `[environment]`, `[resources]`,
`[deploy] ref_env`.
- For the same keys, the node wins. Never from the repo: `name`, `type`, `[source]`, domains, aliases, redirects,
  `trigger`/`poll_minutes` (they show up in `app show` → `_repo.ignored`).
- `[env]` in the repo: `required = […]`, `ask = […]` (the user, through a link), `generate = { KEY = "hex:32" }`
  (nodectl generates missing values itself during the deploy; formats `base64url`, `base64`, `hex`, `alnum`, `uuid`,
  also `{ format = "alnum", length = 40, prefix = "sk_" }`), `from_example = false` (`.env.example` doesn't count as
  required).
- **Sensitive parts only after approval:** `[[port]]`, host folders (`type = "bind"`), `privileged`, `cap_add`,
  `devices`, `security_opt`, `sysctls`, `network_mode`. If something like this arrives new or changed with a push, the
  deploy stops with `APPROVAL_REQUIRED` and the old version keeps running. Show it to the user
  (`app approve <app>` = preview); after their OK, `app approve <app> --confirm <app>` (MCP `app_repo_approve`) –
  this starts the deploy.
- `plan` shows under `repo_file` what comes from the repo and what is waiting for approval.
- This can't be derived from the Dockerfile alone: `EXPOSE` doesn't say which port is the web interface or which one
  should be public on which host port; domain, backup and required variables aren't in there.

## Ports, ranges, sender lists
- `port add <app> 10000-10100:10000-10100/udp`, with a sender list
  `port add <app> 5060:5060/udp --allow-from 198.51.100.0/24`.
- nodectl sets `allow_from` as an iptables rule in `DOCKER-USER` (root service `nodectl-firewall`, after every change,
  at boot and every 5 min). Docker bypasses ufw – this works anyway. `firewall show` shows desired and actual state;
  `doctor` reports when the rules are missing. IPv4 only: such ports are not published over IPv6.
- Telephony (Asterisk): publish SIP 5060/udp + the RTP range 1:1, set `PUBLIC_IP` in the app. The sender IP is kept
  (unlike with the Swarm ingress), RTP works.

## Change, restart, roll back
- Replace the file (`app_define(replace=true)` / `app add --stdin --force`) or change it in a targeted way with
  `volume add`, `port add`, `file put` → `plan` → `apply`. `.env` changes also need `apply`.
- `deploy` always fetches the latest state (or `--ref <sha|branch|tag>`); `apply` builds only if no image exists.
- Restart: `apply --force-recreate` (MCP: `action="restart"`).
- Back: `rollback` (previous image) or `--to <sha>`; the next `deploy` lifts the pin.
- Stop on purpose: `app stop <app> --reason "…"` – doctor and watchdog then leave the app alone. `app start`.
- Remove: `app remove --confirm <app>`; volumes stay unless `--purge-volumes` (offer a backup first).

## Start scripts and config files
`file put <app> <name> --mount /path [--mode 755]` (content via stdin) mounts the file read-only.
Your own start script: `entrypoint = ["/nodectl/start.sh"]` – the image's CMD is kept automatically.
`$VAR` in `command`/`entrypoint` is escaped for Compose and only evaluated inside the container.

## Commands and scripts in a container
For migrations, setup and analysis scripts – instead of `docker exec`:
- `app exec <app> --confirm <app> -- php artisan migrate --force` (MCP: `app_exec(command=[…])`).
- Script: `printf '…' | nodusctl <node> app exec <app> --confirm <app> --stdin -- sh -s` (MCP: `app_exec(script="…")`).
- Compose apps: `--service <service>`; also `--user`, `--workdir`, `--timeout` (default 120 s, max. 3600).
- The app doesn't start (crash loop, missing migration): `--oneoff` starts a one-off container from the image with
  the app's env, volumes and network, without Traefik traffic; it is removed afterwards.
- Long commands with `--async` (MCP: automatically above 150 s) → job.
- Output: `exit_code`, `stdout`, `stderr` (the last 60,000 characters of each). Values from the app's .env are
  replaced by `[env:KEY]` (`OUTPUT_REDACTED`); an exit code ≠ 0 is not an error of the tool (`NONZERO_EXIT`).
- Every call goes into the audit log (command, exit code – no output). So don't write secrets into the command.
- Through the connector: preview → OK → `confirm_token`. If the user explicitly allows several commands, set
  `grant_minutes` (max. 60) on the confirmed call; the approval applies to this app only.

## Redirects (301/302)
- `www` to the main domain: in `[http]` simply `redirect_www = true`.
- More domains (old domains, typo domains, another TLD) – in the app whose domain is the target:
  ```toml
  [[redirect]]
  from = ["old-shop.example.net", "www.old-shop.example.net"]
  to = "https://shop.example.com"   # path and parameters are appended
  # permanent = false               # 302 instead of 301
  # keep_path = false               # always to the home page
  ```
- Domains that only redirect (no container): an app of their own, `type = "redirect"`, with `[[redirect]]` blocks
  (short: `app add old --type redirect --from example.net,www.example.net --to https://example.com`).
- Changing redirects restarts no container; `plan` shows `update_redirects`. Traefik gets certificates for every
  source domain (DNS must point to the node; `doctor` checks this). On a move they go along with the app.

## Renaming
`app rename <old> <new> --confirm <old>` (MCP: `app_rename`, two steps): configuration, .env, files, state,
source code, repo/deploy keys and routes move along; Docker volumes keep their old names (`docker_name`, no copy),
and the old hostname `nc-<old>` stays as an alias so that `DATABASE_URL` and the like keep working. Short
interruption; if the start fails, the old state is restored automatically.
Compose apps keep their project name. Old backups stay available under `app:<old>` (`backup ls <old>`).
To change only the container name (e.g. for adopted containers): `container_name` in the app file, then `apply`.

## Proxy apps
`app add <name> --type proxy --domain home.example.com --url http://192.168.1.10:8123`
(service on the same host: `http://host.docker.internal:<port>`; self-signed https target: `tls_skip_verify = true`).
`status`/`doctor` check whether the target answers.

## Adopting existing containers
1. `status --containers` → `unmanaged_containers`.
2. `app adopt <container>` (preview): app file, ports, devices, privileged, volumes. Go through it with the user:
   public ports? Do other containers refer to the name? (The name stays the same, the internal IP changes.)
3. With OK: `--confirm <app>` – short restart; the old container is kept, stopped, as `<name>-pre-nodectl`;
   on errors (crash loops included) automatic rollback (`ADOPT_FAILED`). Env variables move into `.env`.
4. After 1–2 days without problems: `app adopt-cleanup <app> --confirm <app>`.

Proven in practice: Home Assistant with `network_mode = "host"` and devices (`/dev/ttyACM0`) runs again within
seconds after the adoption; IPv6 port bindings are kept.

## Updates
`app outdated` compares digests and looks for newer version tags (Docker Hub, ghcr, lscr, …).
Offer `update` normally; offer `major_available` only with a note about changes and data migration.
Run it: `app update <app> [--tag <version>]` – backs up first (if there is a backup target), restarts; the way back
is `rollback`.
