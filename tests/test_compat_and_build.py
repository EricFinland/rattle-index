import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import build  # noqa: E402
import compat  # noqa: E402


class TestCompatAndBuild(unittest.TestCase):
    def test_rewrite_local_overrides(self):
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "MODULE.bazel"
            p.write_text(
                'module(name = "demo")\nbazel_dep(name = "rattle")\nbazel_dep(name = "dinero")\n'
                'local_path_override(\n    module_name = "rattle",\n    path = "../rattle/rattle",\n)\n'
                'local_path_override(module_name = "dinero", path = "../rattle-dinero")\n'
                'local_path_override(module_name = "unknown", path = "../x")\n'
                'local_path_override(\n    module_name = "rattle",\n'
                '    # A symlink to a checkout (README.md, "Build").\n    path = ".rattle",\n)\n'
                'bazel_dep(name = "platforms", version = "1.0.0")\n',
                encoding="utf-8",
            )
            mods = {"dinero": ("https://github.com/a/rattle-dinero", "v1", "abc123")}
            self.assertEqual(compat.rewrite_local_overrides(p, mods), ["dinero"])
            out = p.read_text(encoding="utf-8")
            self.assertNotIn('module_name = "rattle",', out)
            self.assertIn('git_override(module_name = "dinero", remote = "https://github.com/a/rattle-dinero.git", commit = "abc123")', out)
            self.assertIn('local_path_override(module_name = "unknown"', out)
            self.assertIn('bazel_dep(name = "rattle")', out)
            self.assertNotIn('".rattle"', out)
            self.assertTrue(out.rstrip().endswith('bazel_dep(name = "platforms", version = "1.0.0")'))

    def test_force_rmtree_read_only(self):
        import os
        import stat
        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td) / "out" / "ro"
            d.mkdir(parents=True)
            f = d / "file"
            f.write_text("x", encoding="utf-8")
            os.chmod(f, stat.S_IREAD)
            os.chmod(d, stat.S_IREAD | stat.S_IEXEC)
            compat.force_rmtree(pathlib.Path(td) / "out")
            self.assertFalse((pathlib.Path(td) / "out").exists())

    def test_proof_rotation_and_preservation(self):
        prev = {
            "a": {compat.OS: {"proof_checked_at": "2026-12-20T00:00:00Z"}},
            "b": {compat.OS: {"proof_checked_at": "2026-12-01T00:00:00Z"}},
        }
        self.assertEqual(compat.proof_order(["a", "b", "c"], prev), ["c", "b", "a"])
        proved = {"status": "proved", "stage": "prove", "ref": "v1", "toolchain": "0.1.0"}
        code = {"status": "code", "stage": "code-build", "ref": "v1", "toolchain": "0.1.0"}
        self.assertTrue(compat.keep_proof_result(proved, code))
        self.assertFalse(compat.keep_proof_result(proved, dict(code, ref="v2")))
        self.assertFalse(compat.keep_proof_result(proved, dict(code, status="fail")))
        self.assertFalse(compat.keep_proof_result(None, code))

    def test_antt_dependency_mounts_are_rewritten(self):
        import json
        with tempfile.TemporaryDirectory() as td:
            td = pathlib.Path(td)
            root = td / "repo"
            root.mkdir()
            lib = td / "lib"
            (lib / "native").mkdir(parents=True)
            (root / "antt-project.json").write_text(json.dumps({"name": "perc", "mounts": {"std": "../s", "svm": "../svm-antt"}}))

            def fake_clone(repo, ref, dest, env):
                dest.mkdir(parents=True)
                (dest / "antt-project.json").write_text(json.dumps({"name": "svm", "mounts": {"std": "../rattle-src/std", "svm": "."}}))
                return 0, "", 0

            real = compat.clone_repo
            compat.clone_repo = fake_clone
            try:
                resolved = []
                compat.rewrite_antt_project(root / "antt-project.json", lib, {"svm": ("https://x/svm", "main", None)}, td, {}, resolved)
            finally:
                compat.clone_repo = real
            self.assertEqual(resolved, ["svm"])
            dep = json.loads((td / "deps" / "svm" / "antt-project.json").read_text())["mounts"]
            self.assertEqual(dep["std"], str(lib))
            self.assertEqual(dep["svm"], ".")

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
