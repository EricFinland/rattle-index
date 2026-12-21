"""Static verification audit of Rattle and AnTT repositories into data/audit.json.

    python scripts/audit.py [--only id,id] [--force]

Downloads each repository's source archive at the same ref the compat runner builds and the site's
snippet pins (latest tag, else default branch) and scans every MODULE.bazel, BUILD.bazel,
antt-project.json, .rt, .rs and .antt file in it, without running the compiler.
"""

import argparse
import concurrent.futures as cf
import datetime
import hashlib
import io
import json
import os
import pathlib
import re
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from entries import ROOT, load_entries, load_meta  # noqa: E402

GITHUB = re.compile(r"^https://github\.com/([^/]+/[^/]+)$")
OUT = ROOT / "data" / "audit.json"

# Bump when the scan or the tier rules change: every entry is audited again on the next run.
ALGORITHM = 6
MAX_ARCHIVE_BYTES = 1024 * 1024 * 1024
MAX_FILE_BYTES = 2 * 1024 * 1024

RATTLE_RULE_START = re.compile(r"\b(rattle_library|rattle_binary|rattle_test)\s*\(")
RULE_NAME = re.compile(r'\bname\s*=\s*"([^"]+)"')
PROVED_FALSE = re.compile(r"\bproved\s*=\s*False\b")
UNPROVED_LIST = re.compile(r"\bunproved\s*=\s*\[([^\]]*)\]", re.S)
SHIMS_ATTR = re.compile(r"\b(shims\s*=|compile_shims\s*\()")
ATTR = re.compile(r'\b(\w+)\s*=\s*"([^"]*)"')
# Modules every Rattle crate uses; not dependencies worth drawing.
COMMON_MODULES = {"rattle", "platforms", "bazel_skylib", "rules_cc", "rules_python", "rules_rust", "rules_shell",
                  "rules_license", "rules_pkg", "rules_java", "rules_proto", "protobuf", "apple_support"}
MODULE_NAME = re.compile(r'\bmodule\s*\([^)]*?\bname\s*=\s*"([^"]+)"', re.S)
QUOTED_STR = re.compile(r'"([^"]+)"')

# Contract clauses may be named: `ensures len { ... }` as well as `ensures { ... }`.
CONTRACT_CLAUSE = re.compile(r"\b(requires|ensures|invariant|decreases)\b(?:\s+[A-Za-z_]\w*)?\s*\{")
PARTIAL_FN = re.compile(r"#\[\s*partial\s*\]")
PARTIAL_CRATE = re.compile(r"#!\[\s*partial\s*\]")
RUST_DIALECT = re.compile(r"#!\[dialect\s*\(\s*Rust\s*\)\]")
ANTT_AXIOM = re.compile(r"^\s*axiom\s+([^\s:]+)", re.M)
ANTT_HOLE = re.compile(r"(?<!\S)\?(?!\S)")

# Direct compiler invocations in scripts and CI, for projects built without Bazel.
CLI_PROVED = [re.compile(r"\brattle-run\b[^\n]*--proved\b"), re.compile(r"\brattle\s+build\b(?![^\n]*--unproved)")]
CLI_UNPROVED = [re.compile(r"\brattle-run\b(?![^\n]*--proved)"), re.compile(r"\brattle\s+build\b[^\n]*--unproved")]

PUB_FN = re.compile(r"\bpub(?:\([^)]*\))?\s+(?:(?:const|unsafe|ghost|extern)\s+)*fn\s+([A-Za-z_]\w*)")
CLAUSE_AT = re.compile(r"(requires|ensures|invariant|decreases)\b(?:\s+([A-Za-z_]\w*))?\s*\{")
ATTRS_BEFORE = re.compile(r"((?:[ \t]*(?:#\[[^\]]*\]|///?[^\n]*)[ \t]*\n)*)[ \t]*$")
MAX_CONTRACT_FNS = 30
MAX_CLAUSE_CHARS = 240

SOURCE_EXT = (".rt", ".rs", ".antt")
SCRIPT_EXT = (".sh", ".bash", ".mk")
CONFIG_NAMES = ("BUILD.bazel", "BUILD", "MODULE.bazel", "antt-project.json", "Makefile", "justfile", "Justfile")


