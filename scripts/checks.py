"""The check history of each entry: one row per change of result, kept in data/checks.json.

A row is {status, stage, ref, commit, toolchain, compiler, first, last, runs, run_url}. Rechecking the same
commit with the same compiler and getting the same status extends the last row instead of adding one, so the
history shows when a result changed and what changed with it.

toolchain is the version of the package the compiler came in, and compiler is the anthropics/rattle commit it
was built from. Two packages of one compiler can't give different verdicts, so only the compiler counts here.
"""

import datetime
import re

KEEP = 60
SAME = ("status", "ref", "commit", "generated_build")
FIELDS = ("status", "stage", "ref", "commit", "toolchain", "compiler", "generated_build", "cause")
PROVED = ("proved", "axioms", "partial")
FAILED = ("proof-fail", "fail")


def compiler_of(r):
    """What tells one compiler from another: its commit, or the package version in results from before that was kept."""
    return r.get("compiler") or r.get("toolchain") or ""


def is_verdict(r):
    """Whether a result says what the compiler makes of the project's proofs."""
    if r.get("status") == "code":
        return r.get("stage") in ("prove", "antt-check")
    return r.get("status") in PROVED + FAILED


def record(rows, r, run_url=""):
    """Add one result to an entry's rows, oldest first. Returns the new rows."""
    rows = list(rows or [])
    if r.get("status") in (None, "skip"):
        return rows  # Not a verdict on the project.
    # Code that was only built says nothing new about proofs that were checked for the same commit.
    if r["status"] == "code" and not is_verdict(r) and rows and rows[-1]["status"] != "code" \
            and rows[-1].get("commit") and rows[-1]["commit"] == r.get("commit") and compiler_of(rows[-1]) == compiler_of(r):
        return rows
    at = r.get("ran_at") or ""
    if rows and all(rows[-1].get(k) == r.get(k) for k in SAME) and compiler_of(rows[-1]) == compiler_of(r):
        rows[-1] = {**rows[-1], "last": at, "runs": rows[-1].get("runs", 1) + 1, **({"run_url": run_url} if run_url else {})}
        return rows
    row = {k: r[k] for k in FIELDS if r.get(k)}
    row |= {"first": at, "last": at, "runs": 1}
    if run_url:
        row["run_url"] = run_url
    return (rows + [row])[-KEEP:]


def blame(old, new):
    """What made the result change: 'compiler', 'commit', 'both' if it could be either, 'recheck' or 'unknown'."""
    if new.get("cause") in ("compiler", "commit") and compiler_of(old) != compiler_of(new):
        return new["cause"]  # The runner tried the old commit with the new compiler.
    if not (old.get("commit") and new.get("commit")):
        return "unknown"
    moved, upgraded = old["commit"] != new["commit"], compiler_of(old) != compiler_of(new)
    return {(True, True): "both", (True, False): "commit", (False, True): "compiler"}.get((moved, upgraded), "recheck")


CAUSES = {"compiler": "new Rattle", "commit": "new commit", "both": "new commit and new Rattle",
          "recheck": "same commit, rechecked", "unknown": "commit not recorded"}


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
    return kind, CAUSES[blame(old, new)]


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


def releases(doc, os_name="linux"):
    """How the projects fared with each Rattle compiler, oldest first.

    Each is {compiler, toolchains, first, last, counts, broke, fixed}. broke and fixed compare the last verdict
    of the compiler before with the first of this one, and say what is to blame and how the project does now.
    """
    found = {}
    for id_, per_os in (doc.get("entries") or {}).items():
        for r in per_os.get(os_name) or []:
            if not is_verdict(r):
                continue
            rel = found.setdefault(compiler_of(r), {"compiler": r.get("compiler"), "toolchains": set(), "first": r["first"],
                                                    "last": r["last"], "rows": {}})
            rel["toolchains"].add(r.get("toolchain") or "")
            rel["first"], rel["last"] = min(rel["first"], r["first"]), max(rel["last"], r["last"])
            rel["rows"].setdefault(id_, []).append(r)
    out = sorted(found.values(), key=lambda rel: rel["first"])
    for i, rel in enumerate(out):
        before, rel["broke"], rel["fixed"] = out[i - 1]["rows"] if i else {}, [], []
        rel["toolchains"] = sorted(rel["toolchains"] - {""}, key=version_key)
        rel["counts"] = {}
        for id_, rows in sorted(rel["rows"].items()):
            now = rows[-1]["status"]
            rel["counts"][now] = rel["counts"].get(now, 0) + 1
            if id_ not in before:
                continue
            old, new = before[id_][-1], rows[0]
            item = {"id": id_, "from": old["status"], "to": new["status"], "now": now, "blame": blame(old, new), "commit": new.get("commit")}
            if old["status"] in PROVED and new["status"] in FAILED:
                rel["broke"].append(item)
            elif old["status"] in FAILED and new["status"] in PROVED:
                rel["fixed"].append(item)
    for rel in out:
        del rel["rows"]
    return out


def version_key(v):
    """Sort key that puts 0.10.0 after 0.9.0 and 1.0.0-rc.1 before 1.0.0."""
    core, _, pre = v.lstrip("v").partition("-")
    return [int(n) for n in re.findall(r"\d+", core)], not pre, [int(n) for n in re.findall(r"\d+", pre)]


def suspect_compiler(old, new, least=20, share=0.8):
    """(broken, checked) if a new compiler fails nearly every project that passed before, else None.

    That points to a broken package or runner rather than to hundreds of projects that broke at once.
    old and new are {id: result}.
    """
    checked = [i for i, r in new.items() if is_verdict(r) and (old.get(i) or {}).get("status") in PROVED
               and compiler_of(old[i]) != compiler_of(r)]
    broken = [i for i in checked if new[i]["status"] in FAILED]
    return (len(broken), len(checked)) if len(checked) >= least and len(broken) > share * len(checked) else None


def week_of(at):
    """The Monday of a timestamp's week, as YYYY-MM-DD."""
    d = datetime.date.fromisoformat(at[:10])
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


def weeks(entries, doc, tags, now, keep=12):
    """What happened in each of the last weeks, newest first: {week, ended, new, tags, broke, fixed, proved, rattle}."""
    out = {}
    first = datetime.date.fromisoformat(week_of(now)) - datetime.timedelta(weeks=keep - 1)

    def add(at, key, item):
        if at and first.isoformat() <= week_of(at) <= week_of(now):
            w = out.setdefault(week_of(at), {"new": [], "tags": [], "broke": [], "fixed": [], "proved": [], "rattle": []})
            w[key].append(item)

    by_id = {x["id"]: x for x in entries}
    for x in entries:
        add(x.get("created"), "new", x["id"])
        for tag, t in (((tags or {}).get("entries") or {}).get(x["id"]) or {}).items():
            add(t.get("date"), "tags", (x["id"], tag))
    for ev in events(doc):
        if ev["id"] in by_id and ev["kind"] in ("broke", "fixed", "proved"):
            add(ev["at"], ev["kind"], (ev["id"], ev["cause"]))
    for id_, per_os in (doc.get("entries") or {}).items():
        rows = per_os.get("linux") or []
        if id_ in by_id and rows and rows[0]["status"] in PROVED:
            add(rows[0]["first"], "proved", (id_, "first check"))
    for rel in releases(doc)[1:]:
        add(rel["first"], "rattle", rel)
    this = week_of(now)
    return [{"week": w, "ended": w < this, **out[w]} for w in sorted(out, reverse=True)]
