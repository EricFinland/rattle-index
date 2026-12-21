"""Build README.md, index.json and the static site from entries/*.toml and data/*.json.

    python scripts/build.py [--site _site]
"""

import argparse
import datetime
import html
import json
import pathlib
import re
import shutil
import sys
import tomllib
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from entries import ROOT, load_audit, load_entries, load_meta  # noqa: E402

SITE = "https://safdafang.github.io/rattle-index"
SOURCE = "https://github.com/safdafang/rattle-index"

KINDS = {
    "crate": "Crate",
    "proof-lib": "Proof lib",
    "binding": "Binding",
    "tool": "Tool",
    "editor": "Editor",
    "app": "App",
    "fork": "Fork",
    "learning-resource": "Learning",
}
ECOS = {"rattle": "Rattle", "antt": "AnTT", "both": "Rattle + AnTT"}
TIERS = {
    "end-to-end": "End-to-end",
    "with-axioms": "With axioms",
    "partial": "Partial",
    "memory-safe": "Memory-safe",
    "unproved": "Unproved",
    "antt-proved": "AnTT proved",
    "antt-with-axioms": "AnTT + axioms",
    "not-applicable": "N/A",
}
TIER_COLORS = {
    "end-to-end": "#1d7347",
    "antt-proved": "#1d7347",
    "with-axioms": "#8f6200",
    "antt-with-axioms": "#8f6200",
    "memory-safe": "#0d6a82",
    "partial": "#a04a17",
    "unproved": "#6a7079",
    "not-applicable": "#6a7079",
}
TIER_ORDER = ["end-to-end", "antt-proved", "with-axioms", "antt-with-axioms", "memory-safe", "partial", "unproved"]


def inline_mark():
    """The brand mark from art/rattle-mark.svg, recoloured through CSS classes m-a / m-b."""
    s = (ROOT / "art" / "rattle-mark.svg").read_text(encoding="utf-8").strip()
    s = re.sub(r"<title>.*?</title>", "", s)
    s = s.replace(' xmlns="http://www.w3.org/2000/svg"', "")
    s = s.replace('role="img" aria-label="Rattle Index"', 'aria-hidden="true" focusable="false"')
    return s.replace('fill="#D14D2B"', 'class="m-a"').replace('fill="#1E2124"', 'class="m-b"')


