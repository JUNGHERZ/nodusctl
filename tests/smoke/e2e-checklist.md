# End-to-end checklist

A manual test of a release on real machines, before it is published: nodes, apps, hooks and the Action, backups,
moving an app, the MCP server and an agent. The unit tests and `tests/smoke/*.sh` cannot cover these, because they
need Docker, Traefik and SSH between real machines.

The last run is at the end: what passed, what is open, and what it found.

## Setup

Three throwaway Ubuntu 24.04 machines with systemd: A and B for the tests, C fresh for the copy prompt. On a Mac,
OrbStack works (`orb create ubuntu:noble <name>`). On each: `openssh-server`, and the public half of a **test key**
in `/root/.ssh/authorized_keys`, never your own key.

Keep the client away from real nodes. Everything goes into one test folder:

- `ssh` and `scp` wrappers first on `PATH`: `exec /usr/bin/ssh -F <folder>/ssh_config "$@"`.
- `ssh_config` with `IdentityFile <folder>/id_ed25519`, `IdentitiesOnly yes` and `UserKnownHostsFile
  <folder>/known_hosts`.
- `NCTL_CONFIG=<folder>/nodes.json` and `NODECTL_MCP_VENV=<folder>/mcp-venv`.
- The client from the packed npm package, not from the checkout:
  `python3 scripts/pack-npm.py --out <folder>/pkg`, `npm pack <folder>/pkg`,
  `npm install -g --prefix <folder>/npm <tgz>`, then `<folder>/npm/bin` on `PATH`.

Test domains under `.test` in `/etc/hosts` of A and B, for example `<ip-a> a.m7.test whoami.m7.test gh.m7.test
notes.m7.test` and `<ip-b> b.m7.test s3.m7.test`. On the Mac, `curl --resolve <domain>:443:<ip>`.

Let's Encrypt cannot reach the machines, so use a test CA:

- a certificate for `*.m7.test` as Traefik's default certificate: certificate, key and a file with
  `tls.stores.default.defaultCertificate` in `/opt/nodectl/traefik/dynamic/`;
- the CA in the trust store of the machines (`update-ca-certificates`) and in the helper image `nodectl/helper:1`
  (rebuild it with the CA under the same tag);
- the CA in the CA bundle of the Traefik container, for the forwarding after a move. Traefik is created anew by
  some changes, for example setting the link domain; add the CA again before testing the forwarding.

### OrbStack

- `*.orb.local` goes through OrbStack's HTTPS proxy with a CA of its own, even between the machines. Use the `.test`
  names for HTTPS; SSH over `*.orb.local` works.
- `nodectl ips` reports the address the Mac sees for the machine. `app move` points DNS and the forwarding there, and
  from the other machine that address cannot be reached (502). For the test, run
  `nodusctl <a> app handoff <app> --to-ip <ip of B among the machines> --minutes 30`.
- The claude CLI needs its own login (`claude auth login`). Strip the variables of a surrounding Claude session
  (`CLAUDE*`, `ANTHROPIC*`) from the environment of a nested `claude -p`.

## Checks

### Client and nodes

- [ ] `nodusctl version` from the installed package
- [ ] `node add <a> --host <host-a> --email <mail>`, same for B
- [ ] `node init <a> --async`, then `next` until done: all steps, Docker, ufw with 22/80/443, no warnings
- [ ] `status` ok, `doctor` healthy (one warning without a link domain)
- [ ] Unknown flags: `nodusctl <a> status --bogus` and `nodusctl app move <app> --from <a> --to <b> --plan` answer
      `USAGE` with exit code 2, and nothing runs

### Apps, deploy, rollback

- [ ] Image app (`traefik/whoami`): `app add`, `plan` shows create, `deploy`, HTTPS through Traefik
- [ ] Rollback: change the image to one that does not stay up (`alpine:3.20`) → `ROLLED_BACK`, `data` names both
  versions, the old version answers again, exit 1; `status.last_error` explains it; `plan` shows no changes
- [ ] Dockerfile app from GitHub (`https://github.com/traefik/whoami`, branch `master`): built, HTTPS

### Build cache

With the line `hours = …` in the test node's `nodectl` changed to `(3 if full else 20) / 3600` (seconds instead of days),
and Docker's data on a small ext4 disk (btrfs frees space late, so `freed_bytes` would be 0). Build images with several
layers and a builder stage, and restart Docker between the build and the cleanup: with one layer, or without the restart,
a cleanup that removes only the top layer looks right.

