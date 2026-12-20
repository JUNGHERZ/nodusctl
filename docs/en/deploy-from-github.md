# Deploy from GitHub

A `dockerfile` or `compose` app gets its code from a GitHub repository. This page shows what a deploy does, how to follow it and roll it back, and the ways to deploy on every push: a webhook with `github connect`, the Nodus Action after your tests, a webhook set up by hand, or an Action over SSH.

## Public and private repositories

A public repository needs nothing more than its address: `repo = "https://github.com/acme/shop.git"`.

A private one uses the SSH address, `repo = "git@github.com:acme/shop.git"`, and the node reads it with a key of its own:

1. Create the node's read key and print its public half:
   ```bash
   nodusctl web-1 repokey shop
   ```
2. On GitHub, add it under the repository's **Settings → Deploy keys**. Leave **Allow write access** off.
3. Deploy:
   ```bash
   nodusctl web-1 deploy shop
   ```

Without the key, a deploy stops with `GIT_FAILED` and points to `repokey`. `github connect` registers the key for you. Over MCP, `github_deploy` creates it and says where it goes.

## What a deploy does

`deploy` takes the head of the branch from `[source] branch`; `--ref` takes a commit, branch or tag instead. For a `dockerfile` app:

1. It fetches the commit into `/opt/nodectl/src/shop`.
2. It reads the app file from the repository. Parts that need approval stop the deploy with `APPROVAL_REQUIRED`, see [The app file](app-file.md#the-app-file-in-the-repository).
3. It builds the image `nodectl/shop:<first 12 characters of the commit>`, with the labels `nodectl.app` and `nodectl.ref` and the build argument `GIT_SHA`. An image that exists already is reused.
4. It creates the missing values from `[env] generate`.
5. It runs `[hooks] pre_deploy`. If that fails, the deploy stops with `HOOK_FAILED`, and the old version keeps running.
6. It starts the new container. If that fails: `APPLY_FAILED`, and `logs` shows why.
7. It runs `[hooks] post_deploy`. A failure here is a warning: the new version runs.
8. It removes old images beyond `[deploy] keep_images`.
9. It waits until the new container runs steadily. If it doesn't, the version before starts again: see [Health check and rollback](#health-check-and-rollback).

A `compose` app is built by Compose itself, with `docker compose up --build`. Hooks run only when the version changes, that is a new commit or image, or the first start; `--skip-hooks` leaves them out.

```json
{"ok": true, "command": "deploy", "node": "web-1",
 "data": {"app": "shop", "ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90", "image": "nodectl/shop:3f2a9c1e7b4d",
          "domains": ["shop.example.com"], "urls": ["https://shop.example.com"], "pruned_images": []},
 "warnings": []}
```

## Follow a deploy

A build can take minutes. With `--async`, `deploy` starts a job and answers at once:

```bash
nodusctl web-1 deploy shop --async
nodusctl web-1 job wait 20261220-101500-a1b2c3
```

`job wait` waits for the job, up to 170 seconds per call (`--timeout`, 150 by default), and answers with the state: `running`, `done`, `failed`, or `lost` when the job died without a result, for example in a reboot. `job status` answers at once; `job ls` lists the recent jobs. Deploys from a webhook run as jobs too.

Over MCP, `app_run` with `action="deploy"` waits up to `wait_seconds` (120 by default). If the job still runs then, `job_get` follows it.

## Roll back

```bash
nodusctl web-1 rollback shop                 # the image before the current one
nodusctl web-1 rollback shop --to 3f2a9c1e   # the image of an earlier commit
```

`rollback` starts an earlier image again, without a build and without hooks. It works for `dockerfile` and `image` apps. `app show` lists the last 20 versions under `state.history`; the node keeps the images of the last `keep_images` of them. If an image is gone, `deploy shop --ref <commit>` builds it again. The image stays pinned until the next `deploy`. Over MCP, `app_run` with `action="rollback"`, and `ref` for an earlier commit.

## Health check and rollback

After a deploy of a `dockerfile` or `image` app, the node waits until the new container runs steadily: until its health check says `healthy`, or, for an image without a `HEALTHCHECK`, until it has run for 10 seconds without a restart. It waits up to `[deploy] health_timeout` seconds, 120 by default.

If the container exits, restarts twice or turns `unhealthy`, the node starts the version before again, without a build and without hooks. The deploy then fails with `ROLLED_BACK`, and `data` names both versions:

```json
{"ok": false, "command": "deploy", "node": "web-1",
 "error": {"code": "ROLLED_BACK",
           "message": "The new version 3f2a9c1e7b4d did not come up: nc-shop does not start (status exited, 0 restarts). The version before, 9b8a7c6d5e4f, runs again.",
           "hint": "nodectl logs shop shows why; the next deploy replaces the version before"},
 "data": {"rolled_back_to": {"ref": "9b8a7c6d5e4f…", "image": "nodectl/shop:9b8a7c6d5e4f"},
          "failed_version": {"ref": "3f2a9c1e7b4d…", "image": "nodectl/shop:3f2a9c1e7b4d"}}}
```

Without a version to go back to, the deploy fails with `NOT_RUNNING` and nothing is rolled back: on the first deploy, for an `image` app whose tag stays the same, such as `:latest`, and for a `dockerfile` app whose image is gone beyond `keep_images`. `[deploy] rollback = false` turns the rollback off; `rollback shop` then goes back by hand.

If the health check still says `starting` when the time is up, the deploy counts as done, with the warning `HEALTH_PENDING`. `health_timeout = 0` turns the check off. `compose` and `database` apps are not checked.

The rollback doesn't undo what `pre_deploy` changed, such as a database migration. If the version before can't run on the migrated database, set `rollback = false` and fix forward with a new deploy.

## Deploy on every push with `github connect`

With the GitHub CLI `gh` installed and signed in on your computer, one command sets up auto-deploy:

```bash
nodusctl github connect web-1 shop
```

1. It registers the node's read key at GitHub as a deploy key without write access. This needs admin rights on the repository.
2. It turns on auto-deploy on the node.
3. It creates or updates the webhook at GitHub for push events, with a secret that goes from the node to GitHub without being shown, and waits for GitHub's ping.

The repository comes from `[source] repo`, or from `--repo acme/shop`. Without `gh`, the command stops with `GH_MISSING`; when `gh` isn't signed in, with `GH_LOGIN`.

The webhook lives on the app's own domain: `https://shop.example.com/.well-known/nodectl-hook/shop`. An app without a domain uses the node's link domain: `https://<link domain>/hook/shop`. The receiver needs a link domain in either case. `node init` sets it when the node's name points to the node; otherwise set it with `config set link_domain`.

As a safety net, the node also checks the branch every 15 minutes and deploys a commit that no webhook brought. `--poll 5` changes the minutes, `--poll 0` turns the check off. With `--poll-only`, there is no webhook, and the node checks every 2 minutes.

## Deploy after your tests with the Nodus Action

A webhook deploys every push at once, also one whose tests fail. The Nodus Action deploys from your workflow instead, after the jobs it waits for, and shows the result in the run. One command sets it up:

```bash
nodusctl github connect web-1 shop --action
```

1. It registers the node's read key at GitHub, as above.
2. It turns on auto-deploy on the node without the check of the branch, so that only commits that passed the workflow go live. `--poll 15` keeps the check.
3. It stores the deploy URL as the variable `NODUS_DEPLOY_URL` and the token as the secret `NODUS_DEPLOY_TOKEN` in the repository. The token goes from the node to GitHub without being shown.
4. It turns off a webhook at GitHub that points to the same URL, so that no push deploys before the tests.

Then copy the template `github/nodus-deploy.yml` to `.github/workflows/deploy.yml` in the repository; `workflow_template` in the answer gives its path. Put your tests into its `test` job, and push. The deploy job:

```yaml
  deploy:
    needs: test
    runs-on: ubuntu-latest
    environment:
      name: production
      url: ${{ steps.deploy.outputs.url }}
    steps:
      - id: deploy
        uses: JUNGHERZ/nodusctl/deploy@v1.0.0
        with:
          url: ${{ vars.NODUS_DEPLOY_URL }}
          token: ${{ secrets.NODUS_DEPLOY_TOKEN }}
```

The Action sends the commit of the run to the node and waits for the deploy and its health check. Its log shows each step: queued, waiting for a running deploy, deploying, done. If the deploy fails, the step fails with the error code and its hint; after a rollback, it names the version that runs again. The run's summary shows the commit, the image and the URL, and with `environment`, GitHub lists the deploy with its URL under the repository's environments.

A newer push replaces a deploy that hasn't started yet. That run ends as `superseded`, without an error, and the newer run reports the deploy.

| Input | Default | Meaning |
|---|---|---|
| `url` | — | the deploy URL, `vars.NODUS_DEPLOY_URL` |
| `token` | — | the token, `secrets.NODUS_DEPLOY_TOKEN` |
| `ref` | the commit of the run | the commit, branch or tag to deploy |
| `wait` | `true` | `false`: the step ends once the node took the deploy |
| `timeout` | `900` | seconds to wait for the result |
| `interval` | `5` | seconds between two questions for the state |

Outputs: `state`, `request`, `job`, `ref`, `image`, `url` and `urls`, a JSON list. The Action needs nothing on the runner; it runs on the Node.js that GitHub brings. The node has to take HTTPS requests from GitHub.

## Without the GitHub CLI

1. For a private repository, add the key from `repokey` at GitHub, as above.
2. Turn on auto-deploy:
   ```bash
   nodusctl web-1 hook enable shop
   ```
3. Create a one-time link for the person who sets up the webhook:
   ```bash
   nodusctl web-1 hook link shop
   ```
   The link shows the payload URL, the content type `application/json`, the secret and the event. They enter these at GitHub under **Settings → Webhooks**.

For the Nodus Action, turn on auto-deploy with `hook enable shop --poll 0`, and enter the URL and the secret from the link in the repository as the variable `NODUS_DEPLOY_URL` and the secret `NODUS_DEPLOY_TOKEN`, instead of a webhook.

Over MCP, `github_deploy` and then `app_webhook` with `op="enable"` and `op="link"`.

| Command | What it does |
|---|---|
| `hook show shop` | URL, branch, polling, last deliveries and the fingerprint of the secret |
| `hook disable shop` | back to manual deploys; delete the webhook at GitHub yourself |
| `hook rotate shop --confirm shop` | a new secret; pushes fail until it is set at GitHub with `hook link` or `github connect`, the check goes on |

## How auto-deploy behaves

- **Signed only.** GitHub signs every delivery with the secret. A request with neither a valid signature nor the secret as a bearer token gets `401`.
- **One branch.** Pushes to other branches are ignored.
- **The newest push wins.** If a deploy is running, the next one waits and starts within a few minutes.
- **Stopped stays stopped.** A push doesn't start an app that was stopped on purpose.
- **No loops.** A commit whose deploy failed isn't tried again by the check; the next commit is.
- **Polling starts after the first deploy.** The check only watches apps that have run once.
- **Other CI.** Any system can start a deploy and follow it, as the next section shows.

## From another CI

Any CI can do what the Nodus Action does. A POST to the deploy URL with `Authorization: Bearer <secret>` starts a deploy, of the commit in the optional JSON body `{"ref": "<sha>"}` or of the head of the branch. The answer, `202`, names a `request`, and `GET <URL>/requests/<request>` with the same token answers with its state:

```bash
curl -sS -X POST -H "Authorization: Bearer $NODUS_DEPLOY_TOKEN" -H "Content-Type: application/json" \
  -d '{"ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90"}' "$NODUS_DEPLOY_URL"
curl -sS -H "Authorization: Bearer $NODUS_DEPLOY_TOKEN" "$NODUS_DEPLOY_URL/requests/5f0c2a9e1b7d4c36"
```

```json
{"ok": true, "accepted": true, "app": "shop", "ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90", "request": "5f0c2a9e1b7d4c36", "note": "…"}
```

```json
{"ok": true, "app": "shop", "request": "5f0c2a9e1b7d4c36", "state": "done", "ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90",
 "job": "20261220-101500-a1b2c3",
 "result": {"ref": "3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90", "image": "nodectl/shop:3f2a9c1e7b4d", "urls": ["https://shop.example.com"]},
 "warnings": []}
```

| `state` | Meaning |
|---|---|
| `queued` | the node took the request |
| `waiting` | another deploy of the app is running; this one starts after it |
| `running` | the deploy runs as `job` |
| `done` | finished; `result` holds the commit, the image and the URLs |
| `failed` | `error` holds code, message and hint; after a rollback, `rolled_back_to` names the version that runs |
| `superseded` | a newer request replaced this one before it started; `superseded_by` names it |
| `skipped` | the node didn't start it; `reason` says why, for example a stopped app |

An unknown request answers `404`, a wrong token `401`. The node keeps the states for 7 days.

## With an Action over SSH

If the node shouldn't take requests from GitHub at all, an Action can deploy over SSH instead:

1. Create a deploy key for the Action:
   ```bash
   nodusctl github-key web-1 shop --repo acme/shop
   ```
   This creates a key pair on your computer, puts the public half on the node, and with `gh` stores the secrets `NODECTL_SSH_KEY`, `NODECTL_HOST` and `NODECTL_KNOWN_HOSTS` in the repository. Without `gh`, `secrets_needed` says what to enter.
2. Copy the template `github/deploy.yml` to `.github/workflows/deploy.yml` in the repository. `workflow_template` in the answer gives its path. It deploys pushes to `main`; change `branches` for another branch.
3. Push. The Action sends only the commit, and the node runs `deploy shop --ref <commit>`.

On the node the key has a forced command: no shell, no forwarding, nothing but this deploy. `deploykey ls` lists such keys, `deploykey rm shop --confirm shop` removes one.

## Hooks and start scripts

`pre_deploy` suits database migrations: it runs in a one-off container from the new image, with the app's `.env`, volumes and network, while the old version still serves. `post_deploy` runs in the new container.

```toml
[hooks]
pre_deploy = ["npm run migrate"]
post_deploy = "npm run cache:warm"
timeout = 600
```

A start script that isn't in the image goes onto the node as a file and into the container read-only:

```bash
nodusctl web-1 file put shop start.sh --mount /app/start.sh --mode 755 < start.sh
```

```toml
entrypoint = ["/app/start.sh"]
```

With `entrypoint` alone, the image's command stays, so a script that ends in `exec "$@"` runs right before it. Files are for configuration and scripts; secrets belong in the `.env`. Over MCP, `app_files` with `op="put"`.

## Next

- [Env and secrets](env-and-secrets.md) — the values the app needs.
- [Domains, SSL, redirects](domains-ssl-redirects.md) — where the app is reachable.
- [The app file](app-file.md) — every key of `[deploy]` and `[hooks]`.