LOGO_SVG = inline_mark()


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(p):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def h(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def md_escape(s):
    return str(s or "").replace("|", "\\|").replace("\n", " ")


def anchor(title):
    return re.sub(r"[^a-z0-9 -]+", "", title.lower()).strip().replace(" ", "-")


def ago(iso, ref_time):
    if not iso:
        return ""
    try:
        dt = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        ref = datetime.datetime.fromisoformat(ref_time.replace("Z", "+00:00"))
    except ValueError:
        return iso[:10]
    days = max(0, (ref - dt).days)
    if days == 0:
        return "today"
    if days == 1:
        return "1d ago"
    if days < 30:
        return f"{days}d ago"
    if days < 365:
        return f"{days // 30}mo ago"
    return f"{days // 365}y ago"


def build_snippet(e, m):
    """Generate a copyable Bazel MODULE.bazel or AnTT antt-project.json snippet."""
    b = e.get("build")
    if not b:
        return None
    sys_kind = b.get("system")
    repo = (m or {}).get("canonical_repo") or e.get("repo")
    ref = (m or {}).get("latest_tag") or (m or {}).get("default_branch") or "main"
    commit = (m or {}).get("latest_tag_commit")

    if sys_kind == "bazel" and repo:
        mod = b.get("module") or re.sub(r"[^a-z0-9_]+", "_", e["name"].lower()).strip("_")
        pin = f'commit = "{commit}"' if commit else f'branch = "{ref}"'
        lines = [
            f'bazel_dep(name = "{mod}")',
            "git_override(",
            f'    module_name = "{mod}",',
            f'    remote = "{repo}.git",',
            f"    {pin},",
            ")",
        ]
        targets = b.get("targets") or []
        if targets:
            dep = f"@{mod}{targets[0]}" if targets[0].startswith("//") else f"@{mod}//{targets[0]}"
            lines.append(f'# In BUILD.bazel deps: "{dep}"')
        return "\n".join(lines)

    if sys_kind == "antt" and repo:
        mount = b.get("mount") or re.sub(r"[^a-z0-9_]+", "_", e["name"].lower()).strip("_")
        subdir = f"/{b['subdir']}" if b.get("subdir") else ""
        return f'// antt-project.json -> "mounts":\n"{mount}": "../{e["name"]}{subdir}"'

    if sys_kind == "rattle-cli" and b.get("entry"):
        return f"rattle build --unproved --crate-name {e['name']} {b['entry']}"

    return None


def model(e, m, audit_rec, compat_rec):
    repo = (m or {}).get("canonical_repo") or e.get("repo")
    url = repo or e.get("url") or ""
    available = (m or {}).get("exists", True) if repo else True
    archived = bool((m or {}).get("archived", False))
    lic_override = e.get("license_override")
    lic_gh = (m or {}).get("license")
    lic = lic_override or lic_gh
    lic_src = "entry" if lic_override else ("github" if lic_gh else None)

    native_raw = e.get("native") or {}
    native = {
        "foreign_shims": bool(native_raw.get("foreign_shims", False)),
        "system_libs": native_raw.get("system_libs") or {},
        "tools": native_raw.get("tools") or [],
    }

    b_raw = e.get("build")
    build_obj = None
    if b_raw:
        ref = (m or {}).get("latest_tag") or (m or {}).get("default_branch")
        pinned = bool((m or {}).get("latest_tag"))
        build_obj = {
            "system": b_raw["system"],
            "module": b_raw.get("module"),
            "targets": b_raw.get("targets") or [],
            "subdir": b_raw.get("subdir"),
            "mount": b_raw.get("mount"),
            "project_file": b_raw.get("project_file"),
            "native_extensions": b_raw.get("native_extensions") or [],
            "entry": b_raw.get("entry"),
            "ref": ref,
            "pinned": pinned,
            "commit": (m or {}).get("latest_tag_commit"),
            "snippet": build_snippet(e, m) if available else None,
        }

    audit_obj = None
    if audit_rec:
        audit_obj = {
            "tier": audit_rec.get("tier", "not-applicable"),
            "rt_files": audit_rec.get("rt_files", 0),
            "rs_dialect_files": audit_rec.get("rs_dialect_files", 0),
            "antt_files": audit_rec.get("antt_files", 0),
            "bazel_files": audit_rec.get("bazel_files", 0),
            "has_specs": bool(audit_rec.get("has_specs")),
            "has_proofs": bool(audit_rec.get("has_proofs")),
            "has_lemmas": bool(audit_rec.get("has_lemmas")),
            "has_foreign_shims": bool(audit_rec.get("has_foreign_shims")),
            "has_rust_dialect": bool(audit_rec.get("has_rust_dialect")),
            "proved_false_targets": audit_rec.get("proved_false_targets") or [],
            "unproved_modules": audit_rec.get("unproved_modules") or [],
            "axioms": audit_rec.get("axioms") or [],
            "contract_clauses": audit_rec.get("contract_clauses", 0),
            "holes": audit_rec.get("holes", 0),
        }

    compat_obj = None
    if compat_rec:
        compat_obj = {}
        for os_name, r in compat_rec.items():
            slim = {k: v for k, v in r.items() if k != "log"}
            compat_obj[os_name] = slim

    return {
        "id": e["id"],
        "name": e["name"],
        "ecosystem": e["ecosystem"],
        "kind": e["kind"],
        "category": e["category"],
        "tags": e["tags"],
        "description": e["description"],
        "repo": repo,
        "url": url,
        "page": f"{SITE}/e/{e['id']}/",
        "available": available,
        "archived": archived,
        "latest_tag": (m or {}).get("latest_tag"),
        "tag_count": (m or {}).get("tag_count"),
        "default_branch": (m or {}).get("default_branch"),
        "last_commit": (m or {}).get("last_commit"),
        "created": (m or {}).get("created"),
        "stars": (m or {}).get("stars"),
        "license": lic,
        "license_source": lic_src,
        "platforms": e.get("platforms") or [],
        "native": native,
        "upstream_fork": e.get("upstream_fork"),
        "build": build_obj,
        "audit": audit_obj,
        "compat": compat_obj,
    }


def owner_of(x):
    m = re.match(r"https://[^/]+/([^/]+)/", x.get("repo") or "")
    return m.group(1) if m else None


def load_all():
    with (ROOT / "schema" / "categories.toml").open("rb") as f:
        cats = tomllib.load(f)["category"]
    raw_entries = load_entries()
    meta_doc = read_json(ROOT / "data" / "meta.json")
    audit_doc = read_json(ROOT / "data" / "audit.json")
    compat_doc = read_json(ROOT / "data" / "compat.json")
    history_doc = read_json(ROOT / "data" / "history.json")
    tags_doc = read_json(ROOT / "data" / "tags.json")
    swh_doc = read_json(ROOT / "data" / "swh.json")

    meta = meta_doc.get("entries") or {}
    audit = audit_doc.get("entries") or {}
    compat = compat_doc.get("results") or {}

    entries = [model(e, meta.get(id_), audit.get(id_), compat.get(id_)) for id_, (_, e) in raw_entries.items()]
    entries.sort(key=lambda x: (-(x["stars"] or 0), x["name"].lower()))
    return cats, entries, meta_doc, audit_doc, compat_doc, history_doc, tags_doc, swh_doc


def write_index_json(cats, entries, meta_doc, audit_doc, compat_doc, at):
    counts = {}
    for x in entries:
        counts[x["category"]] = counts.get(x["category"], 0) + 1
    doc = {
        "$schema": f"{SITE}/schema/index.schema.json",
        "format": "rattle-index",
        "version": 1,
        "generated_at": at,
        "meta_fetched_at": meta_doc.get("fetched_at"),
        "audited_at": audit_doc.get("audited_at"),
        "compat": {
            "toolchain": compat_doc.get("toolchain"),
            "upstream_commit": compat_doc.get("upstream_commit"),
            "ran_at": compat_doc.get("ran_at"),
            "run_url": compat_doc.get("run_url"),
        } if compat_doc else None,
        "site": SITE,
        "source": SOURCE,
        "categories": [
            {"id": c["id"], "title": c["title"], "scope": c["scope"], "count": counts.get(c["id"], 0)}
            for c in cats
        ],
        "entries": entries,
    }
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    (ROOT / "index.json").write_text(text, encoding="utf-8")
    return text


def write_readme(cats, entries, audit_doc, compat_doc, at):
    n_total = len(entries)
    n_rattle = sum(1 for x in entries if x["ecosystem"] in ("rattle", "both"))
    n_antt = sum(1 for x in entries if x["ecosystem"] in ("antt", "both"))
    n_proved = sum(1 for x in entries if (x.get("audit") or {}).get("tier") in ("end-to-end", "antt-proved"))

    lines = [
        '<p align="center">',
        '  <img src=".github/assets/banner.png" alt="Rattle Index" width="100%">',
        "</p>",
        "",
        '<p align="center">',
        f'  <a href="{SITE}"><img src="https://img.shields.io/badge/site-rattle--index-d14d2b?style=flat-square" alt="Site"></a>',
        f'  <a href="index.json"><img src="https://img.shields.io/badge/entries-{n_total}-1e2124?style=flat-square" alt="Entries"></a>',
        f'  <a href="{SITE}/verification/"><img src="https://img.shields.io/badge/proved%20(static)-{n_proved}-1d7347?style=flat-square" alt="Proved"></a>',
        '  <a href="LICENSE"><img src="https://img.shields.io/badge/data-CC0%201.0-1e2124?style=flat-square" alt="CC0 1.0"></a>',
        "</p>",
        "",
        '<p align="center">',
        f"  <strong>Every crate, AnTT formal model, toolchain and program for the <a href=\"https://github.com/anthropics/rattle\">Rattle</a> ecosystem.</strong><br>",
        f"  <a href=\"{SITE}\">Browse the site</a> &middot; "
        f"<a href=\"{SITE}/verification/\">Verification matrix</a> &middot; "
        f"<a href=\"index.json\">index.json</a> &middot; "
        f"<a href=\"CONTRIBUTING.md\">Add a project</a>",
        "</p>",
        "",
        f"Tracking **{n_total}** projects ({n_rattle} Rattle, {n_antt} AnTT, {n_proved} statically proved without axioms or `proved = False`).",
        "The index links to upstream repositories and never hosts, mirrors or vendors external code.",
        "",
        "## Categories",
        "",
    ]

    by_cat = {}
    for x in entries:
        by_cat.setdefault(x["category"], []).append(x)

    for c in cats:
        items = by_cat.get(c["id"], [])
        if not items:
            continue
        lines.append(f"- [{c['title']}](#{anchor(c['title'])}) ({len(items)})")

    for c in cats:
        items = by_cat.get(c["id"], [])
        if not items:
            continue
        lines += [
            "",
            f"## {c['title']}",
            "",
            f"_{c['scope']}_",
            "",
            "| Project | Ecosystem | Kind | Verification | Stars | License | Description |",
            "|---|---|---|---|---:|---|---|",
        ]
        for x in items:
            tier = (x.get("audit") or {}).get("tier") or "not-applicable"
            tier_label = TIERS.get(tier, tier)
            eco_label = ECOS.get(x["ecosystem"], x["ecosystem"])
            kind_label = KINDS.get(x["kind"], x["kind"])
            stars = x["stars"] if x["stars"] is not None else ""
            lic = x["license"] or ""
            link = f"[{md_escape(x['name'])}]({x['url']})"
            lines.append(
                f"| {link} | {eco_label} | {kind_label} | {tier_label} | {stars} | {md_escape(lic)} | {md_escape(x['description'])} |"
            )

    lines += [
        "",
        "---",
        "",
        f"Generated from `entries/*.toml` at `{at}`. Do not edit `README.md` or `index.json` by hand.",
    ]
    (ROOT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


ACTIVE = ' class="active" aria-current="page"'


def page_shell(root, title, body, desc="", active=None, path=None):
    nav_items = [
        ("home", f"{root}", "Catalog"),
        ("verification", f"{root}verification/", "Verification"),
        ("compat", f"{root}compat/", "Compatibility"),
        ("authors", f"{root}u/", "Authors"),
        ("stats", f"{root}stats/", "Statistics"),
        ("about", f"{root}about/", "About"),
    ]
    nav_html = "".join(
        f'<a href="{href}"{ACTIVE if active == key else ""}>{label}</a>'
        for key, href, label in nav_items
    )
    canonical = f'<link rel="canonical" href="{SITE}{path}">' if path is not None else ""
    meta_desc = f'<meta name="description" content="{h(desc)}">' if desc else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{h(title)}</title>
{meta_desc}
{canonical}
<meta name="theme-color" content="#1e2124">
<link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{root}assets/style.css">
<link rel="alternate" type="application/atom+xml" title="Rattle Index: new entries" href="{SITE}/feed.xml">
<link rel="alternate" type="application/atom+xml" title="Rattle Index: releases" href="{SITE}/releases.xml">
</head>
<body>
<header class="top">
  <div class="wrap top-inner">
    <a class="brand" href="{root}">{LOGO_SVG}<span>Rattle Index</span><span class="sub">Rattle &amp; AnTT</span></a>
    <nav class="nav" aria-label="Primary">{nav_html}<a class="ext" href="{SOURCE}">GitHub</a></nav>
  </div>
</header>
<main><div class="wrap">{body}</div></main>
<footer class="foot">
  <div class="wrap foot-inner">
    <div class="foot-brand">{LOGO_SVG}<span>Rattle Index. Links-only catalog for Rattle and AnTT. Data CC0 1.0, code MIT.</span></div>
    <div class="foot-links">
      <a href="{root}index.json">index.json</a>
      <a href="{root}llms.txt">llms.txt</a>
      <a href="{root}feed.xml">Atom feed</a>
      <a href="{SOURCE}/blob/main/CONTRIBUTING.md">Contribute</a>
    </div>
  </div>
</footer>
<script src="{root}assets/app.js" defer></script>
</body>
</html>
"""


def facet(name, value, label, count=None, checked=False):
    cnt = f"<em>{count}</em>" if count is not None else ""
    chk = " checked" if checked else ""
    return (
        f'<label class="facet"><input type="radio" name="{h(name)}" value="{h(value)}"{chk}>'
        f'<span class="f">{h(label)}{cnt}</span></label>'
    )


def crumbs(*parts):
    return '<nav class="crumbs" aria-label="Breadcrumb">' + '<span class="sep">/</span>'.join(parts) + "</nav>"


def tier_of(x):
    return (x.get("audit") or {}).get("tier") or "not-applicable"


def eco_badge(x):
    return f'<span class="badge eco-{h(x["ecosystem"])}">{h(ECOS.get(x["ecosystem"], x["ecosystem"]))}</span>'


def row_html(x, root, ref_time, compact=False):
    tier = tier_of(x)
    tier_badge = (
        f'<span class="badge tier-{h(tier)}" title="Static verification tier">{h(TIERS.get(tier, tier))}</span>'
        if tier != "not-applicable" else ""
    )
    cs = ((x.get("compat") or {}).get("linux") or {}).get("status")
    compat_badge = (
        f'<span class="badge st-{h(cs)}" title="CI status on Linux x86-64">CI {h(cs)}</span>'
        if cs and cs != "skip" else ""
    )
    tags = "" if compact else "".join(f'<span class="tag">{h(t)}</span>' for t in x["tags"][:4])
    side = []
    if x["stars"] is not None:
        side.append(f'<span class="stars" title="GitHub stars">{x["stars"]}</span>')
    if not x["available"]:
        side.append('<span class="flag">unavailable</span>')
    if x["archived"]:
        side.append('<span class="flag soft">archived</span>')
    if x["last_commit"] and not compact:
        side.append(f'<span title="Last commit {h(x["last_commit"][:10])}">updated {h(ago(x["last_commit"], ref_time))}</span>')
    if x["latest_tag"] and not compact:
        side.append(f'<span class="mono" title="Latest tag">{h(x["latest_tag"])}</span>')
    if x["license"] == "none":
        side.append('<span class="flag">no license</span>')
    elif x["license"] and not compact:
        side.append(f'<span>{h(x["license"])}</span>')
    snippet = (x.get("build") or {}).get("snippet")
    if snippet and not compact:
        side.append(f'<button type="button" class="copy" data-copy="{h(snippet)}">Copy snippet</button>')
    owner = owner_of(x) or ""
    return f"""<article class="row">
  <div class="row-main">
    <h3 class="row-title"><a href="{root}e/{h(x['id'])}/">{h(x['name'])}</a><span class="row-owner">{h(owner)}</span></h3>
    <p class="row-desc">{h(x['description'])}</p>
    <div class="row-meta">{eco_badge(x)}<span class="badge kind-pill">{h(KINDS.get(x['kind'], x['kind']))}</span>{tier_badge}{compat_badge}<span class="tags">{tags}</span></div>
  </div>
  <div class="row-side">{"".join(side)}</div>
</article>"""


def home_page(cats, entries, ref_time):
    n_total = len(entries)
    n_rattle = sum(1 for x in entries if x["ecosystem"] in ("rattle", "both"))
    n_antt = sum(1 for x in entries if x["ecosystem"] in ("antt", "both"))
    n_proved = sum(1 for x in entries if tier_of(x) in ("end-to-end", "antt-proved"))

    eco_counts = {k: sum(1 for x in entries if x["ecosystem"] == k) for k in ECOS}
    tier_counts = {}
    for x in entries:
        t = tier_of(x)
        tier_counts[t] = tier_counts.get(t, 0) + 1
    kind_counts = {k: sum(1 for x in entries if x["kind"] == k) for k in KINDS}
    cat_counts = {}
    for x in entries:
        cat_counts[x["category"]] = cat_counts.get(x["category"], 0) + 1

    eco_f = facet("eco", "", "All", n_total, True) + "".join(
        facet("eco", k, v, eco_counts[k]) for k, v in ECOS.items() if eco_counts[k]
    )
    tier_f = facet("tier", "", "All", n_total, True) + "".join(
        facet("tier", k, TIERS[k], tier_counts.get(k, 0)) for k in TIER_ORDER if tier_counts.get(k, 0)
    )
    kind_f = facet("kind", "", "All", n_total, True) + "".join(
        facet("kind", k, v, kind_counts[k]) for k, v in KINDS.items() if kind_counts[k]
    )
    cat_f = facet("cat", "", "All categories", n_total, True) + "".join(
        facet("cat", c["id"], c["title"], cat_counts.get(c["id"], 0))
        for c in cats if cat_counts.get(c["id"], 0)
    )
    initial_rows = "".join(row_html(x, "", ref_time) for x in entries[:24])

    body = f"""
<section class="masthead">
  <div>
    <p class="eyebrow">Package &amp; proof catalog</p>
    <h1>Rattle &amp; AnTT Index</h1>
    <p>Searchable, statically audited catalog of crates, formal models, proof libraries, toolchains, editor support and programs built for <a href="https://github.com/anthropics/rattle">Rattle</a> and its proof assistant AnTT.</p>
  </div>
  <dl class="figures">
    <div><dt>Projects</dt><dd>{n_total}</dd></div>
    <div><dt>Rattle</dt><dd>{n_rattle}</dd></div>
    <div><dt>AnTT</dt><dd>{n_antt}</dd></div>
    <div class="accent"><dt>Proved</dt><dd title="Statically proved without axioms or proved = False">{n_proved}</dd></div>
  </dl>
</section>

<div class="catalog">
  <button type="button" class="btn filters-toggle" id="filters-toggle" aria-expanded="false" aria-controls="facets">Filters</button>
  <aside class="facets" id="facets" aria-label="Filters">
    <section class="facet-group"><h2>Ecosystem</h2>{eco_f}</section>
    <section class="facet-group"><h2>Verification</h2>{tier_f}</section>
    <section class="facet-group"><h2>Kind</h2>{kind_f}</section>
    <section class="facet-group"><h2>Properties</h2>
      <div class="checks">
        <label><input type="checkbox" id="has-build"> Has Bazel / AnTT snippet</label>
        <label><input type="checkbox" id="pure"> No foreign shims</label>
        <label><input type="checkbox" id="tagged"> Tagged release</label>
        <label><input type="checkbox" id="licensed"> Open license</label>
      </div>
    </section>
    <section class="facet-group"><h2>Category</h2><div class="facet-scroll">{cat_f}</div></section>
  </aside>

  <div>
    <div class="toolbar" role="search">
      <label class="sr" for="q">Search the catalog</label>
      <input id="q" type="search" placeholder="Search crates, formal models, tags, owners" autocomplete="off">
      <select id="sort" aria-label="Sort by">
        <option value="stars">Most stars</option>
        <option value="updated">Recently updated</option>
        <option value="tier">Verification tier</option>
        <option value="name">Name</option>
      </select>
      <button type="button" class="btn" id="reset">Reset</button>
    </div>
    <div class="bar">
      <div id="count"><strong>{n_total}</strong> entries</div>
      <a href="verification/">Verification matrix &rarr;</a>
    </div>
    <div id="cards" class="results" data-per-page="24">{initial_rows}</div>
    <div id="empty" class="empty" hidden>No projects match the current filters.</div>
    <div id="pager" class="pager"></div>
  </div>
</div>
"""
    return page_shell("", "Rattle Index: Rattle & AnTT Package and Proof Catalog", body,
                      desc="Searchable catalog of Rattle crates, AnTT proof libraries, formal models and tools.",
                      active="home", path="/")


def find_similar(x, entries, limit=4):
    x_tags = set(x["tags"])
    scored = []
    for o in entries:
        if o["id"] == x["id"]:
            continue
        sc = (3 if o["category"] == x["category"] else 0) + (2 if o["ecosystem"] == x["ecosystem"] else 0)
        sc += 2 * len(x_tags & set(o["tags"]))
        if sc > 0:
            scored.append((sc, o["stars"] or 0, o))
    scored.sort(key=lambda t: (-t[0], -t[1]))
    return [o for _, _, o in scored[:limit]]


def entry_page(x, cats_by_id, entries, ref_time, tags_doc, swh_doc):
    cat = cats_by_id[x["category"]]
    owner = owner_of(x)
    audit = x.get("audit") or {}
    tier = tier_of(x)
    build = x.get("build") or {}
    snippet = build.get("snippet")

    snippet_html = ""
    if snippet:
        snippet_html = f"""<section class="panel">
  <h2>Install &middot; {h(build.get('system'))}</h2>
  <div class="snippet-box">
    <button type="button" class="copy" data-copy="{h(snippet)}">Copy</button>
    <pre><code>{h(snippet)}</code></pre>
  </div>
</section>"""

    passport_html = ""
    if audit:
        flags = []
        if audit.get("proved_false_targets"):
            flags.append(f"<li><strong>proved = False targets:</strong> {', '.join(h(t) for t in audit['proved_false_targets'])}</li>")
        if audit.get("unproved_modules"):
            flags.append(f"<li><strong>unproved modules:</strong> {', '.join(h(t) for t in audit['unproved_modules'])}</li>")
        if audit.get("axioms"):
            flags.append(f"<li><strong>AnTT axioms:</strong> {', '.join(h(t) for t in audit['axioms'][:12])}</li>")
        if audit.get("has_foreign_shims") or (x.get("native") or {}).get("foreign_shims"):
            flags.append("<li><strong>Foreign FFI shims:</strong> links external C or Rust code (treated as an axiom by Rattle).</li>")
        if audit.get("has_rust_dialect"):
            flags.append("<li><strong>Rust dialect:</strong> uses <code>#![dialect(Rust)]</code> or <code>.rs</code> files.</li>")
        if audit.get("holes"):
            flags.append(f"<li><strong>Open holes (?):</strong> {audit['holes']} detected in sampled <code>.antt</code> files.</li>")
        if not flags and tier != "not-applicable":
            flags.append("<li>No <code>proved = False</code>, <code>unproved</code> lists, foreign shims or AnTT axioms detected statically.</li>")

        folders = [name for name, key in (("specs/", "has_specs"), ("proofs/", "has_proofs"), ("lemmas/", "has_lemmas")) if audit.get(key)]
        passport_html = f"""<section class="panel">
  <h2>Verification passport &middot; static audit</h2>
  <div class="badges">
    <span class="badge tier-{h(tier)}">{h(TIERS.get(tier, tier))}</span>
    {"".join(f'<span class="badge kind-pill">{f}</span>' for f in folders)}
  </div>
  <div class="passport-grid">
    <div class="pstat"><strong>{audit.get('rt_files', 0)}</strong><span>.rt files</span></div>
    <div class="pstat"><strong>{audit.get('rs_dialect_files', 0)}</strong><span>Rust-dialect .rs</span></div>
    <div class="pstat"><strong>{audit.get('antt_files', 0)}</strong><span>.antt files</span></div>
    <div class="pstat"><strong>{audit.get('bazel_files', 0)}</strong><span>BUILD files</span></div>
    <div class="pstat"><strong>{audit.get('contract_clauses', 0)}</strong><span>Sampled clauses</span></div>
  </div>
  <h3>Trust assumptions &amp; notes</h3>
  <ul>{"".join(flags)}</ul>
</section>"""

    compat_html = ""
    c_linux = ((x.get("compat") or {}).get("linux"))
    if c_linux:
        detail = f"<p><code>{h(c_linux['detail'])}</code></p>" if c_linux.get("detail") else ""
        reason = f"<p>{h(c_linux['reason'])}</p>" if c_linux.get("reason") else ""
        stage = f"<dt>Stage</dt><dd><code>{h(c_linux.get('stage'))}</code></dd>" if c_linux.get("stage") else ""
        toolchain = f"<dt>Toolchain</dt><dd><code>{h(c_linux.get('toolchain'))}</code></dd>" if c_linux.get("toolchain") else ""
        compat_html = f"""<section class="panel">
  <h2>CI build &amp; proof check &middot; Linux x86-64</h2>
  <dl class="kv"><dt>Status</dt><dd><span class="badge st-{h(c_linux['status'])}">{h(c_linux['status'])}</span></dd>{stage}{toolchain}</dl>
  {detail}{reason}
</section>"""

    tag_hist = (tags_doc.get("entries") or {}).get(x["id"]) or {}
    tags_html = ""
    if tag_hist:
        rows = "".join(
            f"<tr><td><code>{h(t)}</code></td><td><code>{h(rec.get('commit', '')[:10])}</code></td><td>{h(rec.get('date') or rec.get('first_seen') or '')}</td></tr>"
            for t, rec in list(tag_hist.items())[:12]
        )
        tags_html = f"""<section class="panel">
  <h2>Tag history</h2>
  <div class="table-wrap"><table><thead><tr><th>Tag</th><th>Commit</th><th>Date</th></tr></thead><tbody>{rows}</tbody></table></div>
</section>"""

    similar = find_similar(x, entries)
    sim_html = ""
    if similar:
        sim_html = f"""<section class="panel">
  <h2>Related projects</h2>
  <div class="results compact">{"".join(row_html(o, "../../", ref_time, compact=True) for o in similar)}</div>
</section>"""

    swh = (swh_doc.get("entries") or {}).get(x["id"])
    swh_row = ""
    if swh and swh.get("status") == "archived" and swh.get("snapshot"):
        swh_url = f"https://archive.softwareheritage.org/browse/snapshot/{swh['snapshot']}/directory/"
        swh_row = f'<dt>Archive</dt><dd><a href="{h(swh_url)}">Software Heritage</a> ({h(swh.get("last_visit", "")[:10])})</dd>'

    owner_link = f'<a href="../../u/{h(owner.lower())}/">{h(owner)}</a>' if owner else "N/A"
    fork_row = f"<dt>Fork changes</dt><dd>{h(x['upstream_fork'])}</dd>" if x.get("upstream_fork") else ""
    plats = ", ".join(x["platforms"]) if x["platforms"] else "unstated"
    badge_md = f"[![Rattle Index]({SITE}/badge/{x['id']}.svg)]({SITE}/e/{x['id']}/)"
    tier_badge = f'<span class="badge tier-{h(tier)}">{h(TIERS.get(tier, tier))}</span>' if tier != "not-applicable" else ""

    body = f"""
{crumbs('<a href="../../">Catalog</a>', f'<a href="../../c/{h(x["category"])}/">{h(cat["title"])}</a>', h(x['name']))}
<header class="entry-head">
  <div class="badges">{eco_badge(x)}<span class="badge kind-pill">{h(KINDS.get(x['kind'], x['kind']))}</span>{tier_badge}</div>
  <h1>{h(x['name'])}</h1>
  <p class="entry-owner">by {owner_link} &middot; <a href="../../c/{h(x['category'])}/">{h(cat['title'])}</a></p>
  <p class="lead">{h(x['description'])}</p>
  <div class="tags">{"".join(f'<span class="tag">{h(t)}</span>' for t in x['tags'])}</div>
  <div class="actions">
    <a class="btn primary" href="{h(x['url'])}">Open repository</a>
    <a class="btn" href="{SOURCE}/edit/main/entries/{h(x['id'])}.toml">Edit entry</a>
  </div>
</header>

<div class="detail-grid">
  <div>
    {snippet_html}
    {passport_html}
    {compat_html}
    {tags_html}
    {sim_html}
  </div>
  <aside>
    <section class="panel">
      <h2>Details</h2>
      <dl class="kv">
        <dt>Owner</dt><dd>{owner_link}</dd>
        <dt>Category</dt><dd><a href="../../c/{h(x['category'])}/">{h(cat['title'])}</a></dd>
        <dt>Stars</dt><dd>{x['stars'] if x['stars'] is not None else 'N/A'}</dd>
        <dt>License</dt><dd>{h(x['license'] or 'unknown')}</dd>
        <dt>Latest tag</dt><dd>{h(x['latest_tag'] or 'untagged')}</dd>
        <dt>Last commit</dt><dd>{h((x['last_commit'] or '')[:10] or 'N/A')}</dd>
        <dt>Platforms</dt><dd>{h(plats)}</dd>
        <dt>Foreign shims</dt><dd>{'yes' if x['native']['foreign_shims'] else 'no'}</dd>
        {fork_row}
        {swh_row}
      </dl>
    </section>
    <section class="panel">
      <h2>README badge</h2>
      <p><img src="../../badge/{h(x['id'])}.svg" alt="Rattle Index badge"></p>
      <div class="snippet-box">
        <button type="button" class="copy" data-copy="{h(badge_md)}">Copy</button>
        <pre><code>{h(badge_md)}</code></pre>
      </div>
    </section>
  </aside>
</div>
"""
    return page_shell("../../", f"{x['name']} | Rattle Index", body, desc=x["description"], path=f"/e/{x['id']}/")


def page_head(title, text, eyebrow=None):
    eb = f'<p class="eyebrow">{eyebrow}</p>' if eyebrow else ""
    return f'<section class="hero">{eb}<h1>{title}</h1><p>{text}</p></section>'


ECO_OPTS = '<option value="">All ecosystems</option><option value="rattle">Rattle</option><option value="antt">AnTT</option><option value="both">Rattle + AnTT</option>'


def verification_page(entries):
    rows = []
    for x in entries:
        a = x.get("audit") or {}
        tier = tier_of(x)
        assumptions = []
        if a.get("proved_false_targets"):
            assumptions.append(f"proved=False ({len(a['proved_false_targets'])})")
        if a.get("unproved_modules"):
            assumptions.append(f"unproved ({len(a['unproved_modules'])})")
        if a.get("axioms"):
            assumptions.append(f"axioms ({len(a['axioms'])})")
        if a.get("has_foreign_shims") or (x.get("native") or {}).get("foreign_shims"):
            assumptions.append("foreign shims")
        if a.get("has_rust_dialect"):
            assumptions.append("Rust dialect")
        text = f"{x['name']} {x['id']} {x['description']} {' '.join(x['tags'])} {tier}"
        rows.append(
            f'<tr data-text="{h(text)}" data-eco="{h(x["ecosystem"])}" data-tier="{h(tier)}" data-kind="{h(x["kind"])}">'
            f'<td><a href="../e/{h(x["id"])}/"><strong>{h(x["name"])}</strong></a></td>'
            f"<td>{eco_badge(x)}</td>"
            f'<td><span class="badge tier-{h(tier)}">{h(TIERS.get(tier, tier))}</span></td>'
            f'<td class="n">{a.get("rt_files", 0)} / {a.get("antt_files", 0)}</td>'
            f'<td class="n">{a.get("contract_clauses", 0)}</td>'
            f'<td>{h(", ".join(assumptions) or "none detected")}</td>'
            f"</tr>"
        )
    tier_opts = "".join(f'<option value="{k}">{v}</option>' for k, v in TIERS.items())
    kind_opts = "".join(f'<option value="{k}">{v}</option>' for k, v in KINDS.items())
    body = f"""
{page_head("Verification Matrix", "Static audit of Rattle and AnTT repositories: detects <code>proved = False</code>, <code>unproved</code> module lists, foreign FFI shims, Rust dialect usage, AnTT axioms and contract clauses without running the compiler.", "Static audit")}
<section class="controls">
  <div class="search-row">
    <input id="vq" type="search" placeholder="Filter by project, tag or assumption" aria-label="Filter">
    <select id="ve" aria-label="Ecosystem">{ECO_OPTS}</select>
    <select id="vt" aria-label="Tier"><option value="">All tiers</option>{tier_opts}</select>
    <select id="vk" aria-label="Kind"><option value="">All kinds</option>{kind_opts}</select>
    <span id="verif-table-count" class="count">{len(entries)} entries</span>
  </div>
</section>
<div class="table-wrap">
  <table id="verif-table">
    <thead><tr><th>Project</th><th>Ecosystem</th><th>Static tier</th><th class="n">.rt / .antt</th><th class="n">Clauses</th><th>Assumptions / notes</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
"""
    return page_shell("../", "Verification Matrix | Rattle Index", body, active="verification", path="/verification/")


def compat_page(entries, compat_doc):
    tc = compat_doc.get("toolchain") or "not yet run"
    ran = compat_doc.get("ran_at") or "never"
    rows = []
    for x in entries:
        c = (x.get("compat") or {}).get("linux") or {}
        st = c.get("status") or "untested"
        detail = c.get("detail") or c.get("reason") or ""
        text = f"{x['name']} {x['id']} {st} {detail}"
        rows.append(
            f'<tr data-text="{h(text)}" data-eco="{h(x["ecosystem"])}" data-st="{h(st)}" data-kind="{h(x["kind"])}">'
            f'<td><a href="../e/{h(x["id"])}/"><strong>{h(x["name"])}</strong></a></td>'
            f"<td>{eco_badge(x)}</td>"
            f'<td>{h(KINDS.get(x["kind"], x["kind"]))}</td>'
            f'<td><span class="badge st-{h(st)}">{h(st)}</span></td>'
            f'<td><code>{h(c.get("stage") or "")}</code></td>'
            f'<td>{h(detail[:160])}</td>'
            f"</tr>"
        )
    body = f"""
{page_head("Build &amp; Proof Compatibility", f"Automated Linux x86-64 checks using a precompiled Rattle toolchain and AnTT checker. Toolchain <code>{h(tc)}</code>, last run <code>{h(ran)}</code>.", "Continuous integration")}
<section class="controls">
  <div class="search-row">
    <input id="cq" type="search" placeholder="Filter compatibility results" aria-label="Filter">
    <select id="ce" aria-label="Ecosystem">{ECO_OPTS}</select>
    <select id="cs" aria-label="Status"><option value="">All statuses</option><option value="proved">proved</option><option value="axioms">axioms</option><option value="code">code</option><option value="fail">fail</option><option value="timeout">timeout</option><option value="skip">skip</option><option value="untested">untested</option></select>
    <span id="compat-table-count" class="count">{len(entries)} entries</span>
  </div>
</section>
<div class="table-wrap">
  <table id="compat-table">
    <thead><tr><th>Project</th><th>Ecosystem</th><th>Kind</th><th>Linux x86-64</th><th>Stage</th><th>Detail / reason</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
"""
    return page_shell("../", "Compatibility | Rattle Index", body, active="compat", path="/compat/")


def category_page(c, entries, ref_time):
    items = [x for x in entries if x["category"] == c["id"]]
    body = f"""
{crumbs('<a href="../../">Catalog</a>', h(c['title']))}
{page_head(h(c['title']), f"{h(c['scope'])} {len(items)} projects.", "Category")}
<div class="results">{"".join(row_html(x, "../../", ref_time) for x in items)}</div>
"""
    return page_shell("../../", f"{c['title']} | Rattle Index", body, desc=c["scope"], path=f"/c/{c['id']}/")


def collect_authors(entries):
    by_owner = {}
    for x in entries:
        o = owner_of(x)
        if not o:
            continue
        rec = by_owner.setdefault(o.lower(), {"name": o, "entries": [], "stars": 0})
        rec["entries"].append(x)
        rec["stars"] += x["stars"] or 0
    return sorted(by_owner.values(), key=lambda g: (-len(g["entries"]), -g["stars"], g["name"].lower()))


def authors_page(authors):
    rows = "".join(
        f'<tr data-text="{h(g["name"])}">'
        f'<td><a href="{h(g["name"].lower())}/"><strong>{h(g["name"])}</strong></a></td>'
        f'<td class="n">{len(g["entries"])}</td>'
        f'<td class="n">{g["stars"]}</td>'
        f'<td>{", ".join(h(x["name"]) for x in g["entries"][:4])}</td></tr>'
        for g in authors
    )
    body = f"""
{page_head("Authors &amp; Organizations", f"{len(authors)} contributors building in Rattle and AnTT.", "Directory")}
<section class="controls"><div class="search-row"><input id="aq" type="search" placeholder="Filter authors" aria-label="Filter authors"><span id="authors-table-count" class="count">{len(authors)} entries</span></div></section>
<div class="table-wrap"><table id="authors-table"><thead><tr><th>Author</th><th class="n">Projects</th><th class="n">Total stars</th><th>Notable projects</th></tr></thead><tbody>{rows}</tbody></table></div>
"""
    return page_shell("../", "Authors | Rattle Index", body, active="authors", path="/u/")


def author_page(g, ref_time):
    body = f"""
{crumbs('<a href="../../">Catalog</a>', '<a href="../">Authors</a>', h(g['name']))}
{page_head(h(g['name']), f"{len(g['entries'])} indexed project(s), {g['stars']} total GitHub stars.", "Author")}
<div class="results">{"".join(row_html(x, "../../", ref_time) for x in g['entries'])}</div>
"""
    return page_shell("../../", f"{g['name']} | Rattle Index", body, path=f"/u/{g['name'].lower()}/")


def stats_page(cats, entries, authors):
    tier_counts = {}
    eco_counts = {}
    lic_counts = {}
    cat_counts = {}
    for x in entries:
        t = tier_of(x)
        tier_counts[t] = tier_counts.get(t, 0) + 1
        eco_counts[x["ecosystem"]] = eco_counts.get(x["ecosystem"], 0) + 1
        lic = x["license"] or "unknown"
        lic_counts[lic] = lic_counts.get(lic, 0) + 1
        cat_counts[x["category"]] = cat_counts.get(x["category"], 0) + 1
    total = max(1, len(entries))

    def table(head, pairs, ok=()):
        top = max([v for _, v in pairs] or [1])
        rows = "".join(
            f'<tr><td>{h(k)}</td><td class="n">{v}</td><td class="n">{100 * v / total:.0f}%</td>'
            f'<td style="width:38%"><div class="meter{" ok" if k in ok else ""}"><i style="width:{100 * v / top:.1f}%"></i></div></td></tr>'
            for k, v in pairs
        )
        return f'<div class="table-wrap"><table><thead><tr><th>{head}</th><th class="n">Count</th><th class="n">Share</th><th></th></tr></thead><tbody>{rows}</tbody></table></div>'

    tiers = [(TIERS.get(k, k), v) for k, v in sorted(tier_counts.items(), key=lambda kv: -kv[1])]
    ecos = [(ECOS.get(k, k), v) for k, v in sorted(eco_counts.items(), key=lambda kv: -kv[1])]
    lics = sorted(lic_counts.items(), key=lambda kv: -kv[1])[:8]
    cat_titles = {c["id"]: c["title"] for c in cats}
    catp = [(cat_titles.get(k, k), v) for k, v in sorted(cat_counts.items(), key=lambda kv: -kv[1])]
    body = f"""
{page_head("Ecosystem Statistics", f"Snapshot of {len(entries)} indexed projects across {len(authors)} authors.", "Statistics")}
<div class="detail-grid even">
  <div>
    <section class="panel"><h2>By verification tier</h2>{table("Tier", tiers, ok=(TIERS["end-to-end"], TIERS["antt-proved"]))}</section>
    <section class="panel"><h2>By ecosystem</h2>{table("Ecosystem", ecos)}</section>
    <section class="panel"><h2>Top licenses</h2>{table("License", lics)}</section>
  </div>
  <div>
    <section class="panel"><h2>By category</h2>{table("Category", catp)}</section>
  </div>
</div>
"""
    return page_shell("../", "Statistics | Rattle Index", body, active="stats", path="/stats/")


def about_page(entries):
    body = f"""
{page_head("About Rattle Index", "A links-only, open-data catalog for the Rattle programming language and AnTT proof assistant.", "About")}
<div class="detail-grid">
  <div>
    <section class="panel">
      <h2>Principles</h2>
      <ul>
        <li><strong>Links only:</strong> the index never mirrors, hosts or vendors third-party code.</li>
        <li><strong>Verification transparency:</strong> every repository is statically audited for <code>proved = False</code>, <code>unproved</code> module lists, foreign FFI shims and AnTT axioms.</li>
        <li><strong>Original descriptions:</strong> every description is written in our own words and verified against GitHub descriptions.</li>
        <li><strong>Machine readable:</strong> all {len(entries)} entries are exported as <a href="../index.json">index.json</a>, <a href="../llms.txt">llms.txt</a> and Atom feeds.</li>
      </ul>
    </section>
    <section class="panel">
      <h2>Contributing</h2>
      <p>Add a TOML file under <code>entries/</code> or open an issue on <a href="{SOURCE}">GitHub</a>. See <a href="{SOURCE}/blob/main/CONTRIBUTING.md">CONTRIBUTING.md</a>.</p>
    </section>
  </div>
  <aside>
    <section class="panel">
      <h2>Data endpoints</h2>
      <dl class="kv">
        <dt>Catalog</dt><dd><a href="../index.json">index.json</a></dd>
        <dt>LLM digest</dt><dd><a href="../llms.txt">llms.txt</a></dd>
        <dt>New entries</dt><dd><a href="../feed.xml">feed.xml</a></dd>
        <dt>Releases</dt><dd><a href="../releases.xml">releases.xml</a></dd>
      </dl>
    </section>
  </aside>
</div>
"""
    return page_shell("../", "About | Rattle Index", body, active="about", path="/about/")


def badge_svg(x):
    tier = tier_of(x)
    right = TIERS.get(tier, tier) if tier != "not-applicable" else ECOS.get(x["ecosystem"], x["ecosystem"])
    color = TIER_COLORS.get(tier, "#6a7079")
    lw = 82
    rw = max(56, len(right) * 7 + 16)
    tw = lw + rw
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}" height="20" role="img" aria-label="rattle-index: {h(right)}">'
        f'<rect width="{lw}" height="20" fill="#1e2124"/>'
        f'<rect x="{lw}" width="{rw}" height="20" fill="{color}"/>'
        f'<rect width="3" height="20" fill="#d14d2b"/>'
        f'<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,sans-serif" font-size="11">'
        f'<text x="{lw / 2 + 1.5:.1f}" y="14">rattle-index</text>'
        f'<text x="{lw + rw / 2:.1f}" y="14">{h(right)}</text>'
        f"</g></svg>"
    )


def build_search_json(entries, ref_time):
    items = []
    for x in entries:
        items.append({
            "id": x["id"],
            "n": x["name"],
            "o": owner_of(x) or "",
            "ec": x["ecosystem"],
            "k": x["kind"],
            "c": x["category"],
            "t": x["tags"],
            "d": x["description"],
            "r": bool(x["repo"]),
            "s": x["stars"] or 0,
            "up": (x["last_commit"] or "")[:10],
            "ag": ago(x["last_commit"], ref_time),
            "tg": x["latest_tag"] or "",
            "lc": x["license"] or "",
            "av": x["available"],
            "ar": x["archived"],
            "fs": x["native"]["foreign_shims"],
            "tr": (x.get("audit") or {}).get("tier") or "not-applicable",
            "cs": ((x.get("compat") or {}).get("linux") or {}).get("status") or "",
            "sn": (x.get("build") or {}).get("snippet") or "",
        })
    return json.dumps({"entries": items}, separators=(",", ":"), ensure_ascii=False)


def llms_txt(cats, entries, at):
    lines = [
        "# Rattle Index",
        "",
        f"> Links-only catalog of {len(entries)} projects for the Rattle programming language and AnTT proof assistant.",
        f"> Updated {at}. Full JSON: {SITE}/index.json",
        "",
        "## Endpoints",
        f"- {SITE}/index.json: Complete machine-readable catalog",
        f"- {SITE}/llms-full.txt: Full text listing with Bazel/AnTT usage snippets and static audit",
        f"- {SITE}/verification/: Static verification matrix",
        "",
        "## Categories",
    ]
    by_cat = {}
    for x in entries:
        by_cat.setdefault(x["category"], []).append(x)
    for c in cats:
        items = by_cat.get(c["id"], [])
        if items:
            lines.append(f"- [{c['title']}]({SITE}/c/{c['id']}/) ({len(items)}): {c['scope']}")
    return "\n".join(lines) + "\n"


def llms_full_txt(cats, entries, at):
    lines = [f"# Rattle Index (full text, {len(entries)} entries, generated {at})", ""]
    for x in entries:
        tier = (x.get("audit") or {}).get("tier") or "not-applicable"
        lines += [
            f"## {x['name']} ({x['id']})",
            f"- URL: {x['url']}",
            f"- Ecosystem: {x['ecosystem']} | Kind: {x['kind']} | Category: {x['category']} | Tier: {tier}",
            f"- Stars: {x['stars']} | License: {x['license']} | Tags: {', '.join(x['tags'])}",
            f"- Description: {x['description']}",
        ]
        sn = (x.get("build") or {}).get("snippet")
        if sn:
            lines += ["- Usage snippet:", "```", sn, "```"]
        lines.append("")
    return "\n".join(lines)


def atom_feed(filename, title, subtitle, items, at):
    entries_xml = []
    for x, updated in items[:40]:
        tier = (x.get("audit") or {}).get("tier") or "not-applicable"
        entries_xml.append(
            f"  <entry>\n"
            f"    <id>{h(x['page'])}</id>\n"
            f"    <title>{h(x['name'])} ({h(x['ecosystem'])} / {h(TIERS.get(tier, tier))})</title>\n"
            f"    <link href=\"{h(x['page'])}\"/>\n"
            f"    <updated>{h(updated)}</updated>\n"
            f"    <summary>{h(x['description'])}</summary>\n"
            f"  </entry>"
        )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<feed xmlns="http://www.w3.org/2005/Atom">\n'
        f"  <id>{SITE}/{filename}</id>\n"
        f"  <title>{h(title)}</title>\n"
        f"  <subtitle>{h(subtitle)}</subtitle>\n"
        f"  <link href=\"{SITE}/{filename}\" rel=\"self\"/>\n"
        f"  <link href=\"{SITE}/\"/>\n"
        f"  <updated>{at}</updated>\n"
        + "\n".join(entries_xml)
        + "\n</feed>\n"
    )


def sitemap_xml(cats, entries, authors):
    urls = [f"{SITE}/", f"{SITE}/verification/", f"{SITE}/compat/", f"{SITE}/u/", f"{SITE}/stats/", f"{SITE}/about/"]
    urls += [f"{SITE}/c/{c['id']}/" for c in cats]
    urls += [f"{SITE}/e/{x['id']}/" for x in entries]
    urls += [f"{SITE}/u/{g['name'].lower()}/" for g in authors]
    body = "\n".join(f"  <url><loc>{h(u)}</loc></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}\n</urlset>\n'


def write_site(out_dir, cats, entries, compat_doc, tags_doc, swh_doc, index_text, ref_time, at):
    out = pathlib.Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    (out / "badge").mkdir(parents=True)
    shutil.copy2(ROOT / "web" / "style.css", out / "assets" / "style.css")
    shutil.copy2(ROOT / "web" / "app.js", out / "assets" / "app.js")
    shutil.copy2(ROOT / "web" / "favicon.svg", out / "assets" / "favicon.svg")
    for mark in ("rattle-mark.svg", "rattle-mark-inverse.svg", "rattle-mark-mono.svg"):
        shutil.copy2(ROOT / "art" / mark, out / "assets" / mark)
    if (ROOT / "schema").exists():
        shutil.copytree(ROOT / "schema", out / "schema")

    cats_by_id = {c["id"]: c for c in cats}
    authors = collect_authors(entries)

    (out / ".nojekyll").write_text("", encoding="utf-8")
    (out / "index.json").write_text(index_text, encoding="utf-8")
    (out / "search.json").write_text(build_search_json(entries, ref_time), encoding="utf-8")
    (out / "llms.txt").write_text(llms_txt(cats, entries, at), encoding="utf-8")
    (out / "llms-full.txt").write_text(llms_full_txt(cats, entries, at), encoding="utf-8")
    (out / "index.html").write_text(home_page(cats, entries, ref_time), encoding="utf-8")
    (out / "404.html").write_text(
        page_shell("/", "Not found | Rattle Index", '<div class="empty"><h1>404</h1><p>Page not found. <a href="/">Return to the catalog</a>.</p></div>'),
        encoding="utf-8",
    )

    for rel, content in [
        ("verification/index.html", verification_page(entries)),
        ("compat/index.html", compat_page(entries, compat_doc)),
        ("u/index.html", authors_page(authors)),
        ("stats/index.html", stats_page(cats, entries, authors)),
        ("about/index.html", about_page(entries)),
    ]:
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    for c in cats:
        p = out / "c" / c["id"] / "index.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(category_page(c, entries, ref_time), encoding="utf-8")

    for g in authors:
        p = out / "u" / g["name"].lower() / "index.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(author_page(g, ref_time), encoding="utf-8")

    for x in entries:
        p = out / "e" / x["id"] / "index.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(entry_page(x, cats_by_id, entries, ref_time, tags_doc, swh_doc), encoding="utf-8")
        (out / "badge" / f"{x['id']}.svg").write_text(badge_svg(x), encoding="utf-8")

    newest = sorted([(x, x["created"] or at) for x in entries], key=lambda t: t[1], reverse=True)
    releases = sorted([(x, x["last_commit"] or at) for x in entries if x["latest_tag"]], key=lambda t: t[1], reverse=True)
    (out / "feed.xml").write_text(atom_feed("feed.xml", "Rattle Index: new projects", "Newly listed Rattle and AnTT projects", newest, at), encoding="utf-8")
    (out / "releases.xml").write_text(atom_feed("releases.xml", "Rattle Index: releases", "Tagged Rattle and AnTT projects", releases, at), encoding="utf-8")
    (out / "sitemap.xml").write_text(sitemap_xml(cats, entries, authors), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", help="output directory for the static site (e.g. _site)")
    a = ap.parse_args()

    at = now_utc()
    cats, entries, meta_doc, audit_doc, compat_doc, _, tags_doc, swh_doc = load_all()
    ref_time = meta_doc.get("fetched_at") or at
    index_text = write_index_json(cats, entries, meta_doc, audit_doc, compat_doc, at)
    write_readme(cats, entries, audit_doc, compat_doc, at)
    if a.site:
        write_site(a.site, cats, entries, compat_doc, tags_doc, swh_doc, index_text, ref_time, at)
    print(f"built {len(entries)} entries (README.md, index.json{', ' + a.site if a.site else ''})")


if __name__ == "__main__":
    main()
