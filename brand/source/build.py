"""Builds the Nodus brand folder (mark: source/mark.py) (run: python3 brand/source/build.py; needs fonttools+brotli, rsvg-convert, ImageMagick): logo SVGs (text as outlines), favicons, OG image, wave pattern, tokens."""
import json
import math
import os
import subprocess

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)          # brand/
FONTDIR = os.path.join(OUT, "fonts")

C = {
    "tiefsee": "#0B2545",
    "petrol": "#13798C",
    "petrol_dark": "#0E5F6E",
    "gischt": "#2EC4B6",
    "nebel": "#E8F4F6",
    "boje": "#FF7A3D",
    "schiefer": "#5C6B7A",
    "white": "#FFFFFF",
}

for d in ["logo", "favicon", "social", "pattern"]:
    os.makedirs(os.path.join(OUT, d), exist_ok=True)


def run(*a):
    subprocess.run(a, check=True)


import sys
sys.path.insert(0, HERE)
import mark as nodus_mark  # noqa: E402

M = nodus_mark.geometry(96)              # logo mark: two linked hosts + container
F = nodus_mark.geometry(96, heavy=1.25)  # favicon: heavier links for 16-32 px


def mark_group(m, link, box, tx=0, ty=0, s=1.0):
    return nodus_mark.group(m, link, box, tx, ty, s)


def svg(w, h, body, title, bg=None):
    rect = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{title}"><title>{title}</title>{rect}{body}</svg>\n')


def write(rel, text):
    with open(os.path.join(OUT, rel), "w") as f:
        f.write(text)


# ---------- text to outlines ----------
def text_path(font_file, text, size, tracking_em=0.0):
    font = TTFont(font_file)
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    upm = font["head"].unitsPerEm
    sc = size / upm
    x = 0.0
    d = []
    for ch in text:
        gname = cmap[ord(ch)]
        pen = SVGPathPen(gs)
        # flip y: font units are y-up
        tpen = TransformPen(pen, (sc, 0, 0, -sc, x, 0))
        gs[gname].draw(tpen)
        d.append(pen.getCommands())
        x += gs[gname].width * sc + tracking_em * size
    x -= tracking_em * size
    os2 = font["OS/2"]
    metrics = {
        "width": x,
        "xh": os2.sxHeight * sc,
        "cap": os2.sCapHeight * sc,
    }
    # real ink bounds of the text
    bp = BoundsPen(gs)
    xx = 0.0
    lo, hi = 0.0, 0.0
    for ch in text:
        gname = cmap[ord(ch)]
        b = BoundsPen(gs)
        gs[gname].draw(b)
        if b.bounds:
            lo = min(lo, b.bounds[1] * sc)
            hi = max(hi, b.bounds[3] * sc)
        xx += gs[gname].width * sc
    metrics["asc_ink"] = hi
    metrics["desc_ink"] = lo
    return " ".join(d), metrics


WORD_SIZE = 100
word_d, wm = text_path(f"{FONTDIR}/manrope-latin-700.woff2", "nodus", WORD_SIZE, -0.025)
cli_d, cm = text_path(f"{FONTDIR}/jetbrains-mono-latin-600.woff2", "nodusctl", 44, 0)

# ---------- wordmark alone ----------
pad = 4
wh = wm["asc_ink"] - wm["desc_ink"] + 2 * pad
ww = wm["width"] + 2 * pad
for nm, col in [("nodus-wordmark", C["tiefsee"]), ("nodus-wordmark-white", C["white"])]:
    body = f'<path fill="{col}" transform="translate({pad} {pad + wm["asc_ink"]:.2f})" d="{word_d}"/>'
    write(f"logo/{nm}.svg", svg(round(ww, 1), round(wh, 1), body, "Nodus"))

# ---------- marks ----------
MW, MH = M["width"], M["height"]
VARIANTS = {
    "nodus-mark": (C["tiefsee"], C["boje"]),
    "nodus-mark-accent": (C["petrol"], C["boje"]),
    "nodus-mark-dark": (C["gischt"], C["boje"]),
    "nodus-mark-mono": (C["tiefsee"], C["tiefsee"]),
    "nodus-mark-white": (C["white"], C["white"]),
}
for nm, (link, box) in VARIANTS.items():
    write(f"logo/{nm}.svg", svg(round(MW, 2), round(MH, 2), mark_group(M, link, box), "Nodus"))

