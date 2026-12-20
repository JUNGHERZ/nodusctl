#!/usr/bin/env python3
"""Builds the website nodusctl.dev into _site/.

    python3 scripts/build-site.py [--out _site]

Sources: the pages in site/pages/ (English at the root, German under /de/), the docs in docs/en/ and docs/de/, the
brand's tokens, fonts, logos and icons (brand/), and the files in site/assets/ and site/static/. Each docs page
becomes /docs/<name>/ (the introduction is /docs/), with its Markdown at /docs/<name>.md, listed in /llms.txt; each
language gets a search index. Every page works without JavaScript: site.js adds the light/dark switch, the phone
menu, the docs search and the copy buttons. Standard library only. Exits with 1 when a link inside the site leads
nowhere.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE, DOCS, BRAND = ROOT / "site", ROOT / "docs", ROOT / "brand"
BASE = "https://nodusctl.dev"
REPO = "https://github.com/JUNGHERZ/nodusctl"
VERSION = (ROOT / "VERSION").read_text().strip()
THEME_KEY = "nodus-theme"
# Runs before the first paint: the theme chosen with the switch, and the class "js" for what needs the script
THEME_SCRIPT = ('(function(d){d.classList.add("js");try{var t=localStorage.getItem("%s");'
                'if(t==="light"||t==="dark")d.setAttribute("data-theme",t)}catch(e){}})(document.documentElement)'
                % THEME_KEY)
SCRIPT_HASH = base64.b64encode(hashlib.sha256(THEME_SCRIPT.encode()).digest()).decode()
CSP = ("default-src 'self'; script-src 'self' 'sha256-%s'; style-src 'self'; img-src 'self' data:; "
       "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'" % SCRIPT_HASH)

GROUPS = [  # the order of the docs: sidebar, pager, llms.txt, sitemap
    ("start", ["introduction", "prepare-a-node", "connect-your-agent"]),
    ("apps", ["app-file", "deploy-from-github", "env-and-secrets", "domains-ssl-redirects"]),
    ("ops", ["backups", "moving-apps", "dns", "monitoring", "migrate-from-easypanel"]),
    ("ref", ["cli", "mcp-tools", "json-contract", "skill"]),
]
ORDER = [slug for _, slugs in GROUPS for slug in slugs]
GROUP_OF = {slug: key for key, slugs in GROUPS for slug in slugs}

T = {
    "en": {
        "locale": "en_US", "home": "/", "docs": "/docs/",
        "og_image": "/assets/og-image.png", "og_alt": "Nodus – the server panel without the panel",
        "skip": "Skip to content", "home_label": "Nodus home", "docs_label": "Docs", "github": "GitHub",
        "quick": "Quick start", "menu_open": "Open menu", "menu_close": "Close menu",
        "dark": "Switch to dark mode", "light": "Switch to light mode", "main_nav": "Main",
        "nav": [("what", "What it is"), ("vibe", "Vibe coding"), ("security", "Security"), ("compare", "Compare")],
        "search": "Search docs", "no_results": "Nothing found", "copy": "Copy", "copied": "Copied",
        "groups": {"start": "Get started", "apps": "Apps", "ops": "Operations", "ref": "Reference"},
        "docs_nav": "Docs", "contents": "Contents", "prev": "Previous", "next": "Next",
        "markdown": "This page as Markdown", "on_github": "Source on GitHub",
        "footer_note": "Latin for <em>knot</em> – the one that keeps the ship at the quay. "
                       "A tool by Jungherz GmbH. No cookies, no tracking.",
        "footer": [("Product", [("/#what", "What it is"), ("/#security", "Security"), (REPO, "GitHub")]),
                   ("Docs", [("/docs/", "Docs"), ("/docs/skill/", "Skill"), ("/llms.txt", "llms.txt")]),
                   ("Legal", [("/imprint/", "Imprint"), ("/privacy/", "Privacy"), ("/license/", "License")])],
        "footer_label": "Footer",
    },
    "de": {
        "locale": "de_DE", "home": "/de/", "docs": "/de/docs/",
        "og_image": "/assets/og-image.de.png", "og_alt": "Nodus – das Server-Panel ohne Panel",
        "skip": "Zum Inhalt springen", "home_label": "Nodus Startseite", "docs_label": "Doku", "github": "GitHub",
        "quick": "Schnellstart", "menu_open": "Menü öffnen", "menu_close": "Menü schließen",
        "dark": "Zum dunklen Modus wechseln", "light": "Zum hellen Modus wechseln", "main_nav": "Hauptmenü",
        "nav": [("what", "Was es ist"), ("vibe", "Vibe-Coding"), ("security", "Sicherheit"), ("compare", "Vergleich")],
        "search": "Doku durchsuchen", "no_results": "Nichts gefunden", "copy": "Kopieren", "copied": "Kopiert",
        "groups": {"start": "Einstieg", "apps": "Apps", "ops": "Betrieb", "ref": "Referenz"},
        "docs_nav": "Doku", "contents": "Inhalt", "prev": "Zurück", "next": "Weiter",
        "markdown": "Diese Seite als Markdown", "on_github": "Quelle auf GitHub",
        "footer_note": "Lateinisch für <em>Knoten</em> – der, der das Schiff am Kai hält. "
                       "Ein Werkzeug der Jungherz GmbH. Keine Cookies, kein Tracking.",
        "footer": [("Produkt", [("/de/#what", "Was es ist"), ("/de/#security", "Sicherheit"), (REPO, "GitHub")]),
                   ("Doku", [("/de/docs/", "Doku"), ("/de/docs/skill/", "Skill"), ("/llms.txt", "llms.txt")]),
                   ("Rechtliches", [("/de/impressum/", "Impressum"), ("/de/datenschutz/", "Datenschutz"),
                                    ("/de/lizenz/", "Lizenz")])],
        "footer_label": "Fußzeile",
    },
}
OTHER = {"en": "de", "de": "en"}

ICON_MOON = ('<svg class="i-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
             'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
             '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>')
ICON_SUN = ('<svg class="i-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/>'
            '<path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/>'
            '</svg>')
ICON_MENU = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
             'aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>')
LOGO = '<img src="/assets/img/nodus-logo-dark.svg" alt="Nodus" width="155" height="34">'


def esc(s: str) -> str:
    return html.escape(s, quote=True)


# --------------------------------------------------------------------------- Markdown (the subset the docs use)

FENCE = re.compile(r"^( {0,3})(`{3,})\s*([\w+-]*)\s*$")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
LIST_ITEM = re.compile(r"^( *)([-*]|\d+\.)( +)(.*)$")
INLINE = re.compile(r"(?P<code>(?P<tick>`+)(?P<ctext>.+?)(?P=tick))"
                    r"|\[(?P<ltext>(?:[^\[\]`]|`[^`]*`)+)\]\((?P<lurl>[^)\s]+)\)"
                    r"|\*\*(?P<bold>.+?)\*\*")
COMMENTED = {"bash", "sh", "shell", "toml", "yaml", "ini"}


def plain(md: str) -> str:
    """Markdown of one line as plain text: link targets, code ticks and bold marks removed."""
    md = re.sub(r"\[((?:[^\[\]`]|`[^`]*`)+)\]\([^)\s]+\)", r"\1", md)
    return re.sub(r"`+", "", md.replace("**", ""))


def slugify(text: str) -> str:
    """The anchor GitHub gives a heading, so that links work on GitHub and on the website alike."""
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def comment_at(line: str) -> int | None:
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return i
    return None


def code_block(code: str, lang: str) -> str:
    out = []
    for line in code.split("\n"):
        tail = ""
        cut = comment_at(line) if lang in COMMENTED else None
        if cut is not None:
            line, tail = line[:cut], f'<span class="c">{esc(line[cut:])}</span>'
        if lang == "toml" and re.match(r"^\s*\[\[?[^\]]+\]\]?\s*$", line):
            head = f'<span class="k">{esc(line)}</span>'
        elif lang in ("bash", "sh", "shell") and line.startswith("$ "):
            head = '<span class="p">$</span>' + esc(line[1:])
        else:
            head = esc(line)
        out.append(head + tail)
    return (f'<pre class="codeblock"><code data-lang="{esc(lang or "text")}">' + "\n".join(out) + "</code></pre>")


class Doc:
    """One docs page: renders its Markdown and keeps what the page around it needs."""

    def __init__(self, lang: str, slug: str, text: str):
        self.lang, self.slug, self.text = lang, slug, text
        self.title, self.lead_text, self.ids, self.links = "", "", set(), []
        self.sections: list[dict] = []
        self._lead_next = False
        self.html = self.blocks(text.splitlines(), top=True)

    # links inside the docs go to the page's address on the website; other files of the repository to GitHub
    def href(self, target: str) -> str:
        m = re.match(r"^([a-z0-9-]+)\.md(#.*)?$", target)
        if m:
            url = doc_url(self.lang, m.group(1)) + (m.group(2) or "")
        elif target.startswith("#") or re.match(r"^[a-z][a-z0-9+.-]*:", target):
            url = target
        else:
            rel = Path("docs", self.lang, target.split("#")[0])
            parts: list[str] = []
            for p in rel.parts:
                parts = parts[:-1] if p == ".." else parts + [p]
            frag = "#" + target.split("#", 1)[1] if "#" in target else ""
            url = f"{REPO}/blob/main/{'/'.join(parts)}{frag}"
        self.links.append(url)
        return url

    def inline(self, s: str) -> str:
        out, pos = [], 0
        for m in INLINE.finditer(s):
            out.append(esc(s[pos:m.start()]))
            if m.group("code") is not None:
                c = m.group("ctext")
                out.append(f"<code>{esc(c[1:-1] if c.startswith(' ') and c.endswith(' ') and c.strip() else c)}</code>")
            elif m.group("ltext") is not None:
                out.append(f'<a href="{esc(self.href(m.group("lurl")))}">{self.inline(m.group("ltext"))}</a>')
            else:
                out.append(f"<strong>{self.inline(m.group('bold'))}</strong>")
            pos = m.end()
        out.append(esc(s[pos:]))
        return "".join(out)

    def heading(self, level: int, md: str, top: bool) -> str:
        text = plain(md)
        if level == 1 and not self.title:
            self.title, self._lead_next = text, top
            return ""
        anchor = base = slugify(text) or "section"
        n = 1
        while anchor in self.ids:
            anchor, n = f"{base}-{n}", n + 1
        self.ids.add(anchor)
        level = max(level, 2)
        return (f'<h{level} id="{esc(anchor)}">{self.inline(md)}'
                f'<a class="anchor" href="#{esc(anchor)}" aria-hidden="true" tabindex="-1">#</a></h{level}>')

    def table(self, rows: list[str]) -> str:
        def cells(row: str) -> list[str]:
            s = row.strip()
            s = s[1:] if s.startswith("|") else s
            s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
            return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]
        head, body = cells(rows[0]), [cells(r) for r in rows[1:]]
        out = ['<div class="table-wrap"><table><thead><tr>']
        out += [f'<th scope="col">{self.inline(c)}</th>' for c in head]
        out.append("</tr></thead><tbody>")
        for row in body:
            row = (row + [""] * len(head))[:len(head)]
            out.append("<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in row) + "</tr>")
        out.append("</tbody></table></div>")
        return "".join(out)

    def list_block(self, lines: list[str], i: int) -> tuple[str, int]:
        first = LIST_ITEM.match(lines[i])
        indent, ordered = len(first.group(1)), first.group(2)[-1] == "."
        items: list[list[str]] = []
        n, loose = len(lines), False
        while i < n:
            m = LIST_ITEM.match(lines[i])
            if not m or len(m.group(1)) != indent or (m.group(2)[-1] == ".") != ordered:
                break
            inner = m.start(4)
            body = [m.group(4)]
            i += 1
            while i < n:
                line = lines[i]
                if not line.strip():
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and len(lines[j]) - len(lines[j].lstrip(" ")) >= inner:
                        body += [""] * (j - i)
                        i, loose = j, True
                        continue
                    break
                if len(line) - len(line.lstrip(" ")) >= inner:
                    body.append(line[inner:])
                elif (body[-1].strip() and not LIST_ITEM.match(line) and not FENCE.match(line)
                      and not HEADING.match(line) and not line.lstrip().startswith("|")):
                    body.append(line.strip())  # a paragraph that goes on without indentation
                else:
                    break
                i += 1
            items.append(body)
            j = i
            while j < n and not lines[j].strip():
                j += 1
            nxt = LIST_ITEM.match(lines[j]) if j < n else None
            if j > i and nxt and len(nxt.group(1)) == indent and (nxt.group(2)[-1] == ".") == ordered:
                i, loose = j, True
        tag = "ol" if ordered else "ul"
        start = int(first.group(2)[:-1]) if ordered else 1
        attr = f' start="{start}"' if start != 1 else ""
        out = [f"<{tag}{attr}>"]
        for body in items:
            inner_html = self.blocks(body, top=False)
            if not loose:  # a tight list: its paragraphs go without <p>, as on GitHub
                inner_html = re.sub(r"^<p>(.*)</p>$", r"\1", inner_html, flags=re.M)
            out.append(f"<li>{inner_html}</li>")
        out.append(f"</{tag}>")
        return "".join(out), i

    def blocks(self, lines: list[str], top: bool) -> str:
        out, i, n = [], 0, len(lines)

        def starts_block(k: int) -> bool:
            line = lines[k]
            return bool(FENCE.match(line) or HEADING.match(line) or LIST_ITEM.match(line)
                        or (line.lstrip().startswith("|") and k + 1 < n and TABLE_SEP.match(lines[k + 1])))

        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            lead, self._lead_next = self._lead_next and top, False
            f = FENCE.match(line)
            if f:
                ind, ticks, lang = len(f.group(1)), f.group(2), f.group(3).lower()
                body, i = [], i + 1
                while i < n and not re.match(r"^ {0,3}`{%d,}\s*$" % len(ticks), lines[i]):
                    raw = lines[i]
                    body.append(raw[min(ind, len(raw) - len(raw.lstrip(" "))):])
                    i += 1
                i += 1
                out.append(code_block("\n".join(body), lang))
                continue
            h = HEADING.match(line)
            if h:
                if top and len(h.group(1)) == 2:
                    self.sections.append({"h": plain(h.group(2)), "md": []})
                out.append(self.heading(len(h.group(1)), h.group(2), top))
                i += 1
                continue
            if line.lstrip().startswith("|") and i + 1 < n and TABLE_SEP.match(lines[i + 1]):
                rows = [line]
                i += 2
                while i < n and lines[i].lstrip().startswith("|"):
                    rows.append(lines[i])
                    i += 1
                out.append(self.table(rows))
                continue
            if LIST_ITEM.match(line):
                block, i = self.list_block(lines, i)
                out.append(block)
                continue
            para = [line.strip()]
            i += 1
            while i < n and lines[i].strip() and not starts_block(i):
                para.append(lines[i].strip())
                i += 1
            text = " ".join(para)
            if lead:
                self.lead_text = plain(text)
                out.append(f'<p class="lead">{self.inline(text)}</p>')
            else:
                out.append(f"<p>{self.inline(text)}</p>")
        return "\n".join(out)

    def search_entries(self, url: str) -> list[dict]:
        """The page in parts, one per section (## heading), as plain text for the search in the browser."""
        parts: list[tuple[str, list[str]]] = [("", [])]
        fence = False
        for line in self.text.splitlines():
            s = line.strip()
            if s.startswith("```"):
                fence = not fence
                continue
            if fence:
                parts[-1][1].append(s)
            elif line.startswith("## "):
                parts.append((plain(line[3:].strip()), []))
            elif line.startswith("# ") or TABLE_SEP.match(line):
                continue
            elif s.startswith("|"):  # a table row: its cells
                cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s.strip("|"))]
                parts[-1][1].append(" · ".join(c for c in cells if c) + ".")
            else:
                parts[-1][1].append(re.sub(r"^(#{1,6}|[-*]|\d+\.)\s+", "", s))
        out, seen = [], set()
        for head, body in parts:
            text = re.sub(r"\s+", " ", plain(" ".join(body))).strip()
            if not head and not text:
                continue
            anchor = slugify(head) if head else ""
            n, a = 1, anchor
            while a and a in seen:
                a, n = f"{anchor}-{n}", n + 1
            seen.add(a)
            out.append({"t": self.title, "h": head, "u": url + (f"#{a}" if a else ""), "x": text})
        return out


