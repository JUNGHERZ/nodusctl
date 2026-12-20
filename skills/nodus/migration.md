# Migrating from Easypanel

Everything here is a **root step** through `nodusctl node migrate <node> <step>` (long steps with `--async`,
then `nodusctl node job <node> <id>`). Through the connector, only prepare and explain, don't run anything.
Step by step, never in one go; get an explicit yes before `export` and again before `uninstall`.

## Ports and host firewall
- Easypanel/Swarm lists every port separately; the migration merges consecutive ports into ranges.
- Custom rules in `DOCKER-USER` of the form `! -s NET … --dport N -j DROP` (e.g. SIP only from the trunk) are taken
  over as `allow_from` (`FIREWALL_RULE_TAKEN_OVER`); other rules are reported as `FIREWALL_RULES_UNMAPPED`.
- Host services that address the Easypanel service by name (e.g. a port watcher after redeploys) are reported as
  `HOST_UNIT_REFERENCES_SERVICE`. After the migration, check them and turn them off once nodectl has taken over the
  task – have the old rule removed only when `firewall show` shows `in_sync: true`.

## Fast path for large amounts of data (same server, same disk)
Instead of packing and unpacking the data (≈ 20 MB/s, more than an hour of downtime for 100 GB), the data folders
are only renamed. Downtime ≈ 1 minute. Steps:
1. Beforehand, without downtime: `nodusctl node init <node> --existing-host --prepare` (everything except starting
   Traefik).
2. Trial run: `nodusctl node migrate <node> export --out /root/easypanel-export --confirm easypanel --move-data --dry-run`
   (`ok_to_proceed`, `problems`; changes nothing).
3. Switch-over: `export … --move-data` (pauses Easypanel's management and its Traefik → no deploys, ports free; stops
   the apps cleanly; moves the folders into the bundle) → `nodusctl node init <node> --existing-host --during-migration`
   → `import --bundle … --apply` (moves the data into the nodectl volume, starts) → check.
