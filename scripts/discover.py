"""Collect candidate Rattle and AnTT repositories into discovery/raw/collected.json.

    python scripts/discover.py [--only seeds,repos,topics,code,tracker,forks]
"""

import argparse
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import ghapi  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "discovery" / "raw"
UPSTREAM = "anthropics/rattle"
SINCE = "2026-12-17"

REPO_QUERIES = [
    "anthropics/rattle in:readme",
    "rattle antt",
    "rattle language",
    "rattle lang",
    "rattle-lang",
    "rattle programming language",
    "rattle verified",
    "rattle formal verification",
    "rattle toolchain",
    "rattle compiler",
    "rattle crate",
    "rattle library",
    "rattle bazel",
    "rattle lsp",
    "rattle tree-sitter",
    "rattle syntax",
    "rattle vscode",
    "rattle sublime",
    "rattle neovim",
    "rattle zed",
    "rattle example",
    "rattle tutorial",
    "rattle workshop",
    "rattle benchmark",
    "awesome-rattle",
    "rattle in:name",
    "rattle- in:name",
    "-rattle in:name",
    "antt proof",
    "antt formal",
    "antt language",
    "antt cubical",
    "antt-project",
    "-antt in:name",
    "antt- in:name",
]

TOPICS = [
    "rattle",
    "rattle-lang",
    "rattle-language",
    "rattle-programming-language",
    "antt",
    "antt-lang",
    "antt-proof-assistant",
    "anthropics-rattle",
]

CODE_QUERIES = [
    'filename:BUILD.bazel "rattle_library" -repo:anthropics/rattle',
    'filename:BUILD.bazel "rattle_binary" -repo:anthropics/rattle',
    'filename:BUILD.bazel "@rattle//bazel:rules.bzl" -repo:anthropics/rattle',
    'filename:MODULE.bazel "bazel_dep(name = \\"rattle\\")" -repo:anthropics/rattle',
    'filename:antt-project.json -repo:anthropics/rattle',
    '"#![dialect(Rust)]" -repo:anthropics/rattle',
    '"anthropics/rattle" extension:md -repo:anthropics/rattle',
    '"from std." extension:antt -repo:anthropics/rattle',
    '"unfolding" extension:antt -repo:anthropics/rattle',
    '"requires {" "ensures {" extension:rt -repo:anthropics/rattle',
    '"#[total]" extension:rt -repo:anthropics/rattle',
    '"ghost {" extension:rt -repo:anthropics/rattle',
]

SEEDS = """
Bndrwe/bob Bndrwe/andrewframes fatihuzuntas/rattle-anything aeyakovenko/percolator-antt
aeyakovenko/svm-antt BastianMIllan/rattlesnake boracomet/rattly RattleSolana/Rattle-Svm
rattle-tools/rattle-toolchain rattle-tools/setup-rattle Ephemeral6/OpenSciLang
punnerud/rattle luojia65/rattle-example lahavi/awesome-rattle pete-builds/rattle-workshop
Decryptu/rattle-prebuilt bruce3401/rattle-mm Mukkandi-Sridhar/rattle-specgap
vicgalle/rattle-ode aahmed-se/sublime-rattle linyiru/awesome-rattle EuanSmith2/rattle-assure
MuncleUscles/rattle-json-ratchets mikamika06/awesome-rattle zeroae/antt zwade/antt-vscode
kaito-zero/antt-gauss snidova1/rattlevm drpaneas/rattlebyexample
edom-editor/tree-sitter-antt quantumkets385/btc-pq-antt
""".split()

LINK = re.compile(r"github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100})")
NOT_REPOS = {
    "user-attachments", "orgs", "settings", "sponsors", "features", "topics",
    "apps", "marketplace", "login", "issues", "pulls", "discussions",
}


def add(found, full_name, source):
    if not full_name or "/" not in full_name:
        return
    full_name = full_name.strip().strip("/").removesuffix(".git")
    key = full_name.lower()
    if key == UPSTREAM:
        return
    e = found.setdefault(key, {"name": full_name, "sources": []})
    if source not in e["sources"]:
        e["sources"].append(source)


