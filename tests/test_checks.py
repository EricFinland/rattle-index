import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402
import checks  # noqa: E402
import compat  # noqa: E402


def r(status, commit="c1", tc="0.1.0", at="2026-12-01T00:00:00Z", stage="prove"):
    return {"status": status, "stage": stage, "ref": "main", "commit": commit, "toolchain": tc, "ran_at": at}


class TestChecks(unittest.TestCase):
    def rows(self, *results):
        rows = []
        for x in results:
            rows = checks.record(rows, x)
        return rows

    def test_the_same_result_extends_the_last_row(self):
        rows = self.rows(r("proved"), r("proved", at="2026-12-08T00:00:00Z"))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["first"][:10], rows[0]["last"][:10], rows[0]["runs"]), ("2026-12-01", "2026-12-08", 2))
        self.assertEqual(len(self.rows(r("proved"), r("proved", "c2"), r("proved", "c2", "0.2.0"))), 3)

    def test_results_that_say_nothing_about_proofs_are_left_out(self):
        self.assertEqual(self.rows({"status": "skip"}), [])
        self.assertEqual([x["status"] for x in self.rows(r("proved"), r("code", stage="code-build"))], ["proved"])
        self.assertEqual([x["status"] for x in self.rows(r("proved"), r("code", "c2", stage="code-build"))], ["proved", "code"])
        self.assertEqual([x["status"] for x in self.rows(r("proved"), r("code"))], ["proved", "code"])

    def test_changes_and_their_causes(self):
        def c(a, b):
            return checks.change(*self.rows(a, b))
        self.assertEqual(c(r("proved"), r("proof-fail", "c2")), ("broke", "new commit"))
        self.assertEqual(c(r("proved"), r("fail", tc="0.2.0")), ("broke", "new Rattle"))
        self.assertEqual(c(r("proof-fail"), r("axioms", "c2")), ("fixed", "new commit"))
        self.assertEqual(c(r("code"), r("proved", "c2")), ("proved", "new commit"))
        self.assertEqual(c(r("proved"), r("axioms", "c2")), ("changed", "new commit"))
        self.assertEqual(c(r("fail", None), r("proved", None)), ("fixed", "commit not recorded"))
        self.assertIsNone(c(r("proved"), r("proved", "c2")))
        self.assertIsNone(c(r("proved"), r("timeout")))

    def test_merge_writes_the_history_and_the_site_shows_it(self):
        id_ = "a-b"
        with tempfile.TemporaryDirectory() as td, mock.patch.object(compat, "ROOT", pathlib.Path(td)), \
                mock.patch.object(compat, "load_entries", lambda: {id_: (None, {})}):
            f = pathlib.Path(td) / "r.json"
            for x in (r("proved"), r("proof-fail", "c2", at="2026-12-08T00:00:00Z")):
                f.write_text(json.dumps({"os": "linux", "results": {id_: x, "gone": x}}), encoding="utf-8")
                compat.merge([f], "https://example.test/run")
            doc = json.loads((pathlib.Path(td) / "data" / "checks.json").read_text(encoding="utf-8"))
        self.assertEqual(list(doc["entries"]), [id_])
        self.assertEqual([x["status"] for x in doc["entries"][id_]["linux"]], ["proved", "proof-fail"])

        x = {"id": id_, "name": "<b>", "repo": "https://github.com/a/b", "page": "https://example.test/e/a-b/"}
        page = build.check_history_panel(x, doc, "../../")
        self.assertIn("Proofs broke (new commit)", page)
        self.assertIn("https://github.com/a/b/commit/c2", page)
        feed = build.checks_feed([x], checks.events(doc), "2026-12-08T00:00:00Z")
        self.assertIn("&lt;b&gt;: proofs broke", feed)
        self.assertEqual(build.check_history_panel(x, {}, ""), "")


if __name__ == "__main__":
    unittest.main()
