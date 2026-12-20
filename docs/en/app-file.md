# The app file

An app file describes one app in TOML: where its code or image comes from, its domains, ports and volumes, and the `.env` keys it needs. This page is the reference for the file: a complete example, every section and key, the six app types, what an app file in the repository may do, and how to apply a file.

## Where the file lives

`nodectl` keeps one file per app on the node, in `/opt/nodectl/apps/<app>.toml`. You don't edit it there: `app add` checks a file and writes it, `app show` shows it. An app name has up to 40 characters from `a-z`, `0-9` and `-` and doesn't start with `-`. Part of the file can also live in the app's repository, see [below](#the-app-file-in-the-repository).

## A complete example

```toml
name = "shop"
type = "dockerfile"

[source]
repo = "git@github.com:acme/shop.git"
branch = "main"
app_file = "nodus.toml"

[http]
domains = ["shop.example.com"]
port = 3000
redirect_www = true

[env]
required = ["STRIPE_KEY"]
generate = { SESSION_SECRET = "hex:32" }

[environment]
TZ = "UTC"

[[volume]]
name = "uploads"
mount = "/app/uploads"

[resources]
memory = "512m"
cpus = 1.5

[healthcheck]
test = ["CMD", "wget", "-qO-", "http://localhost:3000/health"]
interval = "30s"

[hooks]
pre_deploy = "npm run migrate"

[deploy]
trigger = "webhook"
ref_env = true
```

The file holds no secrets. Values belong in the `.env`: see [Env and secrets](env-and-secrets.md).

## Top-level keys

| Key | Type | Meaning | Default |
|---|---|---|---|
| `name` | string | name of the app; must match the file name | the app name |
| `type` | string | `dockerfile`, `image`, `compose`, `database`, `proxy` or `redirect` | required |
| `image` | string | image of an `image` app, e.g. `ghcr.io/acme/api:1.4` | — |
| `engine` | string | image of a `database` app, e.g. `postgres:16` | — |
| `restart` | string | Docker restart policy | `unless-stopped` |
| `command`, `entrypoint` | list or string | replace the image's command or entrypoint; with `entrypoint` alone, the image's command stays | from the image |
| `user`, `working_dir` | string | user and working directory in the container | from the image |
| `aliases` | list | more host names on the Docker network `edge` | `nc-<app>` only |
| `container_name` | string | name of the container | `nc-<app>` |
| `network_mode` | string | `host`, `none`, `bridge` or `container:<name>`; the app leaves `edge`, and `[[port]]` is ignored | — |
| `networks` | list | more external Docker networks | — |
| `privileged`, `cap_add`, `cap_drop`, `devices`, `security_opt`, `sysctls`, `extra_hosts`, `shm_size`, `tmpfs`, `group_add`, `hostname`, `init`, `dns`, `ulimits`, `stop_grace_period`, `stop_signal` | as in Compose | passed on to Docker Compose unchanged | — |
| `backup_raw` | boolean | `database`: back up the raw files as well as the dump | `false` |

Compose leaves a `$` in `command`, `entrypoint`, `user`, `working_dir`, `[healthcheck]` and `[environment]` alone: it reaches the container as written, so the shell in the container expands `$VAR`.

## [source]

| Key | Type | Meaning | Default |
|---|---|---|---|
| `repo` | string | `https://github.com/…` for a public repository, `git@github.com:…` for a private one | required for `dockerfile` and `compose` |
| `branch` | string | branch that is deployed | `main` |
| `path` | string | folder in the repository: build context or Compose folder | `.` |
| `dockerfile` | string | Dockerfile, relative to `path` | `Dockerfile` |
| `compose_file` | string | Compose file, relative to `path` | `docker-compose.yml` |
| `compose_project` | string | an existing Compose project name to keep, with its volumes | `nc-<app>` |
| `app_file` | string | app file in the repository, relative to `path`, ending in `.toml` | — |

## [http]

| Key | Type | Meaning | Default |
|---|---|---|---|
| `domain` or `domains` | string or list | public domains, with SSL from Let's Encrypt | — |
| `port` | integer | port in the container; required with a domain, except for `proxy` | — |
| `path` | string | route only requests under this path prefix | — |
| `redirect_www` | boolean | redirect `www.<domain>` to `<domain>` | `false` |
| `service` | string | `compose`: the service that gets the domains | `web`, `app`, `frontend`, `server`, else the first |
| `url` | string | `proxy`: the target, e.g. `http://192.0.2.20:5000` | — |
| `tls_skip_verify` | boolean | `proxy`: accept a self-signed certificate at an `https` target | `false` |

## [env]