def is_script(path):
    return path.endswith(SCRIPT_EXT) or (path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml")))


def cli_build(scripts):
    """'proved' if some script builds Rattle code with proofs, 'unproved' if only without, else None."""
    text = "\n".join(scripts)
    if any(p.search(text) for p in CLI_PROVED):
        return "proved"
    if any(p.search(text) for p in CLI_UNPROVED):
        return "unproved"
    return None


def call_body(text, open_idx):
    """Return the text between the parenthesis at open_idx and its matching close, skipping strings."""
    depth, i, n = 0, open_idx, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            q = text[i:i + 3] if text[i:i + 3] in ('"""', "'''") else c
            j = text.find(q, i + len(q))
            while j != -1 and len(q) == 1 and text[j - 1] == "\\":
                j = text.find(q, j + 1)
            i = (j + len(q)) if j != -1 else n
            continue
        if c == "#":
            j = text.find("\n", i)
            i = j if j != -1 else n
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1:i]
        i += 1
    return text[open_idx + 1:]


def balanced(text, i, open_c, close_c):
    """Index just past the bracket that closes the one at text[i], or len(text)."""
    depth = 0
    for j in range(i, len(text)):
        if text[j] == open_c:
            depth += 1
        elif text[j] == close_c:
            depth -= 1
            if depth == 0:
                return j + 1
    return len(text)


def public_contracts(text, path):
    """[(name, partial, [(kind, label, body)])] for every pub fn in a comment-stripped Rattle source."""
    out = []
    for m in PUB_FN.finditer(text):
        i = text.find("(", m.end())
        if i == -1:
            continue
        i = balanced(text, i, "(", ")")
        clauses = []
        while i < len(text):
            c = CLAUSE_AT.match(text, i)
            if c:
                end = balanced(text, c.end() - 1, "{", "}")
                body = " ".join(text[c.end():end - 1].split())
                if len(body) > MAX_CLAUSE_CHARS:
                    body = body[:MAX_CLAUSE_CHARS - 1] + "…"
                clauses.append((c.group(1), c.group(2) or "", body))
                i = end
                continue
            ch = text[i]
            if ch in "{;":
                break
            if ch in "[(":
                # Types like [u8; 16] or (A, B) in the return position: skip them whole.
                i = balanced(text, i, ch, "]" if ch == "[" else ")")
                continue
            i += 1
        # Attributes sit right above the function; searching from the start of the file is quadratic.
        attrs = ATTRS_BEFORE.search(text, max(0, m.start() - 4000), m.start())
        partial = bool(attrs and PARTIAL_FN.search(attrs.group(1) or ""))
        out.append((m.group(1), partial, clauses, path))
    return out


def iter_calls(text, names):
    """Yield (name, body, start, end) for each top-level call name(...) in Starlark text, parentheses balanced
    and strings and comments skipped, so a ')' inside a comment or string does not end the call."""
    pat = re.compile(r"\b(" + "|".join(map(re.escape, names)) + r")\s*\(")
    pos = 0
    while True:
        m = pat.search(text, pos)
        if not m:
            return
        line_start = text.rfind("\n", 0, m.start()) + 1
        if "#" in text[line_start:m.start()]:
            pos = m.end()
            continue
        body = call_body(text, m.end() - 1)
        end = m.end() + len(body) + 1
        yield m.group(1), body, m.start(), end
        pos = end


def parse_build_bazel(text):
    """Extract rattle targets, proved=False targets, unproved module names and foreign shims.

    Comments are dropped first: a commented-out target or attribute describes nothing that is built.
    """
    text = strip_starlark_comments(text)
    targets, proved_false, unproved = [], [], []
    has_shims = bool(SHIMS_ATTR.search(text))
    for m in RATTLE_RULE_START.finditer(text):
        rule_kind = m.group(1)
        body = call_body(text, m.end() - 1)
        if rule_kind == "rattle_test":
            continue
        nm = RULE_NAME.search(body)
        name = nm.group(1) if nm else rule_kind
        targets.append(name)
        if PROVED_FALSE.search(body):
            proved_false.append(name)
        um = UNPROVED_LIST.search(body)
        if um:
            unproved.extend(QUOTED_STR.findall(um.group(1)))
    return targets, proved_false, unproved, has_shims


