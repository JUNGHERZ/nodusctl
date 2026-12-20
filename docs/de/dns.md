# DNS

Nodus kann A- und AAAA-Einträge bei LuaDNS und OVH verwalten: Es legt Einträge für neue Subdomains an und stellt sie um, wenn eine App umzieht. Diese Seite zeigt, wie du einen Anbieter hinzufügst, den DNS-Knoten wählst, Einträge anlegst und prüfst und wie TTL und Umstellung funktionieren.

## So funktioniert es

- **Zwei Anbieter:** LuaDNS und OVH. Bei einem anderen Anbieter setzt du die Einträge selbst; alles andere in Nodus funktioniert genauso.
- **Ein DNS-Knoten:** Der Zugang liegt auf einem Knoten deiner Wahl, in `/opt/nodectl/keys/dns.json`, lesbar nur für den Benutzer `nodectl`. Menschen tragen ihn über einen Einmal-Link ein, so geht er nie durch einen Chat.
- **Nur A und AAAA:** Nodus legt fehlende Einträge an und stellt Einträge um, die auf einen bestimmten Knoten zeigen. CNAMEs und Einträge, die woandershin zeigen, bleiben, wie sie sind.

## Einen Anbieter hinzufügen

1. Besorg den API-Zugang. LuaDNS: die E-Mail-Adresse deines Kontos und einen API-Schlüssel; die API muss in deinen LuaDNS-Einstellungen eingeschaltet sein. OVH: einen Application Key, ein Application Secret und einen Consumer Key mit GET, POST, PUT und DELETE auf `/domain/zone/*`. Die Antwort des nächsten Schritts sagt, wo du sie anlegst (`where_to_get`).
2. Leg auf dem Knoten, der den Zugang halten soll, einen Einmal-Link an:

   ```bash
   nodusctl web-1 dns provider add luadns --type luadns
   ```

   Für OVH: `nodusctl web-1 dns provider add ovh --type ovh --endpoint eu` (oder `ca`, `us`). Den Namen wählst du selbst, aus Kleinbuchstaben, Ziffern und Bindestrichen. Der Link öffnet sich einmal und gilt 30 Minuten (`--ttl` erlaubt bis zu 60); er braucht die Link-Domain des Knotens.
3. Gib den Link weiter: Wer die Zugangsdaten hat, trägt sie dort ein.
4. Prüf den Zugang. Die Antwort führt jeden Anbieter mit `ok`, der Zahl seiner Zonen (`zones`), einer Auswahl davon (`zones_sample`) und einem `credentials_fingerprint` auf:

   ```bash
   nodusctl web-1 dns provider ls
   ```

5. Sag `nodusctl`, welcher Knoten den Zugang hält:

   ```bash
   nodusctl dns-node web-1
   ```

   Das bricht mit `NOT_CONFIGURED` ab, solange dieser Knoten keinen Anbieter hat. `nodusctl dns-node` zeigt den aktuellen DNS-Knoten, und `nodusctl dns-node --off` löscht die Angabe.

Bei mehreren Anbietern entscheidet die längste passende Zone. Liegt dieselbe Zone bei zwei Anbietern, entscheiden ihre NS-Einträge; tun sie das nicht eindeutig, gilt die Domain als nicht verwaltet. Einen Anbieter entfernen: `nodusctl web-1 dns provider rm luadns --confirm luadns`.

Über MCP: `dns_settings` mit `op="add_provider"`, `provider`, `type` und, für OVH, `endpoint`; `op="providers"` prüft den Zugang. Der MCP-Server nimmt den DNS-Knoten aus seiner Knotenliste, sonst den Knoten, auf dem er läuft; `node` wählt einen anderen.

## Einträge ansehen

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

`managed` ist `false`, mit einer `note`, wenn keiner deiner Anbieter die Zone hat. `nodusctl web-2 ips` zeigt die öffentlichen Adressen eines Knotens, also die, die Nodus in Einträge schreibt. Hat ein Knoten keine öffentliche IPv4-Adresse auf seinen Schnittstellen, etwa hinter NAT, nimmt er die Adresse, auf die sein eigener Name auflöst (`ipv4_via_dns`).

## Neue Subdomains

```bash
nodusctl dns-ensure web-2 api.example.com --dry-run
nodusctl dns-ensure web-2 api.example.com
```

- `dns-ensure` nimmt die Adressen von `web-2` und legt über den DNS-Knoten einen A-Eintrag an und, wenn der Knoten IPv6 hat, einen AAAA-Eintrag, mit einer TTL von 300 Sekunden.
- Es legt nur Einträge für Namen an, die noch keinen A-, AAAA- oder CNAME-Eintrag haben. Ein vorhandener Eintrag bleibt: Die Antwort sagt `already correct` oder `exists – not touched` mit der Warnung `DNS_EXISTS`.
- Führ es aus, bevor du einer App die neue Domain gibst, damit Traefik das Zertifikat gleich bekommt.