# ---------- horizontal lockup ----------
# mark height = 1.85 x x-height of the wordmark, centred on the x-height band
xh = wm["xh"]
mh = 1.85 * xh
s = mh / MH
mw = MW * s
gap = 0.26 * WORD_SIZE
base = mh / 2 + xh / 2       # baseline so that the x-height band is centred on the mark
asc_top = base - wm["asc_ink"]
desc_bot = base - wm["desc_ink"]
y0 = min(0, asc_top)
H = max(mh, desc_bot) - y0
W = mw + gap + wm["width"]
LOCK = {
    "nodus-logo": (C["tiefsee"], C["boje"], C["tiefsee"]),
    "nodus-logo-accent": (C["petrol"], C["boje"], C["tiefsee"]),
    "nodus-logo-dark": (C["gischt"], C["boje"], C["white"]),
    "nodus-logo-mono": (C["tiefsee"], C["tiefsee"], C["tiefsee"]),
    "nodus-logo-white": (C["white"], C["white"], C["white"]),
}
for nm, (link, box, ink) in LOCK.items():
    body = mark_group(M, link, box, 0, -y0, s)
    body += f'<path fill="{ink}" transform="translate({mw + gap:.2f} {base - y0:.2f})" d="{word_d}"/>'
    write(f"logo/{nm}.svg", svg(round(W, 1), round(H, 1), body, "Nodus"))

# ---------- stacked lockup ----------
smw = 0.82 * wm["width"]
ss = smw / MW
smh = MH * ss
sgap = 0.24 * WORD_SIZE
SW = max(smw, wm["width"])
sbase = smh + sgap + wm["asc_ink"]
SH = sbase - wm["desc_ink"]
for nm, (link, box, ink) in [("nodus-logo-stacked", LOCK["nodus-logo"]),
                             ("nodus-logo-stacked-dark", LOCK["nodus-logo-dark"])]:
    body = mark_group(M, link, box, (SW - smw) / 2, 0, ss)
    body += f'<path fill="{ink}" transform="translate({(SW - wm["width"]) / 2:.2f} {sbase:.2f})" d="{word_d}"/>'
    write(f"logo/{nm}.svg", svg(round(SW, 1), round(SH, 1), body, "Nodus"))

# ---------- CLI lockup: mark + nodusctl in mono ----------
cmh = 2.1 * cm["xh"]
cs = cmh / MH
cmw = MW * cs
cgap = 16
cbase = cmh / 2 + cm["xh"] / 2
cy0 = min(0, cbase - cm["asc_ink"])
CH = max(cmh, cbase - cm["desc_ink"]) - cy0
CW = cmw + cgap + cm["width"]
for nm, (link, box, ink) in [("nodusctl-logo", LOCK["nodus-logo"]),
                             ("nodusctl-logo-dark", LOCK["nodus-logo-dark"])]:
    body = mark_group(M, link, box, 0, -cy0, cs)
    body += f'<path fill="{ink}" transform="translate({cmw + cgap:.2f} {cbase - cy0:.2f})" d="{cli_d}"/>'
    write(f"logo/{nm}.svg", svg(round(CW, 1), round(CH, 1), body, "nodusctl"))

# ---------- favicon / app icon ----------
def icon(m, inner, rx):
    sc_ = inner / m["width"]
    tx = (96 - inner) / 2
    ty = (96 - m["height"] * sc_) / 2
    bg = f'<rect width="96" height="96" rx="{rx}" fill="{C["tiefsee"]}"/>' if rx else f'<rect width="96" height="96" fill="{C["tiefsee"]}"/>'
    return bg + mark_group(m, C["gischt"], C["boje"], tx, ty, sc_)


write("favicon/favicon.svg", svg(96, 96, icon(F, 80, 22), "Nodus"))
write("favicon/app-icon.svg", svg(96, 96, icon(M, 70, 0), "Nodus"))
for px in (16, 32, 48):
    run("rsvg-convert", "-w", str(px), "-h", str(px), f"{OUT}/favicon/favicon.svg", "-o", f"{OUT}/favicon/favicon-{px}.png")
