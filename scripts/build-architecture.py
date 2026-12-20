#!/usr/bin/env python3
"""Draws docs/assets/nodus-architecture.svg (English) and nodus-architecture.de.svg (German) from one layout.

    python3 scripts/build-architecture.py

The picture has its own dark background (the brand's Tiefsee), so it reads on light and dark pages alike.
"""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent.parent / "docs" / "assets"

BG, BOX, BOX_LINE, NODE, INNER = "#0B2545", "#12335C", "#2A4E7A", "#0F2D52", "#163B66"
GISCHT, BOJE, INK, MUTED, LABEL = "#2EC4B6", "#FF7A3D", "#FFFFFF", "#B8CCE0", "#8FE3DA"
SANS = "Manrope, 'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif"
MONO = "'JetBrains Mono', SFMono-Regular, Menlo, Consolas, monospace"

TEXT = {
    "en": {
        "title": "How Nodus is built",
        "control": "CONTROL", "access": "ACCESS", "nodes": "NODES",
        "you": ("You", ["in a terminal"]),
        "agent": ("Your agent", ["Claude Code · Codex", "skill + shell or MCP"]),
        "web": ("claude.ai · Open WebUI", ["connectors, teams"]),
        "monitor": ("Monitoring", ["Uptime Kuma,", "Prometheus & co."]),
        "nodusctl": ["on your computer", "node list · root steps", "moves and copies across nodes"],
        "mcp": ("MCP server", ["stdio on your computer, or HTTP", "in a container on a node", "one connector for all nodes"]),
        "a_cmd": "commands", "a_shell": "shell", "a_stdio": "stdio", "a_https": "HTTPS + token", "a_status": "status address",
        "a_ssh": "SSH · your key", "a_gw": "SSH · gateway key: read | operate | full", "a_move": "backups · app move",
        "node": "node", "node_sub": "Ubuntu 22.04 / 24.04 · user nodectl",
        "nodectl": ["app file → plan → apply", "Docker Compose per app", "one JSON object per call"],
        "traefik": ["Let's Encrypt · 80/443"],
        "files": ("On the node", [".env files (600)", "state · audit.log", "timers: watchdog,", "metrics, backups"]),
        "browser": ("You, in a browser", ["one-time link: secrets", "straight into .env"]),
        "github": ("GitHub", ["signed webhook:", "a deploy on every push"]),
        "other": ("another node", ["Garage S3: a bucket and a key for each node",
                                   "app move: data, backups, DNS records and webhook follow"]),
    },
    "de": {
        "title": "So ist Nodus aufgebaut",
        "control": "STEUERUNG", "access": "ZUGANG", "nodes": "KNOTEN",
        "you": ("Du", ["im Terminal"]),
        "agent": ("Dein Agent", ["Claude Code · Codex", "Skill + Shell oder MCP"]),
        "web": ("claude.ai · Open WebUI", ["Konnektoren, Teams"]),
        "monitor": ("Überwachung", ["Uptime Kuma,", "Prometheus & Co."]),
        "nodusctl": ["auf deinem Rechner", "Knotenliste · Root-Schritte", "Umzüge und Kopien über Knoten"],
        "mcp": ("MCP-Server", ["stdio auf deinem Rechner oder HTTP", "im Container auf einem Knoten", "ein Konnektor für alle Knoten"]),
        "a_cmd": "Befehle", "a_shell": "Shell", "a_stdio": "stdio", "a_https": "HTTPS + Token", "a_status": "Statusadresse",
        "a_ssh": "SSH · dein Schlüssel", "a_gw": "SSH · Gateway-Schlüssel: read | operate | full", "a_move": "Backups · Umzug",
        "node": "Knoten", "node_sub": "Ubuntu 22.04 / 24.04 · Benutzer nodectl",
        "nodectl": ["App-Datei → plan → apply", "Docker Compose je App", "ein JSON-Objekt je Aufruf"],
        "traefik": ["Let's Encrypt · 80/443"],
        "files": ("Auf dem Knoten", [".env-Dateien (600)", "Zustand · audit.log", "Timer: Watchdog,", "Metriken, Backups"]),
        "browser": ("Du, im Browser", ["Einmal-Link: Geheimnisse", "direkt in die .env"]),
        "github": ("GitHub", ["signierter Webhook:", "Deploy bei jedem Push"]),
        "other": ("weiterer Knoten", ["Garage S3: eigener Bucket und Schlüssel je Knoten",
                                      "Umzug: Daten, Backups, DNS-Einträge und Webhook ziehen mit"]),
    },
}


def text(x, y, s, size=12.5, fill=MUTED, weight=500, anchor="start", family=SANS, spacing=None):
    sp = f' letter-spacing="{spacing}"' if spacing else ""
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}"{sp}>{escape(s)}</text>')


def box(x, y, w, h, fill=BOX, stroke=BOX_LINE, width=1.2, r=12):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>'


