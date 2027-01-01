# .env and secrets

Principle: values never pass through the chat or the model. Outputs show key, length and fingerprint
(`sha256:` + 12 characters) – they reveal changes without anyone knowing the values.

## Workflow for an app
1. `env check` → `missing` (from `.env.example` in the repo, `[env].required`, database engine).
2. **Generate random values yourself** – passwords, session/JWT secrets, `POSTGRES_PASSWORD`, `MYSQL_ROOT_PASSWORD`:
   `env generate <app> <KEY> [--length 32]` (MCP: `app_env(op="generate", key=…)`). Don't ask the user.
3. **External values** (API keys, SMTP, Stripe): a one-time link for exactly this key:
   `env link <app> <KEY>` (MCP: `app_env(op="link", key=…)`) → write the URL into your reply, in full: the user does not see the output.
4. Non-secret values (URLs, switches, modes, numbers) may be set directly:
   MCP `app_env(op="set", values={"APP_URL": "https://…"})`, nodusctl `printf 'APP_URL=https://…\n' | nodusctl <node> env set <app>`.
   nodectl classifies every value: names with SECRET/TOKEN/KEY/PASSWORD/AUTH/SESSION…, credentials in URLs
   (`mongodb://user:pass@…`) and long random values count as secret. Through the connector such values are rejected
   (`SECRET_IN_CHAT`); with nodusctl you get the warning `SECRET_LIKE_VALUE`. Exceptions for durations and limits
   (`LOGIN_TOKEN_TTL_MINUTES=15` is not secret). Adjust the classification in the node's app file:
   `[env] public = ["KEY"]` or `secret = ["KEY"]` (`public` counts only in the node's file, not from the repo).
   `env ls` shows non-secret values in plain text, all others only with length and fingerprint.
5. `env check` again until `complete: true`, then `apply`.

## Taking over a whole .env
- Best through a link: `env link <app>` without a key (MCP: `link_mode="file"`) – the user pastes the file;
  new keys are added, existing ones are overwritten; `--replace` replaces everything.
- If the file is local and the shell has nodusctl: `nodusctl <node> env import <app> < path/.env` (`--dry-run` shows
  added/changed/removed first). Don't display or read the content while doing so.

## Viewing and editing
- `env link <app> --view --confirm <app>` shows all values **once** in the browser; `--edit` opens a text field with
  the current .env. Get both confirmed first (MCP: two steps with `confirm_token`).
- Expiry: `--ttl` in minutes (default 15). Afterwards `env ls` shows new fingerprints; then `apply`.
- If `link_domain` is missing, `env link` tries the node name itself. Only if that fails: `NOT_CONFIGURED` (the
  message says which names were checked) → ask the user for a subdomain, have the DNS record set,
  `config set link_domain <domain>` or MCP `node_settings(key="link_domain", value=…)` (`setup.md`).

## Formats when generating
`env generate <app> KEY --format hex|base64|base64url|alnum|uuid [--length N] [--prefix sk_]`
(MCP: `app_env(op="generate", format=…, length_bytes=…, prefix=…)`). `--length` = bytes, for `alnum` characters.

## Copying values between apps and nodes
Never write values out, copy them – the value stays on the server or in the memory of nodusctl/the MCP server:
- Same node: `env copy <from-app> KEY <to-app> [NEW_KEY]`
- With a template: `env copy db POSTGRES_PASSWORD web DATABASE_URL --template 'postgres://app:{url}@nc-db:5432/app'`
  (`{}` = value, `{url}` = URL-encoded – for passwords in connection URLs).
- Another node: `nodusctl env copy node-1/db/POSTGRES_PASSWORD node-2/web/DATABASE_URL --template '…'`.
- MCP: `app_env(op="copy", key=…, to_app=…, to_node=…, to_key=…, template=…)`.
- The target already has a different value → `CONFLICT`; overwrite only after asking, with `--force` / `force=true`.
- Output: fingerprints of the source and the target. Then `apply` the target app.
Hostname of the database in the network `edge`: `nc-<db-app>` (or a name from its `aliases`).

## Values from the shell (nodusctl only)
If a program produces a value (openssl, a cloud CLI, a token command), pass it on directly, never display it:
`openssl rand -hex 32 | nodusctl <node> env set <app> KEY` · `stripe … | nodusctl <node> env set <app> STRIPE_KEY`.
One value in two places (node and GitHub secret): keep it in a shell variable and pipe it into both targets,
`v=$(openssl rand -hex 32); printf %s "$v" | nodusctl … env set …; printf %s "$v" | gh secret set …; unset v`.
This doesn't work through the connector: whatever is passed to a tool goes through the chat. There, use `generate`
or `copy`.

## Emergency plain text
`env get <app> <KEY> --reveal --confirm <app>` only if the user explicitly asks for the plain text; it is logged.
Blocked through the connector (scope `operate`). The user runs `backup password --reveal --confirm backup` themselves
and stores the password in their password manager.

## Don't
- Pass values as command-line arguments (they end up in the process list) – always stdin.
- Echo values back into the chat, not even "to check them".
- Open or fetch one-time links yourself, or write them into files.
