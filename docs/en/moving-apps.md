# Moving apps

`nodusctl app move` takes an app to another node with its data, its certificates, its webhook, its backups and its DNS records. This page shows what to check first, what happens step by step, how to move back, and what to do when a move fails.

## Before you move

- **Both nodes are in your node list** (`nodusctl node ls`) and prepared with Nodus.
- **The target has room.** Nodus does not check this for you. Compare the size of the app with the free disk and memory of the target:

  ```bash
  nodusctl web-1 metrics shop --volumes
  nodusctl web-2 metrics
  ```

- **A DNS node is set**, if the app has domains and you want their records switched for you: `nodusctl dns-node web-1` (see [DNS](dns.md)). Without one, you switch the records yourself; the result tells you which domain should point where.
- **The target has a backup target.** Otherwise the app is not backed up there, and the move warns with `BACKUP_TARGET_MISSING`.

## Move an app

```bash
nodusctl app move shop --from web-1 --to web-2
```

| Flag | Default | What it does |
|---|---|---|
| `--force` | off | overwrites an app of the same name that runs on the target |
| `--keep-source-running` | off | leaves the app running on the old node, for tests: no forwarding, no DNS switch, and from then on two copies with two states |
| `--no-presync` | off | skips the copy ahead: stops first, then streams everything |
| `--no-dns` | off | leaves the DNS records alone, even with a DNS node |
| `--handoff N` | 30 | minutes the old node forwards the domains to the new one; `0` turns the forwarding off |
| `--dns-wait N` | 300 | only with `--handoff 0`: the most seconds to wait for the old TTL before the stop |

## What happens

1. **Copy ahead.** While the app keeps running, its Docker volumes go to the target with rsync. The data flows through your computer: the nodes need no access to each other, and nothing passes through the model.
2. **Prepare the target.** The app file, the `.env`, the files, the keys, the certificates and the webhook secret go to the target, and the image is built at the deployed commit or pulled. Nothing starts yet.
3. **Short stop.** The app stops on the old node, and a second rsync round copies only what changed since step 1.
4. **Start on the target.** If the configuration is unchanged and the app has no host folders, the prepared app starts at once (`fast_start`). Otherwise a last stream brings the rest, such as host folders or a database dump, and starts it.
5. **Forwarding.** The Traefik of the old node passes requests for the app's domains on to the new node over HTTPS, with the host name kept and the certificate checked. Devices that still have the old address cached notice nothing. The forwarding runs for 30 minutes, at least for the old TTL plus 5 minutes, and for 24 hours when no DNS node is set or you use `--no-dns`. It ends by itself, or at once when the app starts again on the old node; `nodusctl web-1 app handoff shop --off` ends it by hand.
6. **DNS switch.** With a DNS node, A and AAAA records that point to the old node get the addresses of the new one, at LuaDNS or OVH. Records that point elsewhere and CNAMEs stay as they are.
7. **Webhook and backups follow.** A webhook on the app's own domain follows the DNS switch. A webhook on the node's address is moved at GitHub when `gh` is logged in on your computer; otherwise the result has the command in `auto_deploy.fix`, and polling deploys in the meantime. The new node records where the older backups are and starts a first backup.

The app is away from the stop in step 3 to the start in step 4. How long depends on how much changed since the first round and how fast the app starts, not on how much data it has: measured moves were away for about a dozen seconds. A database app (`type = "database"`) is not copied ahead. It moves as a consistent dump, so its stop lasts as long as the dump and the load. `--keep-source-running`, `--no-presync` and `--force` onto a running app skip the copy ahead as well. A volume or host folder marked `backup = false` does not move: on the target it starts empty.

## The answer

Shortened:

```json
{"ok": true, "command": "app.move", "data": {
  "app": "shop", "from": "web-1", "to": "web-2", "seconds": 96, "downtime_seconds": 11.4, "fast_start": true,
  "presync": {"volumes": ["uploads"], "prepare_seconds": 74},
  "handoff": {"until": "2026-12-20T11:17:31.204816+00:00", "domains": ["shop.example.com"]},
  "dns_switch": {"ok": true, "via": "web-1", "results": [
    {"domain": "shop.example.com", "provider": "luadns", "zone": "example.com", "steps": ["A 203.0.113.10 → 198.51.100.20"]}]},
  "backup": {"older_backups_on": ["web-1"],
             "first_backup": {"job": "20261220-101231-9f8e7d", "check": "nodusctl web-2 job wait 20261220-101231-9f8e7d"}},
  "source_state": "stopped (not deleted)",
  "rollback": "nodusctl web-2 app remove shop --confirm shop && nodusctl web-1 apply shop"},
 "warnings": []}
```

`downtime_seconds` runs from the stop until the start on the target has returned. `dns` lists the domains you have to point yourself, with the address. `next` says what to check.

## After the move

1. Check the app: `nodusctl web-2 status`, then open its domain.
2. Keep the stopped copy on the old node for a while: it is the fastest way back. Remove it once you are sure: `nodusctl web-1 app remove shop --confirm shop`.
3. If the app deploys through a GitHub Action (`nodusctl github-key`), set that up again for the new node.

## Moving back

```bash
nodusctl app move shop --from web-2 --to web-1
```

This works without `--force` while `web-1` still has the stopped copy. The copy is the base: rsync sends only the changes, and the image is usually there already. A failed move never removes that copy.

## When a move fails

- The answer is `MOVE_FAILED` with a hint. If the app was already stopped, the old node starts it again, and a lowered TTL is set back.
- On the target, the move removes only what it created itself: an app in the state `move in progress` and the volumes copied ahead. A running app and a stopped copy from an earlier move stay untouched. The hint says what was cleaned up.
- If the hint says the target was not cleaned up, run the cleanup yourself. It refuses with `CONFLICT` when the app is in operation on that node:

  ```bash
  nodusctl web-2 app sync-abort shop
  ```

- Then try again. If the copy ahead was the problem, `--no-presync` takes the plain way.

## Over MCP

`app_move` with `app`, `from_node` and `to_node`, plus `force`, `keep_source_running`, `dns_wait_max_seconds` and `handoff_minutes` if needed. The first call returns a preview: the volumes, what happens to the old copy, which domain should point where, whether DNS switches by itself, and the forwarding. Your agent shows it to you and calls again with the `confirm_token` only after your OK. The move runs as a job `move-…` on the MCP server; `job_get` shows its `phase`, and a failure names its `failed_phase`. Over MCP, the move also waits up to 2 minutes until the app answers on its domain on the target (`ready`) before it sets up the forwarding, and `downtime_seconds` runs until then.

## Spreading the load

Nodus does not balance load by itself. Your agent reads the metrics of every node, suggests where an app would have room, and moves it after your OK. See [Metrics and watchdog](monitoring.md).

## Next

- [DNS](dns.md) — set up the DNS node that switches the records.
- [Backups and Garage](backups.md) — what happens to the backups of a moved app.
