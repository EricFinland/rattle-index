import json
import pathlib
import sys
import tempfile
import unittest
import xml.dom.minidom
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402
import checks  # noqa: E402
import compat  # noqa: E402
import notify  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent


def r(status, commit="c1", compiler="k1", tc="0.1.0", at="2026-12-01T00:00:00Z", stage="prove", **kw):
    out = {"status": status, "stage": stage, "ref": "main", "commit": commit, "compiler": compiler, "toolchain": tc, "ran_at": at, **kw}
    return {k: v for k, v in out.items() if v is not None}


def history(**results):
    entries = {}
    for id_, rs in results.items():
        rows = []
        for x in rs:
            rows = checks.record(rows, x, x.get("run", ""))
        entries[id_] = {"linux": rows}
    return {"version": 1, "entries": entries}


NEW = {"compiler": "k2", "tc": "0.3.0", "at": "2026-12-15T00:00:00Z"}


class TestReleases(unittest.TestCase):
    def test_a_new_package_of_the_same_compiler_is_not_a_new_rattle(self):
        doc = history(a=[r("proved"), r("proved", tc="0.2.0", at="2026-12-08T00:00:00Z")])
        self.assertEqual(len(doc["entries"]["a"]["linux"]), 1)
        self.assertEqual(len(checks.releases(doc)), 1)
        # A result from before compilers were recorded is told apart by its package version.
        self.assertEqual(len(checks.releases(history(a=[r("proved", compiler=None), r("proved", compiler=None, tc="0.2.0")]))), 2)

    def test_summary_says_what_broke_and_who_is_to_blame(self):
        doc = history(
            same=[r("proved"), r("fail", **NEW)],
            both=[r("proved"), r("proof-fail", "c2", **NEW)],
            theirs=[r("proved"), r("proof-fail", "c2", cause="commit", **NEW)],
            ours=[r("proved"), r("proof-fail", "c2", cause="compiler", **NEW), r("proved", "c3", **{**NEW, "at": "2026-12-20T00:00:00Z"})],
            cured=[r("proof-fail"), r("proved", **NEW)],
            fine=[r("proved"), r("proved", **NEW)],
            late=[r("proved"), r("timeout", **NEW)],
            fresh=[r("proved", **NEW)],
        )
        old, new = checks.releases(doc)
        self.assertEqual((old["counts"], old["broke"], old["fixed"]), ({"proved": 6, "proof-fail": 1}, [], []))
        self.assertEqual({b["id"]: b["blame"] for b in new["broke"]},
                         {"same": "compiler", "both": "both", "theirs": "commit", "ours": "compiler"})
        self.assertEqual({b["id"]: b["now"] for b in new["broke"]}["ours"], "proved")
        self.assertEqual([b["id"] for b in new["fixed"]], ["cured"])

        xs = [{"id": i, "name": i, "repo": f"https://github.com/a/{i}", "kind": "crate", "category": "data"} for i in doc["entries"]]
        page = build.releases_html(xs, doc, "../")
        self.assertIn("4 broke, 2 of them because of Rattle; 1 fixed", page)
        self.assertIn("From Rattle 0.1.0 to 0.3.0", page)

    def test_newest_toolchain(self):
        def rel(v, **kw):
            return {"tag_name": f"v{v}", "assets": [{"name": f"rattle-{v}-linux-x86_64.tar.gz"}], **kw}
        found = [rel("0.9.0"), rel("0.10.0"), rel("0.11.0", assets=[]), rel("0.12.0", prerelease=True), rel("0.13.0", draft=True),
                 rel("1.0.0-rc.1"), rel("$(id)")]
        self.assertEqual(compat.newest_toolchain(found), "0.10.0")
        self.assertIsNone(compat.newest_toolchain([]))

    def test_is_new_compiler(self):
        doc = {"results": {str(i): {"linux": r("proved")} for i in range(4)}}
        self.assertFalse(compat.is_new_compiler(doc, "k1"))
        self.assertTrue(compat.is_new_compiler(doc, "k2"))
        doc["results"]["0"]["linux"]["compiler"] = "k2"  # One project tried by hand does not settle it.
        self.assertTrue(compat.is_new_compiler(doc, "k2"))
        self.assertFalse(compat.is_new_compiler({**doc, "rejected": {"compiler": "k2"}}, "k2"))
        self.assertTrue(compat.is_new_compiler({}, "k1"))

    def test_upgrade_cause_tries_the_commit_that_passed(self):
        tried = []

        def again(status, **kw):
            def check(commit):
                tried.append(commit)
                return r(status, commit, "k2", **kw)
            return check
        old = r("proved")
        self.assertEqual(compat.upgrade_cause(old, r("fail", "c2", "k2"), again("proof-fail")), "compiler")
        self.assertEqual(compat.upgrade_cause(old, r("fail", "c2", "k2"), again("proved")), "commit")
        self.assertIsNone(compat.upgrade_cause(old, r("fail", "c2", "k2"), again("timeout")))
        self.assertIsNone(compat.upgrade_cause(old, r("fail", "c2", "k2"), again("fail", stage="clone")))
        self.assertEqual(tried, ["c1"] * 4)
        self.assertEqual(compat.upgrade_cause(old, r("fail", "c1", "k2"), None), "compiler")
        for a, b in ((old, r("fail", "c2")), (r("fail"), r("fail", "c2", "k2")), (old, r("proved", "c2", "k2")), (None, r("fail"))):
            self.assertIsNone(compat.upgrade_cause(a, b, None))

    def merge(self, td, new, existing, **kw):
        ids = set(new) | set(existing)
        data = pathlib.Path(td) / "data"
        data.mkdir(exist_ok=True)
        (data / "compat.json").write_text(json.dumps({"toolchain": "0.1.0", "upstream_commit": "k1", "results": {
            i: {"linux": x} for i, x in existing.items()}}), encoding="utf-8")
        f = pathlib.Path(td) / "r.json"
        f.write_text(json.dumps({"os": "linux", "toolchain": "0.3.0", "upstream_commit": "k2", "results": new}), encoding="utf-8")
        with mock.patch.object(compat, "ROOT", pathlib.Path(td)), mock.patch.object(compat, "load_entries", lambda: dict.fromkeys(ids)):
            compat.merge([f], "https://example.test/run", **kw)
        return (json.loads(p.read_text(encoding="utf-8")) if (p := data / n).exists() else None for n in ("compat.json", "checks.json"))

    def test_a_compiler_that_fails_nearly_everything_is_not_recorded(self):
        old = {str(i): r("proved", compiler=None) for i in range(20)}
        new = {i: r("fail", compiler=None, tc="0.3.0") for i in old}
        with tempfile.TemporaryDirectory() as td:
            doc, hist = self.merge(td, new, old)
            self.assertEqual(doc["results"]["0"]["linux"]["status"], "proved")
            self.assertEqual((doc["rejected"]["compiler"], doc["rejected"]["broken"], hist), ("k2", 20, None))
        with tempfile.TemporaryDirectory() as td:
            doc, hist = self.merge(td, new, old, accept=True)
            self.assertEqual(doc["results"]["0"]["linux"]["status"], "fail")
            self.assertNotIn("rejected", doc)
            # What was known before the history began is its first row.
            self.assertEqual([(x["status"], x["compiler"]) for x in hist["entries"]["0"]["linux"]], [("proved", "k1"), ("fail", "k2")])
        with tempfile.TemporaryDirectory() as td:
            half = {i: x if int(i) < 10 else r("proved", tc="0.3.0", compiler=None) for i, x in new.items()}
            doc, _ = self.merge(td, half, old)
            self.assertNotIn("rejected", doc)

    def test_only_authors_who_asked_are_told(self):
        run = "https://example.test/run/2"
        doc = history(a=[r("proved"), r("fail", "c2", at="2026-12-08T00:00:00Z", run=run)], b=[r("proved"), r("fail", "c2", run=run)],
                      c=[r("fail"), r("proved", "c2", at="2026-12-08T00:00:00Z", run=run)])
        entries = {"a": {"repo": "https://github.com/a/a", "notify": ["ann"]}, "b": {"repo": "https://github.com/b/b"},
                   "c": {"repo": "https://github.com/c/c", "notify": ["cat"]}}
        opened, closed = notify.messages(doc, entries, run)
        self.assertEqual([(o[0], o[1]) for o in opened], [("a", "Proofs broke: a")])
        self.assertIn("@ann", opened[0][2])
        self.assertIn("https://github.com/a/a/commit/c2", opened[0][2])
        self.assertEqual([c[0] for c in closed], ["c"])
        self.assertEqual(notify.messages(doc, entries, "https://example.test/run/3"), ([], []))

    def test_weekly_digest(self):
        xs = [{"id": i, "name": f"<{i}>", "page": f"https://example.test/e/{i}/", "created": c, "stars": 1}
              for i, c in (("a", "2026-12-09T00:00:00Z"), ("b", "2020-01-01T00:00:00Z"))]
        doc = history(a=[r("proved", at="2026-12-08T00:00:00Z"), r("fail", at="2026-12-15T00:00:00Z", compiler="k2", tc="0.3.0")],
                      gone=[r("proved", at="2026-12-08T00:00:00Z")])
        tags = {"entries": {"b": {"v1": {"date": "2026-12-13"}}}}
        this, last = checks.weeks(xs, doc, tags, "2026-12-16T00:00:00Z")
        self.assertEqual((this["week"], this["ended"], this["broke"], len(this["rattle"])), ("2026-12-14", False, [("a", "new Rattle")], 1))
        self.assertEqual((last["week"], last["ended"], last["new"], last["tags"]), ("2026-12-07", True, ["a"], [("b", "v1")]))
        self.assertEqual(last["proved"], [("a", "first check")])
        self.assertIn("&lt;a&gt;", build.weekly_page(xs, [this, last]))
        busy = {**last, "tags": [("b", "v1.9"), ("b", "v1.10")], "fixed": [("a", "commit not recorded"), ("a", "commit not recorded")]}
        text = build.week_html(busy, {x["id"]: x for x in xs}, "../")
        self.assertIn("</a> v1.10 and 1 more.", text)
        self.assertIn("Proofs pass again: 1.", text)
        self.assertNotIn("not recorded", text)
        feed = build.weekly_feed(xs, [this, last], "2026-12-16T00:00:00Z")
        xml.dom.minidom.parseString(feed)
        self.assertEqual(feed.count("<entry>"), 1)  # The week that is not over yet has no entry.

    def test_status_json_and_project_feed(self):
        x = {"id": "a", "name": "A & B", "repo": "https://github.com/a/a", "page": "https://example.test/e/a/", "compat": {"linux": r("proved")}}
        rec = json.loads(build.status_json([x, {**x, "id": "b", "compat": None}], "t"))["entries"]
        self.assertEqual((rec[0]["status"], rec[0]["compiler"], rec[1]["status"]), ("proved", "k1", "untested"))
        self.assertNotIn("commit", rec[1])
        feed = build.checks_feed([x], [], "2026-12-16T00:00:00Z", only=x)
        xml.dom.minidom.parseString(feed)
        self.assertIn("/e/a/checks.xml", feed)

    def test_the_workflow_names_no_toolchain_version(self):
        text = (ROOT / ".github" / "workflows" / "compat.yml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r'version: "?\d+\.\d+\.\d+')
        daily = "41 2 * * *"
        self.assertEqual(text.count(daily), 3)  # The schedule, and the two steps that tell it from the weekly one.


if __name__ == "__main__":
    unittest.main()
