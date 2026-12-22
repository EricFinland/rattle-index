"""Build-test and proof-check Rattle and AnTT entries on Linux x86-64.

Statuses:
  proved      - Bazel proof build or `antt check` succeeded, with nothing excluded and no axioms
  axioms      - proof check succeeded with declared axioms or foreign shims
  partial     - proof check succeeded, but some targets set `proved = False` or list `unproved` modules
  code        - Rattle code built (`--output_groups=code`); proofs not run, or every target opts out of them
  proof-fail  - Rattle code built, but the proof build failed
  fail        - clone, code build or `antt check` failed
  timeout     - the build or the proof check exceeded its time or memory limit
  skip        - entry is not build-tested

    python scripts/compat.py libs [--shard 0/2] [--only id,id] [--stale]
    python scripts/compat.py run --out F [--shard 0/2] [--only id,id] [--stale] [--prove]
    python scripts/compat.py merge F... [--run-url URL] [--accept]
    python scripts/compat.py newest     the newest toolchain version there is
    python scripts/compat.py is-new     whether the installed compiler still has to be tried on the index
"""

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from audit import (  # noqa: E402
    ANTT_AXIOM, ATTR, is_test_path, iter_calls, parse_build_bazel, strip_code_comments, strip_line_comments,
    strip_starlark_comments,
)
import checks  # noqa: E402
from entries import ROOT, load_entries, load_meta  # noqa: E402

OS = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}.get(platform.system(), "linux")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
CODE_TIMEOUT = 900
PROVE_TIMEOUT = 1500
ANTT_TIMEOUT = 600
MIN_FREE_BYTES = 6 * 1024 ** 3
BASE = None
# Bazel caches shared by every entry of a run: downloads and actions are reused instead of redone.
CACHE_DIR = pathlib.Path(os.environ.get("COMPAT_CACHE") or (pathlib.Path(tempfile.gettempdir()) / "rattle-compat-cache"))


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def shard_of(id_, n):
    return int(hashlib.sha256(id_.encode()).hexdigest(), 16) % n


def toolchain_info():
    """Detect installed Rattle toolchain metadata from RATTLE_HOME or PATH."""
    home = os.environ.get("RATTLE_HOME")
    if home:
        p = pathlib.Path(home)
        meta_file = p / "TOOLCHAIN.json"
        if meta_file.exists():
            try:
                doc = json.loads(meta_file.read_text(encoding="utf-8"))
                ver = doc.get("version") or p.name
                commit = doc.get("upstream_commit") or doc.get("commit") or "unknown"
                return p, str(ver), str(commit)[:12]
            except ValueError:
                pass
        return p, p.name, "unknown"
    exe = shutil.which("rattle")
    if exe:
        p = pathlib.Path(exe).resolve().parent.parent
        return p, p.name, "unknown"
    return None, "unknown", "unknown"


def load_compat_doc():
    """data/compat.json, with the compiler named in results that date from before each one said it."""
    p = ROOT / "data" / "compat.json"
    doc = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    if doc.get("upstream_commit"):
        for per_os in (doc.get("results") or {}).values():
            for r in per_os.values():
                if r.get("toolchain") == doc.get("toolchain") and r.get("status") != "skip":
                    r.setdefault("compiler", doc["upstream_commit"])
    return doc


def load_compat():
    return load_compat_doc().get("results") or {}


TOOLCHAIN_REPO = "rattle-tools/rattle-toolchain"


def newest_toolchain(found):
    """The newest version in GitHub's list of the toolchain's releases that has a Linux archive."""
    versions = []
    for r in found:
        v = (r.get("tag_name") or "").removeprefix("v")
        if r.get("draft") or r.get("prerelease") or not re.fullmatch(r"\d+(\.\d+){1,3}", v):
            continue
        if any(a.get("name") == f"rattle-{v}-linux-x86_64.tar.gz" for a in r.get("assets") or []):
            versions.append(v)
    return max(versions, key=checks.version_key) if versions else None


def print_newest_toolchain():
    import ghapi
    v = newest_toolchain(ghapi.rest(f"repos/{TOOLCHAIN_REPO}/releases", {"per_page": 100}) or [])
    if not v:
        sys.exit(f"found no usable release of {TOOLCHAIN_REPO}")
    print(v)


def is_new_compiler(doc, commit):
    """Whether most of the recorded results are from other compilers, and this one was not turned down before."""
    if (doc.get("rejected") or {}).get("compiler") == commit:
        return False
    verdicts = [r for per_os in (doc.get("results") or {}).values() for r in per_os.values() if r.get("status") != "skip"]
    return 2 * sum(r.get("compiler") == commit for r in verdicts) <= len(verdicts)


def print_is_new():
    _, tc, commit = toolchain_info()
    if commit == "unknown":
        sys.exit("the installed toolchain doesn't say which compiler it has")
    new = is_new_compiler(load_compat_doc(), commit)
    print(f"toolchain {tc} has compiler {commit}, which is {'new' if new else 'not new'} to the index", file=sys.stderr)
    print("true" if new else "false")


def select_ids(es, shard="0/1", only="", stale=False, compiler=None):
    k, n = (int(x) for x in shard.split("/"))
    ids = {i.strip() for i in only.split(",") if i.strip()} if only else None
    todo = [i for i in es if (ids is None or i in ids) and shard_of(i, n) == k]
    if not stale:
        return todo
    prev = load_compat()
    return [
        i for i in todo
        if not (r := (prev.get(i) or {}).get(OS))
        or (r.get("status") != "skip" and r.get("compiler") != compiler)
    ]


def plan(e, m):
    """Decide how to test an entry: ('skip', reason) | (mode, ref)."""
    c = e.get("compat") or {}
    if c.get("skip"):
        return "skip", c["skip"]
    if not e.get("repo"):
        return "skip", "not a repository"
    if not m:
        return "skip", "no fetched metadata yet"
    if not m.get("exists"):
        return "skip", "repository is unavailable"
    ref = m.get("latest_tag") or m.get("default_branch")
    if not ref:
        return "skip", "no default branch or tag"

    if c.get("mode"):
        return c["mode"], ref

    build = e.get("build") or {}
    bsys = build.get("system")
    if c.get("entry"):
        return "rattle-cli", ref
    if bsys == "bazel":
        return "bazel", ref
    if bsys == "antt":
        return "antt", ref
    if bsys == "rattle-cli" and build.get("entry"):
        return "rattle-cli", ref

    if e["kind"] in ("crate", "binding", "app"):
        return "bazel", ref
    if e["kind"] == "proof-lib":
        return "antt", ref

    kind = e["kind"].replace("-", " ")
    return "skip", f"{'an' if kind[0] in 'aeiou' else 'a'} {kind} is not build-tested"


