# Migrate from Easypanel

Nodus takes over a server that runs Easypanel: its services, domains, volumes, env files and certificates become apps on a node, on the same server or on a new one. This page is for the person who plans and runs the move. It goes through the steps in order, says what to check between them, and how to go back.

## Before you start

The migration is built in and has been proven on several production servers. Still, it is a step to plan, not a command to try out:

1. **Back up first.** Take a snapshot of the server at your provider, or back up its data in another way you trust. The export keeps a copy of Easypanel's configuration, but it does not replace a backup.
2. **Pick a time window.** Your apps are down from the export until the import has started them again.
3. **Add the server to your list**, with root access by SSH key. Run `node init` only where the steps below say so: as long as Easypanel runs, a plain `init` stops with `EASYPANEL_DETECTED`.

```bash
nodusctl node add web-1 --host 203.0.113.10 --email you@example.com
```

Every step runs as root with `nodusctl node migrate <node> <step>` and answers with one JSON object. Long steps take `--async`; you then follow them with `nodusctl node job web-1 <job-id>`. An agent can prepare the migration over MCP, with the prompt `plan_easypanel_migration` and the guide `nodus://guide/migration`, and check the result with `node_status` and `node_doctor`. The steps themselves run with `nodusctl`, from your computer.

## What comes along

| In Easypanel | On the node |
|---|---|
| service `<project>_<service>` | app `<project>-<service>` (`shop_db` becomes `shop-db`, `shop_shop` becomes `shop`), with the old name as an alias, so host names in values such as `DATABASE_URL` keep working |
| image of a service | `type = "image"`; Postgres, MySQL, MariaDB, MongoDB, Redis and Valkey become `type = "database"` |
| Compose service | `type = "compose"` under its old project name, so its volumes keep their names |
| environment | the app's `.env` file |
| domains and paths | `[http]` with domains, port and path |
| volumes and mounted folders | Docker volumes `nc-<app>-<name>` with the data; mounted files go to `/opt/nodectl/files/<app>/` |
| published ports | `[[port]]`, neighboring ports as one range; simple sender allowlists from `DOCKER-USER` become `allow_from` |
| command, entrypoint, limits, health check | the same settings in the app file |
| certificates | imported into Traefik, so HTTPS works at once |
| custom routes to a URL | `type = "proxy"` apps |
| domain redirects in `custom.yaml` | `[[redirect]]` at the app of the target domain, or a `type = "redirect"` app |
| stopped services | imported but not started; `app start` starts them later |

Not taken over: Docker secrets and configs, more than one replica (an app runs one container), Easypanel's own backups and cron jobs, and its access to GitHub. Images that Easypanel built from Git keep running as `type = "image"`, but without auto-deploy (warning `EASYPANEL_GIT_BUILDS`). With `--api-url https://panel.example.com/api --api-key-stdin` and Easypanel's API key on stdin, `inventory` and `export` read the repositories, and the export writes them into the app files as a commented suggestion. [Deploy from GitHub](deploy-from-github.md) shows how to switch such an app to `type = "dockerfile"`.

## Two paths

| | Normal path | Fast path |
|---|---|---|
| Data | packed into the export folder, then unpacked into the volumes | data folders renamed on the same disk; nothing is copied |
| Downtime | grows with the amount of data | does not grow with the amount of data |
| Easypanel goes | before `init`, so before the apps run on Nodus | at the end, after you have checked the apps |
| Works for | every server, also a move to a new node | the same server, when the dry run finds no problem: database services, data on another disk than Docker, large Compose project folders and other swarm services rule it out |

`inventory` and `init --prepare` cost no downtime. And since the certificates come along, HTTPS works as soon as the apps run, without waiting for Let's Encrypt.

## The normal path