run("rsvg-convert", "-w", "180", "-h", "180", f"{OUT}/favicon/app-icon.svg", "-o", f"{OUT}/favicon/apple-touch-icon.png")
run("rsvg-convert", "-w", "512", "-h", "512", f"{OUT}/favicon/app-icon.svg", "-o", f"{OUT}/favicon/icon-512.png")
run("rsvg-convert", "-w", "192", "-h", "192", f"{OUT}/favicon/app-icon.svg", "-o", f"{OUT}/favicon/icon-192.png")
run("convert", f"{OUT}/favicon/favicon-16.png", f"{OUT}/favicon/favicon-32.png", f"{OUT}/favicon/favicon-48.png",
    f"{OUT}/favicon/favicon.ico")


# ---------- wave pattern ----------
def wave(w, y, amp, length, phase=0.0, n=None):
    n = n or int(w / 4)
    pts = []
    for i in range(n + 1):
        x = w * i / n
        pts.append((x, y + amp * math.sin(2 * math.pi * x / length + phase)))
    return "M" + " L".join(f"{x:.1f} {yy:.1f}" for x, yy in pts)


DW, DH = 1440, 96
div_top = wave(DW, 40, 14, 480, 0.0)
div = (f'<path d="{div_top} L{DW} {DH} L0 {DH} Z" fill="{C["tiefsee"]}"/>'
       f'<path d="{wave(DW, 34, 12, 360, 1.2)}" fill="none" stroke="{C["gischt"]}" stroke-width="2" stroke-linecap="round" opacity=".9"/>')
write("pattern/wave-divider.svg", svg(DW, DH, div, "Welle", None).replace(
    'width="1440" height="96"', 'width="1440" height="96" preserveAspectRatio="none"'))

# ---------- OG images: the claim of the landing page, one image per language ----------
OW, OH = 1200, 630
lines = ""
for k, (yy, amp, ln, ph, col, op, sw) in enumerate([
    (490, 18, 520, 0.0, C["petrol"], .55, 2),
    (518, 16, 430, 1.1, C["petrol"], .45, 2),
    (548, 20, 610, 2.3, C["gischt"], .85, 2.5),
    (580, 14, 380, 0.6, C["petrol_dark"], .9, 2),
    (607, 18, 540, 1.9, C["petrol"], .35, 2),
]):
    lines += f'<path d="{wave(OW, yy, amp, ln, ph)}" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" opacity="{op}"/>'
ls = 0.8
og_logo = (f'<g transform="translate(96 64) scale({ls})">' + mark_group(M, C["gischt"], C["boje"], 0, -y0, s)
           + f'<path fill="{C["white"]}" transform="translate({mw + gap:.2f} {base - y0:.2f})" d="{word_d}"/></g>')
OG = {  # file: (claim in two lines, as in the hero; the line below it)
    "og-image": (["The server panel", "without the panel."],
                 "Let your AI run the servers. Secrets never touch the model."),
    "og-image.de": (["Das Server-Panel", "ohne Panel."],
                    "Lass deine KI die Server betreiben. Geheimnisse berühren nie das Modell."),
}
og_cli, _ = text_path(f"{FONTDIR}/jetbrains-mono-latin-400.woff2", "$ npm install -g @jungherz-de/nodusctl", 24, 0)
for name, (claim, lead) in OG.items():
    og = lines + og_logo
    for i, line in enumerate(claim):
        d, _ = text_path(f"{FONTDIR}/manrope-latin-700.woff2", line, 68, -0.015)
        og += f'<path fill="{C["white"]}" transform="translate(96 {254 + i * 80})" d="{d}"/>'
    d, _ = text_path(f"{FONTDIR}/manrope-latin-500.woff2", lead, 28, 0)
    og += f'<path fill="{C["nebel"]}" opacity=".85" transform="translate(96 392)" d="{d}"/>'
    og += f'<path fill="{C["gischt"]}" transform="translate(96 438)" d="{og_cli}"/>'
    write(f"social/{name}.svg", svg(OW, OH, og, "Nodus – " + " ".join(claim), C["tiefsee"]))
    run("rsvg-convert", f"{OUT}/social/{name}.svg", "-o", f"{OUT}/social/{name}.png")

# ---------- PNG exports of the main logos ----------
for nm, w in [("nodus-logo", 1200), ("nodus-logo-dark", 1200), ("nodus-mark", 512), ("nodus-mark-dark", 512)]:
    run("rsvg-convert", "-w", str(w), f"{OUT}/logo/{nm}.svg", "-o", f"{OUT}/logo/{nm}.png")

print("lockup", round(W, 1), round(H, 1), "xh", round(xh, 1), "mark", round(mh, 1))
