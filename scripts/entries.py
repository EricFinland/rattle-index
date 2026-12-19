"""Read entries/*.toml and data/*.json using the standard library only."""

import json
import pathlib
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_entries():
    """Return {id: (path, entry)} for every entries/<id>.toml, sorted by id."""
    entries = {}
    for p in sorted((ROOT / "entries").glob("*.toml")):
        with p.open("rb") as f:
            entries[p.stem] = (p, tomllib.load(f))
    return entries


def load_meta():
    """Return fetched GitHub metadata by entry id; empty before the first fetch."""
    p = ROOT / "data" / "meta.json"
    return json.loads(p.read_text(encoding="utf-8"))["entries"] if p.exists() else {}


def load_audit():
    """Return static verification audit data by entry id; empty before the first audit."""
    p = ROOT / "data" / "audit.json"
    return json.loads(p.read_text(encoding="utf-8"))["entries"] if p.exists() else {}
