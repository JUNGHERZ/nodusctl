# Backup, restore, move

## Backup target (once per node) – credentials never through the chat
| Type | Example | Versions | Encrypted |
|---|---|---|---|
| `s3` | `--repository s3:https://s3.eu-central-1.amazonaws.com/bucket/node-1` | yes (restic) | yes |
| `sftp` | `--repository sftp:u123@u123.your-storagebox.de:/backups/node-1 --port 23` | yes (restic) | yes |
| `local` | `--repository local:/mnt/backup/restic` | yes (restic) | yes |
| `rsync` | `--target u123@host:/backups --port 23` | latest state only | no (.env only with `--include-env`) |

**Garage (your own S3 store in the fleet) – preferred if there is one.** Garage runs as a completely normal app
(image `dxflrs/garage`, S3 API through Traefik, e.g. `s3.example.com`, admin token as `GARAGE_ADMIN_TOKEN` in its
`.env`). Not every node needs a Garage – a node is only **connected** to one:
- MCP: `backup_target(node="<node>", op="garage_connect", garage_node="<garage-node>")`;
  nodusctl: `nodusctl garage-connect <node> --garage <garage-node>`.
- This creates the bucket `nodectl-<node>` on the Garage and a key **for this bucket only** (admin API,
  `garage grant`), sends the key through a pipe straight into `backup target set --stdin` on the node (nobody sees
  it), creates the restic repository (`backup target test`) and, if a new password was generated, returns a one-time
  link (`password_link`) → give it to the user, who stores the password in their password manager.
- A node is **not** connected to the Garage on itself (if the node fails, the backups would be gone too); use a second
  Garage in another place for it (e.g. on a server at a second site). Only deliberately: `allow_self` / `--allow-self`.
- Running it again is harmless (same bucket, same key). Another existing target is replaced only after confirmation;
  the old backups stay there. State of the Garage: `backup_target(op="garage_info")`
  or `nodusctl <garage-node> garage info`.
- Garage has no object versioning: the protection comes from the separation (each node sees only its own bucket).
- Use an existing bucket instead of `nodectl-<node>`: `bucket=` or `--bucket`. Disconnect a node (delete its key):
  `nodusctl <garage-node> garage revoke <node> --confirm <node> [--delete-bucket]` (Garage deletes only empty buckets).

**Another S3 provider:** `backup_target(op="link", type="s3", repository="s3:https://…/bucket")` or
`nodusctl <node> backup target link --type s3 --repository …` → one-time link; the user enters the access key, the
secret and, if needed, the region. Then `op="test"` and `op="password_link"`.
**SFTP/local/rsync:** `backup_target(op="set", type="sftp", repository=…, port=23)` or `backup target set …` – no
secrets; have the printed `public_key` added at the target (Hetzner Storage Box: authorized_keys), then `test`.
**Password:** `backup password-link` (MCP `op="password_link"`) shows the restic password once – without it the
backups are worthless if the node is lost. In the terminal, `backup password --reveal --confirm backup` still works.
The user can also pipe credentials in their own terminal:
`printf 'AWS_ACCESS_KEY_ID=…\nAWS_SECRET_ACCESS_KEY=…\n' | nodusctl <node> backup target set … --stdin`.

Retention: `--keep-daily 7 --keep-weekly 4 --keep-monthly 6`. The timer runs daily (`--backup-time` at `node init`).

## Backing up
- `backup run <app>` / `--all` (MCP: `backups(op="run")`), one snapshot per app: app file, `.env`, files, volumes with
  `backup = true`, databases as a dump (`pg_dumpall`, `mysqldump`/`mariadb-dump`, `mongodump`, Redis `SAVE`).