def parse_module_deps(text):
    """[{"module": name, "remote"?: url, "path"?: local path}] for non-dev bazel_deps besides the common ones."""
    overrides = {}
    for _, body, _, _ in iter_calls(text, ("git_override", "archive_override", "local_path_override")):
        attrs = dict(ATTR.findall(strip_starlark_comments(body)))
        if attrs.get("module_name"):
            overrides[attrs["module_name"]] = attrs.get("remote") or attrs.get("urls") or attrs.get("path")
    deps = []
    for _, body, _, _ in iter_calls(text, ("bazel_dep",)):
        body = strip_starlark_comments(body)
        if re.search(r"\bdev_dependency\s*=\s*True", body):
            continue
        name = dict(ATTR.findall(body)).get("name")
        if not name or name in COMMON_MODULES or any(d["module"] == name for d in deps):
            continue
        d = {"module": name}
        where = overrides.get(name)
        if where:
            d["remote" if "://" in where or where.startswith("git@") else "path"] = where
        deps.append(d)
    return deps


def antt_mount_paths(text):
    try:
        doc = json.loads(text)
    except ValueError:
        return {}
    mounts = doc.get("mounts") if isinstance(doc, dict) else None
    return {k: str(v) for k, v in mounts.items() if k not in ("std", "native")} if isinstance(mounts, dict) else {}


def parse_module_bazel(text):
    m = MODULE_NAME.search(text)
    return m.group(1) if m else None


def parse_antt_project(text):
    try:
        doc = json.loads(text)
    except ValueError:
        return [], [], []
    if not isinstance(doc, dict):
        return [], [], []
    mounts = sorted((doc.get("mounts") or {}).keys()) if isinstance(doc.get("mounts"), dict) else []
    raw_axioms = doc.get("axioms")
    if isinstance(raw_axioms, list):
        axioms = [str(a) for a in raw_axioms]
    elif raw_axioms:
        axioms = ["(enabled in antt-project.json)"]
    else:
        axioms = []
    exts = doc.get("native-extensions") or []
    exts = [str(x) for x in exts] if isinstance(exts, list) else []
    return mounts, axioms, exts


def strip_line_comments(text, prefix):
    return "\n".join(line.split(prefix, 1)[0] for line in text.splitlines())


STARLARK_TOKEN = re.compile(r'"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\''
                            r'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|#[^\n]*', re.S)


def strip_starlark_comments(text):
    """Remove # comments from Starlark, leaving a # inside a string alone."""
    return STARLARK_TOKEN.sub(lambda m: "" if m.group().startswith("#") else m.group(), text)


CODE_TOKEN = re.compile(r'\br(#*)"|"|\'(?:\\[^\n][^\'\n]*|[^\\\'\n])\'|//|/\*')
BLOCK_EDGE = re.compile(r"/\*|\*/")
STRING_END = re.compile(r'(?:[^"\\]|\\.)*"', re.S)


def strip_code_comments(text):
    """Remove // and nested /* */ comments from Rattle or Rust source, keeping strings and line breaks."""
    out, pos = [], 0
    while True:
        m = CODE_TOKEN.search(text, pos)
        if not m:
            out.append(text[pos:])
            return "".join(out)
        tok = m.group()
        if tok == "//":
            out.append(text[pos:m.start()])
            end = text.find("\n", m.end())
            pos = end if end != -1 else len(text)
        elif tok == "/*":
            out.append(text[pos:m.start()])
            depth, end = 1, m.end()
            while depth:
                e = BLOCK_EDGE.search(text, end)
                if not e:
                    end = len(text)
                    break
                depth += 1 if e.group() == "/*" else -1
                end = e.end()
            out.append("\n" * text.count("\n", m.start(), end) or " ")
            pos = end
        else:
            end = m.end()
            if tok == '"':
                e = STRING_END.match(text, end)
                end = e.end() if e else len(text)
            elif tok.startswith("r"):
                close = text.find('"' + m.group(1), end)
                end = close + 1 + len(m.group(1)) if close != -1 else len(text)
            out.append(text[pos:end])
            pos = end


