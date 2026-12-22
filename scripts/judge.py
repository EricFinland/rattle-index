"""Have a language model judge scout candidates and write confident entries.

    python scripts/judge.py scout.json [--write] [--record] [--out judged.json]
                            [--pr-body pr.md] [--issue-body issue.md] [--run-url URL]

Environment: OPENROUTER_API_KEY (required), JUDGE_MODEL (default anthropic/claude-haiku-5.5),
JUDGE_ESCALATE_MODEL (default deepseek/deepseek-v4.1-flash-1017), JUDGE_BUDGET_USD (default 1).
"""

import argparse
import concurrent.futures as cf
import json
import os
import pathlib
import re
import sys
import threading
import tomllib
import urllib.error
import urllib.request

import jsonschema

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import verify  # noqa: E402
from entries import ROOT, load_entries  # noqa: E402
from validate import shingles  # noqa: E402

API = "https://openrouter.ai/api/v1/chat/completions"
PROMPT = pathlib.Path(__file__).with_name("judge_prompt.md")
STATE = ROOT / "discovery" / "scouted.json"
MODEL = os.environ.get("JUDGE_MODEL") or "anthropic/claude-haiku-5.5"
ESCALATE = os.environ.get("JUDGE_ESCALATE_MODEL", "deepseek/deepseek-v4.1-flash-1017")
BUDGET = float(os.environ.get("JUDGE_BUDGET_USD") or 1)
GENERIC_TAGS = {"rattle", "rattle-lang", "rattle-language", "antt", "library", "lib", "programming-language"}
KINDS = ["crate", "proof-lib", "binding", "tool", "editor", "app", "fork", "learning-resource"]
ECOSYSTEMS = ["rattle", "antt", "both"]
BUILD_SYSTEMS = ["bazel", "antt", "rattle-cli", "none"]
EXCLUDE_KINDS = [
    "none", "namesake", "no-rattle-code", "too-little-code", "incidental",
    "mirror-or-copy", "fork-without-changes", "other-language", "not-a-project",
]


def load_categories():
    with (ROOT / "schema" / "categories.toml").open("rb") as f:
        return tomllib.load(f)["category"]


def answer_schema(categories):
    s = {"type": "string"}
    arr = {"type": "array", "items": s}
    entry = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "name": s,
            "ecosystem": {"type": "string", "enum": ECOSYSTEMS},
            "kind": {"type": "string", "enum": KINDS},
            "category": {"type": "string", "enum": categories},
            "tags": arr,
            "description": s,
            "platforms": {"type": "array", "items": {"type": "string", "enum": ["linux", "macos", "windows"]}},
            "build_system": {"type": "string", "enum": BUILD_SYSTEMS},
            "bazel_module": s,
            "bazel_targets": arr,
            "build_subdir": s,
            "antt_mount": s,
            "antt_project_file": s,
            "antt_native_extensions": arr,
            "foreign_shims": {"type": "boolean"},
            "upstream_fork": s,
            "system_libs_linux": arr,
            "tools": arr,
            "compat_skip": s,
        },
    }
    entry["required"] = list(entry["properties"])
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "evidence_summary": s,
            "is_rattle_or_antt": {"type": "boolean"},
            "verdict": {"type": "string", "enum": ["include", "exclude", "unsure"]},
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
            "exclude_kind": {"type": "string", "enum": EXCLUDE_KINDS},
            "reasoning": s,
            "entry": entry,
        },
        "required": [
            "evidence_summary", "is_rattle_or_antt", "verdict", "confidence",
            "exclude_kind", "reasoning", "entry",
        ],
    }


def toml_entry(e):
    """Render an entry dictionary into entries/<id>.toml format."""
    q = lambda v: json.dumps(v, ensure_ascii=False)  # noqa: E731
    lines = [
        f"id = {q(e['id'])}",
        f"name = {q(e['name'])}",
        f"ecosystem = {q(e['ecosystem'])}",
        f"kind = {q(e['kind'])}",
        f"category = {q(e['category'])}",
        f"tags = {q(e['tags'])}",
    ]
    for k in ("repo", "url"):
        if k in e:
            lines.append(f"{k} = {q(e[k])}")
    lines += [f"description = {q(e['description'])}", f"platforms = {q(e['platforms'])}"]
    for k in ("upstream_fork", "license_override"):
        if k in e:
            lines.append(f"{k} = {q(e[k])}")
    if "build" in e:
        b = e["build"]
        lines += ["", "[build]", f"system = {q(b['system'])}"]
        for k in ("module", "targets", "subdir", "in_tree", "mount", "project_file", "native_extensions", "entry"):
            if k in b:
                lines.append(f"{k} = {q(b[k])}")
    n = e["native"]
    lines += ["", "[native]", f"foreign_shims = {'true' if n['foreign_shims'] else 'false'}"]
    for os_name, libs in (n.get("system_libs") or {}).items():
        if libs:
            lines.append(f"system_libs.{os_name} = {q(libs)}")
    if n.get("tools"):
        lines.append(f"tools = {q(n['tools'])}")
    if "compat" in e:
        c = e["compat"]
        lines += ["", "[compat]"]
        for k in ("skip", "mode", "targets", "antt_check_dir", "entry"):
            if k in c:
                lines.append(f"{k} = {q(c[k])}")
    return "\n".join(lines) + "\n"


