# Nodus brand kit

This folder is the source of the Nodus logo, colors and fonts, for the repository, the README, npm and the landing page.

## Files

| Path | Contents |
|---|---|
| `logo/` | Logos as SVG (text converted to paths, no font needed), plus PNGs of the main variants |
| `favicon/` | `favicon.svg`, `favicon.ico`, PNG 16/32/48, `apple-touch-icon.png`, `icon-192/512.png`, `app-icon.svg` |
| `social/` | `og-image.png` / `.svg` (English) and `og-image.de.png` / `.svg` (German), 1200 × 630, with the claim |
| `pattern/` | `wave-divider.svg` |
| `tokens.json` | The source: colors (light/dark), type, spacing, radii, shadows |
| `tokens.css` | CSS variables generated from `tokens.json`, `@font-face`, type classes; dark theme via `data-theme="dark"` or the system setting |
| `components.css` | Button, Terminal, StatusPill, WaveDivider (`nds-…`) |
| `fonts/` | Manrope 500/700/800, JetBrains Mono 400/600 (woff2, Latin subset), plus the OFL license texts |
| `source/` | `mark.py` (geometry of the mark) and `build.py` (rebuilds all logos, icons and the OG image) |

To rebuild: `python3 brand/source/build.py` (needs `fonttools`, `brotli`, `rsvg-convert`, ImageMagick). `tokens.css` is generated from `tokens.json`, so change colors only in `tokens.json`.

Nodus is the brand of the open-source tool **`nodusctl`** (formerly `nodectl`). AI agents use it to run Ubuntu Docker nodes: apps, domains, SSL, backups and moves between nodes. Secrets never touch the model. This brand book applies to the logo, the landing page, the README, the docs and social images.

## Origin and meaning

*Nodus* is Latin for **knot** and the root of the English *node*. In seafaring, a knot keeps the ship at the quay: the servers are moored, and the agent is the pilot who moves them safely. The story in one sentence: **nodectl becomes Nodus.**

The brand carries these images. Use them sparingly, at most one per section:

| Image | Stands for |
|---|---|
| Knot, chain link | the server nodes that `nodusctl` connects |
| Pilot | the AI agent that steers but does not seize the helm |
| Quay, mooring | servers and domains, safely moored |
| Tides | backups that come regularly and follow the app |
| Buoy | the one point that deserves attention; in the logo, the container |

## Name

- Brand: **Nodus**, capitalized in running text. In the logo it is lowercase: `nodus`.
- Technical name: `nodusctl`. It is used for the npm package (`@jungherz-de/nodusctl`), the GitHub repository (`JUNGHERZ/nodusctl`), the domain (`nodusctl.dev`), the container image of the MCP server (`ghcr.io/jungherz/nodusctl-mcp`) and the command. Always set it in monospace and lowercase.
- Commands: `nodusctl` and its short form `nodus`. On the nodes, the program keeps the name `nodectl`. It is the program that runs there, not an alias.
- Never write “NODUS”, “NodusCTL”, “Nodus CTL” or “nodus-ctl”.

## Logo

The mark is **two interlocking chain links**: two servers, firmly connected. In the space they share sits **a container** (Boje orange): the app that moves between the hosts. The container has the same rounding as the links and keeps the same distance from them all around. It is a small, filled chain link. Where one link passes under the other, it has a real gap, not an outline. That is why the mark works on any background and in one color.

Construction (`source/mark.py`): two rounded squares, side 34, corner radius 9, rotated by 45°, centers 16 apart. At the top, the left link passes under the right one; at the bottom, it passes over it. Stroke 7 on a 96-unit grid, round ends, gap at an underpass 1.15 × stroke on each side of the crossing. Container: corner radius in the same ratio as the links (9 : 34), clearance to the links 0.4 × stroke. The wordmark is `nodus` in **Manrope Bold (700)**, letter spacing −2.5%, set as paths. In the lockup, the mark is about 1.85 × as tall as the “n” and is vertically centered on it.

Variants (folder `logo/`):

| File | When |
|---|---|
| `nodus-logo.svg` | Default on white and Nebel: links in Tiefsee, container in Boje, lettering in Tiefsee |
| `nodus-logo-dark.svg` | On Tiefsee: links in Gischt, container in Boje, lettering in white. The hero logo |
| `nodus-logo-accent.svg` | On light backgrounds, more playful: links in Petrol, container in Boje |
| `nodus-logo-mono.svg`, `nodus-logo-white.svg` | Single color: print, stamps, photos |
| `nodus-logo-stacked*.svg` | Stacked, for square formats |
| `nodusctl-logo*.svg` | Mark + `nodusctl` in JetBrains Mono: README header, npm, CLI docs |
| `nodus-mark*.svg` | Mark alone: avatars and other small areas |
| `nodus-wordmark*.svg` | Wordmark alone, when the mark is already nearby |

Rules:

