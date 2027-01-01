# Problems and error codes

Always run `doctor` first (MCP: `node_doctor`): for each finding `status` ok/warn/fail, `message`, `fix`. Handle `fail`
first and suggest the `fix`. Then look closer with `status`, `app show`, `logs --tail 200 [--since 30m]`.

## Error codes (error.code)
| Code | Meaning → what to do |
|---|---|
| `USAGE` (exit 2) | wrong call → read `describe` or the tool description, correct the call |
| `CONFIRM_REQUIRED` (exit 3) | confirmation missing → explain it to the user, wait for a yes, then repeat with `--confirm <app>` |
| `CONFIRM_INVALID` / `CONFIRM_MISMATCH` | MCP: token expired, already used or parameters changed → get a new preview |
| `NOT_FOUND` | app/node/job/snapshot unknown → `apps_list` / `nodusctl node ls` / `job ls` |
| `CONFLICT` | a rule is violated or another operation of the same app is running → read the message; if locked, wait briefly |
| `FORBIDDEN` | the gateway key may not do this (its scope, a shell command, `guide --install`), or `nodectl_read` got a command that changes something → don't work around it; name the nodusctl way or another scope |
| `SSH_FAILED` / `TIMEOUT` | node not reachable → check host/port/key (`nodusctl mcp check`, connector: `nodes_list(check=true)`); run long tasks as jobs |
| `NOT_CONFIGURED` | e.g. `link_domain` or backup target missing → `setup.md` / `move-backup.md` |
| `BUILD_FAILED`, `GIT_FAILED` | build/clone → show the output; private repo? `repokey` registered? branch/path right? |
| `HOOK_FAILED` | `pre_deploy` failed, the old version keeps running → read the hook output |
| `APPLY_FAILED` | `docker compose up` failed → read the message: often an image that can't be pulled, a port that is taken or a wrong mount |
| `NOT_RUNNING` | the container doesn't start or doesn't stay up → `logs`; often a missing `.env` value (`env check`) or a wrong `[http] port` |
| `ADOPT_FAILED` | adoption rolled back, the old container runs again → the cause is in the message, do nothing more |
| `CERTS_REJECTED` | Traefik didn't accept imported certificates → the old state has been restored |
| `BACKUP_UNREACHABLE` / `BACKUP_FAILED` / `RESTORE_FAILED` | check the target and access: `backup target test` |
| `BACKUP_PARTIAL` | `backup run`: some apps failed → `data.errors` names them, `data.results` the apps that were backed up |
| `DISK_LOW` | migration export: not enough space → `metrics` (`docker.disk.*.reclaimable_bytes`), have old images/exports cleaned up |
| `NOT_IMPLEMENTED` | planned, not there yet → say so, don't rebuild it by hand with Docker |

`app outdated` has no error code for registries: an app with `status` `unknown` carries the reason in `error`
(registry not reachable, rate limit) → try again later.

## Warnings (warnings[].code)
`PORT_PUBLIC` (port without `host_ip` = reachable from the internet), `ENV_INCOMPLETE`, `PRIVILEGED`, `APP_DOWN`,
`TRAEFIK_DOWN`, `CERT_EXPIRING`, `PROXY_TARGET_UNREACHABLE`, `DISK_LOW` (under 10 % free), `BACKUP_NOT_CONFIGURED|NEVER|STALE|FAILED`,
`UPDATE_AVAILABLE`, `MAJOR_VERSION_AVAILABLE`, `NO_BACKUP_BEFORE_UPDATE`, `WATCHDOG_GAVE_UP`, `SECRET_REVEALED`.
Metrics: `CPU_HIGH`, `CPU_STEAL_HIGH` (a problem at the VPS provider), `MEMORY_HIGH`, `SWAP_HIGH`, `DISK_HIGH`,
`CONTAINER_OOM_KILLED` / `CONTAINER_MEMORY_NEAR_LIMIT` (raise `[resources] memory` or look for a leak),
`CONTAINER_RESTARTED`, `CONTAINER_UNHEALTHY`. For the load of an app, report `cpu_percent_of_host` and
`memory_bytes`, not Docker's `cpu_percent` (per core, can be above 100).

## Analysing inside the container
If the logs aren't enough: `app exec <app> --confirm <app> -- <command>` (e.g. check the configuration, test the
connection to the database, migration status) – preview and confirmation as with everything destructive. If the app
doesn't start at all: `--oneoff`. Codes: `NONZERO_EXIT` (the command itself failed, read the output),
`OUTPUT_REDACTED`, `TIMEOUT` (with `exec` the process may keep running in the container), `NOT_RUNNING` (→ `--oneoff`).

## Typical problems
- **Domain shows 404 or a wrong certificate:** DNS doesn't point to the node (`doctor` → `app.<app>.dns`), wrong
  `[http] port`, or the app isn't running. Let's Encrypt needs port 80 from outside.
- **Traefik finds no containers (Docker 29+):** Traefik is older than v3.6 → run `init` again (it updates Traefik).
- **`app.<app>.route` fail:** Traefik can't reach a service on the host – the service is off or ufw blocks
  edge → host. `fix` contains the ufw rule (as root).
- **Disk filling up (`DISK_HIGH`, `DISK_LOW`), often after many rebuilds:** `cleanup --dry-run`, then `cleanup` (MCP:
  `node_cleanup`). It deletes only build cache that no build has used for `build_cache_days` (default 7); each node does
  this every night, and once a day with 24 hours when the disk is above `alerts.disk_percent`. Still tight: a lower
  `build_cache_days`, a lower `[deploy] keep_images`, or large volumes (`metrics --volumes`). Never `docker system prune`
  or `docker image prune -a`: `rollback` needs the older images.
- **Uploads break off with a `502` after a minute:** Traefik waits only so long for a request with its body (`status` →
  `traefik.request_timeout`; 60 s on nodes set up before 1.1, 600 s since). `config set request_timeout <seconds>`
  (10–3600; MCP: `node_settings`) re-creates Traefik: all websites of the node are unreachable for a few seconds, so show
  that to the user first and add `--confirm traefik` only after their OK.
- **Crash loop:** `status` shows restarts, the watchdog gives up after 3 restarts per hour (`WATCHDOG_GAVE_UP`) →
  look for the cause in `logs`, don't keep restarting.
- **After an adoption a port works only over IPv4:** fixed since v0.6 (ports without `host_ip` bind IPv4 and IPv6);
  in old app files remove `host_ip = "0.0.0.0"` and `apply`.
- **Certificates broken for all domains after an import:** a foreign ACME account in acme.json – nodectl never takes
  over accounts; if it was copied by hand: put the old acme.json back and use `certs import`.
- **`$VAR` in command is empty:** nodectl escapes `$` for Compose; the variable must be in `.env`/`[environment]`.
- **Job `lost`:** the process ended without a result (restart of the node or similar) → `status`, then repeat the
  action.
- **A stopped app is reported:** stopped on purpose? Then `app stop <app> --reason "…"` – doctor and watchdog ignore
  it.
