"""Construct the Rattle Index mark (an R built from interlocking blocks) as exact SVG paths.

Geometry lives on a 100-unit grid: the stem is 30 wide and four 25-unit blocks tall,
the bowl is a ring of thickness 25 around C = (48, 37.5), the leg is a slanted band.
Every piece is cut from the silhouette by a partition whose joints carry trapezoid
teeth, then shrunk by half the gap so that all seams are the same width.
Arcs are written back as true SVG arc commands.

Needs shapely (dev only):  python art/build_mark.py
"""

import math
import pathlib
import sys

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent

G = 2.4  # seam width
CX, CY = 48.0, 37.5
R_OUT, R_IN = 37.5, 12.5
STEM_W = 30.0
XS = STEM_W + G / 2  # stem / bowl seam centre line
K = 0.66  # leg slope dx/dy
LEG_L, LEG_R = 60.0, 93.0  # leg edges at the baseline (y = 100)
QS = 512  # circle resolution (segments per quarter)

TOOTH = dict(base=13.0, tip=9.5, depth=4.6)


def disk(r):
    return Point(CX, CY).buffer(r, quad_segs=QS)


def shrink(p):
    return p.buffer(-G / 2, join_style="mitre", mitre_limit=10)


def tooth(p0, u, v, at, s=1, base=None, tip=None, depth=None):
    """Points of a trapezoid tooth on a straight joint p0 + t*u, protruding along s*v."""
    base = base or TOOTH["base"]
    tip = tip or TOOTH["tip"]
    depth = depth or TOOTH["depth"]
    P = lambda t, n=0.0: (p0[0] + u[0] * t + v[0] * n * s, p0[1] + u[1] * t + v[1] * n * s)
    return [P(at - base / 2), P(at - tip / 2, depth), P(at + tip / 2, depth), P(at + base / 2)]


# ---- silhouette -------------------------------------------------------------
stem = box(0, 0, STEM_W, 100)
bowl = (box(STEM_W, 0, CX, 75).union(disk(R_OUT))).difference(box(STEM_W - 1, 25, CX, 50).union(disk(R_IN)))
bowl = bowl.intersection(box(STEM_W, -1, 200, 200))
leg_band = Polygon([(LEG_L - K * 60, 40), (LEG_R - K * 60, 40), (LEG_R, 100), (LEG_L, 100)])
bowl_grown = box(-10, -10, CX, 75 + G).union(disk(R_OUT + G))
leg = leg_band.difference(bowl_grown)

# ---- partition --------------------------------------------------------------
# stem / bowl seam with a tooth from the top stem block into the top bar
seam = [(XS, -50)] + tooth((XS, 0), (0, 1), (1, 0), 12.5) + [(XS, 200)]
stem_half = Polygon([(-50, -50)] + seam + [(-50, 200)])
col_half = Polygon(seam + [(250, 200), (250, -50)])

# stem rows: joints at y = 25, 50, 75 with teeth pointing down
def hjoint(y):
    return [(-50, y)] + tooth((0, y), (1, 0), (0, 1), STEM_W / 2) + [(XS + 30, y)]

rows = [[(-50, -50), (XS + 30, -50)]] + [hjoint(y) for y in (25, 50, 75)] + [[(-50, 200), (XS + 30, 200)]]
stem_cells = []
for a, b in zip(rows, rows[1:]):
    stem_cells.append(Polygon(a + list(reversed(b))).intersection(stem_half))


def ray(theta_deg, s=0):
    t = math.radians(theta_deg)
    u = (math.cos(t), math.sin(t))
    v = (-math.sin(t), math.cos(t))
    pts = [(CX, CY)]
    if s:
        pts += tooth((CX, CY), u, v, (R_OUT + R_IN) / 2, s, base=11.5, tip=8.5, depth=4.3)
    pts.append((CX + u[0] * 300, CY + u[1] * 300))
    return pts


def wedge(a, b, ra, rb):
    """Region between ray a and ray b (a < b, degrees, clockwise on screen)."""
    far = [(CX + 300 * math.cos(math.radians(t)), CY + 300 * math.sin(math.radians(t)))
           for t in [a + (b - a) * i / 16 for i in range(17)]]
    return Polygon(ra + far[1:-1] + list(reversed(rb)))


T1, T3 = -62.0, 58.0
r180a, r1, r0, r3, r180b = ray(-180), ray(T1, +1), ray(0, +1), ray(T3, -1), ray(180)
D1 = wedge(-180, T1, r180a, r1).intersection(col_half)
O2 = wedge(T1, 0, r1, r0).intersection(col_half)
O3 = wedge(0, T3, r0, r3).intersection(col_half)
D3 = wedge(T3, 180, r3, r180b).intersection(col_half)

# leg: cut perpendicular to the leg with a tooth from the upper block into the lower
d = (K / math.hypot(K, 1), 1 / math.hypot(K, 1))
n = (-d[1], d[0])
my = 88.5
mx = (LEG_L + LEG_R) / 2 - K * (100 - my)
p0 = (mx - n[0] * 40, my - n[1] * 40)
cut = [p0] + tooth(p0, n, d, 40, 1) + [(mx + n[0] * 40, my + n[1] * 40)]
back = [(cut[-1][0] - d[0] * 80, cut[-1][1] - d[1] * 80), (cut[0][0] - d[0] * 80, cut[0][1] - d[1] * 80)]
fwd = [(cut[-1][0] + d[0] * 80, cut[-1][1] + d[1] * 80), (cut[0][0] + d[0] * 80, cut[0][1] + d[1] * 80)]
D4c = Polygon(cut + back)
O5c = Polygon(cut + fwd)