- Offer it before risky steps: database update, `volume rm --purge`, `app remove --purge-volumes`, migration.
- `status` warns with `BACKUP_NOT_CONFIGURED`, `BACKUP_NEVER`, `BACKUP_STALE` (> 26 h), `BACKUP_FAILED`.
- Stopped database: no dump possible – the volume files are backed up raw (consistent while the database is stopped).
- **Database inside the app container** (e.g. mongod in the app's own image, `MONGODB_URI=mongodb://127.0.0.1…`):
  nodectl recognizes type `database` by its image (postgres, mysql, mariadb, mongo, redis, valkey) – not a database
  built into the app. In that case add `[backup] dump = "mongo"` (or postgres/mysql/mariadb; fields: see `apps.md`) to
  the app file. Before each backup, a tool container runs briefly in the network of the app container (127.0.0.1
  there) and makes the dump; the raw files (`data_dir`, default e.g. `/data/db`) are skipped (`dump.raw_skipped`).
  Restore: volumes back, the app starts with an empty database folder, the dump is loaded (`mongorestore --drop`,
  `psql`, `mysql`). `--only <volume>` without `dump` leaves the database untouched. If the app isn't running, it is
  backed up raw. Moves still copy the raw files (with the app stopped). Not with `network_mode = "host"` (127.0.0.1
  would be the host). `doctor` warns if an app's `.env` points to a database on 127.0.0.1/localhost and
  `[backup] dump` is missing.
- The stopped copy that a move leaves behind is no longer backed up by the nightly run (`skipped` in the result).
- Exclude whole volumes: `backup = false` on the `[[volume]]`. Single folders inside: `[backup] exclude = ["/data/backup"]`
  (paths in the container, e.g. the app's own backups – otherwise you get backups of backups). Listed in the result
  under `excluded`. On restore these folders stay as they are.

## Backups follow the app (move)
- After `app move`, the target node remembers where the app ran before (`backup origin <app>`) and immediately starts
  a first backup (`result.backup.first_backup` = job). If the target has no backup target, the move warns
  (`BACKUP_TARGET_MISSING`) – then set one up with `backup_target`.
- `backup ls <app>` (MCP `backups(op="list", app=…)`) shows the app's own snapshots and, under `data.older`, the
  snapshots on the nodes before (only up to the move – a later app of the same name there doesn't count).
- Restore an older snapshot: `backups(op="restore", app=…, from_node="<old node>", snapshot=<id|latest>)` or
  `nodusctl <new> backup restore <app> --from-node <old> [--snapshot <id>] --confirm <app>`. The old node unpacks the
  snapshot (`backup export --stream`), the stream runs through your computer or the MCP server to the new node
  (`backup restore --stream`) – keys and passwords stay where they are. Without a move (app recreated by hand):
  nodusctl with `--host <host name of the old node>`.
- On the old node the snapshots stay as long as the retention allows (the longest of keep-daily days, keep-weekly
  weeks, keep-monthly months; default ~6 months), then the nightly run deletes them (`expired`).
  The same applies to removed apps. If the app comes back, everything stays.

## Restoring
1. Show `backup ls <app>`, choose the snapshot together with the user (older snapshots after a move: `data.older`,
   see above).
2. Say what will happen: the app stops, volumes are emptied and refilled, the database is initialized fresh and the
   dump is loaded, the app starts (without hooks). Partial restore: `--only uploads,dump`.
3. After the OK: `backup restore <app> --snapshot <id> --confirm <app>` (MCP: preview → `confirm_token`). Runs as a job.

## Moving an app to another node
`nodusctl app move <app> --from <a> --to <b>` or `app_move` (preview → OK → `confirm_token`).
- Transfers the app file, `.env`, files, volumes, database dump and certificates as a stream through your computer or
  the MCP server – the nodes need no access to each other, and the data doesn't pass through the model.
- Back to a node with a stopped copy (from an earlier move): works without `--force`; the old copy serves as the base,
  rsync transfers only the changes, the image is usually there already. A failure never deletes this copy.
- Default: the source is stopped, **not** deleted. `--keep-source-running` for tests (caution: two states).
- Afterwards: point the domains' DNS to the target node (it's in the result), check the target, and remove the
  source only when asked to (`app remove … --confirm`). The way back is in `data.rollback` (nodusctl).
- Certificates go along: the target answers with HTTPS right after the DNS switch.
- Failure: the source is started again automatically; whatever the move created on the target (a prepared app in the
  state "move in progress", pre-copied volumes) it cleans up itself (`app sync-abort <app>` on the target, which
  doesn't touch a running app). The result names the `failed_phase`.

**Short downtime even with lots of data (default):**
1. While the app keeps running: copy the Docker volumes ahead with rsync, prepare the target (app file, `.env`,
   keys, certificates; build or load the image – don't start it).
2. Stop the source, sync only the changes since step 1 (rsync), start the app on the target.
The downtime thus depends on the changes, not on the amount of data; a build doesn't fall into the downtime.
Fast start: without bind mounts and with the configuration unchanged since the preparation, the target starts right
after the last sync (`app sync-start`), without a second stream (`fast_start` in the result). `downtime_seconds`
measures until the app really answers on the target (`ready`; apps with a health check are routed by Traefik only
once they are healthy).
Right afterwards the old node sets up the forwarding; only then is the DNS switched. Result:
`presync` (statistics per round), `downtime_seconds`. Exceptions: database apps (consistent dump as before), bind
mounts (go along in the stream), `--keep-source-running`, the target has the app already (`--force`).
`--no-presync` = the old way.

**Auto-deploy moves along:** the read key for the repo and the webhook secret go along (the deploy key at GitHub
stays valid), and so does the commit state. On the target, polling takes effect immediately. The old copy is stopped
and ignores webhooks.
- Apps with a domain: the webhook URL is on the app domain (`https://<domain>/.well-known/nodectl-hook/<app>`) and
  follows the DNS switch – nothing to change at GitHub.
- Apps without a domain (node URL `https://<node>/hook/<app>`): `nodusctl app move` with a logged-in `gh` switches
  the URL itself; through the connector, give the user `result.auto_deploy.fix`. Until then, polling deploys.
- Auto-deploy through an Action over SSH (`nodusctl github-key`) must be set up again for the target. The Nodus
  Action keeps working for apps with a domain (its URL follows the DNS switch, the token moves with the app); for
  apps without a domain, run `nodusctl github connect <target> <app> --action` again.

**Switching DNS (LuaDNS, OVH):** set it up once – the access lives on one node (with the connector: the node of its
server):
1. `nodusctl <node> dns provider add <name> --type luadns|ovh [--endpoint eu]` or `dns_settings(op="add_provider")` →
   give the one-time link to the user, who enters the credentials (LuaDNS: e-mail + API key; OVH: application key,
   application secret, consumer key with rights on `/domain/zone/*`).
2. Check: `dns provider ls` (access ok, zones). For nodusctl, run `nodusctl dns-node <node>` once.
3. From then on `app move` switches all domains and redirect domains of the app: A/AAAA records that point to the old
   node get the addresses of the target (`nodectl ips`); AAAA is deleted if the target has no IPv6. Records that
   point elsewhere (CDN, other servers) and CNAMEs stay untouched and are listed in the result (`dns_switch`).
   `--no-dns` leaves the DNS alone. Preview: `dns switch … --dry-run`, current state: `dns show --domains …`.
4. A new (sub)domain for an app: `nodusctl dns-ensure <node> app.example.com` or
   `dns_settings(op="ensure", domains=[…], point_to="<node>")` creates missing A/AAAA records (existing ones stay;
   `--dry-run` shows them first). Then create the app with the domain – Traefik gets the certificate right away.
5. Switching without a move (e.g. to let a domain point to another node): connector
   `dns_settings(op="switch", domains=[…], point_to="<node>", from_node="<old node>")` – preview with
   `confirm_token`, run it after the OK; without `from_node`, all A/AAAA records of the names are switched. nodusctl:
   `nodusctl <dns-node> dns switch --domains … --from-ip … --to-ip …` (IPs: `nodusctl <node> ips`).
6. TTL during a move: with forwarding (default, point 7) there is no waiting – devices with the old address land on
   the old node and are passed on; the forwarding runs at least for the old TTL + 5 min. Only without forwarding
   (`--handoff 0` or `handoff_minutes=0`) does the move lower the TTL to 60 s and wait before the stop until the old
   TTL has expired (at most 300 s, `--dns-wait N` / `dns_wait_max_seconds`); afterwards the old TTL is restored.
   Certificates: `certificates` in the result (taken over or already there).
7. Forwarding afterwards: the old node forwards the app's domains to the new one over HTTPS for 30 min (at least the
   old TTL + 5 min; without DNS automation 24 h) (`app handoff`; host and SNI stay, the certificate is checked) –
   devices with a cached old address notice nothing. It ends by itself (watchdog) or immediately when the app starts
   again on the old node; by hand: `app handoff <app> --off`. Duration: `--handoff N` or `handoff_minutes` (0 = off).
8. With large TTLs (e.g. 7200), still run `dns ttl --domains … --ttl 60` (or `dns_settings(op="ttl")`) a few hours
   before, so that the change arrives everywhere quickly; afterwards set it back to 3600.