4. Only then `uninstall --bundle … --confirm easypanel` (refuses as long as the data isn't in the volume).
The way back until step 4: `resume --bundle …` – removes the nodectl app, moves the data back, starts Easypanel.
Compose projects stay where they are (same project name → same volumes; only the project folder is copied,
at most 500 MiB; bind mounts into Easypanel's folder outside the project rule out the fast path).
The export takes over the certificates beforehand, before nodectl's Traefik starts; errors appear as `CERTS_NOT_TAKEN`.
Not possible with database services or another disk (`MOVE_NOT_POSSIBLE` → normal path).

## Workflow (on the same server)
1. `inventory` (read-only): services, domains, ports, volumes, env keys (without values), amount of data.
   Go through it with the user – especially `inventory.untouched` and all warnings `FOREIGN_*`, `EASYPANEL_GIT_BUILDS`.
2. `export --out /root/easypanel-export --confirm easypanel` → **downtime begins**: database dumps, stop services,
   save data, app files, certificates (`certs/easypanel-acme.json`). Aborting is still possible now: `resume --bundle …`.
3. `uninstall --bundle … --confirm easypanel` → verifies checksums, removes Easypanel, leaves the swarm, moves
   `/etc/easypanel` to `/root/easypanel-etc.removed-<time>` (delete it only after a successful check). Never
   `docker system prune`. With foreign swarm services only with `--keep-swarm`.
4. `nodusctl node init <node>` – on servers with other containers `--existing-host`.
5. `import --bundle … --apply` → volumes back, databases first, certificates taken over, apps start.
6. `status`, `doctor`, have the user check the domains in the browser.

Onto a **new** server: export with `--save-images` (it also saves the images Easypanel built itself), copy the folder,
then after `init` run `import` there.

## What is taken over, and how
- Swarm service `project_service` → app `project-service` with the alias `project_service` (old hostnames in
  `DATABASE_URL` keep working). Postgres/MySQL/MariaDB → `type = database`, Compose → `type = compose` with the old
  project name.
- Env values, command, mounts, ports, limits, health checks, domains.
- Services that are **stopped** in Easypanel are imported but not started (marked as "was stopped in Easypanel";
  doctor/watchdog leave them alone). Start them later with `app start`.
- Custom forwards ("Custom" routes to a URL) → `type = proxy`.
- **Domain redirects** from Easypanel's own Traefik configuration (`custom.yaml`: router → `redirectRegex` →
  `noop@internal`) are taken over: if the target domain points to a migrated app, the redirect is attached to that
  app as `[[redirect]]`; otherwise an app `redirect-<target>` (`type = redirect`) is created for each target domain.
  Their certificates are taken over as well. Other custom rules are listed under `CUSTOM_ROUTES_UNMAPPED` (rebuild
  them by hand).
- Compose services that Easypanel addresses as `<project>_<service>` get their domain on the Compose stack.
- **Certificates** are taken over (`certs import --domains …`), Easypanel's ACME account never – Traefik renews
  later with its own account. Result: HTTPS works immediately, no Let's Encrypt limits. If Traefik rejects the file,
  the old state is restored automatically (`CERTS_REJECTED`).
- Not taken over: Docker secrets/configs, replicas > 1 (one container), Easypanel backups and cron jobs.

## GitHub deploys from Easypanel
Easypanel builds from Git with a GitHub access of its own (token or GitHub App, in Easypanel's settings). That is not
how Nodus does it, and it is **deliberately not taken over** (warning `EASYPANEL_GIT_BUILDS`):
1. The images built by Easypanel (`easypanel/…`) keep running unchanged after the import as `type = image` –
   no downtime, but no more auto-deploy.
2. With `--api-url https://<panel>/api --api-key-stdin` on `inventory`/`export`, the migration writes the repo into
   the app file as a commented-out suggestion (`type = "dockerfile"`, `[source] repo/branch/path`).
3. Switch each app over: take over the comment (`app add --stdin --force`), add the read key from `repokey <app>` to
   the repo as a deploy key without write access, `deploy`, then set up auto-deploy (`apps.md`): the webhook with
   `nodusctl github connect <node> <app>`, the Nodus Action after the repo's tests with
   `nodusctl github connect <node> <app> --action`, or an Action over SSH with
   `nodusctl github-key <node> <app> --repo owner/name` + workflow `github/deploy.yml`.
4. Have the user clean up at GitHub: Easypanel's webhook in the repo; revoke the Easypanel GitHub App or the token.
5. If Easypanel built **without a Dockerfile** (Nixpacks/Buildpacks; a hint in the `notes`): nodectl needs a
   Dockerfile in the repo. Until then the old image keeps running.

## Lessons from real migrations
- Server with foreign production containers: the migration touches only services under `/etc/easypanel/projects`;
  afterwards `uninstall` checks that all foreign containers that ran before are still running. Still, present
  `inventory.untouched` beforehand and agree on the order.
- Downtime for domains behind Easypanel's Traefik: a few minutes between `uninstall` and import (the certificates are
  taken over, so no waiting for Let's Encrypt).
- Optionally adopt foreign containers afterwards (`app adopt`, `apps.md`). Check first whether other containers
  address them by their **container name** (the name stays, the IP changes) – Home Assistant, for example, used host
  IP addresses, so no problem.
- After a successful migration, have things cleaned up: `/root/easypanel-export` contains `.env` files in plain
  text → delete it as soon as everything runs; `*-pre-nodectl` containers after 1–2 days with `app adopt-cleanup`;
  remove temporary SSH keys.
- Services outside Docker (e.g. a pm2 Node service on a port of its own, NFS): the migration leaves them alone, but
  an `init` without `--existing-host` would cut them off with ufw – `init` then stops with `HOST_SERVICES_EXPOSED`.
  On such servers use `--existing-host` or a targeted `--allow-port`.
- Empty Easypanel installation (panel only): `inventory` reports `NOTHING_FOUND`; export → uninstall → init → import
  takes a few minutes. The panel domain has no route afterwards.
- Newer Easypanel versions write `Host("domain")` instead of ``Host(`domain`)`` – both are recognized. If `inventory`
  still shows `domains: []` for services with a domain, stop before the export and check.
- **Easypanel volumes as references:** Easypanel often creates volumes as local "bind" volumes whose data lives under
  `/etc/easypanel/projects/<project>/<service>/volumes/…`; the Docker volume is empty once the service runs.
  The migration therefore copies the folder itself, aborts the export if data "vanishes" between inventory and
  copy (`DATA_VANISHED`, the services start again automatically), and `uninstall` moves `/etc/easypanel`
  to `/root/easypanel-etc.removed-<time>` instead of deleting it. Have it deleted only after a successful check.
  Always before `uninstall`: compare the archive size in the export with the amount of data in the inventory.
- **Services outside Docker (e.g. a production database):** `init` installs only missing packages and switches off
  `needrestart` – earlier versions upgraded existing packages, and Ubuntu then restarted services.
  Still check the service before and after every step, and record it as a node rule.
- No backup target? `status` reports `BACKUP_NOT_CONFIGURED` – accept it deliberately or set one up (`move-backup.md`).
- **Compose projects with an Easypanel network:** if a Compose service is attached to the external network
  `easypanel-<project>` so that other apps can reach it (e.g. n8n → a sandbox API), the import replaces the network
  with `edge` (warning `COMPOSE_NETWORK_SWITCHED`, the original is kept as `<file>.easypanel`). Aliases are kept.
  Afterwards check from the other app that the name resolves.
- **One-off services in Compose** (others wait for them with `service_completed_successfully`, e.g. to create
  certificates): nodectl sets no restart policy for them and counts them as done once they exit with code 0 (since
  0.8.6). With older versions the service restarted endlessly and `compose up` waited forever.
- **Easypanel backups under `/etc/easypanel/backups`** end up in the configuration archive of the export as well and
  make the preparation longer (example: 5.9 GB ≈ 5 minutes, without downtime – the services are still running then).