def doc_url(lang: str, slug: str) -> str:
    base = T[lang]["docs"]
    return base if slug == "introduction" else f"{base}{slug}/"


# --------------------------------------------------------------------------- page frame

def head(lang: str, title: str, description: str, path: str, alt: str | None, extra: str = "") -> str:
    t = T[lang]
    links = [f'<link rel="canonical" href="{BASE}{path}">']
    if alt:
        en, de = (path, alt) if lang == "en" else (alt, path)
        links += [f'<link rel="alternate" hreflang="en" href="{BASE}{en}">',
                  f'<link rel="alternate" hreflang="de" href="{BASE}{de}">',
                  f'<link rel="alternate" hreflang="x-default" href="{BASE}{en}">']
    return f"""<!doctype html>
<html lang="{lang}" data-copy="{esc(t['copy'])}" data-copied="{esc(t['copied'])}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="color-scheme" content="light dark">
<script>{THEME_SCRIPT}</script>
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
{chr(10).join(links)}
<link rel="alternate" type="text/plain" title="llms.txt" href="/llms.txt">
<meta name="theme-color" content="#0B2545">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/assets/img/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/assets/img/apple-touch-icon.png">
<link rel="preload" href="/assets/fonts/manrope-latin-500.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/manrope-latin-700.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/site.css?v={VERSION}">
<script src="/assets/site.js?v={VERSION}" defer></script>
<meta property="og:type" content="website">
<meta property="og:site_name" content="Nodus">
<meta property="og:locale" content="{t['locale']}">
<meta property="og:locale:alternate" content="{T[OTHER[lang]]['locale']}">
<meta property="og:url" content="{BASE}{path}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:image" content="{BASE}{t['og_image']}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{t['og_alt']}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{BASE}{t['og_image']}">
{extra}</head>
"""