def classify_tier(entry, info):
    """Infer a static verification tier from build rules, sources, axioms and shims."""
    has_rattle = bool(info["rattle_targets"] or info["rt_files"] > 0 or info["rs_dialect_files"] > 0)
    has_antt = bool(info["antt_files"] > 0 or info["has_antt_project"])

    if entry["kind"] in ("tool", "editor", "fork", "learning-resource") and not info["rattle_targets"] and not has_antt:
        return "not-applicable"

    def antt_tier():
        return "antt-with-axioms" if info["axioms"] else "antt-proved"

    if has_rattle:
        targets = info["rattle_targets"]
        pfalse = info["proved_false_targets"]
        unproved = info["unproved_modules"]
        if targets and len(pfalse) >= len(targets):
            return "unproved"
        if not targets and info.get("cli_build") != "proved":
            # Rattle code with no Bazel target and no script building it with proofs: nothing shows it is
            # verified. A mixed project is then judged by its AnTT side.
            return antt_tier() if has_antt else "unproved"
        if pfalse or unproved:
            return "partial"
        if info["has_foreign_shims"] or (entry.get("native") or {}).get("foreign_shims") or info["axioms"]:
            return "with-axioms"
        if info["contract_clauses"] > 0:
            return "end-to-end"
        # Built through the verifier but states no functional property: memory and type safety only. A specs/
        # or proofs/ directory is not enough, since project templates create one with a one-line stub.
        return "memory-safe"

    if has_antt:
        return antt_tier()

    return "not-applicable"


def empty_audit(source=None, ref=None):
    return {
        "tier": "not-applicable",
        "rt_files": 0,
        "rs_dialect_files": 0,
        "antt_files": 0,
        "bazel_files": 0,
        "has_specs": False,
        "has_proofs": False,
        "has_lemmas": False,
        "has_antt_project": False,
        "has_module_bazel": False,
        "module_name": None,
        "module_roots": [],
        "rattle_targets": [],
        "proved_false_targets": [],
        "unproved_modules": [],
        "has_foreign_shims": False,
        "has_rust_dialect": False,
        "axioms": [],
        "native_extensions": [],
        "mounts": [],
        "module_deps": [],
        "mount_paths": {},
        "contract_clauses": 0,
        "partial_fns": 0,
        "holes": 0,
        "pub_fns": 0,
        "pub_fns_specified": 0,
        "contracts": [],
        "cli_build": None,
        "label_style": None,
        "ref": ref,
        "source": source,
    }


def audit_ref(meta, entry=None):
    """The ref the compat runner builds and the snippet pins, and a key that changes when it moves."""
    tag = meta.get("latest_tag")
    if tag:
        return tag, source_key("tag", tag, meta.get("latest_tag_commit"), entry)
    branch = meta.get("default_branch") or "main"
    return branch, source_key("branch", branch, meta.get("last_commit"), entry)


def source_key(kind, ref, stamp, entry=None):
    # The algorithm version is part of the key, so changing the scan re-audits each entry once; so is a
    # digest of the entry's [build] table, since target labels are read relative to build.subdir.
    build = json.dumps((entry or {}).get("build") or {}, sort_keys=True)
    digest = hashlib.sha256(build.encode()).hexdigest()[:8]
    return f"a{ALGORITHM}:{kind}:{ref}@{stamp or ''}#{digest}"


_TOKEN = None


def gh_token():
    global _TOKEN
    if _TOKEN is None:
        _TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
        if not _TOKEN:
            try:
                p = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20)
                _TOKEN = p.stdout.strip() if p.returncode == 0 else ""
            except (OSError, subprocess.TimeoutExpired):
                _TOKEN = ""
    return _TOKEN


