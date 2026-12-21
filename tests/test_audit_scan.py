"""Tests for the full-source audit scan, the build cross-checks in validate.py and install snippets."""

import io
import pathlib
import sys
import tarfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import audit  # noqa: E402
import build  # noqa: E402
import validate  # noqa: E402

CRATE = {"kind": "crate", "ecosystem": "rattle", "native": {"foreign_shims": False}, "build": {"system": "bazel"}}


def tarball(files):
    """A GitHub-style archive: every path under one top-level directory."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for path, text in files.items():
            data = text.encode()
            ti = tarfile.TarInfo(f"owner-repo-abc123/{path}")
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def scan(files, entry=CRATE):
    return audit.scan(entry, *audit.read_archive(tarball(files)))


class TestContracts(unittest.TestCase):
    def test_named_and_anonymous_clauses(self):
        src = """
pub fn f(x: u8) -> u8
    requires { x < 10 }
    ensures len { result ≡ x }
    ensures ok_stream { result ≡ true → x ≡ x }
{ x }
// ensures commented { not counted }
"""
        self.assertEqual(len(audit.CONTRACT_CLAUSE.findall(audit.strip_line_comments(src, "//"))), 3)

    def test_partial_functions_are_counted(self):
        info = scan({
            "MODULE.bazel": 'module(name = "m")\nbazel_dep(name = "rattle")\n',
            "BUILD.bazel": 'load("@rattle//bazel:rules.bzl", "rattle_library")\nrattle_library(name = "m")\n',
            "src/lib.rt": "#[partial]\nfn a() ensures { true } {}\n#[partial]\nfn b() {}\n",
        })
        self.assertEqual(info["partial_fns"], 2)
        self.assertEqual(info["contract_clauses"], 1)
        self.assertEqual(info["tier"], "end-to-end")


class TestBuildParsing(unittest.TestCase):
    def test_proved_false_after_a_nested_call(self):
        # The old regex stopped at the first ')', inside glob(), and missed proved = False.
        text = '''
rattle_library(
    name = "json",
    srcs = glob(["src/**/*.rt"]),
    deps = ["@rattle//library/std"],
    proved = False,
)
rattle_library(name = "other", srcs = ["a.rt"])  # proved = False only in a comment
'''
        targets, pfalse, _, _ = audit.parse_build_bazel(text)
        self.assertEqual(targets, ["json", "other"])
        self.assertEqual(pfalse, ["json"])

    def test_antt_project_with_boolean_axioms(self):
        _, axioms, _ = audit.parse_antt_project('{"name": "p", "axioms": true}')
        self.assertEqual(axioms, ["(enabled in antt-project.json)"])


class TestScan(unittest.TestCase):
    def test_every_file_is_read(self):
        files = {
            "MODULE.bazel": 'module(name = "m")\n',
            "BUILD.bazel": 'rattle_library(name = "m", deps = ["@rattle//library/std"])\n',
        }
        for i in range(12):
            files[f"src/f{i}.rt"] = "fn f() ensures { true } {}\n"
        files["proofs/Deep.antt"] = "axiom choice : Type\n"
        info = scan(files)
        self.assertEqual(info["rt_files"], 12)
        self.assertEqual(info["contract_clauses"], 12)
        self.assertEqual(info["axioms"], ["choice"])
        self.assertEqual(info["tier"], "with-axioms")

    def test_labels_are_relative_to_the_module_root(self):
        entry = dict(CRATE, build={"system": "bazel", "subdir": "core"})
        info = scan({
            "core/MODULE.bazel": 'module(name = "core")\n',
            "core/BUILD.bazel": 'rattle_library(name = "core", deps = ["@rattle//library/std"])\n',
            "core/cli/BUILD.bazel": 'rattle_binary(name = "cli", deps = ["@rattle//library/std"])\n',
            "examples/BUILD.bazel": 'rattle_binary(name = "demo", deps = ["@rattle//library/std"])\n',
            "core/src/lib.rt": "fn f() ensures { true } {}\n",
        }, entry)
        self.assertEqual(info["module_roots"], ["core"])
        self.assertEqual(info["module_name"], "core")
        self.assertIn("//:core", info["rattle_targets"])
        self.assertIn("//cli:cli", info["rattle_targets"])
        self.assertIn("///examples:demo", info["rattle_targets"])
        self.assertEqual(info["label_style"], "external")

    def test_test_fixtures_do_not_add_axioms(self):
        info = scan({
            "antt-project.json": '{"name": "p", "mounts": {"std": "../std"}}',
            "src/Lib.antt": "def x : Type 0 := Nat\n",
            "tests/false-proofs/axiom-not-allowed/src/Lib.antt": "axiom chosen : Empty\n",
            "tests/false-proofs/axiom-not-allowed/antt-project.json": '{"name": "t", "axioms": true}',
        }, {"kind": "proof-lib", "ecosystem": "antt", "native": {"foreign_shims": False}})
        self.assertEqual(info["axioms"], [])
        self.assertEqual(info["tier"], "antt-proved")

    def test_in_tree_label_style(self):
        info = scan({
            "BUILD.bazel": 'load("//bazel:rules.bzl", "rattle_library")\nrattle_library(name = "x", deps = ["//library/std"])\n',
            "src/lib.rt": "fn f() ensures { true } {}\n",
        })
        self.assertEqual(info["label_style"], "in-tree")
        self.assertEqual(info["module_roots"], [])


class TestComments(unittest.TestCase):
    def test_commented_out_build_code_is_ignored(self):
        text = ('# rattle_library(name = "old", proved = False, shims = ":c")\n'
                'rattle_library(\n    name = "a#1",  # proved = False until the proof landed\n    tags = ["#x"],\n)\n')
        self.assertEqual(audit.parse_build_bazel(text), (["a#1"], [], [], False))

    def test_code_comments_strings_and_lifetimes(self):
        s = audit.strip_code_comments
        self.assertEqual(s("a // b\nc"), "a \nc")
        self.assertEqual(s("a /* x /* ensures { y } */ z */ b"), "a   b")
        self.assertEqual(s("a /* 1\n2 */ b").count("\n"), 1)
        self.assertEqual(s('let u = "http://x"; // c'), 'let u = "http://x"; ')
        self.assertEqual(s('let u = r#"a "/* b"#; k'), 'let u = r#"a "/* b"#; k')
        self.assertEqual(s("let q = '\"'; // c\nfn f<'a>(x: &'a u8) {} // d"), "let q = '\"'; \nfn f<'a>(x: &'a u8) {} ")
        self.assertEqual(s("let e = '\\''; /* c */ k"), "let e = '\\'';   k")

    def test_contracts_in_block_comments_do_not_count(self):
        info = scan({"MODULE.bazel": 'module(name = "m")', "BUILD.bazel": 'rattle_library(name = "x")',
                     "src/lib.rt": "/* pub fn f() ensures { true } {} */\npub fn g() {}\n"})
        self.assertEqual((info["contract_clauses"], info["pub_fns"], info["tier"]), (0, 1, "memory-safe"))


class TestTiers(unittest.TestCase):
    base = {
        "rattle_targets": ["//:lib"], "proved_false_targets": [], "unproved_modules": [], "rt_files": 3,
        "rs_dialect_files": 0, "antt_files": 0, "has_antt_project": False, "has_specs": False,
        "has_proofs": False, "has_foreign_shims": False, "has_rust_dialect": False, "axioms": [],
        "contract_clauses": 0, "cli_build": None,
    }

    def test_targets_without_any_contract_are_memory_safe(self):
        self.assertEqual(audit.classify_tier(CRATE, dict(self.base)), "memory-safe")
        self.assertEqual(audit.classify_tier(CRATE, dict(self.base, contract_clauses=4)), "end-to-end")
        folders = dict(self.base, has_specs=True, has_proofs=True)
        self.assertEqual(audit.classify_tier(CRATE, folders), "memory-safe")

    def test_code_without_a_proved_build(self):
        no_targets = dict(self.base, rattle_targets=[], contract_clauses=5)
        self.assertEqual(audit.classify_tier(CRATE, no_targets), "unproved")
        self.assertEqual(audit.classify_tier(CRATE, dict(no_targets, cli_build="proved")), "end-to-end")
        mixed = dict(no_targets, antt_files=2, has_antt_project=True)
        self.assertEqual(audit.classify_tier(CRATE, mixed), "antt-proved")

    def test_cli_build_detection(self):
        self.assertEqual(audit.cli_build(["rattle-run --proved --release main.rs"]), "proved")
        self.assertEqual(audit.cli_build(["rattle-run --release -o bin/x main.rs"]), "unproved")
        self.assertEqual(audit.cli_build(["rattle build --unproved src/main.rt"]), "unproved")
        self.assertEqual(audit.cli_build(["rattle build src/main.rt"]), "proved")
        self.assertIsNone(audit.cli_build(["cargo build"]))


class TestBuildMismatches(unittest.TestCase):
    def test_wrong_target_and_missing_module(self):
        a = {"source": "k", "ref": "v1", "module_roots": [""], "module_name": "coil",
             "label_style": "external", "rattle_targets": ["//cli:coil_cli", "//coil:coil"]}
        bad = {"build": {"system": "bazel", "module": "coil", "targets": ["//coil:coil", "//:coil_cli"]}}
        good = {"build": {"system": "bazel", "module": "coil", "targets": ["//coil:coil", "//cli:coil_cli"]}}
        self.assertEqual(len(validate.build_mismatches(bad, a)), 1)
        self.assertEqual(validate.build_mismatches(good, a), [])
        nested = dict(a, module_roots=["core"])
        self.assertIn("no MODULE.bazel", validate.build_mismatches(good, nested)[0])

    def test_in_tree_targets(self):
        a = {"source": "k", "ref": "main", "module_roots": [], "label_style": "in-tree",
             "rattle_targets": ["//:steppers", "//fp:odefloat"]}
        e = {"build": {"system": "bazel", "in_tree": "examples/ode", "targets": ["//examples/ode:steppers"]}}
        self.assertEqual(validate.build_mismatches(e, a), [])
        no_in_tree = {"build": {"system": "bazel", "targets": ["//:steppers"]}}
        self.assertIn("build.in_tree", validate.build_mismatches(no_in_tree, a)[0])
        wrapped = dict(a, label_style="external")
        self.assertEqual(validate.build_mismatches(no_in_tree, wrapped), [])


class TestSnippets(unittest.TestCase):
    meta = {"default_branch": "main", "latest_tag": "v1.0.0", "latest_tag_commit": "abc"}

    def test_subdir_uses_strip_prefix(self):
        e = {"name": "rattlebrain", "repo": "https://github.com/o/rattlebrain",
             "build": {"system": "bazel", "module": "rattlebrain", "subdir": "brain", "targets": ["//:rattlebrain"]}}
        sn = build.build_snippet(e, self.meta)
        self.assertIn('strip_prefix = "brain"', sn)
        self.assertIn('commit = "abc"', sn)

    def test_in_tree_snippet(self):
        e = {"name": "rattle-ode", "repo": "https://github.com/v/rattle-ode",
             "build": {"system": "bazel", "in_tree": "examples/ode", "targets": ["//examples/ode:steppers"]}}
        sn = build.build_snippet(e, self.meta)
        self.assertNotIn("bazel_dep", sn)
        self.assertIn("examples/ode", sn)
        self.assertIn("bazel build //examples/ode:steppers", sn)


class TestDependencies(unittest.TestCase):
    def test_module_deps_and_trust_closure(self):
        mod = """module(name = "app")
