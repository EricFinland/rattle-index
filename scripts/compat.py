"""Build-test and proof-check Rattle and AnTT entries on Linux x86-64.

Statuses:
  proved   - Bazel proof build or `antt check` succeeded cleanly without axioms
  axioms   - proof check succeeded with declared axioms or foreign shims
  code     - Rattle code built (`--output_groups=code` or `rattle build --unproved`), proofs skipped or failed
  fail     - clone, code build or proof check failed
  timeout  - proof check exceeded time or memory limit after code built
  skip     - entry is not build-tested

    python scripts/compat.py libs [--shard 0/2] [--only id,id] [--stale]
    python scripts/compat.py run --out F [--shard 0/2] [--only id,id] [--stale] [--prove]
    python scripts/compat.py merge F... [--run-url URL]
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
from audit import ATTR, iter_calls, strip_line_comments  # noqa: E402
from entries import ROOT, load_entries, load_meta  # noqa: E402

OS = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}.get(platform.system(), "linux")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
CODE_TIMEOUT = 900
PROVE_TIMEOUT = 1500
ANTT_TIMEOUT = 600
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


def load_compat():
    p = ROOT / "data" / "compat.json"
    return json.loads(p.read_text(encoding="utf-8")).get("results", {}) if p.exists() else {}


def select_ids(es, shard="0/1", only="", stale=False, toolchain=None):
    k, n = (int(x) for x in shard.split("/"))
    ids = {i.strip() for i in only.split(",") if i.strip()} if only else None
    todo = [i for i in es if (ids is None or i in ids) and shard_of(i, n) == k]
    if not stale:
        return todo
    prev = load_compat()
    return [
        i for i in todo
        if not (r := (prev.get(i) or {}).get(OS))
        or (r.get("status") != "skip" and r.get("toolchain") != toolchain)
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
    _, tc, _ = toolchain_info()
    seen = []
    for id_ in select_ids(es, shard, only, stale, tc if stale else None):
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
    return sh(
        ["git", "clone", "--depth", "1", "--branch", ref, "--recurse-submodules",
         "--shallow-submodules", repo_url + ".git", str(dest)],
        dest.parent, env, 300,
    )


def indexed_modules(es, ms):
    """{bazel module name: (repo url, ref, commit)} for entries that declare a build.module."""
    out = {}
    for id_, e in es.items():
        mod = (e.get("build") or {}).get("module")
        m = ms.get(id_) or {}
        repo = m.get("canonical_repo") or e.get("repo")
        if not mod or not repo or not m.get("exists"):
            continue
        out.setdefault(mod, (repo, m.get("latest_tag") or m.get("default_branch") or "main", m.get("latest_tag_commit")))
    return out


def rewrite_local_overrides(module_bazel, modules):
    """Point local_path_override()s at something the runner can fetch.

    The rattle module is overridden on the command line with the installed toolchain, so its local
    override is dropped. A module another entry publishes becomes a git_override of that entry's repo.
    Others are left alone; Bazel then reports the missing directory.
    """
    if not module_bazel.exists():
        return []
    text = module_bazel.read_text(encoding="utf-8", errors="replace")
    resolved = []

    def sub_override(name, original):
        if name == "rattle":
            return "# local_path_override for rattle removed by compat runner"
        if name in modules:
            repo, ref, commit = modules[name]
            pin = f'commit = "{commit}"' if commit else f'branch = "{ref}"'
            resolved.append(name)
            return (f"# local_path_override for {name} replaced by compat runner\n"
                    f'git_override(module_name = "{name}", remote = "{repo}.git", {pin})')
        return original

    out, pos = [], 0
    for _, body, start, end in iter_calls(text, ("local_path_override",)):
        name = dict(ATTR.findall(strip_line_comments(body, "#"))).get("module_name")
        if not name:
            continue
        out.append(text[pos:start])
        out.append(sub_override(name, text[start:end]))
        pos = end
    out.append(text[pos:])
    new_text = "".join(out)
    if new_text != text:
        module_bazel.write_text(new_text, encoding="utf-8")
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
    return ["bazel", f"--output_base={work / 'bazel-out'}", "--max_idle_secs=15", *([] if home_rc else ["--nohome_rc"])]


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
    targets = (e.get("compat") or {}).get("targets") or build.get("targets") or ["//..."]
    caches = [f"--repository_cache={CACHE_DIR / 'repo'}", f"--disk_cache={CACHE_DIR / 'disk'}"]
    extra = {}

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
            return _bazel_steps(e, ref, ws, env, base_cmd, targets, prove, code_only, {"in_tree": build["in_tree"]})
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

    resolved = rewrite_local_overrides(cwd / "MODULE.bazel", modules or {})
    if resolved:
        extra["resolved_overrides"] = resolved
    override = [f"--override_module=rattle={home / 'rattle'}"] if home and (home / "rattle").exists() else []
    base_cmd = [*bazel_startup(work), "build", *override, *caches, "--local_resources=memory=10000"]

    try:
        return _bazel_steps(e, ref, cwd, env, base_cmd, targets, prove, code_only, extra)
    finally:
        bazel_shutdown(work, cwd, env)


def _bazel_steps(e, ref, cwd, env, base_cmd, targets, prove, code_only, extra):
    rc, log, secs = sh([*base_cmd, "--output_groups=code", *targets], cwd, env, CODE_TIMEOUT)
    if rc != 0:
        if re.search(r"no such (target|package) '//", log):
            # The entry names a label the repository does not have: the index is wrong, not the project.
            r = result("fail", ref, "plan", log, seconds=secs, **extra)
            r["detail"] = "index entry: build.targets name a missing target: " + r.get("detail", "")
            return r
        return result("fail", ref, "code-build", log, seconds=secs, **extra)

    if not prove or code_only:
        return result("code", ref, "code-build", seconds=secs, **extra)

    rc, plog, psecs = sh([*base_cmd, *targets], cwd, env, PROVE_TIMEOUT)
    if rc == 0:
        has_shims = bool((e.get("native") or {}).get("foreign_shims"))
        has_axioms = "axiom" in plog.lower() or "with-axioms" in plog.lower()
        st = "axioms" if (has_shims or has_axioms) else "proved"
        return result(st, ref, "prove", seconds=round(secs + psecs, 1), **extra)
    if rc in (-1, 137) or "OutOfMemoryError" in plog:
        return result("timeout", ref, "prove", plog, seconds=round(secs + psecs, 1), **extra)
    return result("code", ref, "prove", plog, seconds=round(secs + psecs, 1), **extra)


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


def rewrite_antt_project(proj_path, antt_lib, antt_mounts, work, env, resolved, depth=0):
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
            rewrite_antt_project(dep_root / "antt-project.json", antt_lib, antt_mounts, work, env, resolved, depth + 1)
        mounts[name] = str(dest / dep_sub) if dep_sub else str(dest)
        resolved.append(name)
    doc["mounts"] = mounts
    proj_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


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

    antt_lib = find_antt_lib(home)
    resolved = []
    rewrite_antt_project(proj_path, antt_lib, antt_mounts or {}, work, env, resolved)

    check_dir = (e.get("compat") or {}).get("antt_check_dir") or ("src" if (cwd / "src").is_dir() else ".")
    env_antt = dict(env, ANTT_CACHE_DIR=str(work / "antt-cache"))
    extra = {"resolved_mounts": resolved} if resolved else {}
    rc, log, secs = sh([antt, "check", check_dir], cwd, env_antt, ANTT_TIMEOUT)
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
    """A run that skipped proofs must not erase a proof result for the same ref and toolchain."""
    if not old or not new:
        return False
    skipped_proofs = new.get("status") == "code" and new.get("stage") == "code-build"
    had_proofs = old.get("status") in ("proved", "axioms", "timeout") or old.get("stage") == "prove"
    same = old.get("ref") == new.get("ref") and old.get("toolchain") == new.get("toolchain")
    return skipped_proofs and had_proofs and same


def run_all(out_path, shard="0/1", only="", stale=False, prove=False, budget_minutes=0):
    global BASE
    es = {id_: e for id_, (_, e) in load_entries().items()}
    ms = load_meta()
    home, tc, commit = toolchain_info()
    ids = select_ids(es, shard, only, stale, tc if stale else None)
    if prove:
        ids = proof_order(ids, load_compat())
    deadline = time.time() + budget_minutes * 60 if budget_minutes else None
    modules = indexed_modules(es, ms)
    antt_mounts = indexed_antt_mounts(es, ms)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    antt = find_antt_bin(home)
    print(f"toolchain {tc} at {home}; antt: {antt or 'NOT FOUND'}; antt lib: {find_antt_lib(home) or 'NOT FOUND'}", flush=True)
    results = {}

    with tempfile.TemporaryDirectory(prefix="rattle-compat-") as tmp:
        BASE = pathlib.Path(tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GH_", "GITHUB_", "ACTIONS_", "OPENROUTER_"))}
        for n, id_ in enumerate(ids):
            if deadline and time.time() > deadline:
                print(f"time budget of {budget_minutes} min used up; {len(ids) - n} entries left for the next run", flush=True)
                break
            e = es[id_]
            mode, info = plan(e, ms.get(id_))
            print(f"[{id_}] {mode} ({info})", flush=True)
            work = BASE / id_
            if mode == "skip":
                res = {"status": "skip", "reason": info}
            elif mode in ("bazel", "bazel-code"):
                res = run_bazel(e, info, work, env, home, prove=prove, code_only=(mode == "bazel-code"), modules=modules)
            elif mode == "antt":
                res = run_antt(e, info, work, env, home, antt_mounts=antt_mounts)
            else:
                res = {"status": "skip", "reason": f"mode {mode} not yet automated"}
            res["toolchain"] = tc
            res["ran_at"] = utc_now()
            if res.get("stage") in ("prove", "antt-check"):
                res["proof_checked_at"] = res["ran_at"]
            results[id_] = res
            force_rmtree(work)

    doc = {
        "os": OS,
        "toolchain": tc,
        "upstream_commit": commit,
        "ran_at": utc_now(),
        "results": results,
    }
    pathlib.Path(out_path).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out_path}: {len(results)} results")


def merge(files, run_url=""):
    compat_path = ROOT / "data" / "compat.json"
    hist_path = ROOT / "data" / "history.json"
    existing = json.loads(compat_path.read_text(encoding="utf-8")) if compat_path.exists() else {}
    results = existing.get("results", {})
    valid_ids = set(load_entries())
    results = {k: v for k, v in results.items() if k in valid_ids}

    tc = existing.get("toolchain")
    commit = existing.get("upstream_commit")
    ran_at = utc_now()

    for f in files:
        doc = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
        os_name = doc.get("os", "linux")
        tc = doc.get("toolchain") or tc
        commit = doc.get("upstream_commit") or commit
        for id_, r in (doc.get("results") or {}).items():
            if id_ in valid_ids:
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

    counts = {}
    for per_os in results.values():
        st = (per_os.get("linux") or {}).get("status", "untested")
        counts[st] = counts.get(st, 0) + 1
    history = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else {"version": 1, "runs": []}
    history["runs"].append({"ran_at": ran_at, "toolchain": tc, "counts": counts})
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

    a = ap.parse_args()
    if a.cmd == "libs":
        libs(a.shard, a.only, a.stale)
    elif a.cmd == "run":
        run_all(a.out, a.shard, a.only, a.stale, a.prove, a.budget_minutes)
    elif a.cmd == "merge":
        merge(a.files, a.run_url)


if __name__ == "__main__":
    main()
