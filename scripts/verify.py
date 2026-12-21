"""Inspect candidate repositories for Rattle and AnTT signals into discovery/raw/signals.json.

    python scripts/verify.py [--snowball 1]
"""

import argparse
import base64
import concurrent.futures as cf
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import ghapi  # noqa: E402
from discover import UPSTREAM, add, links_in  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "discovery" / "raw"

FIELDS = """
  nameWithOwner url description homepageUrl isFork isArchived isMirror stargazerCount
  createdAt pushedAt parent { nameWithOwner }
  licenseInfo { spdxId }
  repositoryTopics(first: 20) { nodes { topic { name } } }
  defaultBranchRef { name target { ... on Commit { committedDate } } }
  tags: refs(refPrefix: "refs/tags/", first: 100, orderBy: {field: TAG_COMMIT_DATE, direction: DESC}) {
    totalCount nodes { name } }
  top: object(expression: "HEAD:") { ... on Tree { entries { name type } } }
"""

RATTLE_STRONG = [re.compile(p, re.M) for p in (
    r"\b(requires|ensures)\b(?:\s+[A-Za-z_]\w*)?\s*\{",
    r"#!\[dialect\s*\(\s*Rust\s*\)\]",
    r"#\[(total|partial)\]",
    r"\bghost\s*\{",
    r"\bstd::marker::Model\b",
    r"\bspecs\.[A-Za-z_]",
)]
RATTLE_WEAK = [re.compile(p, re.M) for p in (
    r"^\s*(pub\s+)?fn\s+\w+",
    r"\b(usize|u8|u32|u64|i32|i64)\b",
    r"\bunsafe\s*\{",
    r"\bresult\b",
    r"\.now\b",
)]

ANTT_STRONG = [re.compile(p, re.M) for p in (
    r"^\s*from\s+[A-Za-z0-9_.]+\s+use\b",
    r"^\s*data\s+\S+\s*:.*Type\b",
    r"^\s*unfolding\s+",
    r"◌",
    r"\b(hcom|coe|IsProp|IsSet|grind_qf)\b",
)]
ANTT_WEAK = [re.compile(p, re.M) for p in (
    r"≡",
    r"→",
    r"^\s*record\s+\w+",
    r"^\s*axiom\s+\w+",
    r"\belim\s+\S+\s*\[",
)]

FAILED = "FAILED"


def rattle_score(text):
    return (
        sum(1 for p in RATTLE_STRONG if p.search(text)),
        sum(1 for p in RATTLE_WEAK if p.search(text)),
    )


def is_rattle_code(text):
    s, w = rattle_score(text)
    return s >= 1 or w >= 4


def antt_score(text):
    return (
        sum(1 for p in ANTT_STRONG if p.search(text)),
        sum(1 for p in ANTT_WEAK if p.search(text)),
    )


def is_antt_code(text):
    s, w = antt_score(text)
    return s >= 2 or (s >= 1 and w >= 1)


def fetch_meta(names):
    parts = []
    for i, n in enumerate(names):
        owner, repo = n.split("/", 1)
        parts.append(f'r{i}: repository(owner: {json.dumps(owner)}, name: {json.dumps(repo)}) {{ {FIELDS} }}')
    try:
        res = ghapi.graphql("query {" + "\n".join(parts) + "}", partial=True)
    except RuntimeError:
        return {n: FAILED for n in names}
    data = res.get("data") or {}
    missing = {e["path"][0] for e in res.get("errors", []) if e.get("type") == "NOT_FOUND" and e.get("path")}
    return {
        n: data.get(f"r{i}") if data.get(f"r{i}") is not None or f"r{i}" in missing else FAILED
        for i, n in enumerate(names)
    }


def raw_file(full, path, ref):
    res = ghapi.rest(f"repos/{full}/contents/{path}", {"ref": ref})
    if not res or isinstance(res, list) or res.get("encoding") != "base64":
        return None
    return base64.b64decode(res["content"]).decode("utf-8", "replace")


def readme(full):
    res = ghapi.rest(f"repos/{full}/readme")
    if not res or res.get("encoding") != "base64":
        return ""
    return base64.b64decode(res["content"]).decode("utf-8", "replace")