class _Capped(io.RawIOBase):
    """A read-only stream that fails once more than limit bytes have been read."""

    def __init__(self, raw, limit):
        self.raw, self.left = raw, limit

    def readable(self):
        return True

    def readinto(self, b):
        n = self.raw.readinto(b)
        self.left -= n or 0
        if self.left < 0:
            raise RuntimeError(f"archive larger than {MAX_ARCHIVE_BYTES >> 20} MiB")
        return n


def read_archive_stream(stream):
    """Return (all file paths, {path: text} for the files the audit reads), paths relative to the repo root."""
    paths, texts = [], {}
    with tarfile.open(fileobj=stream, mode="r|gz") as tf:
        for ti in tf:
            if not ti.isfile():
                continue
            parts = ti.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            path = parts[1]
            paths.append(path)
            base = path.rsplit("/", 1)[-1]
            if (base in CONFIG_NAMES or path.endswith(SOURCE_EXT) or is_script(path)) and ti.size <= MAX_FILE_BYTES:
                f = tf.extractfile(ti)
                if f:
                    texts[path] = f.read().decode("utf-8", "replace")
    return paths, texts


def read_archive(data):
    return read_archive_stream(io.BytesIO(data))


def fetch_tree(full, ref):
    """Stream a repository tarball at ref into (paths, texts). Returns None when the ref does not exist."""
    url = f"https://codeload.github.com/{full}/tar.gz/{urllib.parse.quote(ref, safe='')}"
    headers = {"User-Agent": "rattle-index-audit"}
    tok = gh_token()
    if tok:
        headers["Authorization"] = f"token {tok}"
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as r:
                return read_archive_stream(io.BufferedReader(_Capped(r, MAX_ARCHIVE_BYTES), 1 << 20))
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                return None
            last = ex
        except (urllib.error.URLError, TimeoutError, ConnectionError, tarfile.ReadError, EOFError) as ex:
            last = ex
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"download failed: {last}")


def is_test_path(p):
    parts = p.split("/")
    return any(x in ("tests", "test", "benches", "examples", "fuzz") for x in parts[:-1])


def dirname(p):
    return p.rsplit("/", 1)[0] if "/" in p else ""


