# Contributing

Thanks for taking the time.

## Getting started

```bash
git clone https://github.com/JUNGHERZ/nodusctl.git
cd nodusctl
python3 -m unittest discover -s tests
```

The tests run offline and touch no server: they work in a temporary node folder with an empty node list. The MCP tests need the MCP SDK (`pip install "mcp>=1.10,<3"`) and are skipped without it; the npm tests need Node.js 20 or later.

## Before opening a pull request

```bash
ruff check node/nodectl node/migrate-easypanel nodusctl mcp/nodectl_mcp.py scripts tests
shellcheck -S warning node/init.sh mcp/install-mcp.sh mcp/install-local.sh tests/smoke/*.sh
python3 -m unittest discover -s tests
tests/smoke/node.sh ubuntu:22.04 ubuntu:24.04   # needs Docker: the node program in a fresh Ubuntu
tests/smoke/mcp.sh                              # needs Docker: the MCP server's image
claude plugin validate . && claude plugin validate skills/nodus   # if you changed the plugin or the marketplace
```

Before a release, go through [tests/smoke/e2e-checklist.md](tests/smoke/e2e-checklist.md) on throwaway machines: nodes, deploys, hooks, backups, moving an app, MCP and an agent, which the tests above cannot cover.

CI runs the same on Python 3.10 to 3.14, and the client on Python 3.9 as well. Commit messages are in English and say in one line what changed, for example "Reject a trailing newline in validated input".

## Things to know

- **One JSON object per call.** Every command of `nodectl` and `nodusctl` prints exactly one JSON object: `ok`, `command`, `node`, `data` and `warnings`, or `error` with `code`, `message` and `hint`. Agents act on the error codes and exit codes (0 ok, 1 error, 2 usage, 3 confirmation needed), so add new codes rather than renaming old ones. `describe` lists every command with its flags.
- **Secrets never reach the model.** A command that takes a secret reads it from stdin or a one-time link and prints a fingerprint, never the value. A command that prints a value belongs to the `full` scope of the gateway.
- **Destructive steps take two steps.** Whatever deletes data, stops an app or overwrites a `.env` first shows a preview and then needs `--confirm <app>` on the command line or the `confirm_token` of the preview over MCP.
- **The standard library only.** `node/nodectl` runs on Ubuntu 22.04 and 24.04 with nothing but Python 3.10 or later (and `python3-tomli` on 3.10). `nodusctl` must keep running on the Python 3.9 that ships with macOS.
- **The names on the node stay.** The product is Nodus and its client `nodusctl`, but on a node the program, its user, paths, labels and systemd units are called `nodectl`. Existing nodes depend on these names: keep them.
- **Some German stays.** Nodes set up by Nodus' predecessor wrote a few German markers into their files (a move in progress, the old header of a `.env`), and `nodectl` still recognizes them. They are marked in the code; leave them as they are.
- **No real servers.** Tests, examples and docs use `example.com`, node names such as `web-1` and the addresses reserved for documentation (`192.0.2.x`, `198.51.100.x`, `203.0.113.x`).
- **One version.** `VERSION` holds the version of every part. Each program carries a copy, because it is deployed as a single file (`nodectl`, `nodusctl`, the MCP server, the Easypanel migration, `install-mcp.sh`), and the skill and the Claude Code plugin name it too; a test checks that every copy matches. The npm package takes its version from `VERSION` when it is packed.
- **Documentation in two languages.** `README.md` is English and `README.de.md` German, the docs are under `docs/en/` and `docs/de/`; a change to one language goes into the other as well. `SPEC.md` and the skill are English.
- **The website is built from the docs.** `python3 scripts/build-site.py` builds nodusctl.dev into `_site/` from the pages in `site/`, the docs and the brand, and stops at a link that leads nowhere; `python3 -m http.server --directory _site` shows it. A new docs page needs its place in `GROUPS` of the build script. The site loads nothing from other hosts and has no inline styles or scripts beyond the theme line, which its Content Security Policy enforces.
- **The skill is also the plugin.** `skills/nodus/` holds the skill `nodus` and, in `.claude-plugin/plugin.json`, the Claude Code plugin around it; `.claude-plugin/marketplace.json` at the top of the repository lists it. The same files are the guide on every node and the MCP resources `nodus://guide/<topic>`, so a new topic needs a line in the table of `SKILL.md`.
