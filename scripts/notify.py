"""Tell the authors who asked for it that a run broke their proofs, with an issue in this repository.

    python scripts/notify.py --run-url URL [--dry-run]

Only entries with a notify list get an issue, which mentions the GitHub accounts in it. The issue is closed
once the proofs pass again. Run it after compat.py merge, and with the same --run-url.
"""

import argparse
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import checks  # noqa: E402
from entries import ROOT, load_entries  # noqa: E402

LABEL = "proofs-broke"
SITE = "https://safdafang.github.io/rattle-index"


def messages(doc, entries, run_url):
    """(what to open, what to close) after a run: [(id, title, body)] and [(id, comment)]."""
    opened, closed = [], []
    for ev in checks.events(doc):
        who = (entries.get(ev["id"]) or {}).get("notify")
        if not who or not run_url or ev["new"].get("run_url") != run_url or ev["new"]["first"] != ev["new"]["last"]:
            continue  # Nobody asked, or the change is from another run.
        new, repo = ev["new"], entries[ev["id"]].get("repo") or ""
        commit = f"[`{new['commit'][:10]}`]({repo}/commit/{new['commit']})" if new.get("commit") else "an unrecorded commit"
        if ev["kind"] == "broke":
            body = (f"The proofs of [{ev['id']}]({SITE}/e/{ev['id']}/) passed before, and now the result is `{new['status']}`.\n\n"
                    f"- Commit: {commit}\n- Rattle toolchain: {new.get('toolchain') or 'unknown'}\n- What changed: {ev['cause']}\n"
                    f"- Log: {run_url}\n\n"
                    + " ".join(f"@{w}" for w in who)
                    + f"\n\nYou get this because `notify` in `entries/{ev['id']}.toml` names you. Remove it there to stop. "
                      "This issue closes itself when the proofs pass again.\n")
            opened.append((ev["id"], title_of(ev["id"]), body))
        elif ev["kind"] == "fixed":
            closed.append((ev["id"], f"The proofs pass again at commit {commit} ({ev['cause']}): {run_url}"))
    return opened, closed


def title_of(id_):
    return f"Proofs broke: {id_}"


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"gh {args[0]} {args[1]}: {r.stderr.strip()}")
    return r.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run-url", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    path = ROOT / "data" / "checks.json"
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    opened, closed = messages(doc, {i: e for i, (_, e) in load_entries().items()}, a.run_url)
    print(f"{len(opened)} to open, {len(closed)} to close")
    if a.dry_run or not (opened or closed):
        for _, title, body in opened:
            print(f"--- {title}\n{body}")
        return

    gh("label", "create", LABEL, "--force", "--color", "B3261E", "--description", "A listed project's proofs stopped passing")
    issues = {i["title"]: str(i["number"]) for i in
              json.loads(gh("issue", "list", "--label", LABEL, "--state", "open", "--limit", "500", "--json", "number,title"))}
    for id_, title, body in opened:
        if title not in issues:
            print(gh("issue", "create", "--label", LABEL, "--title", title, "--body", body).strip())
    for id_, comment in closed:
        if title_of(id_) in issues:
            gh("issue", "close", issues[title_of(id_)], "--comment", comment)
            print(f"closed the issue about {id_}")


if __name__ == "__main__":
    main()
