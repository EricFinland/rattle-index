# Schema reference

The index separates hand-curated facts from automatically fetched facts:

| File | Owner | Schema |
|---|---|---|
| `entries/<id>.toml` | Maintainers and contributors | `schema/entry.schema.json` |
| `schema/categories.toml` | Maintainers | checked by `scripts/validate.py` |
| `data/meta.json` | `scripts/fetch_meta.py` (daily) | `schema/meta.schema.json` |
| `data/audit.json` | `scripts/audit.py` (daily) | `schema/audit.schema.json` |
| `data/compat.json` | `scripts/compat.py` (weekly CI) | documented in `docs/index-json.md` |
| `index.json` | `scripts/build.py` | `schema/index.schema.json` |

## Verification tiers (`data/audit.json`)

`scripts/audit.py` inspects each repository's file tree, `BUILD.bazel`, `MODULE.bazel`,
`antt-project.json`, `.rt`, `.rs` and `.antt` files statically without invoking the compiler:

- `end-to-end`: Rattle targets with no `proved = False`, no `unproved` module list, no foreign
  shims, and no AnTT axioms.
- `with-axioms`: Proved Rattle targets that rely on AnTT `axiom` declarations or foreign `shims`.
- `partial`: Mix of proved and unproved targets or explicit `unproved = [...]` module lists.
- `memory-safe`: Uses Rattle's Rust dialect (`#![dialect(Rust)]` or `.rs` sources) without custom
  functional contracts.
- `unproved`: Targets set `proved = False` or build via `rattle build --unproved`.
- `antt-proved`: Standalone AnTT project with no declared `axiom` statements.
- `antt-with-axioms`: Standalone AnTT project declaring axioms or enabling axioms in `antt-project.json`.
- `not-applicable`: Tools, editors, forks and learning resources without verifiable Rattle/AnTT targets.

Static auditing is a fast structural signal, not a substitute for running `bazel build` or `antt check`.
Live build and proof results live separately in `data/compat.json`.