Über MCP: `dns_settings` mit `op="ensure"`, `domains` und `point_to="web-2"`; `dry_run=true` zeigt erst an, was passieren würde.

## TTL

Die TTL sagt, wie lange Resolver einen Eintrag zwischenspeichern dürfen. Du setzt sie für die A- und AAAA-Einträge einer Domain:

```bash
nodusctl web-1 dns ttl --domains shop.example.com --ttl 60
```

Erlaubt sind 60 bis 86400 Sekunden oder 0 für den Standard der Zone bei OVH; LuaDNS nimmt keine 0. Über MCP: `dns_settings` mit `op="ttl"`.

Ein Umzug braucht keine Arbeit an der TTL: Der alte Knoten leitet die Domains der App mindestens so lange wie die alte TTL plus 5 Minuten weiter. Nur wenn du mit `--handoff 0` umziehst, senk eine lange TTL vorher auf 60, mindestens so lange vorher, wie die alte TTL dauert, und setz sie nach dem Umzug zurück.

## Umstellen

Mit DNS-Knoten stellt `nodusctl app move` die Einträge der Domains und Umleitungs-Domains der App von selbst um:

1. Mit eingeschalteter Weiterleitung, wie standardmäßig, liest der Umzug die alte TTL, um zu wissen, wie lange er weiterleitet, und senkt nichts.
2. Nach dem Start auf dem Zielknoten beginnt der alte Knoten, die Domains weiterzuleiten. Dann bekommen die A- und AAAA-Einträge, die auf den alten Knoten zeigen, die Adressen des neuen.
3. Ein AAAA-Eintrag wird gelöscht, wenn der neue Knoten keine IPv6-Adresse hat.
4. Einträge, die woandershin zeigen, etwa auf ein CDN oder einen anderen Server, und CNAMEs bleiben. Das Ergebnis führt jeden Schritt in `dns_switch` auf.
5. Domains, die keiner deiner Anbieter verwaltet, sind als `not managed` markiert (Warnung `DNS_NOT_MANAGED`), und das Ergebnis führt sie unter `dns` mit der Adresse auf, die du setzen musst.

Mit `--handoff 0` senkt der Umzug stattdessen beim Start die TTL auf 60, wartet vor dem Stopp, bis die alte TTL abgelaufen ist (höchstens `--dns-wait`, standardmäßig 300 Sekunden), stellt um und setzt dann die alte TTL zurück. War die alte TTL länger als die Wartezeit, sagt eine `note` im Ergebnis, dass manche Resolver noch eine Weile auf den alten Knoten zeigen.

Um eine Domain ohne Umzug auf einen anderen Knoten zu richten, schau die Adressen beider Knoten nach und sieh dir die Umstellung auf dem DNS-Knoten erst als Vorschau an:

```bash
nodusctl web-1 ips
nodusctl web-2 ips
nodusctl web-1 dns switch --domains shop.example.com --from-ip 203.0.113.10 --to-ip 198.51.100.20 --dry-run
```

Führ es ohne `--dry-run` noch einmal aus, um umzustellen. Beide Optionen nehmen eine kommagetrennte Liste von IPv4- und IPv6-Adressen: Gib alle Adressen beider Knoten an, wie `ips` sie zeigt, denn ein Eintrag, der auf keine der `--from-ip`-Adressen zeigt, bleibt. `--any-from` statt `--from-ip` stellt alle A- und AAAA-Einträge der Namen um, egal wohin sie zeigen; `--ttl N` setzt die TTL im selben Schritt. Über MCP: `dns_settings` mit `op="switch"`, `domains`, `point_to` und `from_node`; ohne `from_node` alle A- und AAAA-Einträge der Namen. Der erste Aufruf zeigt die Änderungen und ein `confirm_token`, der zweite stellt um.

Lehnt der Anbieter ab, sagt Nodus, warum: `DNS_ACCESS` (prüf die Rechte des Schlüssels), `DNS_RATE` (zu viele Anfragen, versuch es später noch einmal) oder `DNS_API`. Scheitert bei einer Umstellung eine Domain, bekommt sie die Warnung `DNS_FAILED`, und die anderen laufen weiter.

## Weiter

- [Apps umziehen](moving-apps.md) — der Umzug, der all das nutzt.
- [Domains, SSL, Umleitungen](domains-ssl-redirects.md) — einer App ihre Domains geben.