def libs(shard="0/1", only="", stale=False):
    es = {id_: e for id_, (_, e) in load_entries().items()}
    ms = load_meta()
    _, _, commit = toolchain_info()
    seen = []
    for id_ in select_ids(es, shard, only, stale, commit):
        if plan(es[id_], ms.get(id_))[0] == "skip":
            continue
        for lib in (es[id_].get("native", {}).get("system_libs") or {}).get(OS, []):
            if lib not in seen:
                seen.append(lib)
    print("\n".join(seen))


def sh(cmd, cwd, env, timeout):
    t0 = time.time()
    try:
        r = subprocess.run(
            cmd, cwd=cwd, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
        out, rc = (r.stdout or "") + (r.stderr or ""), r.returncode
    except subprocess.TimeoutExpired as ex:
        out = ex.stdout or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        out += f"\n(timed out after {timeout}s)"
        rc = -1
    out = ANSI.sub("", out)
    return rc, (tidy(out, BASE) if BASE else out), round(time.time() - t0, 1)


def tidy(log, base):
    for b in {str(base), str(base).replace("\\", "/"), os.path.realpath(base)}:
        log = log.replace(b, "")
    return log


def first_error(log):
    lines = [ln.strip() for ln in log.splitlines() if ln.strip()]
    # What the compiler or a build rule says is wrong, rather than Bazel's line about the step that failed.
    for ln in lines:
        if re.match(r"error(\[\w+\])?: |Error in \w+: ", ln):
            return ln[:240]
    for pat in (r"\berror\b[: ]|ERROR:|fatal error|rejected|OutOfMemory", r"timed out|not found|cannot|no such", r"failed"):
        for ln in lines:
            if re.search(pat, ln, re.I):
                return ln[:240]
    return lines[-1][:240] if lines else ""


def result(status, ref, stage, log="", **extra):
    r = {"status": status, "ref": ref, "stage": stage}
    if log:
        r["detail"] = first_error(log)
        r["log"] = log[-3000:]
    r.update(extra)
    return r


def clone_repo(repo_url, ref, dest, env):
    if ref and re.fullmatch(r"[0-9a-f]{40,64}", ref):
        # git clone takes no commit, so fetch it on its own.
        log = ""
        dest.mkdir(parents=True, exist_ok=True)
        for args in (["init", "-q"], ["fetch", "-q", "--depth", "1", repo_url + ".git", ref], ["checkout", "-q", "FETCH_HEAD"],
                     ["submodule", "update", "-q", "--init", "--recursive", "--depth", "1"]):
            rc, log, _ = sh(["git", *args], dest, env, 300)
            if rc != 0:
                break
        return rc, log, 0
    return sh(
        ["git", "clone", "--depth", "1", *(["--branch", ref] if ref else []), "--recurse-submodules",
         "--shallow-submodules", repo_url + ".git", str(dest)],
        dest.parent, env, 300,
    )


def head_commit(repo_dir, env):
    """The commit a clone is at, so a result can be tied to code rather than to a branch name that moves."""
    rc, out, _ = sh(["git", "rev-parse", "HEAD"], repo_dir, env, 60)
    out = out.strip()
    return out if rc == 0 and re.fullmatch(r"[0-9a-f]{40,64}", out) else None


def proof_gaps(root, prefix=""):
    """What the sources under root exclude from the proof build, which Bazel does not report on success.

    Read before building, from every BUILD file and .antt source. Labels are relative to root, below prefix.
    """
    root = pathlib.Path(root)
    gaps = {"targets": [], "proved_false": [], "unproved_modules": [], "shims": False, "axioms": []}
    for d, dirnames, files in os.walk(root):
        dirnames[:] = [n for n in dirnames if n != ".git"]
        rel = pathlib.Path(d).relative_to(root).as_posix()
        pkg = "/".join(p for p in (prefix.strip("/"), "" if rel == "." else rel) if p)
        for f in files:
            is_build = f == "BUILD.bazel" or (f == "BUILD" and "BUILD.bazel" not in files)
            path = f if rel == "." else f"{rel}/{f}"
            if not is_build and not (f.endswith(".antt") and not is_test_path(path)):
                continue
            try:
                text = (pathlib.Path(d) / f).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if is_build:
                targets, proved_false, unproved, shims = parse_build_bazel(text)
                gaps["targets"] += [f"//{pkg}:{t}" for t in targets]
                gaps["proved_false"] += [f"//{pkg}:{t}" for t in proved_false]
                gaps["unproved_modules"] += unproved
                gaps["shims"] = gaps["shims"] or shims
            else:
                gaps["axioms"] += ANTT_AXIOM.findall(strip_line_comments(text, "--"))
    return gaps


def full_label(target):
    """//a/b -> //a/b:b, the form proof_gaps uses."""
    return target if ":" in target else f"{target}:{target.rstrip('/').rsplit('/', 1)[-1]}"


NO_AXIOMS = re.compile(r"\b(?:0|no|zero|without(?: any)?)\s+axioms?\b|\baxioms?(?: used)?\s*[:=]\s*(?:0\b|none\b|\[\s*\])"
                       r"|\baxiom-free\b", re.I)


def log_names_axioms(log):
    """Whether a successful proof log speaks of axioms, other than to say there are none."""
    return "axiom" in NO_AXIOMS.sub("", log).lower()


def proof_status(e, targets, gaps, log):
    """(status, extra fields) for a proof build that succeeded: success covers only what was asked to be proved."""
    pf, asked = set(gaps["proved_false"]), {full_label(t) for t in targets}
    wildcard = any(t.endswith(("...", ":all", ":*")) for t in targets)
    if pf and (pf >= set(gaps["targets"]) or (not wildcard and asked <= pf)):
        return "code", {"detail": "every target built sets proved = False, so nothing was proved"}
    if pf or gaps["unproved_modules"]:
        return "partial", {
            **({"proved_false_targets": sorted(pf)} if pf else {}),
            **({"unproved_modules": sorted(set(gaps["unproved_modules"]))} if gaps["unproved_modules"] else {}),
        }
    shims = gaps["shims"] or (e.get("native") or {}).get("foreign_shims")
    return ("axioms" if shims or gaps["axioms"] or log_names_axioms(log) else "proved"), {}


def indexed_modules(es, ms):
    """{bazel module name: [(repo url, ref, commit, subdir)]} for entries that declare a build.module."""
    out = {}
    for id_, e in es.items():
        b = e.get("build") or {}
        m = ms.get(id_) or {}
        repo = m.get("canonical_repo") or e.get("repo")
        if not b.get("module") or not repo or not m.get("exists"):
            continue
        out.setdefault(b["module"], []).append(
            (repo, m.get("latest_tag") or m.get("default_branch") or "main", m.get("latest_tag_commit"), b.get("subdir")))
    return out


def owner_url(repo_url):
    return repo_url.rstrip("/").rsplit("/", 1)[0].lower()


def bazel_deps(text, root=True):
    """({module: version or None}, {module: (kind of override, its path, its text)}) of a MODULE.bazel.

    Bazel leaves out the dev_dependency ones of every module but the root.
    """
    deps, overrides = {}, {}
    for _, body, _, _ in iter_calls(text, ("bazel_dep",)):
        body = strip_starlark_comments(body)
        a = dict(ATTR.findall(body))
        if a.get("name") and (root or not re.search(r"\bdev_dependency\s*=\s*True", body)):
            deps[a["name"]] = a.get("version")
    kinds = ("local_path_override", "git_override", "archive_override")
    for kind, body, start, end in iter_calls(text, kinds):
        a = dict(ATTR.findall(strip_starlark_comments(body)))
        if a.get("module_name"):
            overrides[a["module_name"]] = (kind, a.get("path"), text[start:end])
    return deps, overrides


def module_sources(name, version, path, folder, repo_dir, repo_url, tagged, modules):
    """Where a module that Bazel cannot fetch may be: [(repo url, ref or None, subdir)], the likeliest first.

    Authors keep their projects side by side, so ../rattle-json is their own rattle-json and not that of
    somebody else who chose the same module name. A branch goes with the branches beside it, a release
    with releases.
    """
    mine = owner_url(repo_url)
    known = modules.get(name) or []
    out = []
    for repo, ref, commit, sub in known:
        if owner_url(repo) == mine:
            if version:
                out.append((repo, f"v{version}", sub))
            out.append((repo, (commit or ref) if tagged else None, sub))
    if path:
        beside = os.path.relpath(os.path.normpath(folder / path), repo_dir.parent).replace("\\", "/")
        first, _, sub = beside.partition("/")
        if first == "..":
            first, sub = pathlib.PurePosixPath(path).name, ""
        if first != repo_dir.name and re.fullmatch(r"[A-Za-z0-9._-]+", first):
            out.append((f"{repo_url.rsplit('/', 1)[0]}/{first}", None, sub or None))
    if not version:
        if not path:
            out += [(f"{repo_url.rsplit('/', 1)[0]}/{n}", None, None) for n in dict.fromkeys((name.replace("_", "-"), name))]
        out += [(repo, commit or ref, sub) for repo, ref, commit, sub in known if owner_url(repo) != mine]
    return list(dict.fromkeys(out))


def fetch_module(name, sources, dest, env):
    """Clone the first of the sources that holds the module: (its folder, its repo url) or None."""
    for repo, ref, sub in sources:
        force_rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if clone_repo(repo, ref, dest, env)[0] != 0:
            continue
        folder = dest / sub if sub else dest
        f = folder / "MODULE.bazel"
        if f.is_file():
            for _, body, _, _ in iter_calls(f.read_text(encoding="utf-8", errors="replace"), ("module",)):
                if dict(ATTR.findall(strip_starlark_comments(body))).get("name") == name:
                    return folder, repo
    force_rmtree(dest)
    return None


def provide_modules(cwd, repo_dir, repo_url, work, env, modules):
    """Fetch the modules that a project expects beside it on its author's disk, and point MODULE.bazel at them.

    The rattle module is overridden on the command line with the installed toolchain, so its local
    override is dropped. Bazel reads only the root's overrides, so those of the fetched modules are
    written into the root too. What nobody has is left alone; Bazel then reports it.
    """
    root = cwd / "MODULE.bazel"
    if not root.exists():
        return []
    tagged = sh(["git", "symbolic-ref", "-q", "HEAD"], repo_dir, env, 60)[0] != 0
    text = root.read_text(encoding="utf-8", errors="replace")
    settled = {"rattle"} | {n for n, (kind, path, _) in bazel_deps(text)[1].items()
                            if kind != "local_path_override" or (path and (cwd / path).exists())}
    dropped, added, resolved = {"rattle"}, [], []
    todo = [(text, cwd, repo_dir, repo_url)]
    while todo:
        module_text, folder, clone, url = todo.pop(0)
        deps, overrides = bazel_deps(module_text, root=folder == cwd)
        for name, version in deps.items():
            if name in settled:
                continue
            kind, path, call = overrides.get(name, (None, None, ""))
            if kind and kind != "local_path_override":
                settled.add(name)
                added.append(call)
                continue
            if kind and path and (folder / path).exists():
                got = folder / path, url
            else:
                got = fetch_module(name, module_sources(name, None if kind else version, path, folder, clone, url, tagged, modules),
                                   work / "deps" / name, env)
            if not got:
                continue
            settled.add(name)
            dropped.add(name)
            resolved.append(name)
            added.append(f'local_path_override(module_name = "{name}", path = "{got[0].resolve().as_posix()}")')
            dep_text = got[0] / "MODULE.bazel"
            if dep_text.is_file():
                own_clone = work / "deps" / name if got[1] != url else clone
                todo.append((dep_text.read_text(encoding="utf-8", errors="replace"), got[0], own_clone, got[1]))

    out, pos = [], 0
    for _, body, start, end in iter_calls(text, ("local_path_override",)):
        name = dict(ATTR.findall(strip_starlark_comments(body))).get("module_name")
        if name in dropped:
            out += [text[pos:start], f"# local_path_override for {name} replaced by compat runner"]
            pos = end
    out.append(text[pos:])
    if added:
        out.append("\n# Added by the compat runner.\n" + "\n".join(added) + "\n")
    if "".join(out) != text:
        root.write_text("".join(out), encoding="utf-8")
    return resolved


def indexed_antt_mounts(es, ms):
    """{AnTT mount name: (repo url, ref, subdir)} for entries that declare build.mount."""
    out = {}
    for id_, e in es.items():
        b = e.get("build") or {}
        m = ms.get(id_) or {}
        repo = m.get("canonical_repo") or e.get("repo")
        if b.get("system") != "antt" or not b.get("mount") or not repo or not m.get("exists"):
            continue
        out.setdefault(b["mount"], (repo, m.get("latest_tag") or m.get("default_branch") or "main", b.get("subdir")))
    return out


def bazel_startup(work, home_rc=True):
    # setup-rattle writes --override_module=rattle=<toolchain> into ~/.bazelrc. That is right for a crate
    # of its own, and invalid when rattle is the root module, as in an in-tree build: skip it there.
    # A project's .bazelrc may name folders of its author's machine, so say where the outputs go.
    return ["bazel", f"--output_user_root={CACHE_DIR / 'user'}", f"--output_base={work / 'bazel-out'}", "--max_idle_secs=15", *([] if home_rc else ["--nohome_rc"])]


def bazel_shutdown(work, cwd, env, home_rc=True):
    """Stop the Bazel server of one entry so servers do not pile up and eat the runner's memory."""
    if (work / "bazel-out").exists():
        try:
            subprocess.run([*bazel_startup(work, home_rc), "shutdown"], cwd=cwd, env=env, capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            pass


def force_rmtree(path):
    """Delete a tree, including the read-only files and directories Bazel leaves in its output base."""
    def onerror(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            parent = os.path.dirname(p)
            os.chmod(parent, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            func(p)
        except OSError:
            pass
    if not os.path.exists(path):
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=onerror)
    else:
        shutil.rmtree(path, onerror=onerror)


WRAPPER_MODULE = (
    "# Written by the Rattle Index compat runner: the repository has BUILD files naming @rattle but no module.\n"
    'module(name = "rattle_index_wrapper")\n'
    'bazel_dep(name = "rattle")\n'
)


def uses_external_rattle(cwd):
    for p in list(cwd.rglob("BUILD.bazel")) + list(cwd.rglob("BUILD")):
        if ".git" in p.parts:
            continue
        try:
            if "@rattle//" in p.read_text(encoding="utf-8", errors="replace"):
                return True
        except OSError:
            pass
    return False


def run_bazel(e, ref, work, env, home, prove=False, code_only=False, modules=None):
    repo_dir = work / "repo"
    work.mkdir(parents=True, exist_ok=True)
    rc, log, _ = clone_repo(e["repo"], ref, repo_dir, env)
    if rc != 0:
        return result("fail", ref, "clone", log)

    build = e.get("build") or {}
    subdir = build.get("subdir")
    cwd = (repo_dir / subdir) if subdir else repo_dir
    if not cwd.is_dir():
        return result("skip", ref, "plan", reason=f"index entry: build.subdir {subdir} does not exist at {ref}")
    whole = f"//{build['in_tree']}/..." if build.get("in_tree") else "//..."
    targets = (e.get("compat") or {}).get("targets") or build.get("targets") or [whole]
    caches = [f"--repository_cache={CACHE_DIR / 'repo'}", f"--disk_cache={CACHE_DIR / 'disk'}"]
    commit = head_commit(repo_dir, env)
    extra = {"commit": commit} if commit else {}
    gaps = proof_gaps(cwd, build.get("in_tree") or "")

    if build.get("in_tree"):
        # A package of the anthropics/rattle workspace: copy it there and build from the workspace.
        ws = home / "rattle" if home else None
        if not ws or not (ws / "MODULE.bazel").exists():
            return result("skip", ref, "plan", reason="in-tree build needs the rattle workspace from the toolchain")
        dest = ws / build["in_tree"]
        if dest.exists():
            return result("fail", ref, "plan", reason=f"{build['in_tree']} already exists in the rattle workspace")
        shutil.copytree(cwd, dest, ignore=shutil.ignore_patterns(".git"))
        base_cmd = [*bazel_startup(work, home_rc=False), "build", *caches, "--local_resources=memory=10000"]
        try:
            return _bazel_steps(e, ref, ws, env, base_cmd, targets, prove, code_only,
                                {**extra, "in_tree": build["in_tree"]}, gaps)
        finally:
            bazel_shutdown(work, ws, env, home_rc=False)
            force_rmtree(dest)

    if not (cwd / "MODULE.bazel").exists():
        if uses_external_rattle(cwd):
            (cwd / "MODULE.bazel").write_text(WRAPPER_MODULE, encoding="utf-8")
            extra["wrapped"] = True
        else:
            found = sorted(str(p.parent.relative_to(repo_dir)).replace("\\", "/") for p in repo_dir.rglob("MODULE.bazel")
                           if ".git" not in p.parts)[:3]
            hint = (f"; set build.subdir to one of: {', '.join(found)}" if found
                    else "; if it builds inside an anthropics/rattle checkout, set build.in_tree")
            where = f"{subdir}/" if subdir else "the repository root"
            return result("skip", ref, "plan", reason=f"index entry: no MODULE.bazel in {where}{hint}")

    if "rattlex" in bazel_deps((cwd / "MODULE.bazel").read_text(encoding="utf-8", errors="replace"))[0]:
        return result("skip", ref, "plan", reason="builds with the Rattlex toolchain, not with Rattle's", **extra)
    pins = (e.get("compat") or {}).get("pins") or {}
    modules = {**(modules or {}), **{n: [(repo, pin, pin, sub) for repo, _, _, sub in (modules or {}).get(n, [])] for n, pin in pins.items()}}
    resolved = provide_modules(cwd, repo_dir, e["repo"], work, env, modules)
    if resolved:
        extra["resolved_overrides"] = resolved
    override = [f"--override_module=rattle={home / 'rattle'}"] if home and (home / "rattle").exists() else []
    rc_file = cwd / ".bazelrc"
    if rc_file.is_file() and re.search(r"checked=take\b", rc_file.read_text(encoding="utf-8", errors="replace")):
        # That takes the standard library's proofs from a release's folder, which the toolchain does not have: check them.
        override.append("--define=checked=off")
    base_cmd = [*bazel_startup(work), "build", *override, *caches, "--local_resources=memory=10000"]

    try:
        return _bazel_steps(e, ref, cwd, env, base_cmd, targets, prove, code_only, extra, gaps)
    finally:
        bazel_shutdown(work, cwd, env)


LIBRARY_CRATES = ("std", "alloc", "os", "heap", "access", "global")
CRATE_IN_PROOFS = re.compile(r"\bRattle\.([A-Za-z_][A-Za-z0-9_]*)\.crate\b")


def generate_package(root, name):
    """Write the MODULE.bazel and BUILD.bazel a crate without build files needs. Returns (folder, crate name).

    root is the file of its root module. The crate gets the name its proofs call it by, since they import
    Rattle.NAME.crate, and depends on std and on each other library crate that its source names.
    """
    in_src = root.parent.name == "src"
    pkg = root.parent.parent if in_src else root.parent
    names = {}
    for d in ("proofs", "specs", "lemmas"):
        for p in sorted((pkg / d).rglob("*.antt")):
            for n in CRATE_IN_PROOFS.findall(p.read_text(encoding="utf-8", errors="replace")):
                if n != "core" and n not in LIBRARY_CRATES:
                    names[n] = names.get(n, 0) + 1
    crate = max(names, key=names.get) if names else re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    if crate == "core" or crate in LIBRARY_CRATES or not re.match(r"[A-Za-z_]", crate):
        crate = f"crate_{crate}"

    sources = [p for p in sorted((root.parent if in_src else pkg).rglob("*")) if p.suffix in (".rt", ".rs") and p.is_file()]
    text = "\n".join(strip_code_comments(p.read_text(encoding="utf-8", errors="replace")) for p in sources)
    deps = [c for c in LIBRARY_CRATES if c == "std" or re.search(rf"(?<![\w:]){c}::", text)]
    own = strip_code_comments(root.read_text(encoding="utf-8", errors="replace"))
    rule = "rattle_binary" if root.stem == "main" or re.search(r"^\s*(?:pub\s+)?fn\s+main\s*\(", own, re.M) else "rattle_library"

    attrs = [f'    name = "{crate}",', f'    root = "{root.relative_to(pkg).as_posix()}",']
    if not in_src:
        attrs.append('    srcs = glob(["**/*.rt", "**/*.rs"], allow_empty = True),')
    if re.search(r"\bthread_local!|\bstatic\s+(?:mut\s+)?\w+\s*:|\bconst\s+\w+\s*:[^=;]*=[^;]*\w\(", text):
        attrs.append("    const_eval = True,")
    attrs.append("    deps = [" + ", ".join(f'"@rattle//library/{c}"' for c in deps) + "],")
    (pkg / "MODULE.bazel").write_text(WRAPPER_MODULE.replace(
        "the repository has BUILD files naming @rattle but no module", "the repository has no Bazel files"), encoding="utf-8")
    (pkg / "BUILD.bazel").write_text(
        f'load("@rattle//bazel:rules.bzl", "{rule}")\n\n{rule}(\n' + "\n".join(attrs) + "\n)\n", encoding="utf-8")
    return pkg, crate


MOD_DECL = re.compile(r'(?:#\[path\s*=\s*"([^"\n]+)"\]\s*)?(?:pub(?:\([^)]*\))?\s+)?\bmod\s+(\w+)\s*;')
SIDE_DIRS = {"bench", "benches", "example", "examples", "fuzz"}


def crate_files(root):
    """The source files of a crate: its root module and every module file declared below it."""
    seen, todo = set(), [(root, root.parent)]
    while todo:
        path, below = todo.pop()  # A module file, and the folder that its own modules are in.
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        for m in MOD_DECL.finditer(strip_code_comments(path.read_text(encoding="utf-8", errors="replace"))):
            named, mod = m.groups()
            if named:
                todo.append(((path.parent / named).resolve(), (path.parent / named).resolve().parent))
                continue
            for ext in (".rt", ".rs"):
                todo += [(below / f"{mod}{ext}", below / mod), (below / mod / f"mod{ext}", below / mod)]
    return seen


def crate_coverage(repo_dir, root):
    """(files in the crate, Rattle and Rust files of the project that are not), without tests, benchmarks and examples."""
    repo_dir, root = pathlib.Path(repo_dir).resolve(), pathlib.Path(root).resolve()
    inside = crate_files(root)
    left = []
    for p in repo_dir.rglob("*"):
        rel = p.relative_to(repo_dir)
        if p in inside or p.suffix not in (".rt", ".rs") or not p.is_file() or ".git" in rel.parts:
            continue
        if is_test_path(rel.as_posix()) or SIDE_DIRS & set(rel.parts[:-1]):
            continue
        left.append(rel.as_posix())
    return len(inside), sorted(left)


def generated_result(r, has_proofs, coverage=(0, ())):
    """Never blame a project for build files it did not write: only its successes are its own.

    And never call a project proved when the one crate that was checked is only a part of it.
    """
    r["generated_build"] = True
    inside, left = coverage
    if r["status"] in ("proved", "axioms") and left:
        r["status"] = "partial"
        r["detail"] = f"only the crate the index can build was proved: {inside} of the project's {inside + len(left)} source files"
    if r["status"] == "fail":
        r["status"] = "skip"
        r["reason"] = "has no Bazel files, and does not build with the standard ones the index generates"
        r.pop("detail", None)
    elif r["status"] == "proof-fail":
        r["status"] = "code"
        r["detail"] = ("builds, but its proofs were not accepted with the build files the index generates" if has_proofs
                       else "builds, but it ships no proofs and its safety was not proved automatically")
    return r


def run_generated(e, ref, work, env, home, prove=False):
    """Test a crate that has no Bazel files, with ones written for it, so that its proofs are checked too."""
    entry = (e.get("compat") or {}).get("entry") or e["build"]["entry"]
    repo_dir = work / "repo"
    work.mkdir(parents=True, exist_ok=True)
    rc, log, _ = clone_repo(e["repo"], ref, repo_dir, env)
    if rc != 0:
        return result("fail", ref, "clone", log)
    root = repo_dir / entry
    if not root.is_file():
        return result("skip", ref, "plan", reason=f"index entry: {entry} does not exist at {ref}")
    pkg = root.parent.parent if root.parent.name == "src" else root.parent
    own = [f for f in ("MODULE.bazel", "BUILD.bazel", "BUILD") if (pkg / f).exists()]
    if own:
        return result("skip", ref, "plan", reason=f"index entry: it has its own {own[0]}; set build.system to bazel")
    commit = head_commit(repo_dir, env)
    coverage = crate_coverage(repo_dir, root)
    pkg, crate = generate_package(root, e["name"])
    override = [f"--override_module=rattle={home / 'rattle'}"] if home and (home / "rattle").exists() else []
    caches = [f"--repository_cache={CACHE_DIR / 'repo'}", f"--disk_cache={CACHE_DIR / 'disk'}"]
    base_cmd = [*bazel_startup(work), "build", *override, *caches, "--local_resources=memory=10000"]
    try:
        r = _bazel_steps(e, ref, pkg, env, base_cmd, [f"//:{crate}"], prove, False,
                         {"commit": commit} if commit else {}, proof_gaps(pkg))
    finally:
        bazel_shutdown(work, pkg, env)
    return generated_result(r, any(repo_dir.rglob("*.antt")), coverage)


PROOF_ERROR = re.compile(r"^\s*(?:otherwise answer each goal in proofs/|-->\s+(?:\S*/)?proofs/\S+\.antt:)", re.M)


def names_missing_target(targets, log):
    """Whether a label that the index entry names is missing, and not one that the project's own files name."""
    if re.search(r"^\s*(?:ERROR: )?(?:Traceback|Error in |error loading package)|no such attribute '", log, re.M):
        return False
    asked = {full_label(t) for t in targets}
    packages = {t[2:].split(":")[0] for t in asked}
    return (any(full_label(t) in asked for t in re.findall(r"no such target '(//[^']*)'", log))
            or any(p in packages for p in re.findall(r"no such package '([^'@]*)'", log)))


def _bazel_steps(e, ref, cwd, env, base_cmd, targets, prove, code_only, extra, gaps):
    rc, log, secs = sh([*base_cmd, "--output_groups=code", *targets], cwd, env, CODE_TIMEOUT)
    if rc != 0:
        if rc == -1:
            return result("timeout", ref, "code-build", log, seconds=secs, **extra)
        if PROOF_ERROR.search(log):
            # A crate that others are built on is proved first, so its proofs can fail in this step already.
            return result("proof-fail", ref, "prove", log, seconds=secs, **extra)
        if names_missing_target(targets, log):
            # The entry names a label the repository does not have: the index is wrong, not the project.
            r = result("fail", ref, "plan", log, seconds=secs, **extra)
            r["detail"] = "index entry: build.targets name a missing target: " + r.get("detail", "")
            return r
        return result("fail", ref, "code-build", log, seconds=secs, **extra)

    if not prove or code_only:
        return result("code", ref, "code-build", seconds=secs, **extra)

    rc, plog, psecs = sh([*base_cmd, *targets], cwd, env, PROVE_TIMEOUT)
    if rc == 0:
        st, why = proof_status(e, targets, gaps, plog)
        return result(st, ref, "prove", seconds=round(secs + psecs, 1), **extra, **why)
    if rc in (-1, 137) or "OutOfMemoryError" in plog:
        return result("timeout", ref, "prove", plog, seconds=round(secs + psecs, 1), **extra)
    return result("proof-fail", ref, "prove", plog, seconds=round(secs + psecs, 1), **extra)


def _walk_limited(root, max_depth):
    root = pathlib.Path(root)
    base = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        if len(pathlib.Path(dirpath).parts) - base >= max_depth:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "bazel-out")]
        yield pathlib.Path(dirpath), dirnames, filenames


def toolchain_roots(home):
    roots = []
    for r in (home, os.environ.get("ANTT_HOME"), os.environ.get("RATTLE_HOME")):
        if r and pathlib.Path(r).is_dir() and pathlib.Path(r) not in roots:
            roots.append(pathlib.Path(r))
    rattle = shutil.which("rattle")
    if rattle:
        p = pathlib.Path(rattle).resolve().parent.parent
        if p not in roots:
            roots.append(p)
    return roots


def find_antt_bin(home):
    """Find the AnTT checker: on PATH, as ANTT_BIN, or anywhere a few levels under the toolchain."""
    exe = os.environ.get("ANTT_BIN") or shutil.which("antt")
    if exe:
        return exe
    for root in toolchain_roots(home):
        for d, _, files in _walk_limited(root, 5):
            if "antt" in files:
                cand = d / "antt"
                if os.access(cand, os.X_OK):
                    return str(cand)
    return None


def find_antt_lib(home):
    """Find AnTT's standard library: a directory named lib under an antt directory holding Std/Nat sources."""
    env_lib = os.environ.get("ANTT_LIB")
    if env_lib and pathlib.Path(env_lib).is_dir():
        return pathlib.Path(env_lib)
    for root in toolchain_roots(home):
        for cand in (root / "antt" / "lib", root / "rattle" / "antt" / "lib", root / "share" / "antt" / "lib", root / "lib" / "antt"):
            if cand.is_dir():
                return cand
        for d, _, _ in _walk_limited(root, 5):
            if d.name == "lib" and d.parent.name == "antt":
                return d
    return None


MOUNT_NAMES = {"RattleGenerated": "generated", "RattleLemmas": "lemmas", "Rattle.syntax.types": "syntax_types"}


def rattle_mount(name, path, home):
    """The folder of the toolchain's Rattle tree that a mount means, by its path in a checkout or by its usual name."""
    tree = home / "rattle" if home else None
    if not tree or not tree.is_dir():
        return None
    parts = pathlib.PurePosixPath(str(path)).parts
    tries = [tree.joinpath(*parts[i + 1:]) for i, part in enumerate(parts) if part == "rattle" and parts[i + 1:]]
    known = MOUNT_NAMES.get(name) or (m.group(1) if (m := re.fullmatch(r"Rattle\.(\w+)\.specs", name)) else None)
    if known:
        tries.append(tree / "reference" / "mounts" / known)
    return next((str(t) for t in tries if (t / "antt-project.json").is_file()), None)


def rewrite_antt_project(proj_path, antt_lib, antt_mounts, work, env, resolved, depth=0, home=None):
    """Point an antt-project.json's mounts at things that exist on the runner.

    std and native go to the toolchain's AnTT library. A mount on another indexed AnTT project
    (e.g. "svm": "../svm-antt") is cloned under work/deps, and its own project file is rewritten the
    same way, a few levels deep.
    """
    if not proj_path.exists() or depth > 3:
        return
    try:
        doc = json.loads(proj_path.read_text(encoding="utf-8"))
    except ValueError:
        return
    mounts = doc.get("mounts") or {}
    if antt_lib and "std" in mounts:
        mounts["std"] = str(antt_lib)
    if antt_lib and "native" in mounts and (antt_lib / "native").exists():
        mounts["native"] = str(antt_lib / "native")
    for name, path in list(mounts.items()):
        if name in ("std", "native") or (proj_path.parent / str(path)).exists():
            continue
        if own := rattle_mount(name, path, home):
            mounts[name] = own
            continue
        dep = antt_mounts.get(name)
        if not dep:
            continue
        repo, dep_ref, dep_sub = dep
        dest = work / "deps" / name
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            if clone_repo(repo, dep_ref, dest, env)[0] != 0:
                continue
            dep_root = dest / dep_sub if dep_sub else dest
            rewrite_antt_project(dep_root / "antt-project.json", antt_lib, antt_mounts, work, env, resolved, depth + 1, home)
        mounts[name] = str(dest / dep_sub) if dep_sub else str(dest)
        resolved.append(name)
    doc["mounts"] = mounts
    proj_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def antt_source(proj_path):
    """The folder an antt-project.json names as its source root, if it names one."""
    try:
        src = json.loads(proj_path.read_text(encoding="utf-8")).get("src")
    except (OSError, ValueError, AttributeError):
        return None
    return src if isinstance(src, str) and (proj_path.parent / src).is_dir() else None


def run_antt(e, ref, work, env, home, antt_mounts=None):
    antt = find_antt_bin(home)
    if not antt:
        return result("skip", ref, "plan", reason="antt executable not found in toolchain")
    repo_dir = work / "repo"
    work.mkdir(parents=True, exist_ok=True)
    rc, log, _ = clone_repo(e["repo"], ref, repo_dir, env)
    if rc != 0:
        return result("fail", ref, "clone", log)

    build = e.get("build") or {}
    proj_rel = build.get("project_file") or (f"{build['subdir']}/antt-project.json" if build.get("subdir") else "antt-project.json")
    proj_path = repo_dir / proj_rel
    cwd = proj_path.parent if proj_path.exists() else repo_dir

    commit = head_commit(repo_dir, env)
    antt_lib = find_antt_lib(home)
    resolved = []
    c = e.get("compat") or {}
    mounts = {n: (repo, (c.get("pins") or {}).get(n, dep_ref), sub) for n, (repo, dep_ref, sub) in (antt_mounts or {}).items()}
    in_tree = None
    if build.get("in_tree"):
        # A library of the anthropics/rattle checkout: its mounts are the folders around it there.
        if not home or not (home / "rattle").is_dir():
            return result("skip", ref, "plan", reason="in-tree check needs the rattle workspace from the toolchain")
        in_tree = home / "rattle" / build["in_tree"]
        if in_tree.exists():
            return result("fail", ref, "plan", reason=f"{build['in_tree']} already exists in the rattle workspace")
        shutil.copytree(cwd, in_tree, ignore=shutil.ignore_patterns(".git"))
        cwd, proj_path = in_tree, in_tree / proj_path.name
    rewrite_antt_project(proj_path, antt_lib, mounts, work, env, resolved, home=home)

    check_dir = c.get("antt_check_dir") or antt_source(proj_path) or ("src" if (cwd / "src").is_dir() else ".")
    env_antt = dict(env, ANTT_CACHE_DIR=str(work / "antt-cache"))
    extra = {**({"commit": commit} if commit else {}), **({"resolved_mounts": resolved} if resolved else {})}
    try:
        rc, log, secs = sh([antt, "check", check_dir], cwd, env_antt, ANTT_TIMEOUT)
    finally:
        if in_tree:
            force_rmtree(in_tree)
    if rc == 0:
        st = "axioms" if "accepted:with-axioms" in log else "proved"
        return result(st, ref, "antt-check", seconds=secs, **extra)
    if rc == -1:
        return result("timeout", ref, "antt-check", log, seconds=secs, **extra)
    return result("fail", ref, "antt-check", log, seconds=secs, **extra)


def proof_order(ids, prev):
    """Entries whose proofs were checked longest ago (or never) first, so a time budget rotates through all."""
    def key(id_):
        r = (prev.get(id_) or {}).get(OS) or {}
        return (r.get("proof_checked_at") or "", id_)
    return sorted(ids, key=key)


def keep_proof_result(old, new):
    """A run that skipped proofs must not erase a proof result for the same commit and compiler.

    The ref is not enough: a branch keeps its name when its code changes, and tags get moved.
    """
    if not old or not new:
        return False
    skipped_proofs = new.get("status") == "code" and new.get("stage") == "code-build"
    had_proofs = old.get("stage") in ("prove", "antt-check")
    same = bool(old.get("commit")) and all(old.get(k) == new.get(k) for k in ("commit", "ref")) \
        and checks.compiler_of(old) == checks.compiler_of(new)
    return skipped_proofs and had_proofs and same


def spare_disk():
    """Drop the shared action cache when the disk is nearly full, which would fail builds that are fine."""
    if shutil.disk_usage(CACHE_DIR).free < MIN_FREE_BYTES and (CACHE_DIR / "disk").exists():
        print("disk nearly full: dropping the shared action cache", flush=True)
        force_rmtree(CACHE_DIR / "disk")


def write_results(out_path, toolchain, commit, results):
    """Write a shard's results in one step, so a run that is stopped leaves the last complete file."""
    doc = {
        "os": OS,
        "toolchain": toolchain,
        "upstream_commit": commit,
        "ran_at": utc_now(),
        "results": results,
    }
    out = pathlib.Path(out_path)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, out)