1. **Take stock.** `inventory` only reads:

   ```bash
   nodusctl node migrate web-1 inventory
   ```

   ```json
   {"ok": true, "command": "migrate.inventory", "node": "web-1",
    "data": {"apps": [{"app": "shop", "easypanel_service": "shop_shop", "type": "image", "domains": ["shop.example.com"], "http_port": 3000,
                       "mounts": [{"name": "uploads", "target": "/app/uploads", "kind": "dir", "bytes": 734003200, …}],
                       "env_keys": ["DATABASE_URL", "SESSION_SECRET"], "notes": [], …}, …],
             "compose": [], "data_bytes": 1073741824, "free_bytes": 42949672960,
             "untouched": {"swarm_services": [], "containers": [], "foreign_routes": [], "custom_routes": []},
             "next": "export --out /root/easypanel-export --confirm easypanel  (stops the services)"}, "warnings": []}
   ```

   Check that every service you expect is in `apps` or `compose`, and that every service with a domain has its `domains`. Read the `notes` of each app, `untouched` (what the migration leaves alone) and every warning:

   | Warning | Meaning | What to do |
   |---|---|---|
   | `FOREIGN_SWARM_SERVICES`, `FOREIGN_ON_EASYPANEL_NETWORK` | other swarm services, or other containers on Easypanel's network | uninstall with `--keep-swarm` |
   | `FOREIGN_ROUTES` | domains that lead to containers outside Easypanel; they stop working after the uninstall | set those services up as apps first |
   | `CUSTOM_ROUTES_UNMAPPED` | custom Traefik rules that are not simple redirects | rebuild them by hand afterwards |
   | `HOST_UNIT_REFERENCES_SERVICE` | a systemd service on the host names an Easypanel service | check it after the migration |
   | `YAML_UNAVAILABLE` | Easypanel's Traefik configuration could not be read | on the server, `apt-get install python3-yaml`, then run `inventory` again |
   | `DISK_LOW` | the export does not fit on the disk | put `--out` on another disk |

2. **Export.** The downtime begins:

   ```bash
   nodusctl node migrate web-1 export --out /root/easypanel-export --confirm easypanel --async
   nodusctl node job web-1 20261220-101500-3f9a1c
   ```

   The export saves Easypanel's configuration and certificates, dumps the PostgreSQL, MySQL and MariaDB databases, stops the services, and packs the data, the env files and an app file per app into `/root/easypanel-export`. Check that there is no `DUMP_FAILED` or `STOP_TIMEOUT`, and compare the archives in its `data/` folder with the `bytes` of each mount in the inventory: they are compressed and smaller, but none may be close to empty where the volume held data. If data vanishes between inventory and export, the export stops with `DATA_VANISHED`, deletes nothing and starts the services again.

3. **Uninstall Easypanel**, as described below:

   ```bash
   nodusctl node migrate web-1 uninstall --bundle /root/easypanel-export --confirm easypanel
   ```

4. **Set up the node.** Use `--existing-host` when other containers or services outside Docker run on the server; without it, `init` also sets up the firewall, SSH hardening and automatic updates:

   ```bash
   nodusctl node init web-1 --existing-host
   ```

5. **Import:**

   ```bash
   nodusctl node migrate web-1 import --bundle /root/easypanel-export --apply
   ```

   The import writes the app files and `.env` files, unpacks the volumes, takes over the certificates and starts the apps, databases first. Without `--apply` it only restores, and you start each app with `apply`. `--force` also writes over app files that exist and into volumes that are not empty.

6. **Check.** In the import's answer, `apply` says `ok` for each app, or `not started` for a service that was stopped in Easypanel. Then look at the node, run `env check` for each app, and open every domain in a browser:

   ```bash
   nodusctl web-1 status
   nodusctl web-1 doctor
   nodusctl web-1 env check shop
   ```

## The fast path

1. **Prepare**, without downtime. `init` sets up everything but does not start Traefik, because ports 80 and 443 still belong to Easypanel:

   ```bash
   nodusctl node init web-1 --existing-host --prepare
   ```

2. **Dry run.** It changes nothing; `ok_to_proceed` must be `true` and `problems` empty:

   ```bash
   nodusctl node migrate web-1 export --out /root/easypanel-export --confirm easypanel --move-data --dry-run
   ```