def links_in(text):
    for owner, repo in LINK.findall(text or ""):
        repo = re.sub(r"\.(git|md)$", "", repo).rstrip(".")
        if owner.lower() in NOT_REPOS or not repo:
            continue
        yield f"{owner}/{repo}"


def _searches(found, kind, queries, save):
    done = found.setdefault("_done", [])
    limit = 200 if kind == "code" else 1000
    for label, q in queries:
        if label in done:
            continue
        items = ghapi.search(kind, q, max_results=limit)
        print(f"{label}: {len(items)}", flush=True)
        for it in items:
            add(found, it["repository"]["full_name"] if kind == "code" else it["full_name"], label)
        done.append(label)
        save()


def from_repo_search(found, save):
    queries = [(f"repo-search:{q}", f"{q} created:>={SINCE}") for q in REPO_QUERIES]
    queries += [(f"repo-pushed:{q}", f"{q} pushed:>={SINCE}") for q in ("anthropics/rattle in:readme", "rattle antt", "antt-project")]
    _searches(found, "repositories", queries, save)


def from_topics(found, save):
    _searches(found, "repositories", [(f"topic:{t}", f"topic:{t} pushed:>={SINCE}") for t in TOPICS], save)


def from_code_search(found, save):
    _searches(found, "code", [(f"code-search:{q}", q) for q in CODE_QUERIES], save)


def from_tracker(found):
    texts = []
    for it in ghapi.paginate(f"repos/{UPSTREAM}/issues", {"state": "all"}):
        kind = "pr" if "pull_request" in it else "issue"
        texts.append((f"upstream-{kind}#{it['number']}", it.get("body") or ""))
    for c in ghapi.paginate(f"repos/{UPSTREAM}/issues/comments"):
        num = (c.get("issue_url") or "").rsplit("/", 1)[-1]
        texts.append((f"upstream-comment#{num}", c.get("body") or ""))
    print(f"upstream tracker texts: {len(texts)}", flush=True)
    for src, text in texts:
        for repo in links_in(text):
            add(found, repo, src)


def from_forks(found, max_pages=10):
    """Collect forks of anthropics/rattle that were actually pushed to after creation."""
    detail = {}
    pushed_forks = 0
    for page in range(1, max_pages + 1):
        batch = ghapi.rest(f"repos/{UPSTREAM}/forks", {"sort": "newest", "per_page": 100, "page": page}) or []
        for f in batch:
            if f["pushed_at"] > f["created_at"]:
                pushed_forks += 1
                owner, br = f["owner"]["login"], f["default_branch"]
                cmp = ghapi.rest(f"repos/{UPSTREAM}/compare/main...{owner}:{br}")
                ahead = cmp["ahead_by"] if cmp else None
                subjects = [c["commit"]["message"].split("\n")[0] for c in (cmp or {}).get("commits", [])][-10:]
                detail[f["full_name"].lower()] = {
                    "ahead_by": ahead,
                    "default_branch": br,
                    "recent_commits": subjects,
                }
                if ahead:
                    add(found, f["full_name"], f"fork-of-{UPSTREAM}")
        if len(batch) < 100:
            break
    print(f"forks scanned: {pushed_forks} pushed, {sum(1 for d in detail.values() if d.get('ahead_by'))} ahead", flush=True)
    (RAW / "forks.json").write_text(json.dumps(detail, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma list of: seeds,repos,topics,code,tracker,forks")
    ap.add_argument("--out", default="collected.json")
    a = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    out = RAW / a.out
    found = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    steps = (a.only or "seeds,repos,topics,code,tracker,forks").split(",")

    def save():
        out.write_text(json.dumps(found, indent=1, sort_keys=True), encoding="utf-8")

    for step in steps:
        if step == "seeds":
            for s in SEEDS:
                add(found, s, "seed:initial")
        elif step == "repos":
            from_repo_search(found, save)
        elif step == "topics":
            from_topics(found, save)
        elif step == "code":
            from_code_search(found, save)
        elif step == "tracker":
            from_tracker(found)
        elif step == "forks":
            from_forks(found)
        save()
        print(f"after {step}: {len(found) - (1 if '_done' in found else 0)} candidates", flush=True)


if __name__ == "__main__":
    main()