def theme_toggle(lang: str) -> str:
    t = T[lang]
    return (f'<button type="button" class="theme-toggle" data-theme-toggle aria-label="{esc(t["dark"])}" '
            f'title="{esc(t["dark"])}" data-label-dark="{esc(t["dark"])}" data-label-light="{esc(t["light"])}">'
            f'{ICON_MOON}{ICON_SUN}</button>')


def lang_link(lang: str, alt: str | None) -> str:
    other = OTHER[lang]
    target = alt or T[other]["home"]
    name = "Deutsch" if other == "de" else "English"
    return (f'<a class="lang" href="{esc(target)}" hreflang="{other}" lang="{other}" title="{name}">'
            f'{other.upper()}</a>')


def header(lang: str, kind: str, alt: str | None) -> str:
    """kind: home (anchors on this page), page (anchors on the home page) or docs (search, no section links)."""
    t = T[lang]
    brand = f'<a class="brand" href="{t["home"]}" aria-label="{esc(t["home_label"])}">{LOGO}</a>'
    if kind == "docs":
        search = (f'<div class="search" data-search data-index="{t["docs"]}search.json" '
                  f'data-empty="{esc(t["no_results"])}">'
                  f'<label><span class="search__key" aria-hidden="true">/</span>'
                  f'<input type="search" placeholder="{esc(t["search"])}" aria-label="{esc(t["search"])}" '
                  f'autocomplete="off" spellcheck="false" aria-controls="search-results" aria-expanded="false">'
                  f'</label><div class="search__results" id="search-results" role="listbox" hidden></div></div>')
        return (f'<header class="top top--docs on-dark"><div class="top__in wrap-wide">{brand}'
                f'<a class="top__section" href="{t["docs"]}">{esc(t["docs_label"])}</a>'
                f'<div class="top__tools">{search}<a class="top__link hide-s" href="{REPO}">{t["github"]}</a>'
                f'{lang_link(lang, alt)}{theme_toggle(lang)}</div></div></header>')
    prefix = "" if kind == "home" else t["home"]
    links = [(f"{prefix}#{a}", label) for a, label in t["nav"]] + [(t["docs"], t["docs_label"]), (REPO, t["github"])]
    nav = "".join(f'<a href="{esc(h)}">{esc(label)}</a>' for h, label in links)
    menu = (f'<details class="menu"><summary aria-label="{esc(t["menu_open"])}" '
            f'data-label-open="{esc(t["menu_open"])}" data-label-close="{esc(t["menu_close"])}">{ICON_MENU}</summary>'
            f'<div class="menu__panel">{nav}<a href="{prefix}#start">{esc(t["quick"])}</a></div></details>')
    return (f'<header class="top on-dark"><div class="top__in wrap">{brand}'
            f'<nav class="top__nav" aria-label="{esc(t["main_nav"])}">{nav}</nav>'
            f'<div class="top__tools">{lang_link(lang, alt)}{theme_toggle(lang)}'
            f'<a class="nds-btn nds-btn--primary top__quick" href="{prefix}#start">{esc(t["quick"])}</a>'
            f'{menu}</div></div></header>')


