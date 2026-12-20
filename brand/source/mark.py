"""Nodus mark (Variante A, Abstand 8, chosen 19.12.2026): two chain links (rounded squares at 45°) interlocked = two hosts;
a solid container sits in their shared space = a container moving between hosts.

The container has the links' corner ratio (R/S) and keeps the same gap to the links all round.
Geometry in source units; geometry() fits it into a box WIDTH wide and returns SVG path data.
"""
import math

S = 34.0        # link side
R = 9.0         # link corner radius
DC = 8.0        # half distance between link centres ("Abstand 8")
SW = 7.0        # stroke width in output px at WIDTH = 96
GAPF = 0.4      # container gap, as a share of the stroke width
CUT = 1.15      # half gap at an under-pass, as a share of the stroke width
WIDTH = 96.0


def rrect(w, h, r, n=24):
    pts = []
    for cx, cy, a0 in ((w/2-r, h/2-r, 0), (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180), (w/2-r, -h/2+r, 270)):
        for j in range(n + 1):
            a = math.radians(a0 + 90 * j / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    out = []
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        d = math.hypot(q[0] - p[0], q[1] - p[1]); k = max(1, int(d / 0.5))
        for j in range(k):
            out.append((p[0] + (q[0] - p[0]) * j / k, p[1] + (q[1] - p[1]) * j / k))
    return out


def rot45(x, y):
    a = math.radians(45)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def links():
    cs = [(-DC, 0.0), (DC, 0.0)]
    res = []
    for i, (cx, cy) in enumerate(cs):
        j = 1 - i
        P = []
        for x, y in rrect(S, S, R):
            x2, y2 = rot45(x, y)
            X, Y = x2 + cx, y2 + cy
            vx, vy = cs[j][0] - cx, cs[j][1] - cy
            P.append((X, Y, 1 if vx * (Y - cy) - vy * (X - cx) > 0 else -1))
        res.append(P)
    return res


def _inter(p1, p2, p3, p4):
    d = (p1[0]-p2[0])*(p3[1]-p4[1]) - (p1[1]-p2[1])*(p3[0]-p4[0])
    if abs(d) < 1e-12:
        return None
    t = ((p1[0]-p3[0])*(p3[1]-p4[1]) - (p1[1]-p3[1])*(p3[0]-p4[0])) / d
    u = -((p1[0]-p2[0])*(p1[1]-p3[1]) - (p1[1]-p2[1])*(p1[0]-p3[0])) / d
    return (t, u) if 0 <= t <= 1 and 0 <= u <= 1 else None


def _rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy) or 1e-9
    idx, dmax = 0, 0.0
    for i in range(1, len(pts) - 1):
        d = abs(dy * pts[i][0] - dx * pts[i][1] + x2 * y1 - y2 * x1) / L
        if d > dmax:
            idx, dmax = i, d
    if dmax > eps:
        return _rdp(pts[:idx + 1], eps)[:-1] + _rdp(pts[idx:], eps)
    return [pts[0], pts[-1]]


def geometry(width=WIDTH, heavy=1.0):
    """Tight box `width` wide (incl. stroke). heavy > 1 thickens the links (favicon), gaps follow."""
    L = links()
    xs = [p[0] for c in L for p in c]; ys = [p[1] for c in L for p in c]
    # proportions as approved: 7 px stroke when the links span 85 px
    ref = 85.0 / (max(xs) - min(xs))
    sw_src = SW / ref * heavy
    cut_src = SW * CUT / ref * heavy
    need = (SW / 2 * heavy + GAPF * SW * heavy) / ref
    sc = width / (max(xs) - min(xs) + sw_src)
    height = (max(ys) - min(ys) + sw_src) * sc
    cx = (max(xs) + min(xs)) / 2; cy = (max(ys) + min(ys)) / 2
    tf = lambda x, y: ((x - cx) * sc + width / 2, (y - cy) * sc + height / 2)
    cuts = {0: [], 1: []}
    n0, n1 = len(L[0]), len(L[1])
    for i in range(n0):
        a1, b1 = L[0][i], L[0][(i + 1) % n0]
        for k in range(n1):
            a2, b2 = L[1][k], L[1][(k + 1) % n1]
            r = _inter(a1, b1, a2, b2)
            if not r:
                continue
            t, u = r
            z1 = a1[2] + (b1[2] - a1[2]) * t; z2 = a2[2] + (b2[2] - a2[2]) * u
            if z1 < z2:
                cuts[0].append((a1[0] + (b1[0] - a1[0]) * t, a1[1] + (b1[1] - a1[1]) * t))
            else:
                cuts[1].append((a2[0] + (b2[0] - a2[0]) * u, a2[1] + (b2[1] - a2[1]) * u))
    paths = []
    for ci, pts in enumerate(L):
        m = len(pts)
        keep = [all(math.hypot(p[0] - q[0], p[1] - q[1]) >= cut_src for q in cuts[ci]) for p in pts]
        start = next(i for i in range(m) if not keep[i] and keep[(i + 1) % m])
        runs, cur = [], []
        for j in range(1, m + 1):
            i = (start + j) % m
            if keep[i]:
                cur.append(tf(pts[i][0], pts[i][1]))
            elif cur:
                runs.append(cur); cur = []
        if cur:
            runs.append(cur)
        for run in runs:
            run = _rdp(run, 0.01)
            paths.append("M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in run))
    ratio = R / S
    allp = [(x, y) for c in L for x, y, _ in c]
    lo, hi = 1.0, 40.0
    for _ in range(40):
        s = (lo + hi) / 2
        ok = all(min((x - a) ** 2 + (y - b) ** 2 for a, b in allp) >= need * need
                 for x, y in (rot45(px, py) for px, py in rrect(s, s, ratio * s, n=10)))
        lo, hi = (s, hi) if ok else (lo, s)
    s = lo * sc
    X, Y = tf(0.0, 0.0)
    box = {"x": X - s / 2, "y": Y - s / 2, "w": s, "rx": ratio * s, "cx": X, "cy": Y}
    return {"width": width, "height": height, "stroke": sw_src * sc, "paths": paths, "box": box}


def group(g, link_col, box_col, tx=0.0, ty=0.0, scale=1.0):
    b = g["box"]
    paths = "".join(f'<path d="{d}"/>' for d in g["paths"])
    return (f'<g transform="translate({tx:.2f} {ty:.2f}) scale({scale:.4f})">'
            f'<g fill="none" stroke="{link_col}" stroke-width="{g["stroke"]}" stroke-linecap="round" stroke-linejoin="round">{paths}</g>'
            f'<rect x="{b["x"]:.2f}" y="{b["y"]:.2f}" width="{b["w"]:.2f}" height="{b["w"]:.2f}" rx="{b["rx"]:.2f}" '
            f'fill="{box_col}" transform="rotate(45 {b["cx"]:.2f} {b["cy"]:.2f})"/></g>')
