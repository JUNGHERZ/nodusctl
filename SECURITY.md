# Security policy

Nodus runs Docker apps on your servers and handles what they need: SSH access, `.env` secrets, backup passwords, DNS credentials and deploy keys. Its promise is that none of these pass through an AI model. We take reports about its security seriously and are grateful for them.

## Reporting a vulnerability

Please do not report a vulnerability in a public issue, discussion or pull request. Report it privately instead: [Report a vulnerability](https://github.com/JUNGHERZ/nodusctl/security/advisories/new) under this repository's Security tab (private vulnerability reporting).

Please include what you found, the version (`nodusctl version` on your computer, `nodectl version` on the node) or the commit, how to reproduce it and what an attacker could reach with it. If you have a fix in mind, describe it in the report rather than in a public pull request.

We aim to acknowledge a report within three working days and keep you informed while we work on it. Once a fix is released, we publish a security advisory and name you as its finder if you wish. Please give us a reasonable time to release the fix before you talk about the vulnerability in public.

## Supported versions

Nodus is developed in one line: security fixes go into the newest release, as a new version of the npm package (`@jungherz-de/nodusctl`, which also carries the program for the nodes) and of the MCP server's image (`ghcr.io/jungherz/nodusctl-mcp`). Nodes get a fix with `nodusctl node update <node>`. Please check whether the newest release is still affected before you report.

## Scope

In scope is the code of this repository and what is built from it:

- `nodectl` on the nodes: the SSH gateway and its scopes, the deploy keys' forced commands, one-time links, the webhook receiver, the checks of names, paths and app files, the permissions of the files under `/opt/nodectl`, backups and moves between nodes;
- `node/init.sh` and the hardening it sets up, and the migration from Easypanel;
- `nodusctl`, the npm package and its starter;
- the MCP server, its token check, the status address, `install-mcp.sh` and the container image;
- the skill, where it tells an agent to do something unsafe.

That includes every way for an agent, or for what it reads (logs, files, an app file from a repository), to get a secret into the model, to skip the preview and confirmation of a destructive step, or for a key to do more than its scope allows.

Out of scope:

- vulnerabilities in software that Nodus uses, such as Docker, Traefik, restic, rsync, Garage or the MCP SDK; please report them to their authors, and to us when Nodus is affected in a way it should guard against;
- what a gateway key of the scope `operate` or `full` does within its rights. The scopes are guard rails for agents, not a sandbox: `operate` can define apps, and an app can mount anything Docker can reach, much like a member of the `docker` group. Only `read` is a hard boundary: it runs nothing that changes the node;
- findings that need root on a node, the private key of a gateway or deploy key, or the MCP server's token already;
- denial of service by sheer volume, without a specific flaw behind it.

## Running Nodus safely

- Give each agent and the MCP server a gateway key of the smallest scope that does the job: `read` to watch, `operate` to run apps. `full` adds commands that print secret values; it is meant for a person, not for an agent.
- Let people enter secrets through one-time links. Agents see keys and fingerprints, generate random values on the node and copy values between nodes without seeing them.
- Root steps (`nodusctl node init`, `node update`, `node migrate`) run only from your own computer, with your own SSH key. Neither the gateway nor the MCP server can run them.
- Keep the MCP server's token out of repositories and chats. Clients that can send headers, such as Claude Code and Codex, send it as `Authorization: Bearer <token>` from an environment variable; only connectors that accept nothing but a URL carry it in the address. A token that may have leaked is replaced at once (see [skills/nodus/mcp.md](skills/nodus/mcp.md)).
- Write the rules of a node down with `nodectl rules set`: agents read them first and give them precedence.

[SPEC.md](SPEC.md) describes the security model in detail.