3. **Switch over.** The downtime begins. The export pauses Easypanel's panel and its Traefik, stops the apps, moves their data folders into the export folder and takes over the certificates. `init` then starts Nodus' Traefik, and the import moves the folders into the volumes and starts the apps:

   ```bash
   nodusctl node migrate web-1 export --out /root/easypanel-export --confirm easypanel --move-data
   nodusctl node init web-1 --existing-host --during-migration
   nodusctl node migrate web-1 import --bundle /root/easypanel-export --apply
   ```

   Compose projects stay where they are: the same project name keeps the same volumes, and only the project folder is copied.

4. **Check** as on the normal path, then uninstall Easypanel.

## Onto a new node

Export on the Easypanel server with `--save-images`, which also saves the images Easypanel built itself. Copy the export folder to the new node as root and keep it private: it holds the env values in plain text. Then set up the new node and import there:

```bash
nodusctl node migrate web-1 export --out /root/easypanel-export --confirm easypanel --save-images
nodusctl node add web-2 --host 198.51.100.20 --email you@example.com
nodusctl node init web-2
nodusctl node migrate web-2 import --bundle /root/easypanel-export --apply
```

Afterwards point the domains to the new node ([DNS](dns.md)). On the old server, `resume` starts Easypanel again, and `uninstall` removes it once you no longer need it. For a rehearsal, `export --no-stop` copies while the services keep running; only the database dumps are consistent then (warning `HOT_COPY`), and the real export needs another `--out` or `--force`.

## Stop or go back

| Where you are | Way back |
|---|---|
| after `inventory` | nothing to undo; it only reads |
| on the normal path, after `export` | `resume` starts the Easypanel services again; the export stays |
| on the fast path, after `export`, `init` or `import` | `resume` removes the imported apps, stops Nodus' Traefik, moves the data back and starts Easypanel |
| after `uninstall` | no command: the export folder still holds everything for another `import`; to return to Easypanel, reinstall it and unpack `easypanel-etc.tar.gz` from the export folder to `/` |

```bash
nodusctl node migrate web-1 resume --bundle /root/easypanel-export
```

The migration deletes no data on its way: the export keeps Easypanel's configuration in `easypanel-etc.tar.gz`, and `uninstall` never prunes Docker volumes or images and moves `/etc/easypanel` aside instead of deleting it.

## Uninstall Easypanel

```bash
nodusctl node migrate web-1 uninstall --bundle /root/easypanel-export --confirm easypanel
```

`uninstall` checks the export against its checksums first and refuses if it is incomplete, and on the fast path as long as data still waits in the export folder. Then it removes Easypanel's services, leaves the Docker swarm and moves `/etc/easypanel` to `/root/easypanel-etc.removed-<time>`. At the end it checks that the containers that ran before still run (`FOREIGN_CONTAINER_GONE`) and, if Nodus' Traefik does not run yet, that ports 80 and 443 are free (`PORTS_BUSY`). Domains under `easypanel.host` belong to Easypanel and may stop working.

| Flag | Effect |
|---|---|
| `--keep-swarm` | removes only Easypanel and keeps the swarm; needed after `FOREIGN_SWARM_SERVICES` or `FOREIGN_ON_EASYPANEL_NETWORK` |
| `--keep-etc` | leaves `/etc/easypanel` where it is |

When everything runs, clean up:

- Delete the export folder: it holds the `.env` values in plain text.
- Delete `/root/easypanel-etc.removed-<time>` once you no longer need it.
- At GitHub, remove Easypanel's webhooks and its GitHub app or token.
- Give the node a backup target; until then `status` warns with `BACKUP_NOT_CONFIGURED`.

## Next

- [Prepare a node](prepare-a-node.md) — what `node init` sets up, and its options.
- [Deploy from GitHub](deploy-from-github.md) — auto-deploy for the apps Easypanel built from Git.
- [Backups and Garage](backups.md) — a backup target for the node.