- [ ] `node update` of an older node: `nodectl-cleanup.timer` is enabled, two hours before the backup, and has not run yet
- [ ] Old cache is gone after `cleanup`, fresh cache is still used; `freed_bytes` matches the cache that went
- [ ] `rollback` to the image before works after `cleanup`
- [ ] The same on Docker before 29.10 with the containerd image store and the base image on the node (`docker pull alpine:3`):
      old cache goes as well, with the warning `BUILD_CACHE_SHARED`
- [ ] `build_cache_days` 0: nothing is deleted by hand, by the timer or on a full disk
- [ ] `cleanup` during a deploy: `CONFLICT`; with `--async` it waits; the deploy succeeds
- [ ] A deploy during the cleanup of a large cache (some hundred records, `RUN echo $N` with a build argument) takes little
      longer than alone, and the cleanup goes on after it
- [ ] Disk above `alerts.disk_percent`: one run with 24 h, no second one the same day
- [ ] `doctor` shows the last run, `audit` has an entry with trigger and bytes for each

### Long uploads

With a small HTTP server behind Traefik that reads the whole body, and `curl --limit-rate 100k -T <file>`:

- [ ] A node set up with 1.0.0 and updated: Traefik is untouched, an upload of 68 seconds ends after 60 with an error
- [ ] `config set request_timeout 600` asks for `--confirm traefik`; with it, the same upload succeeds
- [ ] `init` again keeps the value; on a new node it is 600
- [ ] `doctor` has no finding `traefik.request_timeout`

### Hook and Action

- [ ] `config set link_domain a.m7.test`, `hook enable gh --poll 0`
- [ ] POST without a token and with a wrong one: 401; valid: 202 with a request id
- [ ] `GET …/requests/<id>` without a token 401, unknown id 404; the state goes `running` → `done`
- [ ] Three requests in a row: the first two end `superseded` by the third, the third `done`
- [ ] The Action (`node deploy/index.js` with the `INPUT_*` variables, `GITHUB_OUTPUT`, `GITHUB_STEP_SUMMARY`):
  exit 0, outputs `request`, `state`, `job`, `ref`, `image`, `url`, `urls`, summary "… is live"; the token is in no
  log line, output or summary
- [ ] The Action with a commit that does not exist: exit 1, `NOT_FOUND`

Never print hook answers whole: an echo app such as whoami sends the `Authorization` header back. Show only chosen
JSON fields, and leave `::add-mask::` lines out of Action logs.

### Backups and moving

- [ ] Garage app on B (see below): first deploy with `[env] generate`, `garage layout assign` and `apply`,
  `garage info` healthy
- [ ] `garage-connect <a> --garage <b>`: bucket, key, restic repository, `password_link`
- [ ] App with a volume on A: `backup run`, `backup ls`, change the content, `backup restore --snapshot latest
  --confirm <app>` brings the old content back
- [ ] B backs up to a target of its own (in the test `garage-connect <b> --garage <b> --allow-self`)
- [ ] `app move <app> --from <a> --to <b>`: volumes copied ahead, short downtime, source stopped (not deleted),
  first backup on B, `older` lists the snapshots on A
- [ ] Forwarding: A answers for the app's domain with B's content
- [ ] On B: `backup restore <app> --from-node <a> --snapshot <id> --confirm <app>` brings A's older content back

### MCP and agents

- [ ] `nodusctl mcp setup`, `mcp check`, `mcp version`; all tools over stdio
- [ ] A Python MCP client: read tools, `app_define`, `app_run` with `action="deploy"` as a job, `app_env` with
  `op="generate"` (fingerprint only), `app_remove` in two steps (a wrong token gives `CONFIRM_INVALID`)
- [ ] `nodusctl mcp --config <file>` without `NCTL_CONFIG`
- [ ] `skill install` writes to `~/.claude/skills/nodus` and `~/.agents/skills/nodus`, `--codex` only to the second
  (test with `HOME` set to a test folder)
