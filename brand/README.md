# Nodus – Markenkit

Dieser Ordner ist die Quelle für Logo, Farben und Schriften von Nodus – für Repo, README, npm und Landingpage.

## Dateien

| Pfad | Inhalt |
|---|---|
| `logo/` | Logos als SVG (Text in Pfaden, keine Schrift nötig) + PNG der Hauptvarianten |
| `favicon/` | `favicon.svg`, `favicon.ico`, PNG 16/32/48, `apple-touch-icon.png`, `icon-192/512.png`, `app-icon.svg` |
| `social/` | `og-image.png` / `.svg` (1200 × 630) |
| `pattern/` | `wave-divider.svg` |
| `tokens.json` | Farben (hell/dunkel), Typo, Abstände, Radien, Schatten – die Quelle |
| `tokens.css` | daraus erzeugte CSS-Variablen, `@font-face`, Typo-Klassen; Dunkel per `data-theme="dark"` oder Systemeinstellung |
| `components.css` | Button, Terminal, StatusPill, WaveDivider (`nds-…`) |
| `fonts/` | Manrope 500/700/800, JetBrains Mono 400/600 (woff2, latin) + OFL-Lizenzen |
| `source/` | `mark.py` (Geometrie des Zeichens) und `build.py` (alle Logos, Icons, OG-Bild neu erzeugen) |

Neu erzeugen: `python3 brand/source/build.py` (braucht `fonttools`, `brotli`, `rsvg-convert`, ImageMagick). `tokens.css` wird aus `tokens.json` erzeugt – Farben nur in `tokens.json` ändern.

Nodus ist die Marke des Open-Source-Werkzeugs **nodusctl** (vorher nodectl): KI-Agenten betreiben damit Ubuntu-Docker-Knoten – Apps, Domains, SSL, Backups, Umzüge –, ohne dass Geheimnisse je das Modell berühren. Dieses Markenbuch gilt für Logo, Landingpage, README, Doku und Social-Grafiken.

## Herkunft und Bedeutung

*Nodus* ist Latein für **Knoten** und die Wurzel des englischen *node*. Auf See hält ein Knoten das Schiff am Kai: Die Server sind festgemacht, der Agent ist der Lotse, der sie sicher bewegt. Die Geschichte in einem Satz: **Aus nodectl wird Nodus.**

Bilder, die die Marke trägt – sparsam einsetzen, höchstens eines pro Abschnitt:

| Bild | steht für |
|---|---|
| Knoten, Kettenglied | Server-Knoten, die nodusctl verbindet |
| Lotse | der KI-Agent, der steuert, aber nicht das Ruder an sich reißt |
| Kai, festmachen | Server und Domains, sicher vertäut |
| Gezeiten | Backups, die regelmäßig kommen und der App folgen |
| Boje | der eine Punkt, der Aufmerksamkeit verdient – im Logo der Container |

## Name

- Marke: **Nodus** (groß, im Fließtext). Im Logo kleingeschrieben: `nodus`.
- Technischer Name: `nodusctl` – npm-Paket, GitHub-Organisation, Domain, Docker-Image, Befehl. Immer in Monospace und klein.
- Befehle: `nodusctl` und als Kurzform `nodus`. Auf bestehenden Knoten bleibt `nodectl` als Alias.
- Nicht: „NODUS“, „NodusCTL“, „Nodus CTL“, „nodus-ctl“.

## Logo

Das Zeichen sind **zwei ineinandergreifende Kettenglieder** – zwei Server, fest miteinander verbunden. In ihrer Schnittmenge sitzt **ein Container** (Boje-Orange): die App, die zwischen den Hosts wandert. Der Container hat dieselbe Rundung wie die Glieder und hält rundherum denselben Abstand – er ist ein kleines, gefülltes Kettenglied. Unter- und Überführungen sind echte Lücken in den Gliedern, keine Konturen; deshalb funktioniert das Zeichen auf jedem Grund und einfarbig.