| Key | Type | Meaning | Default |
|---|---|---|---|
| `required` | list | keys the app needs, in addition to `.env.example` in the repository | — |
| `ask` | list | keys a person enters through a one-time link; `env check` lists them under `ask_human` | — |
| `generate` | table | keys that get a random value when missing, e.g. `{ SESSION_SECRET = "hex:32" }` | — |
| `from_example` | boolean | count the keys of `.env.example` as required | `true` |
| `public`, `secret` | list | mark keys as plain settings or as secrets | guessed from name and value |

## [[volume]]

One block per volume. Unknown fields are refused.

| Key | Type | Meaning | Default |
|---|---|---|---|
| `name` | string | name; the Docker volume is `nc-<app>-<name>` | required |
| `mount` | string | path in the container | required |
| `backup` | boolean | include in backups | `true` |
| `readonly` | boolean | mount read-only | `false` |
| `type`, `source` | string | `type = "bind"` with `source = "/srv/data"` mounts a folder of the node | Docker volume |
| `docker_name`, `external` | string, boolean | use an existing Docker volume under its own name | — |

## [[port]]

One block per port that is not HTTP. Ranges, public ports and allowlists: [Domains, SSL, redirects](domains-ssl-redirects.md).

| Key | Type | Meaning | Default |
|---|---|---|---|
| `published` | integer or string | port on the node, or a range such as `"10000-10100"` | required |
| `target` | integer or string | port in the container, a range of the same length | required |
| `protocol` | string | `tcp` or `udp` | `tcp` |
| `host_ip` | string | address to bind, e.g. `127.0.0.1` for local use only | all IPv4 and IPv6 addresses |
| `allow_from` | list | IPv4 networks that may connect; the port is then published over IPv4 only | everyone |

## [deploy] and [hooks]

| Key | Type | Meaning | Default |
|---|---|---|---|
| `[deploy] trigger` | string | `manual`, `webhook` or `poll` | `manual` |
| `[deploy] poll_minutes` | integer | how often the node checks the branch, 0 to 1440; `0` = off | 15 with `webhook`, 2 with `poll` |
| `[deploy] keep_images` | integer | images kept for `rollback` | `5` |
| `[deploy] health_timeout` | integer | seconds the node waits after a deploy until the new container runs steadily, 0 to 3600; `0` = no check | `120` |
| `[deploy] rollback` | boolean | start the version before again if the new one doesn't come up | `true` |
| `[deploy] ref_env` | boolean or table | sets `GIT_SHA` and `DEPLOY_TIMESTAMP` in the container; other names with `{ ref = "APP_VERSION", time = "BUILT_AT" }` | off |
| `[hooks] pre_deploy` | string or list | runs in a one-off container from the new image before it goes live | — |
| `[hooks] post_deploy` | string or list | runs in the new container after the start | — |
| `[hooks] service` | string | `compose`: the service the hooks run in | required for `compose` |
| `[hooks] timeout` | integer | seconds per command | `900` |

How deploys and hooks run: [Deploy from GitHub](deploy-from-github.md).

## Other sections

| Section | Example | Meaning |
|---|---|---|
| `[resources]` | `memory = "512m"`, `cpus = 1.5` | limits for memory and CPU |
| `[healthcheck]` | `test = [...]`, `interval = "30s"` | Docker health check, keys as in Compose; the watchdog restarts a container that stays unhealthy |
| `[environment]` | `TZ = "UTC"` | plain variables, visible in the file |
| `[extra_labels]` | `"com.example.team" = "web"` | more Docker labels |
| `[watchdog]` | `enabled = false` | the watchdog leaves this app alone |
| `[build]` | `args_from_env = ["PUBLIC_API_URL"]` | values from the `.env` that `docker build` gets as build arguments |
| `[backup]` | `dump = "postgres"`, `exclude = ["/data/cache"]` | a database inside the app's container, folders to skip; see [Backups and Garage](backups.md) |
| `[[file]]` | `name`, `mount`, `mode` | a file stored with `file put`, mounted read-only |
| `[[redirect]]` | `from`, `to`, `permanent`, `keep_path` | redirects; see [Domains, SSL, redirects](domains-ssl-redirects.md) |

## App types

**`dockerfile`** builds an image from a repository with a Dockerfile, one per commit.

```toml
type = "dockerfile"
[source]
repo = "https://github.com/acme/shop.git"
[http]
domain = "shop.example.com"
port = 3000
```

**`image`** runs a finished image. `deploy` pulls it again; `app update` moves to a newer tag.

```toml
type = "image"
image = "ghcr.io/acme/api:1.4"
[http]
domain = "api.example.com"
port = 8080
```

**`compose`** runs a Compose file from a repository. Your file stays as it is; `nodectl` lays an override on top with labels, the network `edge`, Traefik routing and a restart policy for services without one. The `.env` is Compose's variable file, so the compose file uses its values as `${KEY}`.

