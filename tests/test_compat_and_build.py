import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402
import compat  # noqa: E402


class TestCompatAndBuild(unittest.TestCase):
    def test_strip_rattle_local_override(self):
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "MODULE.bazel"
            p.write_text(
                'module(name = "demo")\nbazel_dep(name = "rattle")\n'
                'local_path_override(\n    module_name = "rattle",\n    path = "../rattle/rattle",\n)\n',
                encoding="utf-8",
            )
            compat.strip_rattle_local_override(p)
            out = p.read_text(encoding="utf-8")
            self.assertNotIn("local_path_override(", out)
            self.assertIn('bazel_dep(name = "rattle")', out)

    def test_plan_modes(self):
        m = {"exists": True, "default_branch": "main", "latest_tag": None}
        e_bazel = {"kind": "crate", "repo": "https://github.com/a/b", "build": {"system": "bazel"}}
        e_antt = {"kind": "proof-lib", "repo": "https://github.com/a/c", "build": {"system": "antt"}}
        e_ed = {"kind": "editor", "repo": "https://github.com/a/d"}
        self.assertEqual(compat.plan(e_bazel, m), ("bazel", "main"))
        self.assertEqual(compat.plan(e_antt, m), ("antt", "main"))
        self.assertEqual(compat.plan(e_ed, m)[0], "skip")

    def test_build_snippets(self):
        e_b = {
            "name": "rattly",
            "repo": "https://github.com/boracomet/rattly",
            "build": {"system": "bazel", "module": "rattle_web", "targets": ["//:rattle_web"]},
        }
        m_b = {"default_branch": "main", "latest_tag": None}
        sn = build.build_snippet(e_b, m_b)
        self.assertIn('bazel_dep(name = "rattle_web")', sn)
        self.assertIn('@rattle_web//:rattle_web', sn)

        e_a = {
            "name": "percolator-antt",
            "repo": "https://github.com/aeyakovenko/percolator-antt",
            "build": {"system": "antt", "mount": "perc"},
        }
        sn_a = build.build_snippet(e_a, m_b)
        self.assertIn('"perc": "../percolator-antt"', sn_a)


if __name__ == "__main__":
    unittest.main()
