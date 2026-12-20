# DNS

Nodus can manage A and AAAA records at LuaDNS and OVH: it creates records for new subdomains and switches them when an app moves. This page shows how to add a provider, pick the DNS node, create and check records, and how TTL and switching work.

## How it works

- **Two providers:** LuaDNS and OVH. With another provider you set records yourself; everything else in Nodus works the same.
- **One DNS node:** the access lives on one node of your choice, in `/opt/nodectl/keys/dns.json`, readable only by the user `nodectl`. People enter it through a one-time link, so it never passes through a chat.
- **Only A and AAAA:** Nodus creates missing records and switches records that point to a given node. CNAMEs and records that point elsewhere stay as they are.

## Add a provider

1. Get the API access. LuaDNS: your account email and an API key; the API must be enabled in your LuaDNS settings. OVH: an application key, an application secret and a consumer key with GET, POST, PUT and DELETE on `/domain/zone/*`. The answer of the next step says where to create them (`where_to_get`).
2. Create a one-time link on the node that should hold the access:

   ```bash
   nodusctl web-1 dns provider add luadns --type luadns
   ```

   For OVH: `nodusctl web-1 dns provider add ovh --type ovh --endpoint eu` (or `ca`, `us`). The name is yours to choose, in lowercase letters, digits and hyphens. The link opens once and lasts 30 minutes (`--ttl` allows up to 60); it needs the node's link domain.
3. Give the link to the person with the credentials. They enter them there.
4. Check the access. The answer lists each provider with `ok`, the number of `zones`, a `zones_sample` and a `credentials_fingerprint`:

   ```bash
   nodusctl web-1 dns provider ls
   ```

5. Tell `nodusctl` which node holds the access:

   ```bash
   nodusctl dns-node web-1
   ```

   It refuses with `NOT_CONFIGURED` while that node has no provider. `nodusctl dns-node` shows the current DNS node, and `nodusctl dns-node --off` clears it.

With several providers, the longest matching zone decides. If the same zone is at two providers, its NS records decide; if they do not, the domain counts as not managed. To remove a provider: `nodusctl web-1 dns provider rm luadns --confirm luadns`.

Over MCP, `dns_settings` with `op="add_provider"`, `provider`, `type` and, for OVH, `endpoint`; `op="providers"` checks the access. The MCP server uses the DNS node of its node list, or else the node it runs on; `node` picks another.

## See the records

```bash
nodusctl web-1 dns show --domains shop.example.com,api.example.com
```

```json
{"ok": true, "command": "dns.show", "node": "web-1", "data": {"domains": [
  {"domain": "shop.example.com", "managed": true, "provider": "luadns", "zone": "example.com",
   "records": [{"id": 41870312, "type": "A", "content": "203.0.113.10", "ttl": 3600}]},
  {"domain": "api.example.com", "managed": true, "provider": "luadns", "zone": "example.com", "records": []}]},
 "warnings": []}
```

`managed` is `false`, with a `note`, when none of your providers has the zone. `nodusctl web-2 ips` shows the public addresses of a node, the ones Nodus writes into records. If a node has no public IPv4 address on its interfaces, for example behind NAT, it takes the address its own name resolves to (`ipv4_via_dns`).

## New subdomains

```bash
nodusctl dns-ensure web-2 api.example.com --dry-run
nodusctl dns-ensure web-2 api.example.com
```

- `dns-ensure` takes the addresses of `web-2` and creates, through the DNS node, an A record and, if the node has IPv6, an AAAA record, with a TTL of 300 seconds.
- It only creates records for names that have no A, AAAA or CNAME record yet. An existing record stays: the answer says `already correct`, or `exists – not touched` with the warning `DNS_EXISTS`.
- Run it before you give an app the new domain, so that Traefik gets the certificate right away.

Over MCP, `dns_settings` with `op="ensure"`, `domains` and `point_to="web-2"`; `dry_run=true` shows first.

## TTL

The TTL says how long resolvers may cache a record. Set it for the A and AAAA records of a domain:

```bash
nodusctl web-1 dns ttl --domains shop.example.com --ttl 60
```

Allowed are 60 to 86400 seconds, or 0 for the zone default at OVH; LuaDNS does not take 0. Over MCP, `dns_settings` with `op="ttl"`.

A move needs no TTL work: the old node forwards the app's domains for at least the old TTL plus 5 minutes. Only if you move with `--handoff 0`, lower a long TTL to 60 ahead of time, at least as long ahead as the old TTL, and set it back after the move.

## Switching

With a DNS node, `nodusctl app move` switches the records of the app's domains and redirect domains by itself:

1. With the forwarding on, as by default, the move reads the old TTL to know how long to forward, and lowers nothing.
2. After the start on the target, the old node begins to forward the domains. Then the A and AAAA records that point to the old node get the addresses of the new one.
3. An AAAA record is deleted if the new node has no IPv6 address.
4. Records that point elsewhere, such as a CDN or another server, and CNAMEs stay. The result lists every step in `dns_switch`.
5. Domains that none of your providers manages are marked `not managed` (warning `DNS_NOT_MANAGED`), and the result lists them under `dns` with the address to set.

With `--handoff 0`, the move instead lowers the TTL to 60 at the start, waits before the stop until the old TTL has run out (at most `--dns-wait`, 300 seconds by default), switches, and then sets the old TTL back. If the old TTL was longer than the wait, a `note` in the result says that some resolvers point to the old node for a while longer.

To point a domain at another node without a move, look up both addresses and preview the switch on the DNS node:

```bash
nodusctl web-1 ips
nodusctl web-2 ips
nodusctl web-1 dns switch --domains shop.example.com --from-ip 203.0.113.10 --to-ip 198.51.100.20 --dry-run
```

Run it again without `--dry-run` to switch. Both options take a comma-separated list of IPv4 and IPv6 addresses: give all addresses of both nodes, as `ips` shows them, because a record that points to none of the `--from-ip` addresses stays. `--any-from` instead of `--from-ip` switches all A and AAAA records of the names, wherever they point; `--ttl N` sets the TTL in the same step. Over MCP, `dns_settings` with `op="switch"`, `domains`, `point_to` and `from_node`; without `from_node`, all A and AAAA records of the names. The first call shows the changes and a `confirm_token`, the second one switches.

When the provider refuses, Nodus says why: `DNS_ACCESS` (check the rights of the key), `DNS_RATE` (too many requests, try again later) or `DNS_API`. During a switch, a domain that failed gets the warning `DNS_FAILED`, and the others go on.

## Next

- [Moving apps](moving-apps.md) — the move that uses all of this.
- [Domains, SSL, redirects](domains-ssl-redirects.md) — give an app its domains.
