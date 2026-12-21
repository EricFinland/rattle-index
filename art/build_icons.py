"""Build the Rattle Index icon set from one set of drawings.

Every glyph sits on a 24-unit grid: 2-unit strokes, square caps, mitred joins,
no curves, no rounded corners, the same block language as the mark. Each part
of a glyph has a role, and the role decides its colour in each output:

    s / f     base stroke / fill        (text colour)
    sa / fa   accent stroke / fill      (brand orange)
    ok, bad, warn, info, mute, part     status colours, stroke or fill (suffix -f)

Outputs
    web/icons.svg                 sprite for the site: <svg><use href="assets/icons.svg#i-name">
    art/icons/<name>.svg          single icons using currentColor, for reuse anywhere
    .github/assets/icons/<name>.svg   20 px dark tiles for the README (legible on light and dark GitHub)

    python art/build_icons.py
"""

import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def star(cx=12, cy=12.6, R=9.6, r=4.1):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rad = R if i % 2 == 0 else r
        pts.append(f"{cx + rad * math.cos(a):.2f} {cy + rad * math.sin(a):.2f}")
    return "M" + " L".join(pts) + "Z"


def rect(x, y, w, h):
    return f"M{x} {y}h{w}v{h}h{-w}Z"


ICONS = {
    # ---- categories ------------------------------------------------------
    "formal-models": [("fa", rect(14, 14, 7, 7)), ("s", rect(4, 4, 6, 6)), ("s", "M7 10v7h7M10 7h7v7")],
    "proof-libraries": [("fa", "M15.2 5.4l3.6-.9 3.6 14.5-3.6.9Z"), ("s", rect(3, 4, 4, 16)), ("s", rect(9, 4, 4, 16))],
    "verification-and-auditing": [("s", "M4 4h16v9l-8 8-8-8Z"), ("sa", "M8 11.5l3 3 5-5.5")],
    "compilers-and-vms": [("fa", rect(10, 10, 4, 4)), ("s", rect(6, 6, 12, 12)),
                          ("s", "M10 2v4M14 2v4M10 18v4M14 18v4M2 10h4M2 14h4M18 10h4M18 14h4")],
    "crypto-and-security": [("s", rect(4, 10, 16, 11)), ("s", "M8 10V4h8v6"), ("fa", rect(11, 13, 2, 5))],
    "networking": [("s", "M5 5l14 14M19 5L5 19"), ("f", rect(2, 2, 5, 5)), ("f", rect(17, 2, 5, 5)),
                   ("f", rect(2, 17, 5, 5)), ("f", rect(17, 17, 5, 5)), ("fa", rect(9, 9, 6, 6))],
    "databases": [("s", rect(4, 3, 16, 4)), ("s", rect(4, 10, 16, 4)), ("s", rect(4, 17, 16, 4)),
                  ("fa", rect(15, 4, 3, 2)), ("fa", rect(15, 11, 3, 2)), ("fa", rect(15, 18, 3, 2))],
    "compression-and-archives": [("s", "M12 2v7M8 5l4 4 4-4M12 22v-7M8 19l4-4 4 4"), ("sa", "M3 12h18")],
    "encoding-and-serialization": [("s", "M9 3H6v7l-3 2 3 2v7h3M15 3h3v7l3 2-3 2v7h-3"), ("fa", rect(10.5, 10.5, 3, 3))],
    "text-and-parsing": [("fa", rect(9, 2, 6, 5)), ("s", rect(3, 16, 6, 5)), ("s", rect(15, 16, 6, 5)),
                         ("s", "M12 7v4.5M6 16v-4.5h12V16")],
    "math-and-science": [("s", "M18 4H6l6 8-6 8h12"), ("sa", "M18 4v4M18 20v-4")],
    "graphics-and-media": [("s", rect(3, 4, 18, 16)), ("s", "M4 18l5-6 4 4 3-3 4 4"), ("fa", rect(14, 7, 3, 3))],
    "os-and-system": [("s", rect(3, 4, 18, 16)), ("s", "M3 8h18"), ("sa", "M7 11l3 3-3 3"), ("s", "M12 17h5")],
    "interop": [("s", rect(3, 3, 11, 11)), ("sa", rect(10, 10, 11, 11))],
    "domain-specific": [("s", rect(5, 5, 14, 14)), ("s", "M12 2v6M12 16v6M2 12h6M16 12h6"), ("fa", rect(10.5, 10.5, 3, 3))],
    "toolchains-and-builds": [("fa", rect(8, 4, 8, 6)), ("s", rect(3, 14, 8, 6)), ("s", rect(13, 14, 8, 6))],
    "testing": [("fa", "M7.2 15h9.6l2.4 4.4H4.8Z"), ("s", "M8 3h8M10 3v6l-6 11h16l-6-11V3")],
    "editor-support": [("s", "M3 6h10M3 10h7M3 14h10M3 18h5"), ("sa", "M18 4v16M15.5 4h5M15.5 20h5")],
    "agent-tooling": [("s", rect(4, 8, 16, 12)), ("s", "M12 3v5M2 12v4M22 12v4"), ("fa", rect(8, 12, 2, 3)), ("fa", rect(14, 12, 2, 3))],
    "applications": [("s", rect(4, 4, 7, 7)), ("s", rect(13, 4, 7, 7)), ("s", rect(4, 13, 7, 7)), ("fa", rect(13, 13, 7, 7))],
    "benchmarks": [("s", "M2 21h20"), ("f", rect(5, 12, 3, 8)), ("f", rect(10.5, 8, 3, 12)), ("fa", rect(16, 3, 3, 17))],
    "learning": [("s", "M12 4l10 5-10 5-10-5Z"), ("s", "M6 11v6l6 3 6-3v-6"), ("sa", "M22 9v6")],
    # ---- ecosystems / languages -----------------------------------------
    "rattle": [("fa", rect(10, 2, 4, 4)), ("s", "M7 9h10M3 19h18"), ("sa", "M5 14h14")],
    "antt": [("s", "M5 4v16M5 12h11"), ("fa", rect(15, 16, 5, 5))],
    "rattle-antt": [("fa", rect(4.5, 2, 3, 3)), ("s", "M3 8.5h6M1 19h10"), ("sa", "M2 13.75h8"), ("s", "M15 4v16M15 12h7")],
    "rust-dialect": [("s", "M12 2l2.6 3.4 4.2-.6.6 4.2L22.8 12l-3.4 2.6.6 4.2-4.2.6L12 22.8 9.4 19.4l-4.2.6-.6-4.2L1.2 12l3.4-2.6-.6-4.2 4.2-.6Z"),
                     ("fa", rect(9, 9, 6, 6))],
    "ffi": [("s", "M2 12h6M16 12h6"), ("s", rect(8, 7, 8, 10)), ("fa", rect(11, 3, 2, 4)), ("fa", rect(11, 17, 2, 4))],
    # ---- kinds -----------------------------------------------------------
    "crate": [("fa", "M12 3l8 4.5-8 4.5-8-4.5Z"), ("s", "M12 3l8 4.5v9L12 21l-8-4.5v-9ZM4 7.5l8 4.5 8-4.5M12 12v9")],
    "proof-lib": "proof-libraries",
    "binding": [("s", rect(2, 8, 11, 8)), ("sa", rect(11, 8, 11, 8))],
    "tool": [("fa", "M14.5 2.5l7 7-3.5 3.5-7-7Z"), ("s", "M13 11l-9 9")],
    "editor": "editor-support",
    "app": "applications",
    "fork": [("s", "M7 6v12M17 6v3l-10 7"), ("f", rect(5, 18, 4, 4)), ("f", rect(5, 2, 4, 4)), ("fa", rect(15, 2, 4, 4))],
    "learning-resource": "learning",
    # ---- verification tiers / CI ----------------------------------------
    "end-to-end": [("ok-f", "M4 3h16v10l-8 8-8-8Z"), ("ink", "M8 10.5l3 3 5-5.5")],
    "antt-proved": [("ok", "M5 4v16M5 12h11"), ("ok-f", rect(15, 16, 5, 5))],
    "with-axioms": [("warn", "M4 3h16v10l-8 8-8-8Z"), ("warn-f", rect(11, 6, 2, 6)), ("warn-f", rect(11, 14, 2, 2))],
    "antt-with-axioms": "with-axioms",
    "memory-safe": [("info", "M4 3h16v10l-8 8-8-8Z"), ("info-f", rect(9, 8, 6, 6))],
    "partial": [("part", rect(4, 4, 16, 16)), ("part-f", "M5 19V5h7v14Z")],
    "unproved": [("mute-f", "M3 3h7v2H5v5H3ZM14 3h7v7h-2V5h-5ZM21 14v7h-7v-2h5v-5ZM10 21H3v-7h2v5h5Z")],
    "pass": [("ok", rect(3, 3, 18, 18)), ("ok", "M7 12l3.5 3.5L17 9")],
    "fail": [("bad", rect(3, 3, 18, 18)), ("bad", "M8 8l8 8M16 8l-8 8")],
    "axioms": "with-axioms",
    "code": [("mute", "M8 6l-6 6 6 6M16 6l6 6-6 6"), ("mute-f", "M13.2 4h2.1l-4.5 16H8.7Z")],
    "timeout": [("warn", "M5 3h14M5 21h14M6 3v4l5 5-5 5v4M18 3v4l-5 5 5 5v4"), ("warn-f", "M9 18.5l3-3 3 3V20H9Z")],
    "skip": [("mute", rect(3, 3, 18, 18)), ("mute", "M8 12h8")],
    "untested": "unproved",
    # ---- metadata / UI ---------------------------------------------------
    "star": [("fa", star())],
    "tag": [("s", "M3 3h8l10 10-8 8L3 11Z"), ("fa", rect(6, 6, 3, 3))],
    "warn": [("sa", "M12 3l10 18H2Z"), ("fa", rect(11, 9, 2, 6)), ("fa", rect(11, 16.5, 2, 2))],
    "archived": [("s", rect(3, 4, 18, 5)), ("s", "M5 9v11h14V9"), ("sa", "M9 13h6")],
    "license": [("s", "M5 3h10l4 4v14H5Z"), ("s", "M8 12h8M8 16h5"), ("fa", rect(8, 6, 4, 3))],
    "clock": [("s", rect(3, 3, 18, 18)), ("sa", "M12 7v5h4")],
    "user": [("fa", rect(8.5, 3, 7, 7)), ("s", "M4 21v-5l4-3h8l4 3v5")],
    "users": [("fa", rect(5, 4, 6, 6)), ("s", "M2 20v-4l3-3h6l3 3v4"), ("s", rect(14, 5, 5, 5)), ("s", "M16 14h3l3 3v3")],
    "copy": [("s", rect(8, 8, 13, 13)), ("s", "M4 16V4h12")],
    "external": [("s", "M17 14v7H3V7h7"), ("sa", "M14 3h7v7M21 3l-9 9")],
    "search": [("s", rect(3, 3, 13, 13)), ("sa", "M16 16l5.5 5.5")],
    "filter": [("s", "M3 4h18l-7 8v8l-4-2v-6Z")],
    "terminal": "os-and-system",
    "json": "encoding-and-serialization",
    "feed": [("s", "M4 10h4l6 6v4"), ("s", "M4 4h6l10 10v6"), ("fa", rect(4, 17, 4, 4))],
    "package": "crate",
    "new": [("fa", "M12 2l2.4 5.6L20 10l-5.6 2.4L12 18l-2.4-5.6L4 10l5.6-2.4Z"), ("s", "M18 16v6M15 19h6")],
    "chart": "benchmarks",
    "info": [("s", rect(3, 3, 18, 18)), ("fa", rect(11, 6, 2, 2)), ("s", "M12 10v8M10 18h4M10 10h2")],
    "git": [("s", "M7 4v16M7 9h6l4 4v7"), ("f", rect(5, 2, 4, 4)), ("f", rect(5, 18, 4, 4)), ("fa", rect(15, 18, 4, 4))],
    "shield": "verification-and-auditing",
    "grid": "applications",
}

