"""Static verification audit of Rattle and AnTT repositories into data/audit.json.

    python scripts/audit.py [--only id,id] [--force]

Inspects each repository's file tree, MODULE.bazel, BUILD.bazel, antt-project.json and a sample
of .rt/.rs/.antt files via the GitHub API without running the compiler.
"""

import argparse
import base64
import concurrent.futures as cf
import datetime
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import ghapi  # noqa: E402
from entries import ROOT, load_entries, load_meta  # noqa: E402

GITHUB = re.compile(r"^https://github\.com/([^/]+/[^/]+)$")
OUT = ROOT / "data" / "audit.json"

RATTLE_RULE = re.compile(r"\b(rattle_library|rattle_binary|rattle_test)\s*\((.*?)\)", re.S)
RULE_NAME = re.compile(r'\bname\s*=\s*"([^"]+)"')
PROVED_FALSE = re.compile(r"\bproved\s*=\s*False\b")
UNPROVED_LIST = re.compile(r"\bunproved\s*=\s*\[([^\]]*)\]", re.S)
SHIMS_ATTR = re.compile(r"\b(shims\s*=|compile_shims\s*\()")
MODULE_NAME = re.compile(r'\bmodule\s*\([^)]*?\bname\s*=\s*"([^"]+)"', re.S)
QUOTED_STR = re.compile(r'"([^"]+)"')

CONTRACT_CLAUSE = re.compile(r"\b(requires|ensures|invariant|decreases)\s*\{")
RUST_DIALECT = re.compile(r"#!\[dialect\s*\(\s*Rust\s*\)\]")
ANTT_AXIOM = re.compile(r"^\s*axiom\s+([^\s:]+)", re.M)
ANTT_HOLE = re.compile(r"(?<!\S)\?(?!\S)")


def raw_file(full, path, ref):
    res = ghapi.rest(f"repos/{full}/contents/{path}", {"ref": ref})
    if not res or isinstance(res, list) or res.get("encoding") != "base64":
        return None
    return base64.b64decode(res["content"]).decode("utf-8", "replace")


def parse_build_bazel(text):
    """Extract rattle targets, proved=False targets, unproved module names and foreign shims."""
    targets, proved_false, unproved = [], [], []
    has_shims = bool(SHIMS_ATTR.search(text))
    for m in RATTLE_RULE.finditer(text):
        rule_kind, body = m.group(1), m.group(2)
        nm = RULE_NAME.search(body)
        name = nm.group(1) if nm else rule_kind
        if rule_kind == "rattle_test":
            continue
        targets.append(name)
        if PROVED_FALSE.search(body):
            proved_false.append(name)
        um = UNPROVED_LIST.search(body)
        if um:
            unproved.extend(QUOTED_STR.findall(um.group(1)))
    return targets, proved_false, unproved, has_shims


def parse_module_bazel(text):
    m = MODULE_NAME.search(text)
    return m.group(1) if m else None


def parse_antt_project(text):
    try:
        doc = json.loads(text)
    except ValueError:
        return [], [], []
    mounts = sorted((doc.get("mounts") or {}).keys())
    axioms = [str(a) for a in (doc.get("axioms") or [])]
    exts = [str(x) for x in (doc.get("native-extensions") or [])]
    return mounts, axioms, exts


def strip_line_comments(text, prefix):
    return "\n".join(line.split(prefix, 1)[0] for line in text.splitlines())


def classify_tier(entry, info):
    """Infer a static verification tier from build rules, sources, axioms and shims."""
    has_rattle = bool(info["rattle_targets"] or info["rt_files"] > 0 or info["rs_dialect_files"] > 0)
    has_antt = bool(info["antt_files"] > 0 or info["has_antt_project"])

    if entry["kind"] in ("tool", "editor", "fork", "learning-resource") and not info["rattle_targets"] and not has_antt:
        return "not-applicable"

    if has_rattle:
        targets = info["rattle_targets"]
        pfalse = info["proved_false_targets"]
        unproved = info["unproved_modules"]
        if targets and len(pfalse) >= len(targets):
            return "unproved"
        if not targets and (entry.get("build") or {}).get("system") == "rattle-cli":
            return "unproved"
        if pfalse or unproved:
            return "partial"
        if info["has_foreign_shims"] or (entry.get("native") or {}).get("foreign_shims") or info["axioms"]:
            return "with-axioms"
        if info["has_rust_dialect"] and info["contract_clauses"] == 0 and not info["has_specs"] and not info["has_proofs"]:
            return "memory-safe"
        if targets or info["has_specs"] or info["has_proofs"] or info["contract_clauses"] > 0:
            return "end-to-end"
        return "unproved"

    if has_antt:
        return "antt-with-axioms" if info["axioms"] else "antt-proved"

    return "not-applicable"


