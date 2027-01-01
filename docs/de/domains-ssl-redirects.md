# Domains, SSL, Umleitungen

Diese Seite zeigt, wie eine App erreichbar wird: Domains mit Zertifikaten von Let's Encrypt, die DNS-Einträge dahinter, Umleitungen, Ports jenseits von HTTP und erlaubte Quellen mit der Firewall, die sie durchsetzt.

## Domains

```toml
[http]
domains = ["shop.example.com", "www.shop.example.com"]
port = 3000
```

Anfragen an diese Domains erreichen Port 3000 im Container, über Traefik auf den Ports 80 und 443. Für eine einzelne Domain geht auch `domain = "shop.example.com"`. Mit `path = "/api"` bekommt die App nur die Anfragen unter `/api`, so können sich zwei Apps eine Domain teilen. Eine `compose`-App nennt in `[http] service` den Dienst, der die Domains bekommt.

Apps erreichen einander ohne Domain, im Docker-Netz `edge`, als `nc-<app>`: Der Shop findet seine Datenbank unter `nc-db:5432`. `aliases = ["shop-web"]` fügt weitere Namen in diesem Netz hinzu. Aliase sind keine Domains; sie gelten nur innerhalb von `edge`.

## Zertifikate

Traefik holt für jede Domain ein Zertifikat von Let's Encrypt, über die HTTP-Challenge auf Port 80, und erneuert es selbst. Anfragen über HTTP werden auf HTTPS umgeleitet. Zwei Dinge müssen stimmen: Der DNS-Eintrag der Domain zeigt auf den Knoten, und Port 80 ist von außen erreichbar.

```bash
nodusctl web-1 certs ls
```

```json
{"ok": true, "command": "certs.ls", "node": "web-1",
 "data": {"certificates": [
   {"domain": "shop.example.com", "sans": ["www.shop.example.com"], "resolver": "le", "not_after": "2027-03-14T08:12:40+00:00", "days_left": 83}]},
 "warnings": []}
```

Bleiben weniger als 14 Tage, warnt `certs ls` mit `CERT_EXPIRING`. `doctor` meldet Domains, für die Let's Encrypt kein Zertifikat ausstellen konnte, und Zertifikate kurz vor dem Ablauf. `certs import` übernimmt vorhandene Zertifikate aus einer `acme.json` über stdin, etwa von einem früheren Traefik; siehe [Von Easypanel migrieren](migrate-from-easypanel.md). Über MCP: `nodectl_read` mit `command="certs ls"`.

## DNS-Einträge

Eine Domain braucht einen A-Eintrag, der auf den Knoten zeigt, und einen AAAA-Eintrag, wenn der Knoten IPv6 hat. Setz die Einträge, bevor die App startet, dann kommt das Zertifikat sofort. `ips` zeigt die öffentlichen Adressen des Knotens:

```bash
nodusctl web-1 ips
```

Liegt dein DNS bei LuaDNS oder OVH und ist ein DNS-Knoten eingerichtet, legt `dns-ensure` die fehlenden Einträge an:

```bash
nodusctl dns-ensure web-1 shop.example.com,www.shop.example.com --dry-run
nodusctl dns-ensure web-1 shop.example.com,www.shop.example.com
```

Vorhandene Einträge bleiben unberührt; einer, der woandershin zeigt, wird mit `DNS_EXISTS` gemeldet. Über MCP: `dns_settings` mit `op="ensure"`, `domains` und `point_to`. `doctor` warnt, wenn eine Domain einer App oder einer Umleitung keinen DNS-Eintrag hat. Anbieter und das Umstellen von Einträgen: [DNS](dns.md).

## Umleitungen

`redirect_www = true` in `[http]` leitet `www.` plus jede Domain auf die Domain selbst um. Alles andere kommt in `[[redirect]]`-Blöcke, etwa von der nackten Domain auf `www`:

```toml
[http]
domain = "www.example.com"
port = 80

[[redirect]]
from = "example.com"
to = "https://www.example.com"
```

| Schlüssel | Bedeutung | Standard |
|---|---|---|
| `from` | eine Domain oder eine Liste von Domains | Pflicht |
| `to` | das Ziel, `https://host[:port][/path]` | Pflicht |
| `permanent` | eine dauerhafte Umleitung; `false` macht sie vorübergehend | `true` |
| `keep_path` | den angefragten Pfad anhängen, `/cart` landet also auf `https://www.example.com/cart` | `true` |

Traefik holt auch für die `from`-Domains Zertifikate, sie brauchen also DNS-Einträge wie jede andere Domain. Eine Domain darf in einer App nur einmal vorkommen, und eine Umleitung kann nicht auf sich selbst zeigen. Geänderte Umleitungen starten den Container nie neu: `plan` zeigt `update_redirects`, und `apply` gibt sie an Traefik.

