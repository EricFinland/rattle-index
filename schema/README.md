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

`scripts/audit.py` downloads each repository's source archive at the ref the compat runner builds and
the site's snippet pins (the latest tag, else the default branch) and reads every `BUILD.bazel`,
`MODULE.bazel`, `antt-project.json`, `.rt`, `.rs` and `.antt` file in it, plus shell scripts and
workflows that call the compiler directly. It does not run the compiler:

- `end-to-end`: Rattle targets (or a script running `rattle-run --proved` / `rattle build`) with
  contracts, and no `proved = False`, `unproved` module list, foreign shims or AnTT axioms.
- `with-axioms`: As above, but resting on AnTT `axiom` declarations or foreign `shims`.
- `partial`: Some targets set `proved = False`, or a target lists `unproved = [...]` modules.
- `memory-safe`: Built through the verifier but states no contract: memory and type safety only. A `specs/`
  or `proofs/` directory does not change that by itself.
- `unproved`: Every target sets `proved = False`, or there is Rattle code and nothing that builds it
  with proofs.
- `antt-proved`: AnTT project with no `axiom` declarations.
- `antt-with-axioms`: AnTT project declaring axioms, or enabling them in `antt-project.json`.
- `not-applicable`: Tools, editors, forks and learning resources without verifiable Rattle/AnTT targets.

The audit also counts `#[partial]` functions, whose contracts hold only if they terminate; the site
lists them under each entry's trust assumptions. `ALGORITHM` in `scripts/audit.py` versions the scan:
bumping it re-audits every entry on the next run.

The static tier says what the source claims, not what the prover accepted. Build and proof results
from running the compiler live separately in `data/compat.json`, and only those count as
"proof-checked in CI" on the site.

## Builds inside an anthropics/rattle checkout

Some crates have no `MODULE.bazel` and load `//bazel:rules.bzl` and `//library/std`: they are meant
to be copied into the `rattle/` Bazel workspace of an anthropics/rattle checkout. For them set
`build.in_tree` to the directory they go to there, and write `build.targets` as labels in that
workspace:

```toml
[build]
system = "bazel"
subdir = "engine"            # the part of the repository that is copied, if not all of it
in_tree = "evenstep"         # where it goes inside rattle/
targets = ["//evenstep:evenstep"]
```

Crates whose BUILD files name `@rattle//...` but have no `MODULE.bazel` need nothing extra: the
compat runner writes a minimal module around them.

An AnTT library whose mounts are its neighbours in that checkout, such as `"RattleSep": "../sep"`, also
sets `in_tree`, e.g. `in_tree = "logic/stack"`.

## Projects built against other projects

The compat runner fetches what a project expects beside it: a `local_path_override` to `../rattle-json`,
or a `bazel_dep` with no version, means the same author's repository of that name, and otherwise the
indexed project with that `build.module`. AnTT mounts are matched by `build.mount`. If the project names
a commit of the other one and does not work with its latest, pin it:

```toml
[compat]
pins = { svm = "4011cc5b4ac378bac4e167ef31785d77158c153c" }
```
