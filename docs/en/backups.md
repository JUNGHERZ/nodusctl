# Backups and Garage

Every node backs up its apps to one target of its own: an S3 bucket, an SFTP server, a folder or an rsync mirror. This page covers what a backup holds, how to set the target and keep its password, how to run, list and restore backups, Garage as the store for your other nodes, and what happens to the backups of an app that moves.

## What a backup holds

Each app gets a snapshot of its own: its app file, its `.env`, its files (`[[file]]`), the data of its volumes and, for databases, a dump.

| Part | How it is backed up |
|---|---|
| Docker volumes | as files; a volume with `backup = false` in its `[[volume]]` block is left out |
| Host folders (`type = "bind"`) | as files, from their folder on the node |
| Compose apps | every volume of the Compose project |
| Database apps (`type = "database"`) | a dump from the running container: `pg_dumpall` for PostgreSQL, `mariadb-dump` or `mysqldump` for MariaDB and MySQL, `mongodump` for MongoDB. Redis and Valkey save first (`SAVE`) and are copied as files. A stopped database is copied as files. |
| A database inside the app's own container | a dump, when the app file asks for it (below) |

Some apps run their database inside their own container, for example MongoDB in the app's image. Tell Nodus in the app file:

```toml
[backup]
dump = "mongo"                # or "postgres", "mysql", "mariadb"
exclude = ["/data/backup"]    # folders inside volumes to leave out
```

Before each backup, a short-lived tools container joins the app's network and dumps the database over 127.0.0.1. The raw database files (`data_dir`, for MongoDB `/data/db` by default) are left out, and the result says so in `dump.raw_skipped`. If the app is not running, its files are copied instead. Optional fields: `data_dir`, `port`, `user`, `password_env`, `uri_env`, `tools_image`, `service` (the Compose service with the database) and `keep_raw`. It does not work with `network_mode = "host"`. `doctor` warns when an app's `.env` points to a database on 127.0.0.1 and `[backup] dump` is missing.

`exclude` takes up to 20 absolute paths in the container that lie inside a volume, without wildcards: for example the app's own backup folder, so you do not back up backups. The result lists them under `excluded`, and a restore leaves those folders as they are.

## Targets

| `--type` | Example | Versions | Encrypted |
|---|---|---|---|
| `s3` | `--repository s3:https://s3.example.com/nodus-web-1` | yes | yes |
| `sftp` | `--repository sftp:backup@backup.example.com:/nodus/web-1` | yes | yes |
| `local` | `--repository local:/mnt/backup/restic` | yes | yes |
| `rsync` | `--target backup@backup.example.com:/nodus` | latest state only | no |

The first three use restic: it keeps versions, deduplicates and encrypts everything with the node's backup password. `rsync` mirrors only the latest state, unencrypted, and leaves `.env` files out unless you add `--include-env` (warning `RSYNC_NO_VERSIONS`); the target needs rsync installed. A `local` folder is lost with the server unless it is a separate disk.

## Set the target

For S3 with keys from your provider:

1. Create the target with a one-time link:

   ```bash
   nodusctl web-1 backup target link --type s3 --repository s3:https://s3.example.com/nodus-web-1 --region eu-central-1
   ```

2. Give the link to the person who has the keys. They enter the access key, the secret and, if needed, the region; the target is saved then. The link needs the node's link domain, otherwise the command stops with `NOT_CONFIGURED`.
3. Check the access. This also creates the restic repository (`initialized_now`):

   ```bash
   nodusctl web-1 backup target test
   ```

4. Keep the password (next section).

If you hold the keys yourself, pipe them in from your own terminal instead: `printf 'AWS_ACCESS_KEY_ID=…\nAWS_SECRET_ACCESS_KEY=…\n' | nodusctl web-1 backup target set --type s3 --repository s3:https://s3.example.com/nodus-web-1 --stdin`.

SFTP, local and rsync need no secret:

```bash
nodusctl web-1 backup target set --type sftp --repository sftp:backup@backup.example.com:/nodus/web-1 --port 23
```

The answer has `public_key`, the node's backup key. Add it to `authorized_keys` at the target (a Hetzner Storage Box, for example, takes it there and listens on port 23), then run `backup target test`.

Setting a target again replaces the old one. Its backups stay where they are, but Nodus no longer reads them. `nodusctl web-1 backup target show` shows the current target without secrets. Over MCP, `backup_target` with `op="link"`, `op="set"`, `op="test"` and `op="show"`; replacing a different target needs a `confirm_token` first.

## The backup password

restic encrypts the backups with a password that the node generates the first time you set a target (warning `SAVE_RESTIC_PASSWORD`). Without it nobody can read the backups, not even you. It stays the same when you change the target.

```bash
nodusctl web-1 backup password-link
```

The one-time link shows the password and the repository once, for 30 minutes (`--ttl` up to 60). Open it yourself and keep the password in your password manager. In your own terminal, `nodusctl web-1 backup password --reveal --confirm backup` prints it instead (warning `SECRET_REVEALED`). Over MCP, `backup_target` with `op="password_link"`.

## Schedule and retention

Every node runs `backup run --all` once a night through the systemd timer `nodectl-backup.timer`: at 03:15 by default, with up to 20 minutes of random delay. A run missed while the server was off follows when it starts. Pick another time when you prepare the node, with `--backup-time 02:30` for `nodusctl node init`. Without a target the nightly run does nothing.

After each run, restic keeps per app and node:

| Flag | Default | Keeps |
|---|---|---|
| `--keep-daily N` | 7 | the latest snapshot of each of the last N days |
| `--keep-weekly N` | 4 | one snapshot per week for N weeks |
| `--keep-monthly N` | 6 | one snapshot per month for N months |