def scan(entry, paths, texts):
    """Compute the audit fields from a repository's files."""
    def has_folder(name):
        return any(p.startswith(f"{name}/") or f"/{name}/" in p for p in paths)

    def depth_order(ps):
        return sorted(ps, key=lambda p: (p.count("/"), len(p), p))

    by_base = {}
    for p in paths:
        by_base.setdefault(p.rsplit("/", 1)[-1], []).append(p)

    module_paths = depth_order(by_base.get("MODULE.bazel", []))
    module_roots = [dirname(p) for p in module_paths]
    subdir = ((entry.get("build") or {}).get("subdir") or "").strip("/")
    root = subdir if subdir in module_roots else (module_roots[0] if module_roots else subdir)

    module_name = None
    module_deps = []
    root_module = f"{root}/MODULE.bazel" if root else "MODULE.bazel"
    main_module = root_module if root_module in texts else (module_paths[0] if module_paths and module_paths[0] in texts else None)
    if main_module:
        module_name = parse_module_bazel(texts[main_module])
        module_deps = parse_module_deps(texts[main_module])

    def label(pkg):
        if root and (pkg == root or pkg.startswith(root + "/")):
            rel = pkg[len(root):].lstrip("/")
        elif not root:
            rel = pkg
        else:
            rel = "/" + pkg  # outside the module root: keep the repository path, marked by a leading /
        return f"//{rel}:"

    rattle_targets, proved_false, unproved_mods = [], [], []
    rattle_bazel_count = 0
    styles = set()
    has_shims = bool((entry.get("native") or {}).get("foreign_shims"))
    for bp in depth_order(by_base.get("BUILD.bazel", []) + by_base.get("BUILD", [])):
        body = texts.get(bp) or ""
        if "rattle_" not in body and "@rattle//" not in body:
            continue
        rattle_bazel_count += 1
        if "@rattle//" in body:
            styles.add("external")
        if re.search(r'load\(\s*"//bazel:rules\.bzl"', body) or '"//library/std"' in body:
            styles.add("in-tree")
        prefix = label(dirname(bp))
        ts, pf, um, sh = parse_build_bazel(body)
        rattle_targets.extend(prefix + t for t in ts)
        proved_false.extend(prefix + t for t in pf)
        unproved_mods.extend(um)
        has_shims = has_shims or sh

    mounts, axioms, native_exts = set(), [], set()
    mount_paths = {}
    # Projects under tests/, examples/, benches/ or fuzz/ are fixtures: a test that an axiom is refused
    # carries one on purpose. They do not describe what the project itself rests on.
    for ap in depth_order(p for p in by_base.get("antt-project.json", []) if not is_test_path(p)):
        for k, v in antt_mount_paths(texts.get(ap) or "").items():
            mount_paths.setdefault(k, v)
        ms, axs, exts = parse_antt_project(texts.get(ap) or "")
        mounts.update(ms)
        native_exts.update(exts)
        axioms.extend(a for a in axs if a not in axioms)

    rt_paths = [p for p in paths if p.endswith(".rt")]
    rs_paths = [p for p in paths if p.endswith(".rs")]
    antt_paths = [p for p in paths if p.endswith(".antt")]

    contract_clauses = partial_fns = holes = rs_dialect_files = 0
    has_rust_dialect = False
    api = []
    for p in rt_paths:
        clean = strip_code_comments(texts.get(p) or "")
        if not is_test_path(p):
            api.extend(public_contracts(clean, p))
        contract_clauses += len(CONTRACT_CLAUSE.findall(clean))
        partial_fns += len(PARTIAL_FN.findall(clean)) + len(PARTIAL_CRATE.findall(clean))
        if RUST_DIALECT.search(clean):
            has_rust_dialect = True

    rattle_dirs = {dirname(bp) for bp in by_base.get("BUILD.bazel", []) + by_base.get("BUILD", [])
                   if "rattle_" in (texts.get(bp) or "")}
    if rattle_bazel_count > 0 or entry["ecosystem"] in ("rattle", "both"):
        for p in rs_paths:
            clean = strip_code_comments(texts.get(p) or "")
            # A .rs file under <crate>/src/ where <crate> has a Rattle BUILD file is Rust-dialect Rattle.
            crate_dir = "" if p.startswith("src/") else (p.split("/src/", 1)[0] if "/src/" in p else None)
            in_rattle_crate = crate_dir is not None and crate_dir in rattle_dirs
            if RUST_DIALECT.search(clean) or in_rattle_crate:
                rs_dialect_files += 1
                has_rust_dialect = True
                if not is_test_path(p):
                    api.extend(public_contracts(clean, p))
                contract_clauses += len(CONTRACT_CLAUSE.findall(clean))
                partial_fns += len(PARTIAL_FN.findall(clean))

    for p in antt_paths:
        if is_test_path(p):
            continue
        clean = strip_line_comments(texts.get(p) or "", "--")
        for ax in ANTT_AXIOM.findall(clean):
            if ax not in axioms:
                axioms.append(ax)
        holes += len(ANTT_HOLE.findall(clean))

    info = {
        "rt_files": len(rt_paths),
        "rs_dialect_files": rs_dialect_files,
        "antt_files": len(antt_paths),
        "bazel_files": rattle_bazel_count,
        "has_specs": has_folder("specs"),
        "has_proofs": has_folder("proofs"),
        "has_lemmas": has_folder("lemmas"),
        "has_antt_project": bool(by_base.get("antt-project.json")),
        "has_module_bazel": bool(module_paths),
        "module_name": module_name,
        "module_roots": module_roots,
        "rattle_targets": sorted(set(rattle_targets)),
        "proved_false_targets": sorted(set(proved_false)),
        "unproved_modules": sorted(set(unproved_mods)),
        "has_foreign_shims": has_shims,
        "has_rust_dialect": has_rust_dialect,
        "axioms": sorted(set(axioms)),
        "native_extensions": sorted(native_exts),
        "mounts": sorted(mounts),
        "module_deps": module_deps,
        "mount_paths": mount_paths,
        "contract_clauses": contract_clauses,
        "partial_fns": partial_fns,
        "holes": holes,
        "label_style": "external" if styles == {"external"} else ("in-tree" if "in-tree" in styles else None),
        "pub_fns": len(api),
        "pub_fns_specified": sum(1 for _, _, cl, _ in api if cl),
        "contracts": [
            {"fn": name, "file": path, **({"partial": True} if partial else {}),
             "clauses": [{"kind": k, **({"label": lb} if lb else {}), "text": body} for k, lb, body in cl]}
            for name, partial, cl, path in sorted(
                (x for x in api if x[2]), key=lambda x: (x[3].count("/"), x[3], x[0])
            )[:MAX_CONTRACT_FNS]
        ],
        "cli_build": cli_build(t for pth, t in texts.items() if is_script(pth) or pth.rsplit("/", 1)[-1] in ("Makefile", "justfile", "Justfile")),
    }
    info["tier"] = classify_tier(entry, info)
    return info