def empty_audit(stamp=None):
    return {
        "tier": "not-applicable",
        "rt_files": 0,
        "rs_dialect_files": 0,
        "antt_files": 0,
        "bazel_files": 0,
        "has_specs": False,
        "has_proofs": False,
        "has_lemmas": False,
        "has_antt_project": False,
        "has_module_bazel": False,
        "module_name": None,
        "rattle_targets": [],
        "proved_false_targets": [],
        "unproved_modules": [],
        "has_foreign_shims": False,
        "has_rust_dialect": False,
        "axioms": [],
        "native_extensions": [],
        "mounts": [],
        "contract_clauses": 0,
        "holes": 0,
        "head_sha": stamp,
    }


def audit_repo(entry, meta):
    repo_url = (meta or {}).get("canonical_repo") or entry.get("repo") or ""
    m = GITHUB.match(repo_url)
    if not m or not (meta or {}).get("exists", False):
        return None
    stamp = meta.get("last_commit") or None

    # Compiler forks and non-buildable editor/doc repos do not carry standalone crate verdicts.
    if entry["kind"] in ("fork", "editor"):
        return empty_audit(stamp)
    if entry["kind"] in ("tool", "learning-resource") and not entry.get("build"):
        return empty_audit(stamp)

    full = m.group(1)
    branch = meta.get("default_branch") or "main"
    tree = ghapi.rest(f"repos/{full}/git/trees/{branch}", {"recursive": "1"}) or {}
    paths = [t["path"] for t in tree.get("tree", []) if t["type"] == "blob"]

    rt_paths = [p for p in paths if p.endswith(".rt")]
    rs_paths = [p for p in paths if p.endswith(".rs")]
    antt_paths = [p for p in paths if p.endswith(".antt")]
    build_paths = [p for p in paths if p.rsplit("/", 1)[-1] in ("BUILD.bazel", "BUILD")]
    module_paths = [p for p in paths if p.rsplit("/", 1)[-1] == "MODULE.bazel"]
    antt_proj_paths = [p for p in paths if p.rsplit("/", 1)[-1] == "antt-project.json"]

    def has_folder(name):
        prefix = f"{name}/"
        mid = f"/{name}/"
        return any(p.startswith(prefix) or mid in p for p in paths)

    module_name = None
    if module_paths:
        mp = sorted(module_paths, key=lambda p: (p.count("/"), len(p)))[0]
        body = raw_file(full, mp, branch) or ""
        module_name = parse_module_bazel(body)

    rattle_targets, proved_false, unproved_mods = [], [], []
    rattle_bazel_count = 0
    has_shims = bool((entry.get("native") or {}).get("foreign_shims"))

    for bp in sorted(build_paths, key=lambda p: (p.count("/"), len(p)))[:4]:
        body = raw_file(full, bp, branch) or ""
        if "rattle_" not in body and "@rattle//" not in body:
            continue
        rattle_bazel_count += 1
        pkg = bp.rsplit("/", 1)[0] if "/" in bp else ""
        prefix = f"//{pkg}:" if pkg else "//:"
        ts, pf, um, sh = parse_build_bazel(body)
        rattle_targets.extend(prefix + t for t in ts)
        proved_false.extend(prefix + t for t in pf)
        unproved_mods.extend(um)
        has_shims = has_shims or sh

    mounts, axioms, native_exts = [], [], []
    for ap in sorted(antt_proj_paths, key=lambda p: (p.count("/"), len(p)))[:2]:
        body = raw_file(full, ap, branch) or ""
        ms, axs, exts = parse_antt_project(body)
        for x in ms:
            if x not in mounts:
                mounts.append(x)
        for x in axs:
            if x not in axioms:
                axioms.append(x)
        for x in exts:
            if x not in native_exts:
                native_exts.append(x)

    contract_clauses = 0
    has_rust_dialect = False
    rs_dialect_files = 0
    holes = 0

    for p in sorted(rt_paths, key=lambda p: (p.count("/"), len(p)))[:4]:
        body = raw_file(full, p, branch) or ""
        clean = strip_line_comments(body, "//")
        contract_clauses += len(CONTRACT_CLAUSE.findall(clean))
        if RUST_DIALECT.search(clean):
            has_rust_dialect = True

    if (rattle_bazel_count > 0 or entry["ecosystem"] in ("rattle", "both")) and rs_paths:
        for p in sorted(rs_paths, key=lambda p: (p.count("/"), len(p)))[:3]:
            body = raw_file(full, p, branch) or ""
            clean = strip_line_comments(body, "//")
            if RUST_DIALECT.search(clean) or (rattle_bazel_count > 0 and p.startswith("src/")):
                rs_dialect_files += 1
                has_rust_dialect = True
            contract_clauses += len(CONTRACT_CLAUSE.findall(clean))

    for p in sorted(antt_paths, key=lambda p: (p.count("/"), len(p)))[:4]:
        body = raw_file(full, p, branch) or ""
        clean = strip_line_comments(body, "--")
        for ax in ANTT_AXIOM.findall(clean):
            if ax not in axioms:
                axioms.append(ax)
        holes += len(ANTT_HOLE.findall(clean))

    info = {
        "rt_files": len(rt_paths),
        "rs_dialect_files": rs_dialect_files,
        "antt_files": len(antt_paths),
        "bazel_files": rattle_bazel_count,
        "has_specs": has_folder("specs"),
        "has_proofs": has_folder("proofs"),
        "has_lemmas": has_folder("lemmas"),
        "has_antt_project": bool(antt_proj_paths),
        "has_module_bazel": bool(module_paths),
        "module_name": module_name,
        "rattle_targets": sorted(set(rattle_targets)),
        "proved_false_targets": sorted(set(proved_false)),
        "unproved_modules": sorted(set(unproved_mods)),
        "has_foreign_shims": has_shims,
        "has_rust_dialect": has_rust_dialect,
        "axioms": sorted(set(axioms)),
        "native_extensions": sorted(set(native_exts)),
        "mounts": sorted(set(mounts)),
        "contract_clauses": contract_clauses,
        "holes": holes,
        "head_sha": stamp,
    }
    info["tier"] = classify_tier(entry, info)
    return info


