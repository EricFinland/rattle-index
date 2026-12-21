import pathlib
import sys
import tomllib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import judge  # noqa: E402
import triage  # noqa: E402
import verify  # noqa: E402


class TestVerifyAndTriage(unittest.TestCase):
    def test_rattle_code_detection(self):
        rt = "#[total]\npub fn at(&self, i: usize) -> &T requires { i < length self.now } ensures { result ≡ 0 } {}"
        self.assertTrue(verify.is_rattle_code(rt))
        self.assertFalse(verify.is_rattle_code("hello world subtitle text"))

    def test_antt_code_detection(self):
        antt = "from std.Nat use zero, ℕ\ndata Bag : Type 0 where\n  [] : Bag\nsum : Bag → ℕ\n"
        self.assertTrue(verify.is_antt_code(antt))
        self.assertFalse(verify.is_antt_code("print('hello')"))

    def test_namesake_exclusions(self):
        conda = {"meta": {"description": "Rust crates for conda-forge rattler-build"}, "readme_head": "conda/rattler"}
        self.assertIn("Conda", triage.auto_reason(conda, {}) or "")
        r_gui = {"meta": {"description": "R Analytics data mining in R"}, "readme_head": "gjwgit/rattle"}
        self.assertIn("R Rattle", triage.auto_reason(r_gui, {}) or "")
        real = {"meta": {"description": "Web framework"}, "has_rattle_bazel": True, "readme_head": ""}
        self.assertIsNone(triage.auto_reason(real, {}))

    def test_toml_entry_round_trips_every_build_field(self):
        build = {"system": "bazel", "targets": ["//examples/ode:steppers"], "subdir": "crate", "in_tree": "examples/ode"}
        e = {"id": "a-b", "name": "b", "ecosystem": "rattle", "kind": "crate", "category": "math-and-science",
             "tags": ["ode"], "repo": "https://github.com/a/b", "description": "Steppers for differential equations.",
             "platforms": [], "build": build, "native": {"foreign_shims": False}}
        self.assertEqual(tomllib.loads(judge.toml_entry(e)), e)


if __name__ == "__main__":
    unittest.main()
