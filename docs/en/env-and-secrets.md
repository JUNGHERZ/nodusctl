# Env and secrets

Each app has a `.env` file on its node, in `/opt/nodectl/env/<app>.env`, readable only by `nodectl`. This page shows how values get there without passing through a chat: one-time links for people, generated and copied values for agents, and the commands to check, import and remove them.

## Why values stay out of the chat

Whatever a chat sees can end up in logs, transcripts and a model provider's records. So values stay on the node. People enter them through a one-time link, and agents work with keys and **fingerprints**: `sha256:` and the first 12 hex characters of the value's SHA-256. Equal values have equal fingerprints, so you can compare two apps or two nodes without seeing either value. Ordinary answers never contain a secret, and the output of `app exec` shows `[env:KEY]` where a value from the `.env` would appear.

## See what an app has and needs

```bash
nodusctl web-1 env ls shop
nodusctl web-1 env check shop
```

`env ls` lists each key with its length, fingerprint and time of change. Plain settings such as URLs and switches also show their value:

```json
{"ok": true, "command": "env.ls", "node": "web-1",
 "data": {"app": "shop", "keys": [
   {"key": "APP_URL", "length": 24, "fingerprint": "sha256:b4981fa59296", "changed": "2026-12-20T09:24:34+00:00", "value": "https://shop.example.com"},
   {"key": "JWT_SECRET", "length": 43, "fingerprint": "sha256:09101005b8d8", "changed": "2026-12-20T09:41:51+00:00"}],
  "note": "value only for non-secret entries (URLs, switches, numbers); …"},
 "warnings": []}
```

`env check` compares the `.env` with what the app needs: `[env] required` and `ask` from the app file, the keys of `.env.example` in the repository, and the password of a database engine. Before the first deploy, it fetches the repository to read `.env.example`.

```json
{"ok": true, "command": "env.check", "node": "web-1",
 "data": {"app": "shop", "complete": false, "missing": ["DATABASE_URL", "STRIPE_KEY"], "empty": [], "extra": [],
          "generated_on_apply": ["SESSION_SECRET"], "ask_human": ["STRIPE_KEY"], "next": ["env link shop STRIPE_KEY"],
          "required_from": {"app_file": ["DATABASE_URL"], "engine": [], "env_example": null}},
 "warnings": []}
```

`generated_on_apply` lists keys from `[env] generate` that get a value at the next `apply` or `deploy`. `ask_human` lists keys a person enters, with the matching `env link` under `next`. While keys are missing, `plan` warns with `ENV_INCOMPLETE`. Over MCP, `app_env` with `op="keys"` and `op="check"`.

## One-time links

A one-time link opens a small form on the node, over HTTPS, for a few minutes. It goes to a person, never into a chat. What they enter goes straight into the `.env`.

| Command | What the person gets | Used up |
|---|---|---|
| `env link shop STRIPE_KEY` | a password field for one key | on submit |
| `env link shop` | a text field for a whole `.env`: new keys are added, existing ones overwritten, others stay; with `--replace`, the pasted file replaces all | on submit |
| `env link shop --view --confirm shop` | all values of the `.env`, shown once | on the first open |
| `env link shop --edit --confirm shop` | the current `.env` in a text field; exactly what is in the field gets saved | on submit |

A link lasts 15 minutes (`--ttl` takes 1 to 60) and stops working after five opens. Until it is used, it is as secret as the value itself. It runs in a short-lived container that ends when the link is used or expires. After a submit, `env ls` shows the new fingerprints, and `apply shop` hands the values to the container.

Over MCP, `app_env` with `op="link"` and `link_mode` `set`, `file`, `view` or `edit`. `view` and `edit` show stored values, so they take two steps: a preview with a `confirm_token`, then the person's yes.

## Generate random values

```bash
nodusctl web-1 env generate shop JWT_SECRET
nodusctl web-1 env generate db POSTGRES_PASSWORD --format alnum --length 32
nodusctl web-1 env generate shop API_TOKEN --prefix sk_
```

The node creates the value and answers with its fingerprint only.

| `--format` | Value | `--length` counts |
|---|---|---|
| `base64url` | URL-safe Base64, the default | bytes, 32 by default |
| `base64` | Base64 | bytes, 32 by default |
| `hex` | hexadecimal | bytes, 32 by default |
| `alnum` | letters and digits | characters, 40 by default |
| `uuid` | a random UUID | — |

`--length` takes 8 to 256; `--prefix` puts up to 24 characters in front. An existing key stays unless you add `--force`. Values the app needs from the start belong in the app file, `generate = { SESSION_SECRET = "hex:32" }` under `[env]`: missing ones are created at each `apply` and `deploy`. Over MCP, `app_env` with `op="generate"`, `format`, `length_bytes` and `prefix`.

