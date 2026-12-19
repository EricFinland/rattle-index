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
    "end-to-end": "#1b7a4b",
    "antt-proved": "#1b7a4b",
    "with-axioms": "#946200",
    "antt-with-axioms": "#946200",
    "memory-safe": "#0c6980",
    "partial": "#a44d17",
    "unproved": "#555c68",
    "not-applicable": "#555c68",
}

LOGO_SVG = (
    '<svg viewBox="0 0 64 64" aria-hidden="true">'
    '<polygon points="32,4 58,20 58,44 32,60 6,44 6,20" fill="none" stroke="#b84a27" stroke-width="4.5" stroke-linejoin="round"/>'
    '<polygon points="32,14 49,24.5 49,39.5 32,50 15,39.5 15,24.5" fill="rgba(184,74,39,0.12)" stroke="#334ec2" stroke-width="2.8" stroke-linejoin="round"/>'
    '<path d="M22 33.5L29 40.5L43 25" fill="none" stroke="#1b7a4b" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'
    "</svg>"
)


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
        f'  <a href="{SITE}"><img src="https://img.shields.io/badge/site-rattle--index-b84a27?style=flat-square" alt="Site"></a>',
        f'  <a href="index.json"><img src="https://img.shields.io/badge/entries-{n_total}-1a1d22?style=flat-square" alt="Entries"></a>',
        f'  <a href="{SITE}/verification/"><img src="https://img.shields.io/badge/proved%20(static)-{n_proved}-1b7a4b?style=flat-square" alt="Proved"></a>',
        '  <a href="LICENSE"><img src="https://img.shields.io/badge/data-CC0%201.0-334ec2?style=flat-square" alt="CC0 1.0"></a>',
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


