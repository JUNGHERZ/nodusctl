# nodusctl

The client of [Nodus](https://nodusctl.dev), the server panel without the panel: AI agents deploy and run Docker apps on your own Ubuntu servers. nodusctl keeps your list of nodes, sets a fresh server up over SSH and passes every other command to `nodectl` on the node: apps from Git or images, domains with Let's Encrypt, `.env` values that never pass through the chat, backups, moves between nodes. Every answer is one JSON object, for agents and scripts alike.

## Install

Node.js 20 or later and Python 3.9 or later, with `ssh` and `scp`:

```bash
npm install -g @jungherz-de/nodusctl
```

This gives you the commands `nodusctl` and `nodus`. Without installing: `npx @jungherz-de/nodusctl <command>`.

## A node

A server with Ubuntu 22.04 or 24.04 that you reach as root with your SSH key:

```bash
nodusctl node add web-1 --host 203.0.113.10 --email you@example.com
nodusctl node init web-1      # Docker, Traefik with Let's Encrypt, firewall, SSH hardening, nodectl
nodusctl web-1 status
```

## An app

```bash
nodusctl web-1 app add shop --type dockerfile --repo git@github.com:acme/shop.git --domain shop.example.com --port 3000
nodusctl web-1 env check shop                 # which .env values the app still needs
nodusctl web-1 env generate shop SESSION_SECRET
nodusctl web-1 env link shop                  # one-time link: the user enters secrets in the browser
nodusctl web-1 plan shop
nodusctl web-1 deploy shop
nodusctl github connect web-1 shop            # deploy on every push (webhook, set up with your gh)
```

Secrets go by one-time link, by stdin or from node to node (`nodusctl env copy`), never through an agent's chat. Commands that delete or replace something need `--confirm <name>`. Exit codes: `0` ok, `1` error, `2` wrong call, `3` confirmation required.

## MCP for Claude Code, Codex and Claude Desktop

```bash
nodusctl mcp setup                            # prepares the MCP server and prints the settings for each client
claude mcp add nodus -- nodusctl mcp          # Claude Code
nodusctl skill install                        # the skill for Claude Code and Codex
```

In Claude Code, the plugin `nodus` brings the skill and the server in one step: `/plugin install nodus --marketplace JUNGHERZ/nodusctl`. For Codex, `nodusctl mcp setup` prints the lines for `~/.codex/config.toml`, and `nodusctl skill install` puts the skill into `~/.agents/skills/nodus`. The server runs on your computer over stdio, uses your node list and your SSH access, and needs Python 3.10 or later; its first start installs the MCP SDK into `~/.nodectl-mcp`. For claude.ai, or for a team, the same server runs on a node behind HTTPS with a token of its own: see the [MCP guide](https://github.com/JUNGHERZ/nodusctl/blob/main/skills/nodus/mcp.md).

## For agents

The package carries the Nodus skill in `skills/nodus/` (`SKILL.md` and its topics); `nodusctl skill install` copies it to where your agent reads skills. `nodusctl <node> describe` lists every command of a node with its arguments and flags.

## More

- [Nodus on GitHub](https://github.com/JUNGHERZ/nodusctl) and [nodusctl.dev](https://nodusctl.dev)
- [Documentation](https://github.com/JUNGHERZ/nodusctl/blob/main/docs/en/introduction.md) in English and [German](https://github.com/JUNGHERZ/nodusctl/blob/main/docs/de/introduction.md)
- [Specification](https://github.com/JUNGHERZ/nodusctl/blob/main/SPEC.md): commands, app file, JSON contract

## License

Apache License 2.0 (`LICENSE`). The name Nodus and its logo are not covered by it (`NOTICE`).