- [ ] Claude Code without the UI, shut off from everything else:
  `claude -p … --restricted --strict-mcp-config --mcp-config <only the Nodus server> --plugin-dir skills/nodus
  --tools Read,Skill --allowedTools mcp__nodus` with `ENABLE_CLAUDEAI_MCP_SERVERS=false`. Before anything else,
  check the init event: only `nodus` among the MCP servers. Read, deploy, and a removal: the agent stops at the
  preview and asks; after a yes it removes the app
- [ ] Codex with the skill and `nodusctl mcp`
- [ ] The copy prompt from the landing page on the fresh machine C, with an agent that may only run `nodusctl`
  (`--tools Bash,Read,Skill --allowedTools 'Bash(nodusctl:*)'`) and a `nodusctl` wrapper that sets `HOME` and
  `NCTL_CONFIG` to a test folder

### Only with a published release or a public machine

- [ ] `npm install -g @jungherz-de/nodusctl` from the registry, then the copy prompt in a fresh agent session
- [ ] `.env` one-time link in a browser
- [ ] Real Let's Encrypt certificates

## Tested Garage app

`garage.toml` (app file):

```toml
name = "garage"
type = "image"
image = "dxflrs/garage:v2.1.0"

[http]
domains = ["s3.example.com"]
port = 3900

[env]
generate = { GARAGE_RPC_SECRET = "hex:32", GARAGE_ADMIN_TOKEN = "hex:32" }

[[volume]]
name = "meta"
mount = "/var/lib/garage/meta"

[[volume]]
name = "data"
mount = "/var/lib/garage/data"
```

Garage's own config, stored with `nodusctl <node> file put garage garage.toml --mount /etc/garage.toml`:

```toml
metadata_dir = "/var/lib/garage/meta"
data_dir = "/var/lib/garage/data"
db_engine = "sqlite"
replication_factor = 1
rpc_bind_addr = "[::]:3901"
rpc_public_addr = "127.0.0.1:3901"

[s3_api]
s3_region = "garage"
api_bind_addr = "[::]:3900"
root_domain = ".s3.example.com"

[admin]
api_bind_addr = "[::]:3903"
```

After `deploy garage`, give the Garage node its role once:

```bash
nodusctl <node> app exec garage --confirm garage -- /garage status          # shows the node id
nodusctl <node> app exec garage --confirm garage -- /garage layout assign -z dc1 -c 1G <node-id>
nodusctl <node> app exec garage --confirm garage -- /garage layout apply --version 1
```

## Last run: 1.0.0, 2026-12-20

OrbStack on a Mac, Ubuntu 24.04.5 arm64, Docker 29.10.2, client from the packed package 1.0.0.

| Area | Result |
| --- | --- |
| Client and nodes | passed; `next` hints show a literal `<node>` (backlog) |
| Apps, deploy, rollback | passed; rollback after about 16 s; `doctor` does not mention the rollback (backlog) |
| Hook and Action | passed, including `superseded` and the unknown commit |
| Backups and moving | passed after the fix for `[env] generate` (below); downtime of the move 1.4 s; forwarding with the OrbStack step above |
| MCP | passed; 27 tools |
| Claude Code | passed; stopped at the removal preview and asked; after the yes in a resumed session the token was unknown, so it fetched a new preview and removed the app |
| Codex | not tested, not installed |
| Unknown flags (run again after the fix below) | passed: `USAGE` with exit code 2 from the node, from `nodusctl app move`, through the MCP server and through a gateway key, whose forced command still passes `--scope`; the backup timer with `--scheduled`, the Action, both moves (1.5 s downtime each) and `backup restore --from-node` ran as before |
| Copy prompt | passed with the package installed beforehand: the agent found `nodusctl`, ran `skill install`, read `SKILL.md` and `setup.md`, then `node add`, `node init --async`, `status` and `doctor` on C; 11 turns. Shell loops and `a \|\| (b)` were refused by Claude Code's permission check, and the agent went on with single commands |
| Registry, one-time link, Let's Encrypt | open, need a published release or a public machine |

Found and fixed:

- `[env] generate` created the values only after the compose model was built. On the first deploy the container
  started without them, and Garage looped with "rpc_secret value is missing" until a second deploy.
- Unknown options were ignored. `nodusctl app move <app> --from <a> --to <b> --plan` moved the app: there is no
  `--plan`, and `nodusctl app move` has no preview (MCP `app_move` has one). The node program did the same
  (`status --bogus` answered ok). Now `nodectl`, `nodusctl`, the Easypanel migration and the MCP server's command line
  answer `USAGE` (exit code 2) before anything runs.

