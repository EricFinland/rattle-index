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
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from entries import ROOT, load_entries, load_meta  # noqa: E402

OS = {"Linux": "linux", "Darwin": "macos", "Windows": "windows"}.get(platform.system(), "linux")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
CODE_TIMEOUT = 600
PROVE_TIMEOUT = 1500
ANTT_TIMEOUT = 600
BASE = None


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


def strip_rattle_local_override(module_bazel):
    """Remove local_path_override for module_name = 'rattle' so --override_module takes effect cleanly."""
    if not module_bazel.exists():
        return
    text = module_bazel.read_text(encoding="utf-8", errors="replace")
    pat = re.compile(r'local_path_override\s*\([^)]*module_name\s*=\s*"rattle"[^)]*\)', re.S)
    new_text = pat.sub("# local_path_override for rattle removed by compat runner", text)
    if new_text != text:
        module_bazel.write_text(new_text, encoding="utf-8")


def run_bazel(e, ref, work, env, home, prove=False, code_only=False):
    repo_dir = work / "repo"
    work.mkdir(parents=True, exist_ok=True)
    rc, log, _ = clone_repo(e["repo"], ref, repo_dir, env)
    if rc != 0:
        return result("fail", ref, "clone", log)

    subdir = (e.get("build") or {}).get("subdir")
    cwd = (repo_dir / subdir) if subdir else repo_dir
    if not (cwd / "MODULE.bazel").exists() and not (cwd / "BUILD.bazel").exists():
        return result("skip", ref, "plan", reason="no MODULE.bazel or BUILD.bazel found")

    strip_rattle_local_override(cwd / "MODULE.bazel")
    targets = (e.get("compat") or {}).get("targets") or (e.get("build") or {}).get("targets") or ["//..."]
    override = [f"--override_module=rattle={home / 'rattle'}"] if home and (home / "rattle").exists() else []
    base_cmd = ["bazel", f"--output_base={work / 'bazel-out'}", "build", *override, "--local_resources=memory=10000"]

    rc, log, secs = sh([*base_cmd, "--output_groups=code", *targets], cwd, env, CODE_TIMEOUT)
    if rc != 0:
        return result("fail", ref, "code-build", log, seconds=secs)

    if not prove or code_only:
        return result("code", ref, "code-build", seconds=secs)

    rc, plog, psecs = sh([*base_cmd, *targets], cwd, env, PROVE_TIMEOUT)
    if rc == 0:
        has_shims = bool((e.get("native") or {}).get("foreign_shims"))
        has_axioms = "axiom" in plog.lower() or "with-axioms" in plog.lower()
        st = "axioms" if (has_shims or has_axioms) else "proved"
        return result(st, ref, "prove", seconds=round(secs + psecs, 1))
    if rc in (-1, 137) or "OutOfMemoryError" in plog:
        return result("timeout", ref, "prove", plog, seconds=round(secs + psecs, 1))
    return result("code", ref, "prove", plog, seconds=round(secs + psecs, 1))


def find_antt_bin(home):
    exe = shutil.which("antt")
    if exe:
        return exe
    if home:
        for cand in (home / "bin" / "antt", home / "antt" / "target" / "release" / "antt"):
            if cand.exists():
                return str(cand)
    return None


def find_antt_lib(home):
    if not home:
        return None
    for cand in (home / "antt" / "lib", home / "rattle" / "antt" / "lib", home / "share" / "antt" / "lib"):
        if cand.exists():
            return cand
    return None


def run_antt(e, ref, work, env, home):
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
    if proj_path.exists() and antt_lib:
        try:
            doc = json.loads(proj_path.read_text(encoding="utf-8"))
            mounts = doc.get("mounts") or {}
            if "std" in mounts:
                mounts["std"] = str(antt_lib)
            if "native" in mounts and (antt_lib / "native").exists():
                mounts["native"] = str(antt_lib / "native")
            doc["mounts"] = mounts
            proj_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        except ValueError:
            pass

    check_dir = (e.get("compat") or {}).get("antt_check_dir") or ("src" if (cwd / "src").is_dir() else ".")
    env_antt = dict(env, ANTT_CACHE_DIR=str(work / "antt-cache"))
    rc, log, secs = sh([antt, "check", check_dir], cwd, env_antt, ANTT_TIMEOUT)
    if rc == 0:
        st = "axioms" if "accepted:with-axioms" in log else "proved"
        return result(st, ref, "antt-check", seconds=secs)
    if rc == -1:
        return result("timeout", ref, "antt-check", log, seconds=secs)
    return result("fail", ref, "antt-check", log, seconds=secs)


def run_all(out_path, shard="0/1", only="", stale=False, prove=False):
    global BASE
    es = {id_: e for id_, (_, e) in load_entries().items()}
    ms = load_meta()
    home, tc, commit = toolchain_info()
    ids = select_ids(es, shard, only, stale, tc if stale else None)
    results = {}

    with tempfile.TemporaryDirectory(prefix="rattle-compat-") as tmp:
        BASE = pathlib.Path(tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GH_", "GITHUB_", "ACTIONS_", "OPENROUTER_"))}
        for id_ in ids:
            e = es[id_]
            mode, info = plan(e, ms.get(id_))
            print(f"[{id_}] {mode} ({info})", flush=True)
            work = BASE / id_
            if mode == "skip":
                res = {"status": "skip", "reason": info}
            elif mode in ("bazel", "bazel-code"):
                res = run_bazel(e, info, work, env, home, prove=prove, code_only=(mode == "bazel-code"))
            elif mode == "antt":
                res = run_antt(e, info, work, env, home)
            else:
                res = {"status": "skip", "reason": f"mode {mode} not yet automated"}
            res["toolchain"] = tc
            res["ran_at"] = utc_now()
            results[id_] = res
            shutil.rmtree(work, ignore_errors=True)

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

    p_merge = sub.add_parser("merge")
    p_merge.add_argument("files", nargs="+")
    p_merge.add_argument("--run-url", default="")

    a = ap.parse_args()
    if a.cmd == "libs":
        libs(a.shard, a.only, a.stale)
    elif a.cmd == "run":
        run_all(a.out, a.shard, a.only, a.stale, a.prove)
    elif a.cmd == "merge":
        merge(a.files, a.run_url)


if __name__ == "__main__":
    main()
