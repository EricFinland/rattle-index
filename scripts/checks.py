"""The check history of each entry: one row per change of result, kept in data/checks.json.

A row is {status, stage, ref, commit, toolchain, first, last, runs, run_url}. Rechecking the same commit with
the same toolchain and getting the same status extends the last row instead of adding one, so the history
shows when a result changed and what changed with it.
"""

KEEP = 60
SAME = ("status", "ref", "commit", "toolchain", "generated_build")
PROVED = ("proved", "axioms", "partial")
FAILED = ("proof-fail", "fail")


def record(rows, r, run_url=""):
    """Add one result to an entry's rows, oldest first. Returns the new rows."""
    rows = list(rows or [])
    if r.get("status") in (None, "skip"):
        return rows  # Not a verdict on the project.
    # Code that was only built says nothing new about proofs that were checked for the same commit.
    proofs_checked = r.get("stage") in ("prove", "antt-check")
    if r["status"] == "code" and not proofs_checked and rows and rows[-1]["status"] != "code" \
            and rows[-1].get("commit") and all(rows[-1].get(k) == r.get(k) for k in ("commit", "toolchain")):
        return rows
    at = r.get("ran_at") or ""
    if rows and all(rows[-1].get(k) == r.get(k) for k in SAME):
        rows[-1] = {**rows[-1], "last": at, "runs": rows[-1].get("runs", 1) + 1, **({"run_url": run_url} if run_url else {})}
        return rows
    row = {k: r[k] for k in ("status", "stage", "ref", "commit", "toolchain", "generated_build") if r.get(k)}
    row |= {"first": at, "last": at, "runs": 1}
    if run_url:
        row["run_url"] = run_url
    return (rows + [row])[-KEEP:]


def change(old, new):
    """What a row means after the one before it: (kind, cause), or None if no verdict on the proofs changed."""
    a, b = old["status"], new["status"]
    if a in PROVED and b in FAILED:
        kind = "broke"
    elif a not in PROVED and b in PROVED:
        kind = "fixed" if a in FAILED else "proved"
    elif a in PROVED and b in PROVED and a != b:
        kind = "changed"
    else:
        return None
    if not (old.get("commit") and new.get("commit")):
        cause = "commit not recorded before" if new.get("commit") else "commit not recorded"
    elif old["commit"] != new["commit"]:
        cause = "new commit"
    elif old.get("toolchain") != new.get("toolchain"):
        cause = "new toolchain"
    else:
        cause = "same commit, rechecked"
    return kind, cause


def events(doc):
    """Every change in every entry's history, newest first."""
    out = []
    for id_, per_os in (doc.get("entries") or {}).items():
        for os_name, rows in per_os.items():
            for old, new in zip(rows, rows[1:]):
                c = change(old, new)
                if c:
                    out.append({"id": id_, "os": os_name, "at": new["first"], "kind": c[0], "cause": c[1], "old": old, "new": new})
    out.sort(key=lambda ev: (ev["at"], ev["id"]), reverse=True)
    return out
