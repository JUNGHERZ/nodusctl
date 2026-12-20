# .env und Geheimnisse

Grundsatz: Werte laufen nie durch Chat oder Modell. Ausgaben zeigen Schlüssel, Länge und Fingerabdruck
(`sha256:` + 12 Zeichen) – daran sieht man Änderungen, ohne Werte zu kennen.

## Ablauf für eine App
1. `env check` → `missing` (aus `.env.example` im Repo, `[env].required`, Datenbank-Engine).
2. **Zufallswerte selbst erzeugen** – Passwörter, Session-/JWT-Secrets, `POSTGRES_PASSWORD`, `MYSQL_ROOT_PASSWORD`:
   `env generate <app> <KEY> [--bytes 32]` (MCP: `app_env(op="generate", key=…)`). Nicht den Menschen fragen.
3. **Fremde Werte** (API-Keys, SMTP, Stripe): Einmal-Link für genau diesen Schlüssel:
   `env link <app> <KEY>` (MCP: `app_env(op="link", key=…)`) → URL dem Menschen geben.
4. Nicht geheime Werte (URLs, Schalter, Modus, Zahlen) dürfen direkt gesetzt werden:
   MCP `app_env(op="set", values={"APP_URL": "https://…"})`, nctl `printf 'APP_URL=https://…\n' | nctl <k> env set <app>`.
   nodectl ordnet jeden Wert ein: Namen mit SECRET/TOKEN/KEY/PASSWORD/AUTH/SESSION…, Zugangsdaten in URLs
   (`mongodb://user:pass@…`) und lange Zufallswerte gelten als geheim. Über den Konnektor werden solche Werte abgelehnt
   (`SECRET_IN_CHAT`), mit nctl gibt es die Warnung `SECRET_LIKE_VALUE`. Ausnahmen bei Dauer/Grenzwerten
   (`LOGIN_TOKEN_TTL_MINUTES=15` ist nicht geheim). Einordnung anpassen in der App-Datei des Knotens:
   `[env] public = ["KEY"]` bzw. `secret = ["KEY"]` (`public` zählt nur aus der Knoten-Datei, nicht aus dem Repo).
   `env ls` zeigt nicht geheime Werte im Klartext, alle anderen nur mit Länge und Fingerabdruck.
5. Wieder `env check`, bis `complete: true`, dann `apply`.

## Ganze .env übernehmen
- Am besten per Link: `env link <app>` ohne Schlüssel (MCP: `link_mode="file"`) – der Mensch fügt die Datei ein;
  neue Schlüssel kommen dazu, vorhandene werden überschrieben; `--replace` ersetzt alles.
- Liegt die Datei lokal und die Shell hat nctl: `nctl <k> env import <app> < pfad/.env` (`--dry-run` zeigt vorher
  added/changed/removed). Inhalt dabei nicht anzeigen oder lesen.

## Ansehen und bearbeiten
- `env link <app> --view --confirm <app>` zeigt alle Werte **einmal** im Browser; `--edit` öffnet ein Textfeld mit der
  aktuellen .env. Beides vorher bestätigen lassen (MCP: zwei Schritte mit `confirm_token`).
- Ablauf: `--ttl` in Minuten (Standard 15). Danach `env ls` zeigt neue Fingerabdrücke; dann `apply`.
- Fehlt `link_domain`, versucht `env link` den Knotennamen selbst. Erst wenn das scheitert: `NOT_CONFIGURED` (die
  Meldung sagt, welche Namen geprüft wurden) → Mensch nach einer Subdomain fragen, DNS setzen lassen,
  `config set link_domain <domain>` bzw. MCP `node_settings(key="link_domain", value=…)` (`setup.md`).

## Formate beim Erzeugen
`env generate <app> KEY --format hex|base64|base64url|alnum|uuid [--length N] [--prefix sk_]`
(MCP: `app_env(op="generate", format=…, length_bytes=…, prefix=…)`). `--length` = Bytes, bei `alnum` Zeichen.

## Werte zwischen Apps und Knoten kopieren
Nie ausschreiben, sondern kopieren – der Wert bleibt auf dem Server bzw. im Speicher von nctl/MCP-Server:
- Gleicher Knoten: `env copy <von-app> KEY <nach-app> [NEUER_KEY]`
- Mit Vorlage: `env copy db POSTGRES_PASSWORD web DATABASE_URL --template 'postgres://app:{url}@nc-db:5432/app'`
  (`{}` = Wert, `{url}` = URL-kodiert – für Passwörter in Verbindungs-URLs).
- Anderer Knoten: `nctl env copy node-1/db/POSTGRES_PASSWORD node-2/web/DATABASE_URL --template '…'`.
- MCP: `app_env(op="copy", key=…, to_app=…, to_node=…, to_key=…, template=…)`.
- Ziel hat schon einen anderen Wert → `CONFLICT`; überschreiben nur nach Rückfrage mit `--force` / `force=true`.
- Ausgabe: Fingerabdruck der Quelle und des Ziels. Danach `apply` der Ziel-App.
Hostname der Datenbank im Netz `edge`: `nc-<db-app>` (oder ein `alias`).

## Werte aus der Shell (nur mit nctl)
Erzeugt ein Programm einen Wert (openssl, eine Cloud-CLI, ein Token-Befehl), direkt weiterreichen, nie anzeigen:
`openssl rand -hex 32 | nctl <k> env set <app> KEY` · `stripe … | nctl <k> env set <app> STRIPE_KEY`.
Ein Wert an zwei Orten (Knoten und GitHub-Secret): in einer Shell-Variable halten und in beide Ziele pipen,
`v=$(openssl rand -hex 32); printf %s "$v" | nctl … env set …; printf %s "$v" | gh secret set …; unset v`.
Über den Konnektor geht das nicht: was einem Werkzeug übergeben wird, läuft durch den Chat. Dort `generate` oder `copy`.

## Notfall-Klartext
`env get <app> <KEY> --reveal --confirm <app>` nur, wenn der Mensch ausdrücklich den Klartext verlangt; wird
protokolliert. Über den Konnektor gesperrt (Scope `operate`). `backup password --reveal --confirm backup` führt der
Mensch selbst aus und legt das Passwort im Passwortmanager ab.

## Nicht tun
- Werte als Kommandozeilenargument übergeben (landet in der Prozessliste) – immer stdin.
- Werte zurück in den Chat spiegeln, auch nicht „zur Kontrolle“.
- Einmal-Links selbst öffnen, abrufen oder in Dateien schreiben.
