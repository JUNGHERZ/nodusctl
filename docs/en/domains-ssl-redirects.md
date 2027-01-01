# Domains, SSL, redirects

This page covers how an app becomes reachable: domains with certificates from Let's Encrypt, the DNS records behind them, redirects, ports beyond HTTP, and source allowlists with the firewall that enforces them.

## Domains

```toml
[http]
domains = ["shop.example.com", "www.shop.example.com"]
port = 3000
```

Requests to these domains reach port 3000 in the container, through Traefik on ports 80 and 443. For a single domain, `domain = "shop.example.com"` works too. With `path = "/api"`, the app only gets the requests under `/api`, so two apps can share a domain. A `compose` app names the service that gets the domains in `[http] service`.

Apps reach each other without a domain, on the Docker network `edge`, as `nc-<app>`: the shop finds its database at `nc-db:5432`. `aliases = ["shop-web"]` adds more names on that network. Aliases aren't domains; they only work inside `edge`.

## Certificates

Traefik gets a certificate from Let's Encrypt for every domain, through the HTTP challenge on port 80, and renews it on its own. Requests over HTTP are redirected to HTTPS. Two things must hold: the domain's DNS record points to the node, and port 80 is reachable from outside.

```bash
nodusctl web-1 certs ls
```

```json
{"ok": true, "command": "certs.ls", "node": "web-1",
 "data": {"certificates": [
   {"domain": "shop.example.com", "sans": ["www.shop.example.com"], "resolver": "le", "not_after": "2027-03-14T08:12:40+00:00", "days_left": 83}]},
 "warnings": []}
```

With fewer than 14 days left, `certs ls` warns with `CERT_EXPIRING`. `doctor` reports domains Let's Encrypt couldn't issue a certificate for, and certificates close to expiry. `certs import` takes over existing certificates from an `acme.json` on stdin, for example from an earlier Traefik; see [Migrate from Easypanel](migrate-from-easypanel.md). Over MCP, `nodectl_read` with `command="certs ls"`.

## DNS records

A domain needs an A record pointing to the node, and an AAAA record if the node has IPv6. Set the records before the app starts, so the certificate comes right away. `ips` shows the node's public addresses:

```bash
nodusctl web-1 ips
```

If your DNS is at LuaDNS or OVH and a DNS node is set up, `dns-ensure` creates the missing records:

```bash
nodusctl dns-ensure web-1 shop.example.com,www.shop.example.com --dry-run
nodusctl dns-ensure web-1 shop.example.com,www.shop.example.com
```

Existing records stay untouched; one that points elsewhere is reported with `DNS_EXISTS`. Over MCP, `dns_settings` with `op="ensure"`, `domains` and `point_to`. `doctor` warns when a domain of an app or of a redirect has no DNS record. Providers and switching records: [DNS](dns.md).

## Redirects

`redirect_www = true` in `[http]` redirects `www.` plus each domain to the domain itself. Anything else goes in `[[redirect]]` blocks, for example from the bare domain to `www`:

```toml
[http]
domain = "www.example.com"
port = 80

[[redirect]]
from = "example.com"
to = "https://www.example.com"
```

| Key | Meaning | Default |
|---|---|---|
| `from` | one domain or a list of domains | required |
| `to` | the target, `https://host[:port][/path]` | required |
| `permanent` | a permanent redirect; `false` makes it temporary | `true` |
| `keep_path` | append the requested path, so `/cart` lands on `https://www.example.com/cart` | `true` |

Traefik gets certificates for the `from` domains too, so they need DNS records like any other domain. A domain may appear only once in an app, and a redirect can't point to itself. Changing redirects never restarts the container: `plan` shows `update_redirects`, and `apply` hands them to Traefik.

Domains that only redirect, with no app behind them, become an app of their own with `type = "redirect"`:

```toml
type = "redirect"

[[redirect]]
from = ["old-shop.example.com", "www.old-shop.example.com"]
to = "https://shop.example.com"
```

```bash
nodusctl web-1 app add old-shop --stdin < old-shop.toml
nodusctl web-1 apply old-shop
```

## Long uploads

Traefik gives a client a limited time to send a request with its body. Whatever takes longer is cut off: the client sees a `502`, although the app is still reading. On nodes set up with Nodus 1.1 or later, the limit is 10 minutes. Older nodes have Traefik's default of 60 seconds, which ends an upload over a 5 Mbit/s line after about 37 MB. Change it with:

```bash
nodusctl web-1 config set request_timeout 600 --confirm traefik
```

The value is in seconds, from 10 to 3600. Traefik is re-created for it, so all websites of the node are unreachable for a few seconds and open connections break off; without `--confirm traefik`, the command only says so. If Traefik doesn't start with the new value, the old configuration comes back. Updates of the node and another `init` keep the value, and `status` and `config show` show it. Over MCP, `node_settings` with `key="request_timeout"`.

A longer limit lets slow clients hold their connections longer, so it can't be turned off. Your apps still need limits of their own for the size and the duration of requests.

## Ports beyond HTTP

HTTP and HTTPS always go through Traefik, and ports 80 and 443 belong to it. Anything else, such as a database client, SIP or a game server, needs a `[[port]]` block or `port add`:

```bash
nodusctl web-1 port add db 127.0.0.1:5432:5432
nodusctl web-1 port add pbx 5060:5060/udp --allow-from 198.51.100.0/24
nodusctl web-1 port add pbx 10000-10100:10000-10100/udp
nodusctl web-1 apply pbx
```

The form is `[127.0.0.1:]HOST:CONTAINER[/udp]`. A range holds up to 1000 ports, with the same length on both sides. A port may not overlap with another port on the node. `port ls` lists all ports with `public` and `allow_from`; `port rm pbx 5060 --protocol udp --confirm pbx` removes one. After each change, `apply` the app. Over MCP, ports change with the app file through `app_define`.

Docker publishes ports past `ufw`. A port without `host_ip` or `allow_from` is open to everyone, over IPv4 and IPv6, and `port add` and `plan` warn with `PORT_PUBLIC`. Bind it to `127.0.0.1` if only the node needs it (or you, through an SSH tunnel), or limit it with `allow_from`.

## Source allowlists

`allow_from` lets only the listed IPv4 networks reach a port:

```toml
[[port]]
published = 5060
target = 5060
protocol = "udp"
allow_from = ["198.51.100.0/24", "203.0.113.7/32"]
```

For now, `allow_from` takes IPv4 networks only, and the port is then published over IPv4 only. `nodectl` writes the rules it wants, and a root service on the node, `nodectl-firewall`, sets them in the iptables chain `DOCKER-USER`: after every change, at boot and every 5 minutes. Traffic from anywhere else is dropped.

```bash
nodusctl web-1 firewall show
```

`firewall show` lists the rules and says with `in_sync` whether the root service has set them; `FIREWALL_PENDING` means not yet. `doctor` checks the same. `firewall sync` sets the rules by hand and runs only as root. Over MCP, `nodectl_read` with `command="firewall show"` or `command="port ls"`.

## Next

- [DNS](dns.md) — providers, records and switching them.
- [The app file](app-file.md) — `[http]`, `[[port]]` and `[[redirect]]` in full.
- [Moving apps](moving-apps.md) — domains and their records move along.