def to_entry_dict(repo_full, raw_entry):
    eid = re.sub(r"[^a-z0-9]+", "-", repo_full.lower()).strip("-")
    tags = []
    for t in raw_entry.get("tags") or []:
        t = re.sub(r"[^a-z0-9+.-]+", "-", t.lower()).strip("-")
        if t and t not in GENERIC_TAGS and t != raw_entry["category"] and t not in tags:
            tags.append(t)
    e = {
        "id": eid,
        "name": raw_entry["name"].strip()[:60],
        "ecosystem": raw_entry["ecosystem"],
        "kind": raw_entry["kind"],
        "category": raw_entry["category"],
        "tags": tags[:7],
        "repo": f"https://github.com/{repo_full}",
        "description": " ".join(raw_entry["description"].split())[:320],
        "platforms": raw_entry.get("platforms") or [],
        "native": {"foreign_shims": bool(raw_entry.get("foreign_shims"))},
    }
    if raw_entry.get("system_libs_linux"):
        e["native"]["system_libs"] = {"linux": raw_entry["system_libs_linux"]}
    if raw_entry.get("tools"):
        e["native"]["tools"] = raw_entry["tools"]
    if raw_entry["kind"] == "fork" and raw_entry.get("upstream_fork"):
        e["upstream_fork"] = raw_entry["upstream_fork"].strip()[:200]

    bsys = raw_entry.get("build_system") or "none"
    if raw_entry["kind"] in ("crate", "binding", "proof-lib") or bsys != "none":
        b = {"system": bsys}
        if raw_entry.get("bazel_module"):
            b["module"] = raw_entry["bazel_module"].strip()
        if raw_entry.get("bazel_targets"):
            b["targets"] = [t.strip() for t in raw_entry["bazel_targets"] if t.strip()]
        if raw_entry.get("build_subdir"):
            b["subdir"] = raw_entry["build_subdir"].strip().strip("/")
        if raw_entry.get("antt_mount"):
            b["mount"] = raw_entry["antt_mount"].strip()
        if raw_entry.get("antt_project_file"):
            b["project_file"] = raw_entry["antt_project_file"].strip().strip("/")
        if raw_entry.get("antt_native_extensions"):
            b["native_extensions"] = [x.strip() for x in raw_entry["antt_native_extensions"] if x.strip()]
        e["build"] = b

    if raw_entry.get("compat_skip"):
        e["compat"] = {"skip": raw_entry["compat_skip"].strip()}
    return e


def build_system_prompt(cats):
    cat_text = "\n".join(f"- `{c['id']}` ({c['title']}): {c['scope']}" for c in cats)
    examples = []
    for id_, (p, _) in list(load_entries().items())[:4]:
        examples.append(f"```toml\n{p.read_text(encoding='utf-8').strip()}\n```")
    text = PROMPT.read_text(encoding="utf-8")
    text = text.replace("{{KINDS}}", ", ".join(f"`{k}`" for k in KINDS))
    text = text.replace("{{CATEGORIES}}", cat_text)
    text = text.replace("{{EXAMPLES}}", "\n\n".join(examples) or "(none yet)")
    return text


