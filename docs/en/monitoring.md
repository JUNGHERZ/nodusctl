# Metrics and watchdog

Nodus watches its nodes without a panel. `status` and `doctor` say what is wrong and how to fix it, metrics keep a history, a watchdog restarts what hangs, and one status address feeds the monitoring service you already use. This page is for whoever looks after the nodes: you, or your agent.

## Status

```bash
nodusctl web-1 status
nodusctl all status
```

`status` shows the node (its rules, uptime, load, memory, disk and version), the state of Traefik, every app with `running`, its domains, its image, `last_backup` and `stopped` if it was stopped on purpose, and the containers Nodus does not manage (`unmanaged_containers`). `nodusctl all` runs it on every node and returns one combined answer. Over MCP, `node_status`.

| Warning | Meaning |
|---|---|
| `APP_DOWN` | an app is deployed but not running |
| `TRAEFIK_DOWN` | Traefik is not running |
| `DOCKER_UNAVAILABLE` | Docker does not answer |
| `DISK_LOW` | less than 10 % free on `/` |
| `PROXY_TARGET_UNREACHABLE` | the target of a proxy app does not answer |
| `WATCHDOG_GAVE_UP` | the watchdog stopped trying for an app (see below) |
| `BACKUP_NOT_CONFIGURED`, `BACKUP_NEVER`, `BACKUP_STALE`, `BACKUP_FAILED` | see [Backups and Garage](backups.md) |
| `DEAD_CONTAINERS` | nameless Docker leftovers, harmless |

## Doctor

```bash
nodusctl web-1 doctor
```

`doctor` checks Docker, its disk use and the last build cache cleanup, Traefik and Let's Encrypt, the sender allowlists of the firewall, one-time links, the resources, every app (configuration, containers, route, `.env`, DNS record, changes not applied yet), certificates that expire within 14 days, backups, the watchdog and orphaned volumes. It changes nothing. Each finding has `check`, `status` (`fail`, `warn` or `ok`), `message` and, where there is one, a `fix`; failures come first. Shortened:

```json
{"ok": true, "command": "doctor", "node": "web-1", "data": {
  "summary": {"fail": 1, "warn": 1, "ok": 9}, "healthy": false, "findings": [
    {"check": "app.api", "status": "fail", "message": "nc-api exited", "fix": "nodectl logs api; nodectl apply api", "app": "api"},
    {"check": "certs", "status": "warn", "message": "Certificate shop.example.com expires in 9 days",
     "fix": "Check renewal: DNS + port 80; doctor shows ACME errors"},
    {"check": "docker", "status": "ok", "message": "Docker is running"}]},
 "warnings": []}
```

A `fix` names the command as it runs on the node. From your computer, put `nodusctl web-1` in front, as in `nodusctl web-1 logs api`. Over MCP, `node_doctor`.

## Metrics

```bash
nodusctl web-1 metrics
nodusctl web-1 metrics shop --volumes
```

One answer in the schema `nodectl.metrics/v1`: the host's CPU (with iowait and steal), memory and swap, disks with inodes, and network; per container and per app the CPU, memory, restarts, health and OOM kills; Docker's disk use with what can be reclaimed; and with `--volumes`, the size of each volume (`volume_bytes`). Docker counts CPU per core, so 200 % means two full cores; `cpu_percent_of_host` is the share of the whole server. Over MCP, `node_metrics`.

| Threshold | Default | Warning |
|---|---|---|
| `cpu_percent` | 90 | `CPU_HIGH` |
| `steal_percent` | 10 | `CPU_STEAL_HIGH` |
| `memory_percent` | 90 | `MEMORY_HIGH` |
| `swap_percent` | 50 | `SWAP_HIGH` |
| `disk_percent` | 85 | `DISK_HIGH` |
| `inode_percent` | 90 | `INODES_HIGH` |
| `container_memory_percent` | 90 | `CONTAINER_MEMORY_NEAR_LIMIT` |