Found, in the backlog (SPEC.md §17): the `<node>` hints, `doctor` after a rollback, a German message in `volume add`,
confirmation tokens that do not survive a restart of the MCP server, a Garage example for the backup docs, and the skill's claim that `status` reports `BACKUP_NOT_CONFIGURED` on a node without apps.

## Build cache cleanup, 2027-01-01

Two OrbStack machines, Ubuntu 24.04 arm64, set up with nodectl 0.12.2 and then updated: Docker 29.10.2 with the
containerd image store and Docker 28.5.2 with overlay2, Docker's data on ext4. All checks under "Build cache" passed on both,
and then on 29.1.0 and 29.8.2 with the containerd image store.

- Docker 29.1.0 to 29.9.1 with the containerd image store mark cache as shared with an image as soon as its base image is on
  the node as an image. `docker builder prune` without `--all` then deletes none of it. 29.10.0 and overlay2 are right.
  `cleanup` adds `--all` on the versions concerned; images started and `rollback` worked on all of them.

- `until` counts from the last use. Of two layers built 23 seconds before, `until=12s` deleted the one not used since and
  kept the one used 2 seconds before.
- The estimate of `--dry-run` matched what went (31.5 of 63 MB), and `freed_bytes` matched it on ext4.
- A build finished while 15 prunes with `until=1s` ran next to it.
- Docker 29 counts layers that images use as build cache (151 MB where Docker 28 says 21 MB); `cleanup` leaves them out.
- `keep_images` does nothing for a Compose app that builds its own images: after four deploys, three nameless images were
  left on overlay2, none with the containerd image store (backlog, SPEC.md §17).

### Again for 1.1.1, the same day

On a production node, 1.1.0 freed 0.2 of 16.7 GB. The records there came from before a restart of Docker: `until=` deletes the
top layer, and that marks the layer below as used just now. 29.1.0, 29.8.2 and 29.10.2 all do this. The checks above had
missed it, because their images had one layer and Docker had not been restarted.

With records picked by nodectl and deleted by id, on 28.5.2 (overlay2), 29.1.0, 29.8.2 and 29.10.2, each with a builder stage
of three layers, two more in the final image and a restart in between: old cache gone (0 of 5 layers), fresh cache complete
(5 of 5), `--dry-run` equal to what went, `rollback` fine. On 29.1.0 and 29.8.2 also: a deploy during a cleanup and a cleanup
during a deploy, a build while unused records were deleted next to it 28 times, the timer, and the full disk.

### And for 1.1.2

On a production node with 5,500 records (238 GB), 1.1.1 deleted in requests of 2,000 records. Docker answered nothing about its
build cache meanwhile (`system/df` ran into every time limit), so new builds would have waited for more than an hour. Ending the
client stopped the deletion at once and released the lock, without harm (tried on 29.1.0 first). With portions of ten on
29.1.0: a deploy in the middle of 1,455 deletions took 24 instead of 14 seconds, and the cleanup went on after it.

### And for 1.1.3

After that deletion was cut off, the production node kept 73 records marked as in use, though nothing was built. 1.1.2 took them
for a running build: it waited 30 minutes and deleted nothing. Docker drops such marks only when it restarts. On 29.1.0:

- A deletion killed after 1.3 seconds left 128 of 780 records marked. The next cleanup did not wait and deleted them all (the
  six hours were 20 seconds in the test copy).
- A cleanup asked to end (`SIGTERM`) stopped after 30 of 475 records and left no marks.
- `doctor` with a Docker that refuses `docker ps`: one finding instead of one for each app. A stopped container with a health
  check is no longer called unhealthy.

The checks of 1.1.1 passed again on 29.1.0 and 29.10.2.

## Long uploads, 2027-01-01

On the same machines, with Traefik v3.6 from `init`; all checks under "Long uploads" passed.

- Node set up with 1.0.0: an upload of 68 seconds ended with a 502 after 60.2 seconds. After `config set request_timeout 600`
  the same upload got its 200 after 68.0 seconds.
- New node: 600 from the start. With 10, an upload of 20 seconds ended after 10.2 seconds; with 30 it got through.
- While Traefik was re-created, the node did not answer for 0.3 to 1.8 seconds.