def call_openrouter(model, system_prompt, user_prompt, schema, api_key):
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "judge_verdict", "strict": True, "schema": schema},
        },
        "temperature": 0.1,
    }
    req = urllib.request.Request(
        API,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/safdafang/rattle-index",
            "X-Title": "rattle-index judge",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage") or {}
    cost = float(usage.get("cost") or 0.0)
    return json.loads(content), cost


def format_evidence(cand):
    s = cand["signals"]
    m = s.get("meta") or {}
    parts = [
        "<repository>",
        f"full_name: {m.get('nameWithOwner', cand['name'])}",
        f"description: {m.get('description') or ''}",
        f"stars: {m.get('stargazerCount', 0)}",
        f"license: {(m.get('licenseInfo') or {}).get('spdxId')}",
        f"rt_files: {s.get('n_rt', 0)}, antt_files: {s.get('n_antt', 0)}, total_files: {s.get('n_files', 0)}",
        f"has_rattle_bazel: {s.get('has_rattle_bazel')}, has_antt_project: {s.get('has_antt_project')}",
    ]
    if s.get("fork_of_rattle"):
        parts.append(f"fork_of_rattle: {json.dumps(s['fork_of_rattle'])}")
    if s.get("module_bazel"):
        parts.append(f"\n--- MODULE.bazel ---\n{s['module_bazel']}")
    if s.get("bazel_head"):
        parts.append(f"\n--- BUILD.bazel ---\n{s['bazel_head']}")
    if s.get("antt_project"):
        parts.append(f"\n--- antt-project.json ---\n{s['antt_project']}")
    for c in (s.get("rt_checked") or []) + (s.get("antt_checked") or []):
        parts.append(f"\n--- {c['path']} ---\n{c['head']}")
    parts.append(f"\n--- README ---\n{(s.get('readme_head') or '')[:5000]}")
    parts.append("</repository>")
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scout_json")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--pr-body")
    ap.add_argument("--issue-body")
    ap.add_argument("--run-url", default="")
    a = ap.parse_args()

    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        sys.exit("OPENROUTER_API_KEY is required")

    cats = load_categories()
    cat_ids = [c["id"] for c in cats]
    schema = answer_schema(cat_ids)
    sys_prompt = build_system_prompt(cats)
    entry_schema = json.loads((ROOT / "schema" / "entry.schema.json").read_text(encoding="utf-8"))
    entry_validator = jsonschema.Draft202012Validator(entry_schema)

    doc = json.loads(pathlib.Path(a.scout_json).read_text(encoding="utf-8"))
    candidates = doc.get("candidates") or []
    lock = threading.Lock()
    spent = [0.0]

    def judge_one(cand):
        with lock:
            if spent[0] >= BUDGET:
                return cand, {"verdict": "unsure", "confidence": "low", "reasoning": "budget exhausted"}
        user_prompt = format_evidence(cand)
        ans, cost = call_openrouter(MODEL, sys_prompt, user_prompt, schema, api_key)
        with lock:
            spent[0] += cost
        if ESCALATE and (ans["verdict"] == "unsure" or ans["confidence"] == "low"):
            ans2, cost2 = call_openrouter(ESCALATE, sys_prompt, user_prompt, schema, api_key)
            with lock:
                spent[0] += cost2
            ans = ans2
        return cand, ans

    results = []
    with cf.ThreadPoolExecutor(4) as ex:
        for cand, ans in ex.map(judge_one, candidates):
            results.append((cand, ans))

    included, review_items = [], []
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"version": 1, "repos": {}, "queue": {}}

    for cand, ans in results:
        repo_full = (cand["signals"].get("meta") or {}).get("nameWithOwner") or cand["name"]
        key = repo_full.lower()
        if ans["verdict"] == "include" and ans["confidence"] in ("high", "medium"):
            e = to_entry_dict(repo_full, ans["entry"])
            errs = list(entry_validator.iter_errors(e))
            up_desc = (cand["signals"].get("meta") or {}).get("description") or ""
            copied = shingles(e["description"]) & shingles(up_desc)
            if not errs and not copied:
                included.append((e, ans))
                if a.write:
                    (ROOT / "entries" / f"{e['id']}.toml").write_text(toml_entry(e), encoding="utf-8")
                if a.record:
                    state["repos"][key] = {"decision": "included", "reason": "model include", "checked": doc["checked"]}
                continue
        if ans["verdict"] == "exclude" and ans["confidence"] in ("high", "medium"):
            if a.record:
                state["repos"][key] = {
                    "decision": "excluded",
                    "reason": f"model: {ans['exclude_kind']}: {ans['reasoning'][:120]}",
                    "checked": doc["checked"],
                }
            continue
        review_items.append((repo_full, ans))

    if a.record:
        STATE.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    if a.out:
        pathlib.Path(a.out).write_text(
            json.dumps([{"repo": c["name"], "verdict": ans} for c, ans in results], indent=1),
            encoding="utf-8",
        )
    if a.pr_body:
        lines = ["## New entries added by scout", ""]
        for e, _ in included:
            lines.append(f"- `{e['id']}` ({e['ecosystem']} / {e['kind']}): {e['description']}")
        if a.run_url:
            lines += ["", f"Run: {a.run_url}"]
        pathlib.Path(a.pr_body).write_text("\n".join(lines) + "\n", encoding="utf-8")
    if a.issue_body:
        lines = ["## Candidates needing manual review", ""]
        for repo_full, ans in review_items:
            lines.append(f"- [{repo_full}](https://github.com/{repo_full}): {ans.get('reasoning', '')}")
        pathlib.Path(a.issue_body).write_text("\n".join(lines) + "\n", encoding="utf-8")

    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"included={','.join(e['id'] for e, _ in included)}\n")
            f.write(f"n_included={len(included)}\n")
            f.write(f"issue={len(review_items)}\n")
    print(f"judge: {len(included)} included, {len(review_items)} for review, spent ${spent[0]:.3f}")


if __name__ == "__main__":
    main()
