"""Search over the published index.json. Standard library only."""

import gzip
import json
import pathlib
import re
import time
import urllib.error
import urllib.request

SITE = "https://safdafang.github.io/rattle-index"
MAX_AGE = 3600  # The index is rebuilt daily, so an hour-old copy is fresh enough.
MAX_LIMIT = 50

MEANING = {
    "proved": "The compiler accepted the proofs of every target.",
    "axioms": "The compiler accepted the proofs, which rest on axioms the project declares itself.",
    "partial": "The compiler accepted the proofs, but the project leaves some targets or modules out of them.",
    "code": "It builds, but nothing was proved.",
    "proof-fail": "It builds, but the compiler did not accept its proofs.",
    "fail": "It did not build.",
    "timeout": "The check ran out of time, so there is no verdict.",
    "skip": "It was not checked.",
    "untested": "It has not been checked yet.",
}
RANK = {"proved": 0, "axioms": 1, "partial": 2, "code": 3}


def status_of(entry):
    return ((entry.get("compat") or {}).get("linux") or {}).get("status") or "untested"


def proof_check(entry):
    """What the index's CI found for a project, with its meaning in words."""
    c = (entry.get("compat") or {}).get("linux") or {}
    status = status_of(entry)
    out = {"status": status, "meaning": MEANING.get(status, "")}
    for key, name in (("commit", "commit"), ("ref", "ref"), ("toolchain", "rattle_version"), ("ran_at", "checked_at"),
                      ("reason", "reason"), ("detail", "detail"), ("proved_false_targets", "targets_left_unproved"),
                      ("unproved_modules", "modules_left_unproved"), ("generated_build", "build_files_written_by_the_index")):
        if c.get(key):
            out[name] = c[key]
    return out


def summary(entry):
    return {
        "id": entry["id"],
        "name": entry["name"],
        "description": entry["description"],
        "kind": entry["kind"],
        "ecosystem": entry["ecosystem"],
        "category": entry["category"],
        "license": entry.get("license"),
        "stars": entry.get("stars"),
        "last_commit": entry.get("last_commit"),
        "archived": bool(entry.get("archived")),
        "proof_check": status_of(entry),
        "url": entry.get("url"),
        "page": entry.get("page"),
    }


def words(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def score(entry, terms):
    """How well an entry matches, or 0 if some term is not in it at all."""
    name = words(entry["name"]) + words(entry["id"])
    tags = [w for t in entry.get("tags") or [] for w in words(t)] + words(entry["category"])
    text = words(entry["description"])
    total = 0
    for t in terms:
        best = 0
        for field, exact, prefix in ((name, 10, 6), (tags, 7, 4), (text, 3, 2)):
            if t in field:
                best = max(best, exact)
            elif len(t) > 2 and any(w.startswith(t) for w in field):
                best = max(best, prefix)
        if not best:
            return 0
        total += best
    return total


def read(source, etag=None):
    """Read JSON from a URL or a file. Returns (document, etag), with None for a document that has not changed."""
    if not re.match(r"https?://", source):
        return json.loads(pathlib.Path(source).read_text(encoding="utf-8")), None
    headers = {"User-Agent": "rattle-index-mcp", "Accept-Encoding": "gzip"}
    if etag:
        headers["If-None-Match"] = etag
    try:
        with urllib.request.urlopen(urllib.request.Request(source, headers=headers), timeout=30) as r:
            body = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return json.loads(body), r.headers.get("ETag")
    except urllib.error.HTTPError as ex:
        if ex.code == 304:
            return None, etag
        raise


class Source:
    """A JSON document that is read again once it is older than MAX_AGE."""

    def __init__(self, location, clock=time.monotonic):
        self.location, self.clock = location, clock
        self.doc = self.etag = self.at = None

    def get(self):
        if self.doc is None or self.clock() - self.at > MAX_AGE:
            try:
                doc, self.etag = read(self.location, self.etag)
                self.doc = doc if doc is not None else self.doc
            except (OSError, ValueError):
                if self.doc is None:
                    raise
                # Keep serving the copy we have.
            self.at = self.clock()
        return self.doc


class Catalog:
    def __init__(self, base=SITE):
        base = base.rstrip("/")
        self.index = Source(f"{base}/index.json")
        self.checks = Source(f"{base}/checks.json")

    def entries(self):
        return self.index.get()["entries"]

    def find(self, name):
        """An entry by id, by repository (owner/name or URL), or by a name only one project has."""
        key = name.strip().lower().rstrip("/")
        key = re.sub(r"^https?://", "", key).removesuffix(".git")
        named = []
        for e in self.entries():
            repo = re.sub(r"^https?://", "", (e.get("repo") or "").lower())
            if key in (e["id"], repo) or (repo and key == repo.partition("/")[2]):
                return e
            if e["name"].lower() == key:
                named.append(e)
        if len(named) == 1:
            return named[0]
        if named:
            raise LookupError(f"{len(named)} projects are called {name}: " + ", ".join(e["id"] for e in named[:20]) + ". Use an id.")
        raise LookupError(f"No project {name} in Rattle Index. Use search_projects to find its id.")

    def search(self, query="", category=None, kind=None, ecosystem=None, license=None, proof_check=None,
               include_archived=False, limit=10):
        ids = [c["id"] for c in self.index.get()["categories"]]
        if category and category not in ids:
            raise LookupError(f"No category {category}. The categories are: " + ", ".join(ids))
        statuses = {proof_check} if isinstance(proof_check, str) else set(proof_check or ())
        terms = words(query)
        found = []
        for e in self.entries():
            if (category and e["category"] != category) or (kind and e["kind"] != kind) \
                    or (ecosystem and e["ecosystem"] not in (ecosystem, "both")) \
                    or (license and (e.get("license") or "").lower() != license.lower()) \
                    or (statuses and status_of(e) not in statuses) \
                    or (not include_archived and (e.get("archived") or not e.get("available", True))):
                continue
            s = score(e, terms) if terms else 1
            if s:
                found.append((-s, RANK.get(status_of(e), 9), -(e.get("stars") or 0), e["id"], e))
        found.sort(key=lambda f: f[:4])
        limit = max(1, min(int(limit), MAX_LIMIT))
        return {"total": len(found), "projects": [summary(f[-1]) for f in found[:limit]]}

    def project(self, name):
        e = self.find(name)
        audit = e.get("audit") or {}
        build = e.get("build") or {}
        return {
            **summary(e),
            "tags": e.get("tags") or [],
            "platforms": e.get("platforms") or [],
            "latest_tag": e.get("latest_tag"),
            "proof_check": proof_check(e),
            "source_scan": {
                "note": "Read from the source without running the prover. proof_check says what the compiler accepted.",
                **{k: audit[k] for k in ("tier", "axioms", "holes", "has_foreign_shims", "pub_fns", "pub_fns_specified") if k in audit},
            },
            "how_to_use": {k: build[k] for k in ("system", "snippet", "ref", "pinned", "targets") if build.get(k) is not None},
            "depends_on": e.get("deps") or [],
            "used_by": e.get("used_by") or [],
        }

    def history(self, name):
        e = self.find(name)
        rows = ((self.checks.get().get("entries") or {}).get(e["id"]) or {}).get("linux") or []
        return {"id": e["id"], "now": proof_check(e), "history": rows[::-1]}

    def categories(self):
        return [{k: c[k] for k in ("id", "title", "scope", "count")} for c in self.index.get()["categories"]]