def save_audit(out):
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {"version": 1, "audited_at": now_iso, "entries": dict(sorted(out.items()))}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", default="", help="entry ids to audit, comma-separated")
    ap.add_argument("--force", action="store_true", help="re-audit even when last_commit has not changed")
    a = ap.parse_args()
    only = {i.strip() for i in a.only.split(",") if i.strip()}

    entries = load_entries()
    meta = load_meta()
    old_doc = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"entries": {}}
    old = old_doc.get("entries", {})
    out = {id_: old[id_] for id_ in entries if id_ in old}

    todo = []
    for id_, (_, e) in entries.items():
        if only and id_ not in only:
            continue
        m = meta.get(id_)
        if not m or not m.get("exists"):
            continue
        prev = old.get(id_)
        if not a.force and prev and prev.get("head_sha") and prev.get("head_sha") == m.get("last_commit"):
            continue
        todo.append((id_, e, m))

    def work(item):
        id_, e, m = item
        try:
            return id_, audit_repo(e, m), None
        except Exception as ex:
            return id_, None, str(ex)

    print(f"auditing {len(todo)} of {len(entries)} entries...", flush=True)
    with cf.ThreadPoolExecutor(4) as ex:
        for i, (id_, res, err) in enumerate(ex.map(work, todo), 1):
            if res is not None:
                out[id_] = res
            elif err:
                print(f"  audit failed for {id_}: {err}", file=sys.stderr)
            if i % 15 == 0 or i == len(todo):
                save_audit(out)
                print(f"  audited {i}/{len(todo)}", flush=True)

    save_audit(out)
    tiers = {}
    for v in out.values():
        t = v.get("tier", "unknown")
        tiers[t] = tiers.get(t, 0) + 1
    print(f"wrote {OUT.relative_to(ROOT)}: {len(out)} entries, tiers={tiers}")


if __name__ == "__main__":
    main()