Set them with `backup target set` or `backup target link`. To change only the retention, run `backup target set` again with the same type and repository; keys and password stay. `--no-prune` on `backup run` skips the cleanup once.

## Run and list backups

```bash
nodusctl web-1 backup run shop
nodusctl web-1 backup run --all --async
nodusctl web-1 job wait 20261220-094102-a1b2c3
```

```json
{"ok": true, "command": "backup.run", "node": "web-1", "data": {"results": [
  {"snapshot": "4f2a9c1e", "bytes_added": 2097152, "bytes_total": 734003200, "files": 5120,
   "app": "shop", "volumes": ["uploads"], "dump": null, "at": "2026-12-20T09:41:07+00:00", "duration_s": 18.6}],
 "errors": [], "retention_applied": true}, "warnings": []}
```

If the target cannot be reached, the run stops with `BACKUP_UNREACHABLE` before it copies anything. If some apps fail, `ok` is `false` with `BACKUP_PARTIAL` (or `BACKUP_FAILED` when none worked), and `data` still lists what worked.

```bash
nodusctl web-1 backup ls shop
nodusctl web-1 backup status
```

`backup ls` lists snapshots with `id`, `time`, `host`, `app` and `bytes`; without an app, those of all apps of this node. `backup status` shows the last run per app. `status` and `doctor` warn with `BACKUP_NOT_CONFIGURED`, `BACKUP_NEVER`, `BACKUP_STALE` (last backup older than 26 hours) and `BACKUP_FAILED`. Over MCP, `backups` with `op="run"`, `op="list"` and `op="status"`.

## Restore

1. Pick a snapshot with `nodusctl web-1 backup ls shop`.
2. Know what happens: the app stops, its volumes are emptied and filled from the snapshot, a database starts empty and the dump is loaded, then the app starts again, without hooks. The app file and the `.env` stay as they are on the node.
3. Restore:

   ```bash
   nodusctl web-1 backup restore shop --snapshot 4f2a9c1e --confirm shop
   ```

Without `--snapshot`, the latest snapshot is used. `--only uploads,dump` restores some parts: volume names and `dump`; without `dump`, the database stays untouched. Long restores take `--async`. Over MCP, `backups` with `op="restore"`: the first call shows a preview with the latest snapshots and a `confirm_token`, the second call with the token restores.

## Garage for your other nodes

Garage is an S3 store that runs as an ordinary app on one of your nodes, here `store-1`. The other nodes back up to it, each into a bucket of its own with a key of its own. Garage keeps no object versions; the protection is the separation, because each node sees only its own bucket.

What Nodus needs from the Garage app:

- the image `dxflrs/garage`: Nodus finds the app by it, and `--app` names it when a node runs more than one;
- the S3 API on a domain: `[http]` with `domain = "s3.example.com"` and `port = 3900`;
- the admin token as `GARAGE_ADMIN_TOKEN` in its `.env`, or as `admin_token` in its `garage.toml`;
- the app running, with Garage itself set up as its documentation describes.

Connect a node:

```bash
nodusctl garage-connect web-1 --garage store-1
```

1. On `store-1`, Nodus creates the bucket `nodectl-web-1` and a key that may read and write only that bucket.
2. The key goes through a pipe straight into `backup target set --stdin` on `web-1`; nobody sees it.
3. `backup target test` creates the restic repository.
4. If `web-1` had no backup password yet, the answer has `password_link` for you.

Then run `nodusctl web-1 backup run --all`, or wait for the night.

- A node never backs up to its own Garage: `garage-connect` stops with `SELF_TARGET`, because the backups would be lost with the node. Back up `store-1` to a Garage or another target elsewhere. `--allow-self` exists for a deliberate exception.
- Running it again is harmless: same bucket, same key. If the node already backs up to another target, `garage-connect` stops with `CONFLICT`; `--force` replaces the target, and the old backups stay there unread. `--bucket` uses an existing bucket instead of `nodectl-<node>`.
- `nodusctl store-1 garage info` shows endpoint, region, health and buckets, without secrets.
- `nodusctl store-1 garage revoke web-1 --confirm web-1` deletes the node's key. `--delete-bucket` also removes the bucket, but Garage deletes only empty buckets.

Over MCP, `backup_target` with `op="garage_connect"` and `garage_node="store-1"`, and `op="garage_info"`.

## When an app moves or goes

- After `nodusctl app move`, the new node records where the app ran before (`backup origin`) and starts a first backup at once (`backup.first_backup` in the result). If the new node has no target, the move warns with `BACKUP_TARGET_MISSING`.
- The older snapshots stay at the old node's target. `nodusctl web-2 backup ls shop` lists them under `data.older`, only those from before the move.
- Restore one of them through your computer; keys and passwords stay on their nodes:

  ```bash
  nodusctl web-2 backup restore shop --from-node web-1 --snapshot 4f2a9c1e --confirm shop
  ```

  For an app you set up again by hand instead of moving it, add `--host` with the host name of the old node. Over MCP, `backups` with `op="restore"` and `from_node`; it runs as a job `brestore-…` on the MCP server, and `job_get` follows it.
- An app that left a node, by a move or by `app remove`, keeps its snapshots there as long as the retention keeps snapshots at all: the longest of `--keep-daily` days, `--keep-weekly` weeks and `--keep-monthly` months of 31 days, so 186 days by default. Then the nightly run forgets them (`expired` in its result). If the app comes back to that node, they stay.
- The stopped copy a move leaves behind is not backed up again (`skipped` in the result).

## Next

- [Moving apps](moving-apps.md) — take an app to another node with its data and backups.
- [Metrics and watchdog](monitoring.md) — backup warnings in `status` and `doctor`.