def page_shell(root, title, body, desc="", active=None, path=None):
    nav_items = [
        ("home", f"{root}", "Index"),
        ("verification", f"{root}verification/", "Verification"),
        ("compat", f"{root}compat/", "Compatibility"),
        ("authors", f"{root}u/", "Authors"),
        ("stats", f"{root}stats/", "Stats"),
        ("about", f"{root}about/", "About"),
    ]
    nav_html = "".join(
        f'<a href="{href}" class="{"active" if active == key else ""}">{label}</a>'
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
<link rel="stylesheet" href="{root}assets/style.css">
<link rel="alternate" type="application/atom+xml" title="Rattle Index: new entries" href="{SITE}/feed.xml">
<link rel="alternate" type="application/atom+xml" title="Rattle Index: releases" href="{SITE}/releases.xml">
</head>
<body>
<header class="top">
  <div class="wrap top-inner">
    <a class="brand" href="{root}">{LOGO_SVG}<span>Rattle Index</span><span class="sub">Rattle &amp; AnTT</span></a>
    <nav class="nav">{nav_html}<a href="{SOURCE}">GitHub</a></nav>
  </div>
</header>
<main><div class="wrap">{body}</div></main>
<footer class="foot">
  <div class="wrap foot-inner">
    <div>Links-only catalog for Rattle and AnTT. Data CC0 1.0, code MIT.</div>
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


def radio_pill(name, value, label, count=None, checked=False):
    cnt = f" <em>{count}</em>" if count is not None else ""
    chk = " checked" if checked else ""
    return f'<label class="pill-radio"><input type="radio" name="{h(name)}" value="{h(value)}"{chk}><span>{h(label)}{cnt}</span></label>'


def card_html(x, root, ref_time):
    tier = (x.get("audit") or {}).get("tier") or "not-applicable"
    tier_badge = (
        f'<span class="badge tier-{h(tier)}" title="Static verification tier">{h(TIERS.get(tier, tier))}</span>'
        if tier != "not-applicable" else ""
    )
    cs = ((x.get("compat") or {}).get("linux") or {}).get("status")
    compat_badge = (
        f'<span class="badge st-{h(cs)}" title="CI status on Linux x86-64">{h(cs)}</span>'
        if cs and cs != "skip" else ""
    )
    tags = "".join(f'<span class="tag">{h(t)}</span>' for t in x["tags"][:4])
    facts = []
    if not x["available"]:
        facts.append('<span class="flag">unavailable</span>')
    if x["archived"]:
        facts.append('<span class="flag soft">archived</span>')
    if x["stars"] is not None:
        facts.append(f'<span title="GitHub stars">&#9733; {x["stars"]}</span>')
    if x["last_commit"]:
        facts.append(f'<span title="Last commit {h(x["last_commit"][:10])}">{h(ago(x["last_commit"], ref_time))}</span>')
    if x["latest_tag"]:
        facts.append(f'<span>{h(x["latest_tag"])}</span>')
    if x["license"] == "none":
        facts.append('<span class="flag">no license</span>')
    elif x["license"]:
        facts.append(f'<span>{h(x["license"])}</span>')
    snippet = (x.get("build") or {}).get("snippet")
    copy_btn = f'<button type="button" class="copy" data-copy="{h(snippet)}">Copy snippet</button>' if snippet else ""
    owner = owner_of(x) or ""
    return f"""<article class="card">
  <div class="card-head">
    <div>
      <div class="card-title"><a href="{root}e/{h(x['id'])}/">{h(x['name'])}</a></div>
      <span class="card-owner">{h(owner)}</span>
    </div>
    <div class="badges">
      <span class="badge eco-{h(x['ecosystem'])}">{h(ECOS.get(x['ecosystem'], x['ecosystem']))}</span>
      <span class="badge kind-pill">{h(KINDS.get(x['kind'], x['kind']))}</span>
    </div>
  </div>
  <div class="badges">{tier_badge}{compat_badge}</div>
  <p class="card-desc">{h(x['description'])}</p>
  <div class="tags">{tags}</div>
  <div class="card-foot">
    <div class="facts">{"".join(facts)}</div>
    {copy_btn}
  </div>
</article>"""


def home_page(cats, entries, ref_time):
    n_total = len(entries)
    n_rattle = sum(1 for x in entries if x["ecosystem"] in ("rattle", "both"))
    n_antt = sum(1 for x in entries if x["ecosystem"] in ("antt", "both"))
    n_proved = sum(1 for x in entries if (x.get("audit") or {}).get("tier") in ("end-to-end", "antt-proved"))

    eco_counts = {k: sum(1 for x in entries if x["ecosystem"] == k) for k in ECOS}
    tier_counts = {}
    for x in entries:
        t = (x.get("audit") or {}).get("tier") or "not-applicable"
        tier_counts[t] = tier_counts.get(t, 0) + 1
    kind_counts = {k: sum(1 for x in entries if x["kind"] == k) for k in KINDS}
    cat_counts = {}
    for x in entries:
        cat_counts[x["category"]] = cat_counts.get(x["category"], 0) + 1

    eco_pills = radio_pill("eco", "", "All", n_total, True) + "".join(
        radio_pill("eco", k, v, eco_counts[k]) for k, v in ECOS.items() if eco_counts[k]
    )
    tier_order = ["end-to-end", "antt-proved", "with-axioms", "antt-with-axioms", "memory-safe", "partial", "unproved"]
    tier_pills = radio_pill("tier", "", "All", n_total, True) + "".join(
        radio_pill("tier", k, TIERS[k], tier_counts.get(k, 0)) for k in tier_order if tier_counts.get(k, 0)
    )
    kind_pills = radio_pill("kind", "", "All", n_total, True) + "".join(
        radio_pill("kind", k, v, kind_counts[k]) for k, v in KINDS.items() if kind_counts[k]
    )
    cat_pills = radio_pill("cat", "", "All categories", n_total, True) + "".join(
        radio_pill("cat", c["id"], c["title"], cat_counts.get(c["id"], 0))
        for c in cats if cat_counts.get(c["id"], 0)
    )
    initial_cards = "".join(card_html(x, "", ref_time) for x in entries[:24])

    body = f"""
<section class="hero">
  <h1>Rattle &amp; AnTT Index</h1>
  <p>Searchable, statically audited catalog of crates, formal models, proof libraries, toolchains, editor support and programs built for <a href="https://github.com/anthropics/rattle">Rattle</a> and its proof assistant AnTT.</p>
  <div class="kpis">
    <div class="kpi"><strong>{n_total}</strong><span>Indexed projects</span></div>
    <div class="kpi"><strong>{n_rattle}</strong><span>Rattle ecosystem</span></div>
    <div class="kpi"><strong>{n_antt}</strong><span>AnTT proof ecosystem</span></div>
    <div class="kpi"><strong>{n_proved}</strong><span>Proved (no axioms / unproved)</span></div>
  </div>
</section>

<section class="controls">
  <div class="search-row">
    <input id="q" type="search" placeholder="Search crates, formal models, tags, owners (typo-tolerant)..." autocomplete="off">
    <select id="sort" aria-label="Sort by">
      <option value="stars">Sort: Stars</option>
      <option value="updated">Sort: Recently updated</option>
      <option value="tier">Sort: Verification tier</option>
      <option value="name">Sort: Name</option>
    </select>
    <button type="button" class="btn" id="reset">Reset</button>
  </div>
  <div class="filter-group"><span class="filter-label">Ecosystem</span>{eco_pills}</div>
  <div class="filter-group"><span class="filter-label">Verification</span>{tier_pills}</div>
  <div class="filter-group"><span class="filter-label">Kind</span>{kind_pills}</div>
  <div class="checks">
    <label><input type="checkbox" id="has-build"> Has Bazel / AnTT snippet</label>
    <label><input type="checkbox" id="pure"> No foreign shims</label>
    <label><input type="checkbox" id="tagged"> Tagged release</label>
    <label><input type="checkbox" id="licensed"> Open license</label>
  </div>
  <details class="cats">
    <summary>Filter by category</summary>
    <div class="cat-grid">{cat_pills}</div>
  </details>
</section>

<div class="bar">
  <div id="count">{n_total} entries</div>
  <div><a href="verification/">View full verification matrix &rarr;</a></div>
</div>

<div id="cards" class="cards" data-per-page="24">{initial_cards}</div>
<div id="empty" class="empty" hidden>No projects match the current filters.</div>
<div id="pager" class="pager"></div>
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
    tier = audit.get("tier") or "not-applicable"
    build = x.get("build") or {}
    snippet = build.get("snippet")

    snippet_html = ""
    if snippet:
        snippet_html = f"""<div class="panel">
  <h2>How to use ({h(build.get('system'))})</h2>
  <div class="snippet-box">
    <button type="button" class="copy" data-copy="{h(snippet)}">Copy</button>
    <pre><code>{h(snippet)}</code></pre>
  </div>
</div>"""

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
        passport_html = f"""<div class="panel">
  <h2>Verification passport (static audit)</h2>
  <div class="badges">
    <span class="badge tier-{h(tier)}">{h(TIERS.get(tier, tier))}</span>
    {"".join(f'<span class="tag">{f}</span>' for f in folders)}
  </div>
  <div class="passport-grid">
    <div class="pstat"><strong>{audit.get('rt_files', 0)}</strong><span>.rt files</span></div>
    <div class="pstat"><strong>{audit.get('rs_dialect_files', 0)}</strong><span>Rust-dialect .rs</span></div>
    <div class="pstat"><strong>{audit.get('antt_files', 0)}</strong><span>.antt files</span></div>
    <div class="pstat"><strong>{audit.get('bazel_files', 0)}</strong><span>Rattle BUILD files</span></div>
    <div class="pstat"><strong>{audit.get('contract_clauses', 0)}</strong><span>Sampled clauses</span></div>
  </div>
  <h3>Trust assumptions &amp; notes</h3>
  <ul>{"".join(flags)}</ul>
</div>"""

    compat_html = ""
    c_linux = ((x.get("compat") or {}).get("linux"))
    if c_linux:
        detail = f"<p><code>{h(c_linux['detail'])}</code></p>" if c_linux.get("detail") else ""
        reason = f"<p>{h(c_linux['reason'])}</p>" if c_linux.get("reason") else ""
        compat_html = f"""<div class="panel">
  <h2>CI build &amp; proof check (Linux x86-64)</h2>
  <p><span class="badge st-{h(c_linux['status'])}">{h(c_linux['status'])}</span>
     {f"stage: <code>{h(c_linux.get('stage'))}</code>" if c_linux.get('stage') else ""}
     {f"toolchain: <code>{h(c_linux.get('toolchain'))}</code>" if c_linux.get('toolchain') else ""}</p>
  {detail}{reason}
</div>"""

    tag_hist = (tags_doc.get("entries") or {}).get(x["id"]) or {}
    tags_html = ""
    if tag_hist:
        rows = "".join(
            f"<tr><td><code>{h(t)}</code></td><td><code>{h(rec.get('commit', '')[:10])}</code></td><td>{h(rec.get('date') or rec.get('first_seen') or '')}</td></tr>"
            for t, rec in list(tag_hist.items())[:12]
        )
        tags_html = f"""<div class="panel">
  <h2>Tag history</h2>
  <div class="table-wrap"><table><thead><tr><th>Tag</th><th>Commit</th><th>Date</th></tr></thead><tbody>{rows}</tbody></table></div>
</div>"""

    similar = find_similar(x, entries)
    sim_html = ""
    if similar:
        sim_html = f"""<div class="panel">
  <h2>Related projects</h2>
  <div class="cards">{"".join(card_html(o, "../../", ref_time) for o in similar)}</div>
</div>"""

    swh = (swh_doc.get("entries") or {}).get(x["id"])
    swh_row = ""
    if swh and swh.get("status") == "archived" and swh.get("snapshot"):
        swh_url = f"https://archive.softwareheritage.org/browse/snapshot/{swh['snapshot']}/directory/"
        swh_row = f'<dt>Archive</dt><dd><a href="{h(swh_url)}">Software Heritage</a> ({h(swh.get("last_visit", "")[:10])})</dd>'

    owner_link = f'<a href="../../u/{h(owner.lower())}/">{h(owner)}</a>' if owner else "N/A"
    fork_row = f"<dt>Fork changes</dt><dd>{h(x['upstream_fork'])}</dd>" if x.get("upstream_fork") else ""
    plats = ", ".join(x["platforms"]) if x["platforms"] else "unstated"
    badge_md = f"[![Rattle Index]({SITE}/badge/{x['id']}.svg)]({SITE}/e/{x['id']}/)"

    body = f"""
<div class="crumbs"><a href="../../">Index</a> / <a href="../../c/{h(x['category'])}/">{h(cat['title'])}</a> / {h(x['name'])}</div>

<div class="detail-grid">
  <div>
    <div class="panel">
      <div class="badges" style="margin-bottom:10px">
        <span class="badge eco-{h(x['ecosystem'])}">{h(ECOS.get(x['ecosystem'], x['ecosystem']))}</span>
        <span class="badge kind-pill">{h(KINDS.get(x['kind'], x['kind']))}</span>
        {f'<span class="badge tier-{h(tier)}">{h(TIERS.get(tier, tier))}</span>' if tier != "not-applicable" else ""}
      </div>
      <h1 style="margin:0 0 10px;font-size:28px">{h(x['name'])}</h1>
      <p style="font-size:16px;color:var(--ink-2);margin:0 0 14px">{h(x['description'])}</p>
      <div class="tags" style="margin-bottom:16px">{"".join(f'<span class="tag">{h(t)}</span>' for t in x['tags'])}</div>
      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <a class="btn primary" href="{h(x['url'])}">Open repository &rarr;</a>
        <a class="btn" href="{SOURCE}/edit/main/entries/{h(x['id'])}.toml">Edit entry</a>
      </div>
    </div>
    {snippet_html}
    {passport_html}
    {compat_html}
    {tags_html}
    {sim_html}
  </div>
  <aside>
    <div class="panel">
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
    </div>
    <div class="panel">
      <h2>Badge</h2>
      <p><img src="../../badge/{h(x['id'])}.svg" alt="Rattle Index badge"></p>
      <div class="snippet-box">
        <button type="button" class="copy" data-copy="{h(badge_md)}">Copy</button>
        <pre><code>{h(badge_md)}</code></pre>
      </div>
    </div>
  </aside>
</div>
"""
    return page_shell("../../", f"{x['name']} | Rattle Index", body, desc=x["description"], path=f"/e/{x['id']}/")


def verification_page(entries):
    rows = []
    for x in entries:
        a = x.get("audit") or {}
        tier = a.get("tier") or "not-applicable"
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
            f'<td><span class="badge eco-{h(x["ecosystem"])}">{h(ECOS.get(x["ecosystem"], x["ecosystem"]))}</span></td>'
            f'<td><span class="badge tier-{h(tier)}">{h(TIERS.get(tier, tier))}</span></td>'
            f'<td>{a.get("rt_files", 0)} / {a.get("antt_files", 0)}</td>'
            f'<td>{a.get("contract_clauses", 0)}</td>'
            f'<td>{h(", ".join(assumptions) or "none detected")}</td>'
            f"</tr>"
        )
    tier_opts = "".join(f'<option value="{k}">{v}</option>' for k, v in TIERS.items())
    kind_opts = "".join(f'<option value="{k}">{v}</option>' for k, v in KINDS.items())
    body = f"""
<section class="hero">
  <h1>Verification Matrix</h1>
  <p>Static audit of Rattle and AnTT repositories: detects <code>proved = False</code>, <code>unproved</code> module lists, foreign FFI shims, Rust dialect usage, AnTT axioms and contract clauses without running the compiler.</p>
</section>
<section class="controls">
  <div class="search-row">
    <input id="vq" type="search" placeholder="Filter by project, tag or assumption...">
    <select id="ve"><option value="">All ecosystems</option><option value="rattle">Rattle</option><option value="antt">AnTT</option><option value="both">Rattle + AnTT</option></select>
    <select id="vt"><option value="">All tiers</option>{tier_opts}</select>
    <select id="vk"><option value="">All kinds</option>{kind_opts}</select>
    <span id="verif-table-count" style="font-size:13px;color:var(--ink-2)">{len(entries)} entries</span>
  </div>
</section>
<div class="table-wrap">
  <table id="verif-table">
    <thead><tr><th>Project</th><th>Ecosystem</th><th>Static Tier</th><th>.rt / .antt</th><th>Clauses</th><th>Assumptions / notes</th></tr></thead>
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
            f'<td><span class="badge eco-{h(x["ecosystem"])}">{h(ECOS.get(x["ecosystem"], x["ecosystem"]))}</span></td>'
            f'<td>{h(KINDS.get(x["kind"], x["kind"]))}</td>'
            f'<td><span class="badge st-{h(st)}">{h(st)}</span></td>'
            f'<td><code>{h(c.get("stage") or "")}</code></td>'
            f'<td>{h(detail[:160])}</td>'
            f"</tr>"
        )
    body = f"""
<section class="hero">
  <h1>Build &amp; Proof Compatibility</h1>
  <p>Automated Linux x86-64 checks using a precompiled Rattle toolchain and AnTT checker. Last toolchain: <code>{h(tc)}</code> (run: <code>{h(ran)}</code>).</p>
</section>
<section class="controls">
  <div class="search-row">
    <input id="cq" type="search" placeholder="Filter compatibility results...">
    <select id="ce"><option value="">All ecosystems</option><option value="rattle">Rattle</option><option value="antt">AnTT</option><option value="both">Rattle + AnTT</option></select>
    <select id="cs"><option value="">All statuses</option><option value="proved">proved</option><option value="axioms">axioms</option><option value="code">code</option><option value="fail">fail</option><option value="timeout">timeout</option><option value="skip">skip</option><option value="untested">untested</option></select>
    <span id="compat-table-count" style="font-size:13px;color:var(--ink-2)">{len(entries)} entries</span>
  </div>
</section>
<div class="table-wrap">
  <table id="compat-table">
    <thead><tr><th>Project</th><th>Ecosystem</th><th>Kind</th><th>Linux x86-64</th><th>Stage</th><th>Detail / Reason</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
"""
    return page_shell("../", "Compatibility | Rattle Index", body, active="compat", path="/compat/")


