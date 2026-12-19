"""Split verified signals into automatic exclusions and discovery/raw/review.txt.

    python scripts/triage.py
"""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "discovery" / "raw"

RATTLE_LANG = re.compile(
    r"anthropics/rattle|Rattle\s+(programming\s+)?language|rattle[- ]lang|rattle_library|rattle_binary|\bAnTT\b|antt-project\.json",
    re.I,
)
NAMESAKES = [
    (re.compile(r"conda/rattler|prefix-dev/rattler|rattler-build|conda-forge|feedstock", re.I),
     "name collision: Conda/rattler ecosystem"),
    (re.compile(r"crytic/rattle|evm binary|solidity|smart contract disassembly", re.I),
     "name collision: crytic/rattle EVM analyzer"),
    (re.compile(r"gjwgit/rattle|r analytics|data mining in r|cran\.r-project", re.I),
     "name collision: R Rattle analytics tool"),
    (re.compile(r"ndmitchell/rattle|forward build system", re.I),
     "name collision: Haskell rattle build system"),
    (re.compile(r"vyfor/rattles|terminal spinner|throbber", re.I),
     "name collision: vyfor/rattles Rust spinner crate"),
    (re.compile(r"comprna/rattle|nanopore|transcriptome|rna-seq", re.I),
     "name collision: bioinformatics RATTLE"),
    (re.compile(r"rattlegram|rattletrap|rocket league|rattlesnakeos|vibration controller|minecraft", re.I),
     "name collision: unrelated project sharing the word rattle"),
    (re.compile(r"\bant design\b|\bapache ant\b|text-to-speech|anttts", re.I),
     "name collision: unrelated Ant/TTS project"),
]


def auto_reason(s, forks):
    """Return exclusion reason string, or None when a person/model must review."""
    if s.get("error"):
        return s["error"]
    fork = s.get("fork_of_rattle")
    if fork is not None:
        fork = fork or forks.get(s["meta"]["nameWithOwner"].lower(), {})
        s["fork_of_rattle"] = fork
        if not fork.get("ahead_by"):
            return "fork of anthropics/rattle with no commits of its own on its default branch"
        return None

    verified = (
        s.get("has_rattle_bazel")
        or s.get("has_antt_project")
        or any(c["rattle"] for c in s.get("rt_checked", []))
        or any(c["antt"] for c in s.get("antt_checked", []))
    )
    text = (s.get("readme_head") or "") + " " + ((s.get("meta") or {}).get("description") or "")
    if verified or RATTLE_LANG.search(text):
        return None
    for pat, reason in NAMESAKES:
        if pat.search(text):
            return reason
    return "no Rattle/AnTT files or Bazel rules, README does not mention anthropics/rattle or AnTT"


def clean(text, n):
    text = re.sub(r"<[^>]+>|!\[[^\]]*\]\([^)]*\)|\[!\[.*?\]\(.*?\)\]\(.*?\)", " ", text or "")
    text = re.sub(r"\s+", " ", text)
    return text[:n]


def main():
    signals = json.loads((RAW / "signals.json").read_text(encoding="utf-8"))
    collected = json.loads((RAW / "collected.json").read_text(encoding="utf-8"))
    forks = json.loads((RAW / "forks.json").read_text(encoding="utf-8")) if (RAW / "forks.json").exists() else {}
    auto, review = {}, []
    for key, s in sorted(signals.items()):
        r = auto_reason(s, forks)
        if r:
            auto[key] = r
            continue
        m = s.get("meta") or {}
        fork = s.get("fork_of_rattle")
        lines = [
            f"### {m.get('nameWithOwner', key)}  *{m.get('stargazerCount')}  created {str(m.get('createdAt'))[:10]}"
            f"  pushed {str(m.get('pushedAt'))[:10]}  lic {(m.get('licenseInfo') or {}).get('spdxId')}"
            f"  tags {(m.get('tags') or {}).get('totalCount')}  archived {m.get('isArchived')}",
            f"  desc: {m.get('description')}",
            f"  sources: {', '.join(collected.get(key, {}).get('sources', [])[:4])}",
        ]
        if fork is not None:
            lines.append(f"  FORK ahead {fork.get('ahead_by')}: {' | '.join(fork.get('recent_commits', [])[-8:])}")
        else:
            lines.append(
                f"  rt={s.get('n_rt', 0)} antt={s.get('n_antt', 0)} files={s.get('n_files', 0)}"
                f" rattle_bazel={s.get('has_rattle_bazel')} antt_proj={s.get('has_antt_project')}"
            )
            if s.get("module_bazel"):
                lines.append(f"  MODULE.bazel: {clean(s['module_bazel'], 240)}")
            if s.get("bazel_head"):
                lines.append(f"  BUILD.bazel: {clean(s['bazel_head'], 280)}")
            if s.get("antt_project"):
                lines.append(f"  antt-project.json: {clean(s['antt_project'], 240)}")
        lines.append(f"  readme: {clean(s.get('readme_head'), 500)}")
        review.append("\n".join(lines))

    (RAW / "review.txt").write_text("\n\n".join(review) + "\n", encoding="utf-8")
    (RAW / "auto_excluded.json").write_text(json.dumps(auto, indent=1, sort_keys=True), encoding="utf-8")
    counts = {}
    for r in auto.values():
        k = r.split(":")[0]
        counts[k] = counts.get(k, 0) + 1
    print(f"{len(signals)} inspected: {len(review)} to review, {len(auto)} auto-excluded {counts}")


if __name__ == "__main__":
    main()