PALETTE_SITE = {
    "s": "currentColor", "f": "currentColor",
    "sa": "var(--i-accent,#e0603c)", "fa": "var(--i-accent,#e0603c)",
    "ink": "var(--i-ink,#0f1113)",
    "ok": "var(--i-ok,#4cb782)", "bad": "var(--i-bad,#e5655a)", "warn": "var(--i-warn,#d9a441)",
    "info": "var(--i-info,#4fb3cc)", "mute": "var(--i-mute,#8a9099)", "part": "var(--i-part,#e08a4f)",
}
PALETTE_TILE = {
    "s": "#E8E5DE", "f": "#E8E5DE", "sa": "#E0603C", "fa": "#E0603C", "ink": "#16181B",
    "ok": "#4CB782", "bad": "#E5655A", "warn": "#D9A441", "info": "#4FB3CC", "mute": "#8A9099", "part": "#E08A4F",
}
PALETTE_PLAIN = dict(PALETTE_SITE, **{"sa": "#D14D2B", "fa": "#D14D2B", "ink": "#ffffff",
                                       "ok": "#1D7347", "bad": "#B3261E", "warn": "#8F6200",
                                       "info": "#0D6A82", "mute": "#6A7079", "part": "#A04A17"})


def resolve(name):
    v = ICONS[name]
    while isinstance(v, str):
        v = ICONS[v]
    return v