def category_page(c, entries, ref_time):
    items = [x for x in entries if x["category"] == c["id"]]
    body = f"""
<div class="crumbs"><a href="../../">Index</a> / {h(c['title'])}</div>
<section class="hero">
  <h1>{h(c['title'])}</h1>
  <p>{h(c['scope'])} ({len(items)} projects)</p>
</section>
<div class="cards">{"".join(card_html(x, "../../", ref_time) for x in items)}</div>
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
        f'<td>{len(g["entries"])}</td>'
        f'<td>{g["stars"]}</td>'
        f'<td>{", ".join(h(x["name"]) for x in g["entries"][:4])}</td></tr>'
        for g in authors
    )
    body = f"""
<section class="hero"><h1>Authors &amp; Organizations</h1><p>{len(authors)} contributors building in Rattle and AnTT.</p></section>
<section class="controls"><div class="search-row"><input id="aq" type="search" placeholder="Filter authors..."></div></section>
<div class="table-wrap"><table id="authors-table"><thead><tr><th>Author</th><th>Projects</th><th>Total stars</th><th>Notable projects</th></tr></thead><tbody>{rows}</tbody></table></div>
"""
    return page_shell("../", "Authors | Rattle Index", body, active="authors", path="/u/")


def author_page(g, ref_time):
    body = f"""