ORANGE, DARK = "a", "b"
pieces = [
    ("s1", ORANGE, shrink(stem_cells[0]).intersection(stem)),
    ("s2", DARK, shrink(stem_cells[1]).intersection(stem)),
    ("s3", ORANGE, shrink(stem_cells[2]).intersection(stem)),
    ("s4", DARK, shrink(stem_cells[3]).intersection(stem)),
    ("b1", DARK, shrink(D1).intersection(bowl)),
    ("b2", ORANGE, shrink(O2).intersection(bowl)),
    ("b3", ORANGE, shrink(O3).intersection(bowl)),
    ("b4", DARK, shrink(D3).intersection(bowl)),
    ("l1", DARK, shrink(D4c).intersection(leg)),
    ("l2", ORANGE, shrink(O5c).intersection(leg)),
]

# ---- path output with true arcs --------------------------------------------
CIRCLES = [R_OUT, R_IN, R_OUT + G]


def on_circle(p):
    dd = math.hypot(p[0] - CX, p[1] - CY)
    for r in CIRCLES:
        if abs(dd - r) < 2e-3:
            return r
    return None


def fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def ring_path(coords):
    pts = list(coords)[:-1]
    # start at a vertex that is not inside an arc run
    n_ = len(pts)
    def is_arc_seg(i):
        a, b = pts[i % n_], pts[(i + 1) % n_]
        ra, rb = on_circle(a), on_circle(b)
        return ra is not None and ra == rb and math.dist(a, b) < 1.0
    start = next(i for i in range(n_) if not is_arc_seg(i - 1))
    pts = pts[start:] + pts[:start]
    out = [f"M{fmt(pts[0][0])} {fmt(pts[0][1])}"]
    i = 0
    while i < n_:
        j = i
        if is_arc_seg(i):
            r = on_circle(pts[i])
            total = 0.0
            while j < n_ and is_arc_seg(j) and on_circle(pts[j]) == r:
                a = (pts[j][0] - CX, pts[j][1] - CY)
                b = (pts[(j + 1) % n_][0] - CX, pts[(j + 1) % n_][1] - CY)
                total += math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])
                j += 1
            q = pts[j % n_]
            large = 1 if abs(total) > math.pi else 0
            sweep = 1 if total > 0 else 0
            out.append(f"A{fmt(r)} {fmt(r)} 0 {large} {sweep} {fmt(q[0])} {fmt(q[1])}")
            i = j
        else:
            q = pts[(i + 1) % n_]
            if (i + 1) % n_ == 0:
                break
            out.append(f"L{fmt(q[0])} {fmt(q[1])}")
            i += 1
    out.append("Z")
    # collapse collinear / tiny L steps
    return compact(out)


def compact(cmds):
    res = []
    for c in cmds:
        if c.startswith("L") and res:
            x, y = map(float, c[1:].split())
            px, py = last_point(res[-1])
            if abs(x - px) < 0.005 and abs(y - py) < 0.005:
                continue
            if abs(x - px) < 0.005:
                c = f"V{fmt(y)}"
            elif abs(y - py) < 0.005:
                c = f"H{fmt(x)}"
        res.append(c)
    return "".join(res)


_cursor = [0.0, 0.0]


def last_point(cmd):
    if cmd[0] in "ML":
        x, y = map(float, cmd[1:].split())
    elif cmd[0] == "A":
        parts = cmd[1:].split()
        x, y = float(parts[-2]), float(parts[-1])
    elif cmd[0] == "H":
        x, y = float(cmd[1:]), _cursor[1]
    elif cmd[0] == "V":
        x, y = _cursor[0], float(cmd[1:])
    else:
        x, y = _cursor
    _cursor[:] = [x, y]
    return x, y


def geom_path(g):
    polys = [g] if g.geom_type == "Polygon" else list(g.geoms)
    polys = [p for p in polys if p.area > 0.5]
    assert len(polys) == 1, (g.geom_type, [p.area for p in polys])
    p = polys[0].simplify(0.0005, preserve_topology=True)
    p = Polygon(p.exterior.coords[::-1]) if not p.exterior.is_ccw else p  # consistent winding
    assert not p.interiors
    return ring_path(p.exterior.coords)


paths = [(pid, tone, geom_path(g)) for pid, tone, g in pieces]

minx = min(g.bounds[0] for _, _, g in pieces)
maxx = max(g.bounds[2] for _, _, g in pieces)
miny = min(g.bounds[1] for _, _, g in pieces)
maxy = max(g.bounds[3] for _, _, g in pieces)
print("bounds", minx, miny, maxx, maxy)
cx = (minx + maxx) / 2
VB = f"{fmt(cx - 52)} -2 104 104"

VARIANTS = {
    "rattle-mark.svg": ("#D14D2B", "#1E2124"),
    "rattle-mark-inverse.svg": ("#D14D2B", "#ECE8E1"),
    "rattle-mark-mono.svg": ("currentColor", "currentColor"),
}


def svg(a, b, title=True):
    body = "".join(f'<path fill="{a if tone == ORANGE else b}" d="{d_}"/>' for _, tone, d_ in paths)
    t = "<title>Rattle Index</title>" if title else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VB}" role="img" aria-label="Rattle Index">{t}{body}</svg>\n'


OUT.mkdir(parents=True, exist_ok=True)
for name, (a, b) in VARIANTS.items():
    (OUT / name).write_text(svg(a, b), encoding="utf-8")
print("viewBox", VB)
for pid, _, d_ in paths:
    print(pid, len(d_))