def card(x, y, w, h, title, lines, mono=False):
    out = [box(x, y, w, h), text(x + 16, y + 27, title, 15.5, INK, 700, family=MONO if mono else SANS)]
    out += [text(x + 16, y + 48 + 18 * i, s) for i, s in enumerate(lines)]
    return out


def arrow(x1, y1, x2, y2, both=False):
    ends = ' marker-end="url(#arrow)"' + (' marker-start="url(#arrow-back)"' if both else "")
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{GISCHT}" stroke-width="1.6"{ends}/>'


def label(x, y, s, anchor="start"):
    return text(x, y, s, 11.5, LABEL, 600, anchor)


def draw(t: dict) -> str:
    W, H = 1000, 700
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
         f'aria-label="{escape(t["title"])}">',
         f'<title>{escape(t["title"])}</title>',
         '<defs>'
         f'<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
         f'<path d="M0,0 L10,5 L0,10 z" fill="{GISCHT}"/></marker>'
         f'<marker id="arrow-back" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
         f'<path d="M10,0 L0,5 L10,10 z" fill="{GISCHT}"/></marker>'
         '</defs>',
         f'<rect width="{W}" height="{H}" rx="18" fill="{BG}"/>']
    cap = dict(size=11.5, fill=GISCHT, weight=700, spacing="1.6")
    s += [text(30, 38, t["control"], **cap), text(30, 188, t["access"], **cap), text(30, 338, t["nodes"], **cap)]

    # control
    s += card(30, 52, 200, 80, *t["you"])
    s += card(260, 52, 270, 80, *t["agent"])
    s += card(560, 52, 230, 80, *t["web"])
    s += card(820, 52, 150, 80, *t["monitor"])
    # access
    s += card(30, 202, 320, 100, "nodusctl", t["nodusctl"], mono=True)
    s += card(380, 202, 320, 100, *t["mcp"])
    # node
    s += [box(42, 364, 670, 200, fill="none", stroke=BOX_LINE, width=1), box(30, 352, 670, 200, NODE, GISCHT, 1.5, 14),
          text(50, 380, t["node"], 15.5, INK, 700), text(50 + 9.5 * len(t["node"]) + 12, 380, t["node_sub"], 12, MUTED)]
    s += [box(50, 394, 200, 140, INNER), text(66, 422, "nodectl", 18, GISCHT, 600, family=MONO)]
    s += [text(66, 446 + 19 * i, line) for i, line in enumerate(t["nodectl"])]
    s += [box(265, 394, 200, 140, INNER), text(281, 421, "Traefik", 15.5, INK, 700), text(281, 442, t["traefik"][0])]
    chip_y = 486
    s += [f'<rect x="281" y="{chip_y}" width="52" height="26" rx="7" fill="{BOJE}"/>',
          text(307, chip_y + 17.5, "shop", 12, BG, 700, "middle", MONO)]
    for i, name in enumerate(("api", "db")):
        cx = 341 + 54 * i
        s += [f'<rect x="{cx}" y="{chip_y}" width="46" height="26" rx="7" fill="none" stroke="#8FA9C4" stroke-width="1.2"/>',
              text(cx + 23, chip_y + 17.5, name, 12, "#DDE8F3", 600, "middle", MONO)]
    files_title, files = t["files"]
    s += [box(480, 394, 200, 140, INNER), text(496, 421, files_title, 15.5, INK, 700)]
    s += [text(496, 444 + 19 * i, line) for i, line in enumerate(files)]
    # around the node
    s += card(730, 352, 240, 90, *t["browser"])
    s += card(730, 462, 240, 90, *t["github"])
    other_title, other = t["other"]
    s += [box(30, 598, 670, 84), text(46, 624, other_title, 15.5, INK, 700)]
    s += [text(46, 646 + 19 * i, line) for i, line in enumerate(other)]

    # arrows
    s += [arrow(130, 132, 130, 200), label(138, 172, t["a_cmd"]),
          arrow(330, 132, 262, 200), label(288, 168, t["a_shell"], "end"),
          arrow(460, 132, 520, 200), label(498, 166, t["a_stdio"]),
          arrow(640, 132, 640, 200), label(648, 172, t["a_https"]),
          arrow(700, 246, 818, 132), label(770, 214, t["a_status"]),
          arrow(190, 302, 190, 350), label(198, 331, t["a_ssh"]),
          arrow(540, 302, 540, 350), label(548, 331, t["a_gw"]),
          arrow(730, 397, 702, 397), arrow(730, 507, 702, 507),
          arrow(365, 554, 365, 596, both=True), label(375, 580, t["a_move"])]
    s.append("</svg>")
    return "\n".join(s) + "\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for lang, suffix in (("en", ""), ("de", ".de")):
        (OUT / f"nodus-architecture{suffix}.svg").write_text(draw(TEXT[lang]), encoding="utf-8")
        print(OUT / f"nodus-architecture{suffix}.svg")


if __name__ == "__main__":
    main()
