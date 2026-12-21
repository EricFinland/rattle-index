"""Construct the Rattle Index mark (a rattlesnake rattle: a bell cap over five interlocking
segments) as exact SVG paths.

Geometry, in drawing units with x = 0 on the axis (the viewBox is fitted afterwards):

  * every segment is a stadium (full round ends) with a tab hanging from its middle;
  * segment i + 1 sits one seam G below segment i, and the tab of segment i bites into it,
    so each segment is cut by the one above grown by G: all seams are exactly G wide;
  * concave corners are filleted (closing) and the notch lips rounded (opening).

Arcs are written back as true SVG arc commands.

Needs shapely (dev only):  python art/build_mark.py
"""

import math
import pathlib
import sys

from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box

OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent

QS = 96          # buffer resolution (segments per quarter circle)
G = 18.0         # seam
FILLET = 9.0     # concave corners
LIP = 11.0       # convex notch corners

# segments: stadium width W, height H; tab width T and depth below the stadium D
SEGMENTS = [
    dict(W=200, H=64, T=84, D=28),
    dict(W=248, H=68, T=96, D=31),
    dict(W=296, H=72, T=108, D=34),
    dict(W=344, H=76, T=120, D=37),
    dict(W=392, H=80, T=None, D=0),
]
Y0 = 113.0       # top of the first segment

ORANGE, DARK = "a", "b"


def rbox(x0, y0, x1, y1, r):
    return box(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, quad_segs=QS)


def stadium(w, y, h):
    r = h / 2
    return LineString([(-w / 2 + r, y + r), (w / 2 - r, y + r)]).buffer(r, quad_segs=QS)


def close(g, r):
    return g.buffer(r, quad_segs=QS).buffer(-r, quad_segs=QS)


def open_(g, r):
    return g.buffer(-r, quad_segs=QS).buffer(r, quad_segs=QS)


# ---- bell cap ---------------------------------------------------------------
BELL_R = 32.5
bell = (Point(0, 35 + BELL_R).buffer(BELL_R, quad_segs=QS)
        .union(box(-BELL_R, 35 + BELL_R, BELL_R, 104))
        .union(rbox(-42.5, 96, 42.5, 120, 12)))
bell = close(bell, 10)

# ---- segments ---------------------------------------------------------------
pieces = [("cap", ORANGE, bell)]
above = bell
y = Y0
for i, s in enumerate(SEGMENTS):
    shape = stadium(s["W"], y, s["H"])
    if s["T"]:
        shape = shape.union(rbox(-s["T"] / 2, y + s["H"] / 2, s["T"] / 2, y + s["H"] + s["D"], 13))
        shape = close(shape, FILLET)
    shape = shape.difference(above.buffer(G, quad_segs=QS))
    shape = open_(shape, LIP)
    pieces.append((f"s{i + 1}", DARK if i % 2 == 0 else ORANGE, shape))
    above = shape
    y += s["H"] + G

# ---- fit into a square viewBox ---------------------------------------------
minx = min(g.bounds[0] for _, _, g in pieces)
miny = min(g.bounds[1] for _, _, g in pieces)
maxx = max(g.bounds[2] for _, _, g in pieces)
maxy = max(g.bounds[3] for _, _, g in pieces)
SIZE, PAD = 100.0, 3.0
k = (SIZE - 2 * PAD) / max(maxx - minx, maxy - miny)
dx = SIZE / 2 - k * (minx + maxx) / 2
dy = SIZE / 2 - k * (miny + maxy) / 2
pieces = [(pid, tone, affinity.affine_transform(g, [k, 0, 0, k, dx, dy])) for pid, tone, g in pieces]


# ---- path output with true arcs --------------------------------------------
def fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def circle3(a, b, c):
    ax, ay = a
    bx, by = b
    cx, cy = c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    return ux, uy, math.dist((ux, uy), a)


TOL = 0.004