bazel_dep(name = "rattle")
bazel_dep(name = "mid")
bazel_dep(name = "tools", dev_dependency = True)
git_override(module_name = "mid", remote = "https://github.com/o/mid.git", commit = "abc")
"""
        self.assertEqual(audit.parse_module_deps(mod), [{"module": "mid", "remote": "https://github.com/o/mid.git"}])

        def x(id_, tier, repo):
            return {"id": id_, "repo": repo, "url": repo, "build": {"module": id_}, "audit": {"tier": tier}}
        entries = [x("app", "end-to-end", "https://github.com/o/app"), x("mid", "end-to-end", "https://github.com/o/mid"),
                   x("base", "with-axioms", "https://github.com/o/base")]
        aud = {
            "app": {"module_deps": [{"module": "mid", "remote": "https://github.com/o/mid.git"}]},
            "mid": {"module_deps": [{"module": "base"}]},
            "base": {"mount_paths": {}},
        }
        build.link_dependencies(entries, aud)
        app, mid, base = entries
        self.assertEqual([d["id"] for d in app["deps"]], ["mid"])
        self.assertEqual(base["used_by"], ["mid"])
        self.assertEqual(app["transitive_deps"], ["base", "mid"])
        self.assertEqual(app["trust_closure"], {"tier": "with-axioms", "from": ["base"]})
        self.assertIsNone(base["trust_closure"])


if __name__ == "__main__":
    unittest.main()