More warnings come without a threshold: `CONTAINER_OOM_KILLED`, `CONTAINER_RESTARTED` (within the last 15 minutes), `CONTAINER_NOT_RUNNING` and `CONTAINER_UNHEALTHY`. Set a threshold to a value from 1 to 100; `config show` lists them all:

```bash
nodusctl web-1 config set alerts.disk_percent 80
```

## History

The timer `nodectl-metrics.timer` stores a sample every 5 minutes in `/opt/nodectl/state/metrics/` and keeps 7 days; `nodusctl web-1 config set metrics_retention_days 30` keeps more, up to 90.

```bash
nodusctl web-1 metrics history --since 7d
nodusctl web-1 metrics history shop --since 6h --points 100
```

`--since` takes minutes, hours or days (`30m`, `6h`, `7d`; default `6h`), and `--points` thins the series to 10 to 2000 points (default 300). The answer has `series` with the times in `t` and the values: for the node CPU, iowait, steal, load, memory, swap, root disk and network totals; for an app its CPU, memory and restarts. `summary` gives min, max and average per series, and `warning_counts` how often each warning came up. Over MCP, `node_metrics` with `since`.

Nodus does not balance load by itself. Your agent compares the history of your nodes and suggests moving an app to where there is room; see [Moving apps](moving-apps.md).

## Watchdog

The timer `nodectl-watchdog.timer` runs the watchdog every 2 minutes, the first time 3 minutes after boot. The watchdog:

1. starts Traefik if it is not running;
2. re-creates the containers of an app when they are missing;
3. restarts containers that are `unhealthy` in two runs in a row, so after about 4 minutes; this needs a health check in the image or the app file;
4. gives up after 3 interventions for an app within an hour (`WATCHDOG_GAVE_UP` in `status` and `doctor`) and tries again an hour later.

Docker itself restarts a container that crashes (restart policy `unless-stopped` by default). The watchdog leaves alone apps stopped on purpose (`app stop`), proxies, redirects and apps with `[watchdog] enabled = false`. `nodusctl web-1 config set watchdog false` turns these checks off for a node; the same timer still runs auto-deploy (webhook jobs, polling), ends the forwarding after a move and cleans up when a disk is full (see below).

## Build cache

Every build leaves layers behind that Docker keeps for the next one. With many rebuilds, by a coding agent for example, this cache grows to many gigabytes. So the timer `nodectl-cleanup.timer` runs `cleanup` every night, two hours before the backup, and deletes the build cache that no build has used for 7 days.

```bash
nodusctl web-1 cleanup --dry-run
nodusctl web-1 cleanup
nodusctl web-1 config set build_cache_days 3
```

- **What stays.** Images, containers and volumes. `rollback` keeps working; `[deploy] keep_images` limits the images of an app. Only the next build of something that hasn't been built for a while takes longer.
- **Preview.** `--dry-run` deletes nothing. It shows the size of the cache (`cache_bytes`) and what would go now (`freeable_bytes_estimate`). Old layers that newer ones build on stay until those go too.
- **Answer.** `cache_before_bytes` and `cache_after_bytes` are the cache without the layers that images use, and `freed_bytes` is the disk space gained.
- **Deploys go first.** While a deploy, a backup, another step of an app or any Docker build is running, the timer waits up to 30 minutes and then skips the night. By hand, the answer is `CONFLICT`; with `--async`, the job waits. A deploy that starts during a cleanup goes first, and the cleanup goes on afterwards. The first run on a node with a large cache can take hours; apps aren't affected.
- **Full disk.** When a disk Docker uses is above `alerts.disk_percent`, the watchdog's timer starts one cleanup of everything unused for 24 hours, at most once a day.
- **Setting.** `build_cache_days` takes 0 to 365 days; 0 turns all of this off.
- **Docker before 29.10.** With its containerd image store, these versions can't tell which cache images still use. So `cleanup` also deletes the cache behind existing images once it's unused for so long, and says so with the warning `BUILD_CACHE_SHARED`. The images stay; only the next build of such an app starts from scratch.