def parts_svg(parts, pal, sw=2.0):
    out = []
    for role, d in parts:
        filled = role in ("f", "fa") or role.endswith("-f")
        key = role[:-2] if role.endswith("-f") else role
        color = pal[key]
        if filled:
            out.append(f'<path d="{d}" fill="{color}"/>')
        else:
            out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" '
                       f'stroke-linecap="square" stroke-linejoin="miter" stroke-miterlimit="10"/>')
    return "".join(out)


def sprite():
    syms = "".join(
        f'<symbol id="i-{n}" viewBox="0 0 24 24">{parts_svg(resolve(n), PALETTE_SITE)}</symbol>' for n in ICONS
    )
    return f'<svg xmlns="http://www.w3.org/2000/svg" style="display:none">{syms}</svg>\n'


def single(name):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
            f'{parts_svg(resolve(name), PALETTE_PLAIN)}</svg>\n')


def tile(name):
    # 20 x 20 charcoal tile, glyph drawn on a 24 grid scaled into 16 px.
    g = parts_svg(resolve(name), PALETTE_TILE, sw=2.2)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20">'
            f'<rect width="20" height="20" fill="#1E2124"/>'
            f'<g transform="translate(2 2) scale(0.6667)">{g}</g></svg>\n')


def main():
    (ROOT / "web" / "icons.svg").write_text(sprite(), encoding="utf-8")
    single_dir = ROOT / "art" / "icons"
    tile_dir = ROOT / ".github" / "assets" / "icons"
    for d in (single_dir, tile_dir):
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("*.svg"):
            old.unlink()
    for n in ICONS:
        (single_dir / f"{n}.svg").write_text(single(n), encoding="utf-8")
        (tile_dir / f"{n}.svg").write_text(tile(n), encoding="utf-8")
    print(f"{len(ICONS)} icons -> web/icons.svg, art/icons/, .github/assets/icons/")


if __name__ == "__main__":
    main()
