"""Validate entries/*.toml, data/meta.json and data/audit.json.

    python scripts/validate.py
    python scripts/validate.py --strict a,b
    python scripts/validate.py --strict ''
"""

import argparse
import json
import os
import pathlib
import re
import sys
import tomllib

import jsonschema

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from entries import ROOT, load_audit, load_entries  # noqa: E402

RUN = 6


def shingles(text, n=RUN):
    """Return all n-word lowercase shingles from text for copy detection."""
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


def build_mismatches(e, a):
    """Compare an entry's [build] table with what the audit found in the repository at the audited ref."""
    b = e.get("build") or {}
    if b.get("system") != "bazel" or not a or a.get("source") is None:
        return []
    out = []
    roots = a.get("module_roots") or []
    subdir = (b.get("subdir") or "").strip("/")
    in_tree = (b.get("in_tree") or "").strip("/")
    at = f" (at {a['ref']})" if a.get("ref") else ""
    style = a.get("label_style")
    if in_tree:
        if subdir in roots:
            out.append(f"build.in_tree is set but {subdir or 'the repository root'} has its own MODULE.bazel{at}")
    elif roots and subdir not in roots:
        where = f"build.subdir {subdir!r}" if subdir else "the repository root"
        shown = ", ".join(repr(r) if r else "'' (root)" for r in roots[:4])
        out.append(f"no MODULE.bazel in {where}{at}; it is in: {shown}")
    elif not roots and style != "external":
        out.append(f"build.system is bazel but the repository has no MODULE.bazel{at}; if it builds inside an "
                   "anthropics/rattle checkout, set build.in_tree to where it goes there")
    if b.get("module") and a.get("module_name") and b["module"] != a["module_name"]:
        out.append(f"build.module {b['module']!r} but MODULE.bazel names {a['module_name']!r}{at}")

    found = set(a.get("rattle_targets") or [])
    if not found or (roots and not in_tree and subdir not in roots):
        return out
    missing = []
    for t in b.get("targets") or []:
        if t.endswith(("/...", ":all")):
            continue
        rel = t
        if in_tree:
            if not (t.startswith(f"//{in_tree}:") or t.startswith(f"//{in_tree}/")):
                missing.append(t)
                continue
            rel = "//" + t[len(in_tree) + 2:].lstrip("/")
        if rel not in found:
            missing.append(t)
    if missing:
        shown = sorted(found, key=lambda t: (t.startswith("///"), len(t)))[:4]
        if in_tree:
            shown = [f"//{in_tree}" + ("/" + t[2:] if not t.startswith("//:") else t[2:]) for t in shown]
        out.append(f"build.targets {missing} not found{at}; the repository has e.g. {shown}")
    return out


def main():
    ap = argparse.ArgumentParser(description="Validate entries/*.toml and data/*.json.")
    ap.add_argument(
        "--strict",
        metavar="IDS",
        default=None,
        help="comma-separated entry ids whose GitHub-fetched checks fail; omitted: all, '': none.",
    )
    a = ap.parse_args()
    strict = None if a.strict is None else {i.strip() for i in a.strict.split(",") if i.strip()}
    errors, warnings, downgraded = [], [], []

    def fetched_problem(stems, msg):
        if strict is None or strict & set(stems):
            errors.append(msg)
        else:
            downgraded.append(msg)

    entry_schema = json.loads((ROOT / "schema" / "entry.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(entry_schema)

    with (ROOT / "schema" / "categories.toml").open("rb") as f:
        cat_ids = [c["id"] for c in tomllib.load(f)["category"]]
    enum = entry_schema["properties"]["category"]["enum"]
    if sorted(cat_ids) != sorted(enum):
        errors.append(
            f"schema/categories.toml and entry.schema.json category enum differ: "
            f"{sorted(set(cat_ids) ^ set(enum))}"
        )

    meta = {}
    meta_path = ROOT / "data" / "meta.json"
    if meta_path.exists():
        doc = json.loads(meta_path.read_text(encoding="utf-8"))
        meta_schema = json.loads((ROOT / "schema" / "meta.schema.json").read_text(encoding="utf-8"))
        for err in jsonschema.Draft202012Validator(meta_schema).iter_errors(doc):
            errors.append(f"data/meta.json: {'/'.join(map(str, err.absolute_path))}: {err.message}")
        meta = doc.get("entries", {})

    audit_path = ROOT / "data" / "audit.json"
    if audit_path.exists():
        adoc = json.loads(audit_path.read_text(encoding="utf-8"))
        audit_schema = json.loads((ROOT / "schema" / "audit.schema.json").read_text(encoding="utf-8"))
        for err in jsonschema.Draft202012Validator(audit_schema).iter_errors(adoc):
            errors.append(f"data/audit.json: {'/'.join(map(str, err.absolute_path))}: {err.message}")

    entries = load_entries()
    audit = load_audit()
    repos = {}
    for stem, (path, e) in entries.items():
        rel = path.relative_to(ROOT).as_posix()
        for err in sorted(validator.iter_errors(e), key=lambda x: list(x.absolute_path)):
            where = "/".join(map(str, err.absolute_path)) or "(top)"
            errors.append(f"{rel}: {where}: {err.message}")
        if e.get("id") != stem:
            errors.append(f"{rel}: id {e.get('id')!r} must equal the file name {stem!r}")

        build = e.get("build") or {}
        if build.get("system") == "bazel" and not (build.get("module") or build.get("targets")):
            warnings.append(f"{rel}: build.system is bazel but neither build.module nor build.targets is set")
        if build.get("system") == "antt" and not build.get("mount"):
            warnings.append(f"{rel}: build.system is antt but build.mount is not set")

        for msg in build_mismatches(e, audit.get(stem)):
            fetched_problem((stem,), f"{rel}: {msg}")

        m = meta.get(stem)
        moved = (m or {}).get("canonical_repo")
        if moved and moved.lower() == (e.get("repo") or "").lower():
            moved = None  # the entry already follows the move; data/meta.json catches up on the next fetch
        for repo, fetched in (((e.get("repo") or "").lower(), False), ((moved or "").lower(), True)):
            if not repo:
                continue
            if repo in repos:
                other_rel, other_stem, other_fetched = repos[repo]
                msg = f"{rel}: repo {repo} is also {other_rel}"
                if fetched or other_fetched:
                    fetched_problem((stem, other_stem), msg)
                else:
                    errors.append(msg)
            repos[repo] = (rel, stem, fetched)
        if moved:
            warnings.append(f"{rel}: repository moved to {moved}; update repo field")
        if m:
            copied = shingles(e.get("description")) & shingles(m.get("upstream_description"))
            if copied:
                fetched_problem(
                    (stem,),
                    f"{rel}: description shares six words in a row with GitHub description: {sorted(copied)[0]!r}",
                )
            if m.get("replaced_by"):
                warnings.append(f"{rel}: repository replaced_by {m['replaced_by']}; check before clearing meta.json")
            elif not m.get("exists"):
                warnings.append(f"{rel}: repository not found")
            elif m.get("license") == "none" and "license_override" not in e:
                warnings.append(f"{rel}: no license (flagged on site)")
        elif meta and e.get("repo"):
            warnings.append(f"{rel}: no fetched metadata yet (run scripts/fetch_meta.py)")

    for w in warnings:
        print(f"warning: {w}")
    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"
    for w in downgraded:
        print(f"::warning::{w}" if in_actions else f"warning: {w}")
    for err in errors:
        print(f"error: {err}")
    print(f"{len(entries)} entries, {len(errors)} errors, {len(warnings) + len(downgraded)} warnings")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