The audit log has an entry for each run with its trigger (`timer`, `manual` or `disk_full`), the space gained and any error. `doctor` shows the last run, and warns when it failed or when the last successful one is more than 3 days old. Over MCP, `node_cleanup` and `node_settings`.

Don't use `docker system prune` or `docker image prune -a` on a node: they also delete the images `rollback` needs.

## Updates

```bash
nodusctl web-1 app outdated
nodusctl web-1 app update db --tag 16.6
```

`app outdated` checks the apps of type `image` and `database` at their registry (Docker Hub, ghcr.io, lscr.io and others): a new image under the same tag, newer versions of the same major version (`newer_tags`, `latest_newer`) or a new major version (`newer_major_tags`). Each app gets a `status`, `update`, `major_available`, `current` or `unknown`, and the warnings are `UPDATE_AVAILABLE` and `MAJOR_VERSION_AVAILABLE`.

`app update` backs the app up first when the node has a target and the app has data (`backup_snapshot`; without a target, the warning `NO_BACKUP_BEFORE_UPDATE`; `--no-backup` skips it), then pulls the image and re-creates the app's containers. `--tag` writes the new version into the app file. A new major version of a database needs `--force`, because its data may need a migration; read its release notes first. Apps built from a repository are updated with a deploy. Over MCP, `updates_check`, and `app_run` with `action="update"` and `tag`.

## Status address

The status address is for a monitoring service: Uptime Kuma, UptimeRobot, Better Stack or any check that looks at the HTTP status code, and Prometheus. The MCP server serves it when it runs on a node with a domain of its own (see [Connect your agent](connect-your-agent.md)), and it covers every node of that server.

1. On the node with the server, run as root:

   ```bash
   bash mcp/install-mcp.sh --monitor on
   ```

2. The answer has `reveal_link`, a one-time link that shows the addresses once, for 30 minutes. They contain a read-only token of their own, not the token of the connector address. Running `--monitor on` again gives you a new link to the same addresses.
3. Add the address to your monitoring service.

| Address | Answer |
|---|---|
| `https://mcp.example.com/status/<monitor-token>` | JSON for all nodes: HTTP 200 when all is well, 503 when something needs attention |
| `https://mcp.example.com/status/<monitor-token>/metrics` | the same figures in the Prometheus text format, always with 200 |
| `https://mcp.example.com/status` with the header `Authorization: Bearer <monitor-token>` | the JSON, for services that send headers |

```json
{"ok": false, "checked_at": "2026-12-20T09:30:00Z", "nodes": {
  "web-1": {"reachable": true, "version": "1.1.3", "memory_percent": 41.2, "disk_percent": 38.0, "load": [0.42, 0.37, 0.31],
            "apps": {"total": 4, "running": 3, "stopped": [], "down": ["api"]}, "traefik": "running", "cpu_percent": 12.5,
            "certs_expiring": [], "problems": ["api is deployed but not running"], "notes": [], "ok": false}},
 "age_seconds": 12}
```

The answer is 503 when a node cannot be reached, an app is down, Docker or Traefik is off, the disk is nearly full (`DISK_LOW`, `DISK_HIGH`), memory or inodes are above their threshold, or a certificate expires within 7 days. Everything else, such as a missing backup target or high CPU, is a note (`notes`) and keeps 200. Values are cached for 30 seconds and certificates for 10 minutes, so frequent checks do not load the nodes. Prometheus gets `nodectl_up`, `nodectl_node_reachable`, `nodectl_node_ok`, `nodectl_node_cpu_percent`, `nodectl_node_memory_percent`, `nodectl_node_disk_percent`, `nodectl_apps_total`, `nodectl_apps_down`, `nodectl_app_down` and `nodectl_cert_days_left`.

`--monitor rotate` makes a new token, and the old addresses stop working; `--monitor off` turns the address off, and it answers 404. `https://mcp.example.com/healthz` answers `ok` without a token, but it only says that the MCP server runs.

## Next

- [Moving apps](moving-apps.md) — move an app to where there is room.
- [Backups and Garage](backups.md) — what the backup warnings mean.