def audit_repo(entry, meta):
    repo_url = (meta or {}).get("canonical_repo") or entry.get("repo") or ""
    m = GITHUB.match(repo_url)
    if not m or not (meta or {}).get("exists", False):
        return None
    ref, source = audit_ref(meta, entry)

    # Compiler forks and non-buildable editor/doc repos do not carry standalone crate verdicts.
    if entry["kind"] in ("fork", "editor"):
        return empty_audit(source, ref)
    if entry["kind"] in ("tool", "learning-resource") and not entry.get("build"):
        return empty_audit(source, ref)

    tree = fetch_tree(m.group(1), ref)
    if tree is None and ref != meta.get("default_branch"):
        ref = meta.get("default_branch") or "main"
        source = source_key("branch", ref, meta.get("last_commit"), entry)
        tree = fetch_tree(m.group(1), ref)
    if tree is None:
        raise RuntimeError(f"no archive for ref {ref}")
    info = scan(entry, *tree)
    info["ref"] = ref
    info["source"] = source
    return info


def save_audit(out):
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = {"version": 1, "algorithm": ALGORITHM, "audited_at": now_iso, "entries": dict(sorted(out.items()))}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", default="", help="entry ids to audit, comma-separated")
    ap.add_argument("--force", action="store_true", help="re-audit even when the audited ref has not moved")
    a = ap.parse_args()
    only = {i.strip() for i in a.only.split(",") if i.strip()}

    entries = load_entries()
    meta = load_meta()
    old_doc = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"entries": {}}
    old = old_doc.get("entries", {})
    current = f"a{ALGORITHM}:"
    out = {id_: old[id_] for id_ in entries if id_ in old}

    todo = []
    for id_, (_, e) in entries.items():
        if only and id_ not in only:
            continue
        m = meta.get(id_)
        if not m or not m.get("exists"):
            continue
        prev = old.get(id_)
        if not a.force and prev and prev.get("source") == audit_ref(m, e)[1]:
            continue
        todo.append((id_, e, m))

    def work(item):
        id_, e, m = item
        try:
            return id_, audit_repo(e, m), None
        except Exception as ex:
            return id_, None, str(ex)

    print(f"auditing {len(todo)} of {len(entries)} entries...", flush=True)
    failed = 0
    with cf.ThreadPoolExecutor(6) as ex:
        for i, (id_, res, err) in enumerate(ex.map(work, todo), 1):
            if res is not None:
                out[id_] = res
            elif err:
                failed += 1
                # Drop a result from an older algorithm rather than keep a verdict it would no longer give.
                if not str((out.get(id_) or {}).get("source") or "").startswith(current):
                    out.pop(id_, None)
                print(f"  audit failed for {id_}: {err}", file=sys.stderr)
            if i % 20 == 0 or i == len(todo):
                save_audit(out)
                print(f"  audited {i}/{len(todo)}", flush=True)

    save_audit(out)
    tiers = {}
    for v in out.values():
        t = v.get("tier", "unknown")
        tiers[t] = tiers.get(t, 0) + 1
    print(f"wrote {OUT.relative_to(ROOT)}: {len(out)} entries, {failed} failed, tiers={tiers}")


if __name__ == "__main__":
    main()