Domains, die nur umleiten, ohne App dahinter, werden zu einer eigenen App mit `type = "redirect"`:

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

## Lange Uploads

Traefik gibt einem Client nur begrenzt Zeit, eine Anfrage samt Inhalt zu schicken. Was länger dauert, wird abgebrochen: Der Client sieht einen `502`, obwohl die App noch liest. Auf Knoten, die mit Nodus 1.1 oder neuer eingerichtet sind, liegt die Grenze bei 10 Minuten. Ältere Knoten haben Traefiks Standard von 60 Sekunden; damit endet ein Upload über eine Leitung mit 5 Mbit/s nach etwa 37 MB. So änderst du sie:

```bash
nodusctl web-1 config set request_timeout 600 --confirm traefik
```

Der Wert steht in Sekunden, von 10 bis 3600. Traefik wird dafür neu angelegt, deshalb sind alle Websites des Knotens einige Sekunden nicht erreichbar, und offene Verbindungen brechen ab; ohne `--confirm traefik` sagt der Befehl das nur. Startet Traefik mit dem neuen Wert nicht, kommt die alte Konfiguration zurück. Updates des Knotens und ein weiteres `init` behalten den Wert, `status` und `config show` zeigen ihn. Über MCP: `node_settings` mit `key="request_timeout"`.

Mit einer längeren Grenze halten langsame Clients ihre Verbindungen länger, deshalb lässt sie sich nicht abschalten. Deine Apps brauchen weiter eigene Grenzen für Größe und Dauer von Anfragen.

## Ports jenseits von HTTP

HTTP und HTTPS laufen immer über Traefik, und die Ports 80 und 443 gehören ihm. Alles andere, etwa ein Datenbank-Client, SIP oder ein Spieleserver, braucht einen `[[port]]`-Block oder `port add`:

```bash
nodusctl web-1 port add db 127.0.0.1:5432:5432
nodusctl web-1 port add pbx 5060:5060/udp --allow-from 198.51.100.0/24
nodusctl web-1 port add pbx 10000-10100:10000-10100/udp
nodusctl web-1 apply pbx
```

Die Form ist `[127.0.0.1:]HOST:CONTAINER[/udp]`. Ein Bereich umfasst bis zu 1000 Ports, auf beiden Seiten gleich lang. Ein Port darf sich mit keinem anderen Port auf dem Knoten überschneiden. `port ls` listet alle Ports mit `public` und `allow_from`; `port rm pbx 5060 --protocol udp --confirm pbx` entfernt einen. Nach jeder Änderung `apply` für die App. Über MCP ändern sich Ports mit der App-Datei über `app_define`.

Docker veröffentlicht Ports an `ufw` vorbei. Ein Port ohne `host_ip` oder `allow_from` ist für alle offen, über IPv4 und IPv6, und `port add` und `plan` warnen mit `PORT_PUBLIC`. Binde ihn an `127.0.0.1`, wenn nur der Knoten ihn braucht (oder du, über einen SSH-Tunnel), oder begrenze ihn mit `allow_from`.

## Erlaubte Quellen

`allow_from` lässt nur die genannten IPv4-Netze an einen Port:

```toml
[[port]]
published = 5060
target = 5060
protocol = "udp"
allow_from = ["198.51.100.0/24", "203.0.113.7/32"]
```

Vorerst nimmt `allow_from` nur IPv4-Netze, und der Port wird dann nur über IPv4 veröffentlicht. `nodectl` schreibt die gewünschten Regeln, und ein Root-Dienst auf dem Knoten, `nodectl-firewall`, setzt sie in der iptables-Kette `DOCKER-USER`: nach jeder Änderung, beim Start und alle 5 Minuten. Verkehr von anderswo wird verworfen.

```bash
nodusctl web-1 firewall show
```

`firewall show` listet die Regeln und sagt mit `in_sync`, ob der Root-Dienst sie gesetzt hat; `FIREWALL_PENDING` heißt: noch nicht. `doctor` prüft dasselbe. `firewall sync` setzt die Regeln von Hand und läuft nur als root. Über MCP: `nodectl_read` mit `command="firewall show"` oder `command="port ls"`.

## Weiter

- [DNS](dns.md) — Anbieter, Einträge und ihr Umstellen.
- [Die App-Datei](app-file.md) — `[http]`, `[[port]]` und `[[redirect]]` vollständig.
- [Apps umziehen](moving-apps.md) — Domains und ihre Einträge ziehen mit.