## Set plain values

Values never go on the command line, only through stdin. One value for one key, or `KEY=VALUE` lines:

```bash
printf 'https://shop.example.com' | nodusctl web-1 env set shop APP_URL
printf 'LOG_LEVEL=info\nSIGNUP_ENABLED=true\n' | nodusctl web-1 env set shop
```

A value that looks like a secret gets the warning `SECRET_LIKE_VALUE`. With `--public-only`, the node refuses it with `SECRET_IN_CHAT` instead; that is the flag for agents. Over MCP, `app_env` with `op="set"` and `values` always works that way. `--allow-empty` accepts an empty value.

## Import a whole .env

When an app moves in from elsewhere, `env import` reads a complete `.env` from stdin in your own terminal:

```bash
nodusctl web-1 env import shop --dry-run < .env
nodusctl web-1 env import shop < .env
```

New keys are added and changed ones overwritten; keys not in the file stay. `--replace` makes the file the whole `.env`. The answer lists `added`, `changed`, `removed` and `unchanged`, the fingerprints, and `still_missing`. `--dry-run` shows all that without writing.

## Copy values

Within a node, `env copy` copies a value to another app or key, and can put it into a template:

```bash
nodusctl web-1 env copy db POSTGRES_PASSWORD shop DATABASE_URL \
  --template 'postgres://postgres:{url}@nc-db:5432/postgres'
```

`{}` stands for the value as it is, `{url}` for the value URL-encoded, which suits a password inside a connection URL. Between nodes, `nodusctl` reads the value on one node and writes it on the other, in memory and never printed:

```bash
nodusctl env copy web-1/api/JWT_SECRET web-2/shop/JWT_SECRET
```

If the target already holds a different value, the copy stops with `CONFLICT`; `--force` overwrites it. The answer shows both fingerprints. Then `apply` the target app. Over MCP, `app_env` with `op="copy"`, `to_app`, and `to_node`, `to_key` and `template` where needed.

## Remove a key

```bash
nodusctl web-1 env rm shop LOG_LEVEL --confirm shop
```

Without `--confirm`, `env rm` stops with `CONFIRM_REQUIRED`. Then `apply shop`. Over MCP, `app_env` with `op="rm"` first returns a preview with the key's fingerprint and whether the app needs or generates it, and removes the key with the `confirm_token`.

In an emergency, a person can read a value in their own terminal with `nodusctl web-1 env get shop STRIPE_KEY --reveal --confirm shop`; the answer carries the warning `SECRET_REVEALED`. A `--view` link is usually the better way.

## Public and secret keys

`nodectl` guesses which values are plain settings. A value counts as secret when its name contains a word like `SECRET`, `TOKEN`, `PASSWORD`, `AUTH` or `SESSION` or ends in `_KEY`, when it is longer than 200 characters, when a URL in it carries a password, or when it looks like a long random string. Switches and numbers stay plain in keys ending in `_ENABLED`, `_TIMEOUT`, `_PORT` and the like. Plain values show in `env ls` and may be set from a chat; secrets show only as length and fingerprint. If the guess is wrong, correct it in the app file:

```toml
[env]
public = ["SESSION_COOKIE_NAME"]
secret = ["SUPPORT_EMAIL"]
```

`[env] public` counts only in the node's file: an app file in the repository can't make a key public.

## The link domain

One-time links and webhooks need a domain that points to the node, the **link domain**. `node init` sets it when the node's name points to the node. Otherwise, point a DNS record such as `web-1.example.com` to the node and set it:

```bash
nodusctl web-1 config set link_domain web-1.example.com
```

`auto` lets the node look for a name of its own that points to it; `off` removes the setting. Without a link domain, `env link` stops with `NOT_CONFIGURED` and names the domains it checked. Links then live under `https://web-1.example.com/l/<token>`. Over MCP, `node_settings` with `key="link_domain"`.

## What an agent may do

An agent may:

- list keys, fingerprints and plain settings, and check what is missing;
- generate random values and copy values, also into templates and to other nodes;
- set plain settings such as URLs and switches;
- create one-time links and hand them to the person;
- remove keys.

An agent may not:

- read a secret: `env get` is no MCP tool and needs the gateway scope `full`;
- take a secret through the chat: `SECRET_IN_CHAT` stops it;
- create a `--view` or `--edit` link without the person's yes;
- pass a one-time link to anyone but the person it is for.

## Next

- [Deploy from GitHub](deploy-from-github.md) — deploy once the `.env` is complete.
- [The app file](app-file.md) — `[env]` with `required`, `ask` and `generate`.
- [Moving apps](moving-apps.md) — the `.env` moves along.