def fits(pts, i, j):
    c = circle3(pts[i], pts[(i + j) // 2], pts[j])
    if not c or c[2] > 200:
        return None
    ux, uy, r = c
    for p in pts[i:j + 1]:
        if abs(math.dist((ux, uy), p) - r) > TOL:
            return None
    # every step must be short compared to the radius, or it is a polygon corner, not an arc
    for p, q in zip(pts[i:j], pts[i + 1:j + 1]):
        if math.dist(p, q) > r * 0.2:
            return None
    return c


def ring_path(coords):
    pts = list(coords)[:-1]
    n = len(pts)
    # start at the beginning of the longest edge, which is never inside an arc
    start = max(range(n), key=lambda i: math.dist(pts[i], pts[(i + 1) % n]))
    pts = pts[start:] + pts[:start] + [pts[start]]
    out = [f"M{fmt(pts[0][0])} {fmt(pts[0][1])}"]
    i, last = 0, len(pts) - 1
    while i < last:
        j, best = i + 2, None
        while j <= last:
            c = fits(pts, i, j)
            if not c:
                break
            best = (j, c)
            j += 1
        if best and best[0] - i >= 3:
            j, (ux, uy, r) = best
            total = 0.0
            for p, q in zip(pts[i:j], pts[i + 1:j + 1]):
                a = (p[0] - ux, p[1] - uy)
                b = (q[0] - ux, q[1] - uy)
                total += math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])
            q = pts[j]
            out.append(f"A{fmt(r)} {fmt(r)} 0 {1 if abs(total) > math.pi else 0} {1 if total > 0 else 0} "
                       f"{fmt(q[0])} {fmt(q[1])}")
            i = j
        else:
            q = pts[i + 1]
            out.append(f"L{fmt(q[0])} {fmt(q[1])}")
            i += 1
    return compact(out)


def compact(cmds):
    """Drop zero-length steps, merge collinear lines, use H / V where possible, close with Z."""
    pts = []  # (cmd, x, y)
    for c in cmds:
        if c[0] == "M":
            x, y = map(float, c[1:].split())
        elif c[0] == "L":
            x, y = map(float, c[1:].split())
        else:
            parts = c[1:].split()
            x, y = float(parts[-2]), float(parts[-1])
        if pts and c[0] == "L" and abs(x - pts[-1][1]) < 0.006 and abs(y - pts[-1][2]) < 0.006:
            continue
        if (c[0] == "L" and len(pts) >= 2 and pts[-1][0][0] == "L"):
            (_, x0, y0), (_, x1, y1) = pts[-2], pts[-1]
            cross = (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)
            if abs(cross) < 0.01 * max(math.dist((x0, y0), (x, y)), 1e-9):
                pts[-1] = (c, x, y)
                continue
        pts.append((c, x, y))
    # the final step returns to the start: Z does that
    if pts[-1][0][0] == "L" and abs(pts[-1][1] - pts[0][1]) < 0.006 and abs(pts[-1][2] - pts[0][2]) < 0.006:
        pts.pop()
    res = []
    px = py = None
    for c, x, y in pts:
        if c[0] == "L":
            if abs(x - px) < 0.005:
                c = f"V{fmt(y)}"
            elif abs(y - py) < 0.005:
                c = f"H{fmt(x)}"
        res.append(c)
        px, py = x, y
    return "".join(res) + "Z"


def geom_path(g):
    polys = [g] if g.geom_type == "Polygon" else list(g.geoms)
    polys = [p for p in polys if p.area > 0.5]
    assert len(polys) == 1, (g.geom_type, [p.area for p in polys])
    p = polys[0]
    assert not p.interiors
    p = Polygon(p.exterior.coords[::-1]) if not p.exterior.is_ccw else p
    return ring_path(p.exterior.coords)


paths = [(pid, tone, geom_path(g)) for pid, tone, g in pieces]
VB = f"0 0 {fmt(SIZE)} {fmt(SIZE)}"

VARIANTS = {
    "rattle-mark.svg": ("#D14D2B", "#1E2124"),
    "rattle-mark-inverse.svg": ("#D14D2B", "#ECE8E1"),
    "rattle-mark-mono.svg": ("currentColor", "currentColor"),
}


def svg(a, b):
    body = "".join(f'<path fill="{a if tone == ORANGE else b}" d="{d_}"/>' for _, tone, d_ in paths)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VB}" role="img" aria-label="Rattle Index">'
            f"<title>Rattle Index</title>{body}</svg>\n")


OUT.mkdir(parents=True, exist_ok=True)
for name, (a, b) in VARIANTS.items():
    (OUT / name).write_text(svg(a, b), encoding="utf-8")
# favicon: dark segments turn light where the browser chrome is dark
fav = "".join(f'<path class="{tone}" d="{d_}"/>' for _, tone, d_ in paths)
FAVICON = OUT.parent / "web" / "favicon.svg"
if FAVICON.parent.is_dir():
    FAVICON.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VB}"><style>.a{{fill:#D14D2B}}.b{{fill:#1E2124}}'
        f"@media (prefers-color-scheme:dark){{.b{{fill:#ECE8E1}}}}</style>{fav}</svg>\n", encoding="utf-8")
print("viewBox", VB, "scale", round(k, 4))
for pid, _, d_ in paths:
    print(pid, len(d_), d_.count("A"), "arcs")