def upgrade_cause(old, new, check_commit):
    """Why proofs that passed with an earlier compiler fail now: 'compiler', 'commit', or None if that is unclear.

    When the project moved on too, the commit that passed is checked again, with the new compiler.
    """
    if not old or old.get("status") not in checks.PROVED or new.get("status") not in checks.FAILED:
        return None
    if checks.compiler_of(old) == checks.compiler_of(new) or not (old.get("commit") and new.get("commit")):
        return None
    if old["commit"] == new["commit"]:
        return "compiler"
    again = check_commit(old["commit"])
    if again.get("stage") == "clone" or not checks.is_verdict(again):
        return None  # The commit is gone, or the check timed out.
    return "compiler" if again["status"] in checks.FAILED else "commit"


def run_all(out_path, shard="0/1", only="", stale=False, prove=False, budget_minutes=0):
    global BASE
    es = {id_: e for id_, (_, e) in load_entries().items()}
    ms = load_meta()
    home, tc, commit = toolchain_info()
    ids = select_ids(es, shard, only, stale, commit)
    prev = load_compat()
    if prove:
        ids = proof_order(ids, prev)
    deadline = time.time() + budget_minutes * 60 if budget_minutes else None
    modules = indexed_modules(es, ms)
    antt_mounts = indexed_antt_mounts(es, ms)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    antt = find_antt_bin(home)
    print(f"toolchain {tc} at {home}; antt: {antt or 'NOT FOUND'}; antt lib: {find_antt_lib(home) or 'NOT FOUND'}", flush=True)
    results, broken = {}, []
    write_results(out_path, tc, commit, results)

    with tempfile.TemporaryDirectory(prefix="rattle-compat-", ignore_cleanup_errors=True) as tmp:
        BASE = pathlib.Path(tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GH_", "GITHUB_", "ACTIONS_", "OPENROUTER_"))}
        env["GIT_TERMINAL_PROMPT"] = "0"  # A repository that is not there fails instead of asking for a password.
        for n, id_ in enumerate(ids):
            if deadline and time.time() > deadline:
                print(f"time budget of {budget_minutes} min used up; {len(ids) - n} entries left for the next run", flush=True)
                break
            e = es[id_]
            mode, info = plan(e, ms.get(id_))
            print(f"[{id_}] {mode} ({info})", flush=True)
            work = BASE / id_

            def check(ref, work):
                if mode in ("bazel", "bazel-code"):
                    return run_bazel(e, ref, work, env, home, prove=prove, code_only=(mode == "bazel-code"), modules=modules)
                if mode == "antt":
                    return run_antt(e, ref, work, env, home, antt_mounts=antt_mounts)
                return run_generated(e, ref, work, env, home, prove=prove)

            try:
                spare_disk()
                res = {"status": "skip", "reason": info} if mode == "skip" else check(info, work)
                if commit != "unknown":
                    res["compiler"] = commit
            except Exception as ex:
                # The runner broke, not the project: keep its previous result and go on with the others.
                print(f"::warning::[{id_}] runner error, no result recorded: {type(ex).__name__}: {ex}", flush=True)
                broken.append(id_)
                force_rmtree(work)
                continue
            res["toolchain"] = tc
            res["ran_at"] = utc_now()
            if prove and mode != "skip":
                try:
                    force_rmtree(work)
                    cause = upgrade_cause((prev.get(id_) or {}).get(OS), res, lambda c: check(c, BASE / f"{id_}-before"))
                    if cause:
                        res["cause"] = cause
                        print(f"[{id_}] proofs passed with an earlier compiler; what broke them: {cause}", flush=True)
                except Exception as ex:
                    print(f"::warning::[{id_}] could not find what broke the proofs: {type(ex).__name__}: {ex}", flush=True)
                force_rmtree(BASE / f"{id_}-before")
            if res.get("stage") in ("prove", "antt-check"):
                res["proof_checked_at"] = res["ran_at"]
            results[id_] = res
            write_results(out_path, tc, commit, results)
            if mode != "skip":
                print(f"[{id_}] -> {res['status']} ({res.get('seconds', 0)}s)", flush=True)
            force_rmtree(work)

    print(f"wrote {out_path}: {len(results)} results" + (f"; runner errors: {', '.join(broken)}" if broken else ""))
    if broken and not results:
        sys.exit("the runner failed on every entry")


def merge(files, run_url="", accept=False):
    compat_path = ROOT / "data" / "compat.json"
    hist_path = ROOT / "data" / "history.json"
    checks_path = ROOT / "data" / "checks.json"
    existing = load_compat_doc()
    results = existing.get("results", {})
    valid_ids = set(load_entries())
    results = {k: v for k, v in results.items() if k in valid_ids}
    checked = json.loads(checks_path.read_text(encoding="utf-8")).get("entries", {}) if checks_path.exists() else {}
    checked = {k: v for k, v in checked.items() if k in valid_ids}

    tc = existing.get("toolchain")
    commit = existing.get("upstream_commit")
    ran_at = utc_now()

    docs = [json.loads(pathlib.Path(f).read_text(encoding="utf-8")) for f in files]
    for doc in docs:
        for r in (doc.get("results") or {}).values():
            if doc.get("upstream_commit") not in (None, "unknown") and r.get("status") != "skip":
                r.setdefault("compiler", doc["upstream_commit"])

    fresh = {i: r for doc in docs if doc.get("os", "linux") == "linux" for i, r in (doc.get("results") or {}).items()}
    bad = checks.suspect_compiler({i: r.get("linux") for i, r in results.items()}, fresh)
    if bad and not accept:
        # Keep every result, and remember the compiler so that the daily look doesn't try it again.
        new = next(doc for doc in docs if doc.get("upstream_commit"))
        existing["rejected"] = {"compiler": new["upstream_commit"], "toolchain": new.get("toolchain"), "broken": bad[0],
                                "checked": bad[1], "ran_at": ran_at, "run_url": run_url}
        compat_path.write_text(json.dumps(existing, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"::error::Rattle {new.get('toolchain')} fails {bad[0]} of the {bad[1]} projects that passed before. That looks like a broken "
              "toolchain, so nothing was recorded. If the projects really broke, run the workflow again with accept.")
        return

    for doc in docs:
        os_name = doc.get("os", "linux")
        tc = doc.get("toolchain") or tc
        commit = doc.get("upstream_commit") or commit
        for id_, r in (doc.get("results") or {}).items():
            if id_ in valid_ids:
                rows = (checked.get(id_) or {}).get(os_name)
                before = (results.get(id_) or {}).get(os_name)
                if not rows and before:
                    rows = checks.record([], before, existing.get("run_url") or "")
                rows = checks.record(rows, r, run_url)
                if rows:
                    checked.setdefault(id_, {})[os_name] = rows
                old = (results.get(id_) or {}).get(os_name)
                if keep_proof_result(old, r):
                    continue
                results.setdefault(id_, {})[os_name] = r

    out = {
        "version": 1,
        "toolchain": tc,
        "upstream_commit": commit,
        "ran_at": ran_at,
        "run_url": run_url or existing.get("run_url"),
        "results": dict(sorted(results.items())),
    }
    compat_path.parent.mkdir(exist_ok=True)
    compat_path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    doc = {"version": 1, "entries": dict(sorted(checked.items()))}
    checks_path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    counts = {}
    for per_os in results.values():
        st = (per_os.get("linux") or {}).get("status", "untested")
        counts[st] = counts.get(st, 0) + 1
    history = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else {"version": 1, "runs": []}
    history["runs"].append({"ran_at": ran_at, "toolchain": tc, "counts": counts, **({"run_url": run_url} if run_url else {})})
    history["runs"] = history["runs"][-60:]
    hist_path.write_text(json.dumps(history, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"merged {len(files)} file(s) into data/compat.json: {counts}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_libs = sub.add_parser("libs")
    p_libs.add_argument("--shard", default="0/1")
    p_libs.add_argument("--only", default="")
    p_libs.add_argument("--stale", action="store_true")

    p_run = sub.add_parser("run")
    p_run.add_argument("--out", required=True)
    p_run.add_argument("--shard", default="0/1")
    p_run.add_argument("--only", default="")
    p_run.add_argument("--stale", action="store_true")
    p_run.add_argument("--prove", action="store_true")
    p_run.add_argument("--budget-minutes", type=int, default=0, help="stop starting entries after this long (0: no limit)")

    p_merge = sub.add_parser("merge")
    p_merge.add_argument("files", nargs="+")
    p_merge.add_argument("--run-url", default="")
    p_merge.add_argument("--accept", action="store_true", help="record the results even if a new compiler fails nearly every project")
    sub.add_parser("newest", help="print the newest toolchain version")
    sub.add_parser("is-new", help="print whether the installed compiler is new to the index")

    a = ap.parse_args()
    if a.cmd == "libs":
        libs(a.shard, a.only, a.stale)
    elif a.cmd == "run":
        run_all(a.out, a.shard, a.only, a.stale, a.prove, a.budget_minutes)
    elif a.cmd == "merge":
        merge(a.files, a.run_url, a.accept)
    elif a.cmd == "newest":
        print_newest_toolchain()
    elif a.cmd == "is-new":
        print_is_new()


if __name__ == "__main__":
    main()