```toml
type = "compose"
[source]
repo = "https://github.com/acme/blog.git"
compose_file = "compose.yml"
[http]
domain = "blog.example.com"
port = 8080
service = "web"
```

**`database`** runs `postgres`, `mysql`, `mariadb`, `mongo`, `redis` or `valkey` from the official image. The volume `data` comes by itself, `env check` asks for `POSTGRES_PASSWORD` (or `MYSQL_ROOT_PASSWORD`, `MARIADB_ROOT_PASSWORD`), and backups take a dump first. Other apps reach it as `nc-db`.

```toml
type = "database"
engine = "postgres:16"
```

**`proxy`** gives a target outside Docker a domain with SSL: a device in your network, a service on the node (`http://host.docker.internal:<port>`) or another server. There is no container; `status` checks that the target answers.

```toml
type = "proxy"
[http]
domain = "nas.example.com"
url = "http://192.0.2.20:5000"
```

**`redirect`** holds domains that only redirect, without a container.

```toml
type = "redirect"
[[redirect]]
from = ["old-shop.example.com", "www.old-shop.example.com"]
to = "https://shop.example.com"
```

## The app file in the repository

What the app needs can live in its repository; where it runs stays on the node. For `dockerfile` and `compose` apps, set `[source] app_file` in the node's file. Any relative path to a `.toml` file works; these pages use `nodus.toml`.

```toml
# on the node: apps/shop.toml
type = "dockerfile"
[source]
repo = "https://github.com/acme/shop.git"
app_file = "nodus.toml"
[http]
domain = "shop.example.com"
```

```toml
# in the repository: nodus.toml
[http]
port = 3000
[env]
required = ["STRIPE_KEY"]
[[volume]]
name = "uploads"
mount = "/app/uploads"
```

`nodectl` reads the file after each checkout and merges it with the node's file:

- **The node wins.** In `[http]`, `[env]`, `[deploy]`, `[hooks]`, `[environment]` and `[resources]`, keys merge one by one, and the lists `[env] required` and `ask` add up. Any other section or list, such as `[[volume]]` or `[backup]`, comes from the repository only if the node's file has none.
- **Never from the repository:** `name`, `type`, `[source]`, `aliases`, `container_name`, `networks`, `[extra_labels]`, `[[redirect]]`, the keys `domain`, `domains`, `redirect_www` and `url` in `[http]`, `trigger` and `poll_minutes` in `[deploy]`, and `[env] public`. `plan` lists them under `ignored`.
- **Only after approval:** `[[port]]`, folders of the node (`type = "bind"`), `privileged`, `cap_add`, `devices`, `security_opt`, `sysctls` and `network_mode`. Until a person approves them, they are left out, and a deploy of a commit that asks for new or changed ones stops with `APPROVAL_REQUIRED`. The running version stays.

`plan` shows under `repo_file` what comes from the repository and what waits under `needs_approval`. Show the request to the person, then approve:

```bash
nodusctl web-1 app approve shop                  # preview: what the file asks for
nodusctl web-1 app approve shop --confirm shop   # approve; a waiting commit is deployed as a job
```

Over MCP, `app_repo_approve` does the same in two steps, the second with the `confirm_token`. An approval covers exactly these parts; when they change, the app asks again.

## Apply a file

1. Hand the file to the node:
   ```bash
   nodusctl web-1 app add shop --stdin < shop.toml
   ```
   `app add` checks the file and writes it, and starts nothing. A file that doesn't fit stops with `CONFLICT` and says why. `--force` replaces an existing file. Flags work too: `app add shop --type dockerfile --repo https://github.com/acme/shop.git --domain shop.example.com --port 3000`.
2. See what is missing and what would change:
   ```bash
   nodusctl web-1 env check shop
   nodusctl web-1 plan shop
   ```
   `plan` changes nothing. It lists `actions` such as `build`, `create`, `recreate` and `update_redirects`, the `changes` field by field, and warnings such as `ENV_INCOMPLETE` or `PORT_PUBLIC`.
3. Start the app:
   ```bash
   nodusctl web-1 deploy shop
   ```
   `deploy` fetches the latest code or image. After a change to the file or the `.env`, `apply` is enough: it builds only if there is no image yet.

Single parts change with their own commands, followed by `plan` and `apply`: `volume add`, `port add` and `file put`. Over MCP, `app_define` writes the file (`replace=true` replaces it) and returns the plan, and `app_run` with `action="deploy"` or `"apply"` starts the app.

## Next

- [Deploy from GitHub](deploy-from-github.md) — builds, auto-deploy and rollback.
- [Env and secrets](env-and-secrets.md) — fill the `.env` without a chat.
- [Domains, SSL, redirects](domains-ssl-redirects.md) — domains, certificates and ports.
