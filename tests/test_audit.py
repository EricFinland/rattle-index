import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import audit  # noqa: E402


class TestAudit(unittest.TestCase):
    def test_parse_build_bazel(self):
        text = '''
load("@rattle//bazel:rules.bzl", "rattle_library", "rattle_test")

rattle_library(
    name = "rattle_web",
    deps = ["@rattle//library/std"],
    proved = False,
)

rattle_library(
    name = "core_lib",
    unproved = ["io", "net"],
    shims = ":ffi_shims",
)

rattle_test(
    name = "rattle_web_test",
    crate = ":rattle_web",
    proved = False,
)
'''
        targets, pfalse, unproved, shims = audit.parse_build_bazel(text)
        self.assertEqual(targets, ["rattle_web", "core_lib"])
        self.assertEqual(pfalse, ["rattle_web"])
        self.assertEqual(unproved, ["io", "net"])
        self.assertTrue(shims)

    def test_parse_module_and_antt_project(self):
        mod = 'module(name = "rattlesnake", version = "0.1.0")'
        self.assertEqual(audit.parse_module_bazel(mod), "rattlesnake")
        proj = '{"name": "perc", "mounts": {"std": "../lib", "svm": "../svm"}, "native-extensions": ["nat"], "axioms": ["Foo.bar"]}'
        mounts, axioms, exts = audit.parse_antt_project(proj)
        self.assertEqual(mounts, ["std", "svm"])
        self.assertEqual(axioms, ["Foo.bar"])
        self.assertEqual(exts, ["nat"])

    def test_classify_tiers(self):
        base = {
            "rattle_targets": ["//:lib"],
            "proved_false_targets": [],
            "unproved_modules": [],
            "rt_files": 4,
            "rs_dialect_files": 0,
            "antt_files": 2,
            "has_antt_project": False,
            "has_specs": True,
            "has_proofs": True,
            "has_foreign_shims": False,
            "has_rust_dialect": False,
            "axioms": [],
            "contract_clauses": 10,
        }
        entry = {"kind": "crate", "ecosystem": "rattle", "native": {"foreign_shims": False}}
        self.assertEqual(audit.classify_tier(entry, dict(base)), "end-to-end")
        self.assertEqual(audit.classify_tier(entry, dict(base, proved_false_targets=["//:lib"])), "unproved")
        self.assertEqual(audit.classify_tier(entry, dict(base, unproved_modules=["net"])), "partial")
        self.assertEqual(audit.classify_tier(entry, dict(base, has_foreign_shims=True)), "with-axioms")
        self.assertEqual(
            audit.classify_tier(
                entry,
                dict(base, rt_files=0, rs_dialect_files=3, has_rust_dialect=True, contract_clauses=0, has_specs=False, has_proofs=False),
            ),
            "memory-safe",
        )
        antt_only = dict(base, rattle_targets=[], rt_files=0, antt_files=5, has_antt_project=True)
        self.assertEqual(audit.classify_tier({"kind": "proof-lib", "ecosystem": "antt", "native": {"foreign_shims": False}}, antt_only), "antt-proved")
        self.assertEqual(audit.classify_tier({"kind": "proof-lib", "ecosystem": "antt", "native": {"foreign_shims": False}}, dict(antt_only, axioms=["A"])), "antt-with-axioms")


if __name__ == "__main__":
    unittest.main()
