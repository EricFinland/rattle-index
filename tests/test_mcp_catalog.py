import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "mcp-server"))
from rattle_index_mcp import catalog  # noqa: E402


def entry(id_, status=None, **kw):
    e = {"id": id_, "name": id_.split("-", 1)[1], "description": "A thing.", "kind": "crate", "ecosystem": "rattle", "category": "networking",
         "tags": [], "license": "MIT", "stars": 0, "archived": False, "available": True, "repo": f"https://github.com/{id_.replace('-', '/', 1)}",
         "compat": {"linux": {"status": status, "toolchain": "0.1.0"}} if status else None}
    return {**e, **kw}


class TestCatalog(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = pathlib.Path(td.name)
        self.write([
            entry("a-http", "code", stars=90, description="An HTTP server."),
            entry("b-httpd", "proved", stars=5, tags=["http"], license="Apache-2.0"),
            entry("c-json", "proved", description="Parses JSON for HTTP clients.", ecosystem="both", category="data"),
            entry("d-old", "proved", archived=True, tags=["http"]),
            entry("e-json", description="Another."),
        ])
        (self.dir / "checks.json").write_text(json.dumps({"version": 1, "entries": {"a-http": {"linux": [
            {"status": "proved", "first": "1"}, {"status": "code", "first": "2"}]}}}), encoding="utf-8")
        self.c = catalog.Catalog(str(self.dir))

    def write(self, entries):
        cats = [{"id": i, "title": i, "scope": "", "count": 1} for i in ("networking", "data")]
        (self.dir / "index.json").write_text(json.dumps({"categories": cats, "entries": entries}), encoding="utf-8")

    def ids(self, *a, **kw):
        return [p["id"] for p in self.c.search(*a, **kw)["projects"]]

    def test_search_ranks_and_filters(self):
        self.assertEqual(self.ids("http"), ["a-http", "b-httpd", "c-json"])  # name, tag, description; no archived
        self.assertEqual(self.ids("http json"), ["c-json"])  # every word must match
        self.assertEqual(self.ids("nothing"), [])
        self.assertEqual(self.ids(), ["b-httpd", "c-json", "a-http", "e-json"])  # proved first
        self.assertEqual(self.ids("http", proof_check=["proved"], include_archived=True), ["b-httpd", "d-old", "c-json"])
        self.assertEqual(self.ids(proof_check=["untested"]), ["e-json"])
        self.assertEqual(self.ids(ecosystem="antt"), ["c-json"])
        self.assertEqual(self.ids(license="apache-2.0"), ["b-httpd"])
        r = self.c.search(limit=1)
        self.assertEqual((r["total"], len(r["projects"])), (4, 1))
        with self.assertRaisesRegex(LookupError, "networking, data"):
            self.c.search(category="net")

    def test_project_lookup(self):
        for name in ("a-http", "a/http", "https://github.com/A/http.git", "HTTP"):
            self.assertEqual(self.c.project(name)["id"], "a-http")
        self.assertIn("nothing was proved", self.c.project("a-http")["proof_check"]["meaning"])
        with self.assertRaisesRegex(LookupError, "c-json, e-json"):
            self.c.project("json")
        with self.assertRaisesRegex(LookupError, "search_projects"):
            self.c.project("zzz")

    def test_history_is_newest_first(self):
        self.assertEqual([r["status"] for r in self.c.history("a-http")["history"]], ["code", "proved"])
        self.assertEqual(self.c.history("e-json")["history"], [])

    def test_a_stale_copy_survives_a_failed_refresh(self):
        now = [0]
        s = catalog.Source(str(self.dir / "index.json"), clock=lambda: now[0])
        s.get()
        self.write([])
        self.assertEqual(len(s.get()["entries"]), 5)
        now[0] = catalog.MAX_AGE + 1
        self.assertEqual(s.get()["entries"], [])
        (self.dir / "index.json").unlink()
        now[0] *= 3
        self.assertEqual(s.get()["entries"], [])


if __name__ == "__main__":
    unittest.main()