def footer(lang: str) -> str:
    t = T[lang]
    cols = "".join(
        f'<div><h2>{esc(title)}</h2>' + "".join(f'<a href="{esc(h)}">{esc(label)}</a>' for h, label in links) + "</div>"
        for title, links in t["footer"])
    return (f'<footer class="foot on-dark" aria-label="{esc(t["footer_label"])}"><div class="wrap foot__grid">'
            f'<div class="foot__brand"><img src="/assets/img/nodus-logo-dark.svg" alt="Nodus" width="127" height="28">'
            f'<p>{t["footer_note"]}</p></div><div class="foot__cols">{cols}</div></div>'
            f'<div class="wrap foot__copy">© 2026 Jungherz GmbH · Nodus {esc(VERSION)} · Apache-2.0</div></footer>')


def page(lang: str, kind: str, title: str, description: str, path: str, alt: str | None, main: str,
         extra_head: str = "") -> str:
    t = T[lang]
    return (head(lang, title, description, path, alt, extra_head)
            + f'<body class="is-{kind}">\n<a class="skip" href="#main">{esc(t["skip"])}</a>\n'
            + header(lang, kind, alt) + "\n" + main + "\n" + footer(lang) + "\n</body>\n</html>\n")


def json_ld(lang: str, description: str) -> str:
    data = {
        "@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Nodus",
        "alternateName": "nodusctl", "url": BASE + T[lang]["home"], "description": description,
        "applicationCategory": "DeveloperApplication", "operatingSystem": "Ubuntu 22.04, Ubuntu 24.04, macOS, Linux",
        "softwareVersion": VERSION, "license": "https://www.apache.org/licenses/LICENSE-2.0",
        "codeRepository": REPO, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
        "publisher": {"@type": "Organization", "name": "Jungherz GmbH"}, "inLanguage": lang,
    }
    return ('<script type="application/ld+json">\n' + json.dumps(data, ensure_ascii=False, indent=1)
            .replace("</", "<\\/") + "\n</script>\n")