Bau (`source/mark.py`): zwei abgerundete Quadrate, Seite 34, Eckradius 9, um 45° gedreht, Mittelpunkte 16 auseinander. Das linke Glied läuft oben unter dem rechten durch, unten darüber. Strich 7 im 96er-Raster, runde Enden, Lücke an der Unterführung 1,15 × Strich. Container: Eckradius im selben Verhältnis wie die Glieder (9 : 34), Luft zu den Gliedern 0,4 × Strich. Die Wortmarke ist `nodus` in **Manrope Bold (700)**, Laufweite −2,5 %, als Pfade gesetzt. Im Lockup ist das Zeichen etwa 1,85 × so hoch wie das „n“ und sitzt mittig auf dessen Höhe.

Varianten (Ordner `logo/`):

| Datei | Wann |
|---|---|
| `nodus-logo.svg` | Standard auf Weiß und Nebel: Glieder Tiefsee, Container Boje, Schrift Tiefsee |
| `nodus-logo-dark.svg` | auf Tiefsee: Glieder Gischt, Container Boje, Schrift Weiß – das Hero-Logo |
| `nodus-logo-accent.svg` | auf Hell, verspielter: Glieder Petrol, Container Boje |
| `nodus-logo-mono.svg`, `nodus-logo-white.svg` | einfarbig: Druck, Stempel, Fotos |
| `nodus-logo-stacked*.svg` | gestapelt für quadratische Flächen |
| `nodusctl-logo*.svg` | Zeichen + `nodusctl` in JetBrains Mono: README-Kopf, npm, CLI-Doku |
| `nodus-mark*.svg` | Zeichen allein: Avatar, GitHub-Organisation, kleine Flächen |
| `nodus-wordmark*.svg` | Wortmarke allein, wenn das Zeichen schon in der Nähe steht |

Regeln:

- **Schutzraum** rund um das Logo: die Breite des Containers (im Lockup etwa die Höhe des „n“).
- **Mindestgröße**: Zeichen 20 px (darunter das Favicon nehmen), Lockup 96 px breit.
- Das **Favicon** ist eigens gezeichnet: Glieder 25 % kräftiger, Gischt mit Boje-Container auf Tiefsee, Radius `radius-xl` – ab 16 px erkennbar, ab 32 px scharf.
- Nicht: Farben tauschen (Glieder Orange), Konturen oder Schatten hinzufügen, die Lücken schließen, den Container verschieben oder anders runden, das Zeichen drehen, Gischt-Glieder auf Weiß stellen.

## Farben

Sieben Markenfarben, abgeleitet von See, Gischt und Boje. Gebaut wird mit den semantischen Tokens (`bg`, `ink`, `accent` …), die zwischen **Hell** und **Dunkel** umschalten.

| Token | Wert | Einsatz |
|---|---|---|
| `tiefsee` | #0B2545 | Schrift auf Hell, Hero, Terminal, dunkles Thema |
| `petrol` | #13798C | Hauptfarbe: Buttons, Links, Glieder im Akzent-Logo |
| `petrol-dunkel` | #0E5F6E | Hover, Links auf Nebel |
| `gischt` | #2EC4B6 | Akzent **nur auf Dunkel**: Welle, Prompt, Glieder im Hero-Logo |
| `nebel` | #E8F4F6 | helle Flächen, Abschnitte |
| `boje` | #FF7A3D | Signal, sparsam: eine Boje pro Ansicht |
| `schiefer` | #5C6B7A | Nebentext auf Hell |

Verhältnis auf einer Seite: rund 60 % Weiß/Nebel, 30 % Tiefsee, 8 % Petrol/Gischt, höchstens 2 % Boje. Kontraste sind in den Token-Notizen vermerkt; Text erreicht überall mindestens 4,5:1. Boje ist auf Weiß nie Textfarbe (2,6:1), nur Fläche oder Grafik; Text auf Boje ist Tiefsee.

