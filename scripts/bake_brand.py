"""Render banner.png, logo.png and social.png from art/brand.html into .github/assets/.

Uses Playwright if installed, otherwise falls back to headless Chrome/Edge.

    python scripts/bake_brand.py
"""

import os
import pathlib
import re
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "art" / "brand.html"
OUT = ROOT / ".github" / "assets"

SHOTS = {
    "banner": (1280, 220, "#1e2124"),
    "logo": (512, 512, "#f6f5f2"),
    "social": (1280, 640, "#1e2124"),
}


def mark_svg():
    """art/rattle-mark.svg with its two fills turned into CSS classes m-a / m-b."""
    s = (ROOT / "art" / "rattle-mark.svg").read_text(encoding="utf-8").strip()
    s = re.sub(r"<title>.*?</title>", "", s)
    return s.replace('fill="#D14D2B"', 'class="m-a"').replace('fill="#1E2124"', 'class="m-b"')


def find_browser():
    for cand in (
        os.environ.get("CHROME"),
        shutil.which("chrome"),
        shutil.which("chromium"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ):
        if cand and pathlib.Path(cand).exists():
            return cand
    return None


def bake_with_chrome(browser):
    html_src = SRC.read_text(encoding="utf-8").replace("<!--MARK-->", mark_svg())
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        for name, (w, h, bg) in SHOTS.items():
            hide_others = "".join(
                f"#{other} {{ display: none !important; }}\n" for other in SHOTS if other != name
            )
            inject = (
                f"<style>html, body {{ margin: 0 !important; padding: 0 !important; background: {bg} !important; "
                f"overflow: hidden !important; }} {hide_others}</style>"
            )
            page = pathlib.Path(td) / f"{name}.html"
            page.write_text(html_src.replace("</head>", inject + "</head>"), encoding="utf-8")
            out_png = OUT / f"{name}.png"
            cmd = [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=2",
                f"--window-size={w},{h}",
                f"--screenshot={out_png}",
            ]
            cmd.append(page.as_uri())
            subprocess.run(cmd, check=True, capture_output=True)
            print(f"{out_png.relative_to(ROOT)}: {out_png.stat().st_size // 1024} kB")


def main():
    browser = find_browser()
    if not browser:
        raise SystemExit("Chrome/Chromium not found; set CHROME env var")
    bake_with_chrome(browser)


if __name__ == "__main__":
    main()