# --------------------------------------------------------------------------- the build

def front_matter(src: Path) -> tuple[dict, str]:
    text = src.read_text(encoding="utf-8")
    m = re.match(r"\s*<!--\s*(\{.*?\})\s*-->\s*", text, re.S)
    if not m:
        raise SystemExit(f"{src}: no front matter (a JSON object in an HTML comment at the top)")
    return json.loads(m.group(1)), text[m.end():]


def out_file(out: Path, path: str) -> Path:
    return out / path.lstrip("/") / "index.html" if path.endswith("/") else out / path.lstrip("/")


def lastmod(*paths: Path) -> str | None:
    try:
        r = subprocess.run(["git", "log", "-1", "--format=%cs", "--", *map(str, paths)], cwd=ROOT,
                           capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() or None


def copy_assets(out: Path) -> None:
    assets = out / "assets"
    (assets / "fonts").mkdir(parents=True)
    (assets / "img").mkdir()
    for f in sorted((BRAND / "fonts").glob("*.woff2")):
        shutil.copy2(f, assets / "fonts" / f.name)
    css = "\n".join(p.read_text(encoding="utf-8") for p in (BRAND / "tokens.css", BRAND / "components.css",
                                                             SITE / "assets" / "site.css"))
    (assets / "site.css").write_text(css, encoding="utf-8")
    shutil.copy2(SITE / "assets" / "site.js", assets / "site.js")
    for name in ("nodus-logo-dark.svg", "nodus-logo.svg", "nodus-mark.svg", "nodus-mark-dark.svg"):
        shutil.copy2(BRAND / "logo" / name, assets / "img" / name)
    shutil.copy2(BRAND / "favicon" / "favicon.svg", assets / "img" / "favicon.svg")
    shutil.copy2(BRAND / "favicon" / "apple-touch-icon.png", assets / "img" / "apple-touch-icon.png")
    shutil.copy2(BRAND / "favicon" / "favicon.ico", out / "favicon.ico")
    for name in ("og-image.png", "og-image.de.png"):
        shutil.copy2(BRAND / "social" / name, assets / name)
    for f in sorted((SITE / "static").iterdir()):
        shutil.copy2(f, out / f.name)


def build_pages(out: Path, sitemap: list[dict]) -> None:
    for src in sorted((SITE / "pages").glob("*/*.html")):
        lang = src.parent.name
        meta, body = front_matter(src)
        extra = json_ld(lang, meta["description"]) if meta["layout"] == "home" else ""
        main = body if meta["layout"] == "home" else f'<main id="main" class="wrap legal">\n{body}</main>'
        target = out_file(out, meta["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page(lang, meta["layout"], meta["title"], meta["description"], meta["path"],
                               meta.get("alt"), main, extra), encoding="utf-8")
        sitemap.append({"path": meta["path"], "lang": lang, "alt": meta.get("alt"), "lastmod": lastmod(src)})


def sidebar(lang: str, current: str, docs: dict[str, Doc]) -> str:
    t = T[lang]
    out = []
    for key, slugs in GROUPS:
        out.append(f'<h2>{esc(t["groups"][key])}</h2>')
        for slug in slugs:
            cur = ' aria-current="page"' if slug == current else ""
            out.append(f'<a href="{doc_url(lang, slug)}"{cur}>{esc(docs[slug].title)}</a>')
    return "".join(out)


def build_docs(out: Path, sitemap: list[dict]) -> dict[str, dict[str, Doc]]:
    every: dict[str, dict[str, Doc]] = {}
    for lang in ("en", "de"):
        found = {p.stem for p in (DOCS / lang).glob("*.md")}
        if found != set(ORDER):
            raise SystemExit(f"docs/{lang}: pages {sorted(found ^ set(ORDER))} are missing here or in GROUPS")
        docs = {slug: Doc(lang, slug, (DOCS / lang / f"{slug}.md").read_text(encoding="utf-8")) for slug in ORDER}
        every[lang] = docs
        t, index = T[lang], []
        for n, slug in enumerate(ORDER):
            d = docs[slug]
            url = doc_url(lang, slug)
            prev_s, next_s = (ORDER[n - 1] if n else None), (ORDER[n + 1] if n + 1 < len(ORDER) else None)
            pager = '<nav class="pager" aria-label="%s">' % esc(t["docs_nav"])
            if prev_s:
                pager += (f'<a class="prev" href="{doc_url(lang, prev_s)}"><small>{esc(t["prev"])}</small>'
                          f'<strong>{esc(docs[prev_s].title)}</strong></a>')
            if next_s:
                pager += (f'<a class="next" href="{doc_url(lang, next_s)}"><small>{esc(t["next"])}</small>'
                          f'<strong>{esc(docs[next_s].title)}</strong></a>')
            pager += "</nav>"
            md_url = f"{t['docs']}{slug}.md"
            side = sidebar(lang, slug, docs)
            main = (f'<div class="docs wrap-wide"><nav class="side" aria-label="{esc(t["docs_nav"])}">{side}</nav>'
                    f'<main id="main" class="doc">'
                    f'<details class="side-m"><summary>{esc(t["contents"])}</summary><nav class="side-m__list" '
                    f'aria-label="{esc(t["docs_nav"])}">{side}</nav></details>'
                    f'<div class="crumb"><a href="{t["docs"]}">{esc(t["docs_label"])}</a> / '
                    f'{esc(t["groups"][GROUP_OF[slug]])}</div>'
                    f'<h1>{esc(d.title)}</h1>\n{d.html}\n'
                    f'<p class="doc-meta"><a href="{md_url}">{esc(t["markdown"])}</a>'
                    f'<a href="{REPO}/blob/main/docs/{lang}/{slug}.md">{esc(t["on_github"])}</a></p>'
                    f'{pager}</main></div>')
            title = f"{d.title} · Nodus {t['docs_label']}"
            target = out_file(out, url)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(page(lang, "docs", title, d.lead_text or d.title, url, doc_url(OTHER[lang], slug), main),
                              encoding="utf-8")
            shutil.copy2(DOCS / lang / f"{slug}.md", out_file(out, md_url))
            index += d.search_entries(url)
            sitemap.append({"path": url, "lang": lang, "alt": doc_url(OTHER[lang], slug),
                            "lastmod": lastmod(DOCS / lang / f"{slug}.md")})
        (out_file(out, t["docs"]) .parent / "search.json").write_text(
            json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return every


def build_404(out: Path) -> None:
    main = ('<main id="main" class="wrap legal notfound">'
            '<p class="kicker">404</p><h1>This page doesn’t exist.</h1>'
            '<p>Maybe it moved, or the address has a typo. <a href="/">Home</a> · <a href="/docs/">Docs</a></p>'
            '<h2 lang="de">Diese Seite gibt es nicht.</h2>'
            '<p lang="de">Vielleicht ist sie umgezogen, oder in der Adresse steckt ein Tippfehler. '
            '<a href="/de/">Startseite</a> · <a href="/de/docs/">Doku</a></p></main>')
    html_ = page("en", "page", "Page not found · Nodus", "This page doesn’t exist.", "/404.html", None, main)
    (out / "404.html").write_text(html_.replace('<link rel="canonical" href="https://nodusctl.dev/404.html">\n', '')
                                  .replace("<head>", '<head>\n<meta name="robots" content="noindex">', 1),
                                  encoding="utf-8")


def build_llms(out: Path, docs: dict[str, dict[str, Doc]]) -> None:
    lines = ["# Nodus", "",
             "> Nodus runs Docker apps on plain Ubuntu servers for AI agents and the people they work for: "
             "Traefik and SSL, DNS, backups, moves between nodes and metrics, operated through MCP or the CLI "
             "`nodusctl`. Secrets never pass through the model.", "",
             f"Install: `npm install -g @jungherz-de/nodusctl`. Source: {REPO}. The docs are below as Markdown; "
             f"each is also a web page without the `.md` (German: {BASE}/de/docs/).", ""]
    for key, slugs in GROUPS:
        lines += [f"## {T['en']['groups'][key]}", ""]
        for slug in slugs:
            d = docs["en"][slug]
            summary = re.sub(r"\s+", " ", d.lead_text).strip()
            lines.append(f"- [{d.title}]({BASE}/docs/{slug}.md): {summary}")
        lines.append("")
    lines += ["## Optional", "",
              f"- [The skill nodus]({REPO}/blob/main/skills/nodus/SKILL.md): what your agent reads before it works "
              "with Nodus",
              f"- [Changelog]({REPO}/blob/main/CHANGELOG.md)", f"- [Specification]({REPO}/blob/main/SPEC.md)", ""]
    (out / "llms.txt").write_text("\n".join(lines), encoding="utf-8")


def build_sitemap(out: Path, entries: list[dict]) -> None:
    rows = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for e in entries:
        rows.append(f"<url><loc>{BASE}{e['path']}</loc>" + (f"<lastmod>{e['lastmod']}</lastmod>" if e["lastmod"] else ""))
        if e["alt"]:
            en, de = (e["path"], e["alt"]) if e["lang"] == "en" else (e["alt"], e["path"])
            rows += [f'<xhtml:link rel="alternate" hreflang="en" href="{BASE}{en}"/>',
                     f'<xhtml:link rel="alternate" hreflang="de" href="{BASE}{de}"/>']
        rows.append("</url>")
    rows.append("</urlset>\n")
    (out / "sitemap.xml").write_text("\n".join(rows), encoding="utf-8")


def check_links(out: Path) -> list[str]:
    """Every link and source inside the site must lead to a file, and every #anchor to an id on its page."""
    problems, ids_of = [], {}
    pages = sorted(out.rglob("*.html"))
    for p in pages:
        ids_of[p] = set(re.findall(r'\sid="([^"]+)"', p.read_text(encoding="utf-8")))
    for p in pages:
        text = p.read_text(encoding="utf-8")
        for ref in re.findall(r'\s(?:href|src)="([^"]+)"', text):
            ref = html.unescape(ref)
            if re.match(r"^[a-z][a-z0-9+.-]*:", ref) or ref.startswith("//"):
                continue
            path, _, frag = ref.partition("#")
            path = path.split("?")[0]
            if not path:
                target = p
            elif path.startswith("/"):
                target = out_file(out, path) if path.endswith("/") else out / path.lstrip("/")
            else:
                target = (p.parent / path).resolve()
                if path.endswith("/"):
                    target = target / "index.html"
            if not target.exists():
                problems.append(f"{p.relative_to(out)}: {ref} leads nowhere")
            elif frag and target.suffix == ".html" and frag not in ids_of.get(target, set()):
                problems.append(f"{p.relative_to(out)}: {ref} – no id {frag!r} there")
    return problems


def build(out: Path) -> list[str]:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    copy_assets(out)
    sitemap: list[dict] = []
    build_pages(out, sitemap)
    docs = build_docs(out, sitemap)
    build_404(out)
    build_llms(out, docs)
    build_sitemap(out, sitemap)
    return check_links(out)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Build nodusctl.dev into a folder")
    ap.add_argument("--out", default=str(ROOT / "_site"), help="target folder, emptied first (default: _site)")
    out = Path(ap.parse_args(argv).out).resolve()
    if out in (ROOT, SITE, DOCS, BRAND) or ROOT.is_relative_to(out):
        print(f"refusing to build into {out}", file=sys.stderr)
        return 2
    problems = build(out)
    for p in problems:
        print(p, file=sys.stderr)
    print(f"{'built' if not problems else 'built with broken links'}: {out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