Zustände folgen der CLI: `ok` (Petrol/Gischt), `warn` (Bernstein), `fail` (Rot) – immer mit Wort, nie nur Farbe.

## Typografie

- **Manrope** (500 Text, 700 Überschriften, 800 Display) – geometrisch, freundlich, gut lesbar auf kleinen Bildschirmen.
- **JetBrains Mono** (400 Ausgabe, 600 Befehle) – für `nodusctl`, Befehle, JSON.
- Beide unter SIL Open Font License, Dateien liegen in `fonts/`, Lizenztexte in `licenses/`.
- Stile: `display`, `h1`–`h3`, `lead`, `body`, `small`, `label`, `cli`, `code` (Klassen in `tokens.css`). Überschriften mit leicht negativer Laufweite, `label` in Versalien mit +8 %.

## Sprache und Ton

- Ruhig, genau, ohne Marktgeschrei. Wie ein Lotse: sagt, was passiert, bevor es passiert.
- Kurze Sätze, aktive Verben. Erst das Ergebnis, dann der Weg.
- Sicherheit konkret statt Versprechen: „Werte siehst du nur als Fingerabdruck“ statt „maximal sicher“.
- Maritime Bilder nur als Würze; die Doku spricht in Fachbegriffen (Knoten, App, Backup, Ziel).
- Zweisprachig möglich: Englisch für Landing und npm, Deutsch für Doku-Varianten. Du-Form im Deutschen.

Beispielzeilen:

- „Your servers, safely moored.“ / „Deine Server, sicher vertäut.“
- „Let your AI run the servers. Secrets never touch the model.“
- „Backups follow the app.“ / „Backups folgen der App.“

## Muster und Bildsprache

- **Wasser und Wellen**: Hero in Tiefsee mit einer langsam treibenden Gischt-Wellenlinie (SVG/CSS, steht still bei „Bewegung reduzieren“). Abschnittswechsel mit dem Wellen-Trenner (`pattern/wave-divider.svg`, Komponente `WaveDivider`).
- **Von der Oberfläche in die Tiefe**: oben helle Abschnitte (Weiß, Nebel), beim Scrollen dunkler bis Tiefsee am Fuß.
- Keine Fotos von Menschen, keine Stock-Server-Bilder, keine Verläufe Blau-Lila. Grafik ist Linie, Fläche und Container.
- Terminal-Blöcke sind das wichtigste „Bild“: echte Befehle, echte JSON-Antworten, nie Geheimnisse.
- Social-Grafik: `social/og-image.png` (1200 × 630).

## Raster und Formen

- Abstände in 4er-Schritten: `space-1` bis `space-24`; Abschnitte `space-24` auf Desktop, `space-16` mobil.
- Radien: `radius-sm` (Badges), `radius-md` (Buttons), `radius-lg` (Karten, Terminal), `radius-xl` (App-Icon), `radius-pill` (Status).
- Schatten nur `shadow-card`, sparsam; auf Dunkel trägt die Fläche, nicht der Schatten.

## Komponenten

Reines CSS in `components.css` (Klassen `nds-…`), ohne Framework; setzt `tokens.css` voraus:

- **Button** – primär, sekundär (auch mit Befehl in Mono), ghost.
- **Terminal** – Befehl und JSON-Antwort, immer dunkel.
- **StatusPill** – ok, warn, fail, info wie in nodusctl-Antworten.
- **WaveDivider** – Wellen-Trenner zwischen Hell und Tiefe.

## Landingpage

Statisch, ohne Tracking, Aufbau wie StripeJack: Hero (Tiefsee, Welle, Hero-Logo, `display`-Headline, Terminal mit `npx nodusctl`), drei Versprechen (Agent bedient – Geheimnisse bleiben draußen – Backups folgen der App), So funktioniert's (MCP, CLI, Skill), Sicherheit, Installation, Fuß in Tiefsee. Favicons und App-Icons in `favicon/`.