def inspect(full, meta, forks):
    if meta == FAILED:
        return {"meta": None, "error": "inspect failed: metadata query did not complete"}
    sig = {"meta": meta}
    if meta is None:
        sig["error"] = "not found (deleted, private or renamed away)"
        return sig
    full = meta["nameWithOwner"]
    br = (meta.get("defaultBranchRef") or {}).get("name")
    if not br:
        sig["error"] = "empty repository"
        return sig

    text = readme(full)
    sig["readme_head"] = text[:6000]
    sig["readme_links"] = sorted(set(links_in(text)))
    sig["readme_mentions_rattle"] = bool(re.search(
        r"anthropics/rattle|Rattle\s+(programming\s+)?language|rattle[- ]lang|rattle_library|rattle_binary|\bAnTT\b|antt-project\.json|\.antt\b",
        text, re.I,
    ))

    if full.lower() in forks or (meta.get("parent") or {}).get("nameWithOwner", "").lower() == UPSTREAM:
        sig["fork_of_rattle"] = forks.get(full.lower(), {})
        return sig

    tree = ghapi.rest(f"repos/{full}/git/trees/{br}", {"recursive": "1"}) or {}
    paths = [t["path"] for t in tree.get("tree", []) if t["type"] == "blob"]
    sig["truncated_tree"] = tree.get("truncated", False)
    sig["n_files"] = len(paths)

    rt = [p for p in paths if p.endswith(".rt")]
    antt = [p for p in paths if p.endswith(".antt")]
    builds = [p for p in paths if p.rsplit("/", 1)[-1] in ("BUILD.bazel", "BUILD")]
    modules = [p for p in paths if p.rsplit("/", 1)[-1] == "MODULE.bazel"]
    antt_projs = [p for p in paths if p.rsplit("/", 1)[-1] == "antt-project.json"]

    sig["n_rt"] = len(rt)
    sig["rt_paths"] = rt[:40]
    sig["n_antt"] = len(antt)
    sig["antt_paths"] = antt[:40]
    sig["has_module_bazel"] = bool(modules)
    sig["has_antt_project"] = bool(antt_projs)
    sig["has_rattle_bazel"] = False
    sig["bazel_head"] = ""
    sig["module_bazel"] = ""
    sig["antt_project"] = ""

    for mp in sorted(modules, key=lambda p: (p.count("/"), len(p)))[:1]:
        body = raw_file(full, mp, br) or ""
        sig["module_bazel"] = body[:1500]
        if 'bazel_dep(name = "rattle")' in body or "@rattle//" in body or "rattle_repository" in body:
            sig["has_rattle_bazel"] = True

    for bp in sorted(builds, key=lambda p: (p.count("/"), len(p)))[:3]:
        body = raw_file(full, bp, br) or ""
        if "rattle_library" in body or "rattle_binary" in body or "@rattle//" in body:
            sig["has_rattle_bazel"] = True
            if not sig["bazel_head"]:
                sig["bazel_head"] = body[:1500]

    for ap in sorted(antt_projs, key=lambda p: (p.count("/"), len(p)))[:1]:
        sig["antt_project"] = (raw_file(full, ap, br) or "")[:1500]

    rt_checked = []
    for p in sorted(rt, key=lambda p: (p.count("/"), len(p)))[:2]:
        body = raw_file(full, p, br) or ""
        s, w = rattle_score(body)
        rt_checked.append({"path": p, "strong": s, "weak": w, "rattle": is_rattle_code(body), "head": body[:400]})
    sig["rt_checked"] = rt_checked

    antt_checked = []
    for p in sorted(antt, key=lambda p: (p.count("/"), len(p)))[:2]:
        body = raw_file(full, p, br) or ""
        s, w = antt_score(body)
        antt_checked.append({"path": p, "strong": s, "weak": w, "antt": is_antt_code(body), "head": body[:400]})
    sig["antt_checked"] = antt_checked

    return sig


def run(names, forks):
    out = {}
    batches = [names[i:i + 25] for i in range(0, len(names), 25)]
    metas = {}
    for b in batches:
        metas.update(fetch_meta(b))
    with cf.ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(inspect, n, metas.get(n), forks): n for n in names}
        for i, f in enumerate(cf.as_completed(futs), 1):
            n = futs[f]
            try:
                out[n] = f.result()
            except Exception as e:
                out[n] = {"meta": metas.get(n), "error": f"inspect failed: {e}"}
            if i % 25 == 0 or i == len(names):
                print(f"  {i}/{len(names)}", flush=True)
    return out


def is_verified_project(s):
    return (
        s.get("has_rattle_bazel")
        or s.get("has_antt_project")
        or any(c["rattle"] for c in s.get("rt_checked", []))
        or any(c["antt"] for c in s.get("antt_checked", []))
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snowball", type=int, default=0, help="rounds of following README links")
    a = ap.parse_args()
    collected = json.loads((RAW / "collected.json").read_text(encoding="utf-8"))
    sig_path = RAW / "signals.json"
    signals = json.loads(sig_path.read_text(encoding="utf-8")) if sig_path.exists() else {}
    forks_path = RAW / "forks.json"
    forks = json.loads(forks_path.read_text(encoding="utf-8")) if forks_path.exists() else {}

    for rnd in range(a.snowball + 1):
        todo = [
            e["name"] for k, e in collected.items()
            if not k.startswith("_") and (k not in signals or signals[k].get("error", "").startswith("inspect failed"))
        ]
        print(f"round {rnd}: {len(todo)} to inspect", flush=True)
        if todo:
            res = run(todo, forks)
            for n, s in res.items():
                signals[n.lower()] = s
            sig_path.write_text(json.dumps(signals, indent=1, sort_keys=True), encoding="utf-8")
        if rnd == a.snowball:
            break
        new = 0
        for s in list(signals.values()):
            if is_verified_project(s) or s.get("readme_mentions_rattle"):
                for link in s.get("readme_links", []):
                    if link.lower() not in collected and link.lower() != UPSTREAM:
                        new += 1
                    add(collected, link, f"readme-of:{s['meta']['nameWithOwner']}")
        (RAW / "collected.json").write_text(json.dumps(collected, indent=1, sort_keys=True), encoding="utf-8")
        print(f"round {rnd}: {new} new links from READMEs", flush=True)
        if not new:
            break


if __name__ == "__main__":
    main()