- **Clear space** around the logo: the width of the container (in the lockup, about the height of the “n”).
- **Minimum size**: mark 20 px (below that, use the favicon), lockup 96 px wide.
- The **favicon** is drawn separately: links 25% heavier, Gischt with a Boje container on Tiefsee, radius `radius-xl`. Recognizable from 16 px, sharp from 32 px.
- Do not swap the colors (orange links), add outlines or shadows, close the gaps, move the container or change its rounding, rotate the mark, or put Gischt links on white.

## Colors

Seven brand colors, drawn from the sea, sea spray and buoys. Pages are built with the semantic tokens (`bg`, `ink`, `accent` …), which switch between the **light** and **dark** themes.

| Token | Value | Use |
|---|---|---|
| `tiefsee` · Tiefsee (deep sea) | #0B2545 | Text on light, hero, terminal, dark theme |
| `petrol` · Petrol (petrol blue) | #13798C | Main color: buttons, links, chain links in the accent logo |
| `petrol-dunkel` · dark Petrol | #0E5F6E | Hover, links on Nebel |
| `gischt` · Gischt (sea spray) | #2EC4B6 | Accent **only on dark**: wave, prompt, chain links in the hero logo |
| `nebel` · Nebel (mist) | #E8F4F6 | Light surfaces, sections |
| `boje` · Boje (buoy) | #FF7A3D | Signal, used sparingly: one Boje accent per view |
| `schiefer` · Schiefer (slate) | #5C6B7A | Secondary text on light |

Proportions on a page: about 60% white/Nebel, 30% Tiefsee, 8% Petrol/Gischt, at most 2% Boje. Contrast ratios are noted with the tokens in `tokens.json`. Text reaches at least 4.5:1 everywhere. On white, Boje is never a text color (2.6:1), only a surface or graphic. Text on Boje is Tiefsee.

States follow the CLI: `ok` (Petrol/Gischt), `warn` (amber), `fail` (red). Always show them with a word, never by color alone.

## Typography

- **Manrope** (500 text, 700 headings, 800 display): geometric, friendly, easy to read on small screens.
- **JetBrains Mono** (400 output, 600 commands): for `nodusctl`, commands, JSON.
- Both are under the SIL Open Font License. The font files and their license texts (`OFL-Manrope.txt`, `OFL-JetBrainsMono.txt`) are in `fonts/`.
- Styles: `display`, `h1`–`h3`, `lead`, `body`, `small`, `label`, `cli`, `code` (classes in `tokens.css`). Headings have slightly negative letter spacing; `label` is in capitals with +8% letter spacing.

## Language and tone

- Calm, precise, no hype. Like a pilot: say what will happen before it happens.
- Short sentences, active verbs. The result first, then the way there.
- Concrete security, not promises: “You only see values as fingerprints” instead of “maximum security”.
- Maritime images only as seasoning. The docs use technical terms (node, app, backup, target).
- Two languages: the website, the README and the docs come in English and German. The German texts use the informal “du”.

Example lines:

- The claim: “The server panel without the panel.” / „Das Server-Panel ohne Panel.“
- “Your servers, safely moored.” / „Deine Server, sicher vertäut.“
- “Let your AI run the servers. Secrets never touch the model.”
- “Backups follow the app.” / „Backups folgen der App.“

## Patterns and imagery

- **Water and waves**: a Tiefsee hero with a slowly drifting Gischt wave line (SVG/CSS; it stands still when “Reduce motion” is on). Sections change with the wave divider (`pattern/wave-divider.svg`, component `WaveDivider`).
- **From the surface to the deep**: light sections at the top (white, Nebel), darker as you scroll, down to Tiefsee in the footer.
- No photos of people, no stock photos of servers, no blue-to-purple gradients. Graphics are lines, surfaces and containers.
- Terminal blocks are the most important “image”: real commands, real JSON responses, never secrets.
- Social images: `social/og-image.png` (English) and `social/og-image.de.png` (German), 1200 × 630, with the claim; the German pages of the website use the German one.

## Grid and shapes

- Spacing in multiples of 4 px: `space-1` to `space-24`. Sections use `space-24` on desktop and `space-16` on mobile.
- Radii: `radius-sm` (badges), `radius-md` (buttons), `radius-lg` (cards, terminal), `radius-xl` (app icon), `radius-pill` (status).
- Shadows: only `shadow-card`, used sparingly. On dark, the surface carries the depth, not the shadow.

## Components

Plain CSS in `components.css` (classes `nds-…`), no framework. It requires `tokens.css`:

- **Button**: primary, secondary (also with a command in mono), ghost.
- **Terminal**: command and JSON response, always dark.
- **StatusPill**: ok, warn, fail, info, as in `nodusctl` responses.
- **WaveDivider**: the wave divider between light and deep.

## Landing page

A static site without tracking, with a light/dark switch, in English (at `/`) and German (at `/de/`). From top to bottom: hero (Tiefsee, wave, hero logo, `display` headline, terminal with `nodusctl`, installed from npm with `npm install -g @jungherz-de/nodusctl`), three promises (the agent operates, secrets stay out, backups follow the app), how it works (MCP, CLI, skill), security, installation, footer in Tiefsee. Favicons and app icons are in `favicon/`.