<div class="crumbs"><a href="../../">Index</a> / <a href="../">Authors</a> / {h(g['name'])}</div>
<section class="hero">
  <h1>{h(g['name'])}</h1>
  <p>{len(g['entries'])} indexed project(s), {g['stars']} total GitHub stars.</p>
</section>
<div class="cards">{"".join(card_html(x, "../../", ref_time) for x in g['entries'])}</div>
"""
    return page_shell("../../", f"{g['name']} | Rattle Index", body, path=f"/u/{g['name'].lower()}/")


def stats_page(cats, entries, authors):
    tier_counts = {}
    eco_counts = {}
    lic_counts = {}
    for x in entries:
        t = (x.get("audit") or {}).get("tier") or "not-applicable"
        tier_counts[t] = tier_counts.get(t, 0) + 1
        eco_counts[x["ecosystem"]] = eco_counts.get(x["ecosystem"], 0) + 1
        lic = x["license"] or "unknown"
        lic_counts[lic] = lic_counts.get(lic, 0) + 1

    def table_rows(pairs):
        return "".join(f"<tr><td>{h(k)}</td><td>{v}</td></tr>" for k, v in pairs)

    body = f"""
<section class="hero"><h1>Ecosystem Statistics</h1><p>Snapshot of {len(entries)} indexed projects across {len(authors)} authors.</p></section>
<div class="detail-grid">
  <div class="panel">
    <h2>By verification tier (static audit)</h2>
    <div class="table-wrap"><table><thead><tr><th>Tier</th><th>Count</th></tr></thead><tbody>{table_rows([(TIERS.get(k, k), v) for k, v in sorted(tier_counts.items(), key=lambda kv: -kv[1])])}</tbody></table></div>
  </div>
  <div class="panel">
    <h2>By ecosystem</h2>
    <div class="table-wrap"><table><thead><tr><th>Ecosystem</th><th>Count</th></tr></thead><tbody>{table_rows([(ECOS.get(k, k), v) for k, v in sorted(eco_counts.items(), key=lambda kv: -kv[1])])}</tbody></table></div>
    <h3>Top licenses</h3>
    <div class="table-wrap"><table><thead><tr><th>License</th><th>Count</th></tr></thead><tbody>{table_rows(sorted(lic_counts.items(), key=lambda kv: -kv[1])[:8])}</tbody></table></div>
  </div>
</div>
"""
    return page_shell("../", "Statistics | Rattle Index", body, active="stats", path="/stats/")


def about_page(entries):
    body = f"""
<section class="hero">
  <h1>About Rattle Index</h1>
  <p>A links-only, open-data catalog for the Rattle programming language and AnTT proof assistant.</p>
</section>
<div class="panel">
  <h2>Principles</h2>
  <ul>
    <li><strong>Links only:</strong> the index never mirrors, hosts or vendors third-party code.</li>
    <li><strong>Verification transparency:</strong> every repository is statically audited for <code>proved = False</code>, <code>unproved</code> module lists, foreign FFI shims and AnTT axioms.</li>
    <li><strong>Original descriptions:</strong> every description is written in our own words and verified against GitHub descriptions.</li>
    <li><strong>Machine readable:</strong> all {len(entries)} entries are exported as <a href="../index.json">index.json</a>, <a href="../llms.txt">llms.txt</a> and Atom feeds.</li>
  </ul>
  <h2>Contributing</h2>
  <p>Add a TOML file under <code>entries/</code> or open an issue on <a href="{SOURCE}">GitHub</a>. See <a href="{SOURCE}/blob/main/CONTRIBUTING.md">CONTRIBUTING.md</a>.</p>
</div>
"""
    return page_shell("../", "About | Rattle Index", body, active="about", path="/about/")


def badge_svg(x):
    tier = (x.get("audit") or {}).get("tier") or "not-applicable"
    right = TIERS.get(tier, tier) if tier != "not-applicable" else ECOS.get(x["ecosystem"], x["ecosystem"])
    color = TIER_COLORS.get(tier, "#555c68")
    lw = 82
    rw = max(56, len(right) * 7 + 16)
    tw = lw + rw
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}" height="20" role="img" aria-label="rattle-index: {h(right)}">'
        f'<rect width="{lw}" height="20" rx="3" fill="#1a1d22"/>'
        f'<rect x="{lw}" width="{rw}" height="20" rx="3" fill="{color}"/>'
        f'<rect x="{lw}" width="4" height="20" fill="{color}"/>'
        f'<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,sans-serif" font-size="11">'
        f'<text x="{lw / 2:.1f}" y="14">rattle-index</text>'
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
        page_shell("/", "Not found | Rattle Index", '<div class="empty"><h1>404</h1><p>Page not found. <a href="/">Return to index</a>.</p></div>'),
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
