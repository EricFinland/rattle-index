# index.json format

`index.json` is the machine-readable snapshot of the Rattle Index, published both at the repository
root and at `https://safdafang.github.io/rattle-index/index.json`.

Its formal JSON Schema is in [schema/index.schema.json](../schema/index.schema.json).

## Stability

- `format` is always `"rattle-index"`.
- `version` is `1` and increments only on breaking changes. New optional fields may appear at any
  time; consumers should ignore unknown fields.
- Every entry `id` is stable once published and is never reassigned to a different project.

## Entry fields

Each object in `entries[]` combines:

1. Curated metadata from `entries/<id>.toml` (`id`, `name`, `ecosystem`, `kind`, `category`,
   `tags`, `description`, `platforms`, `native`, `build`, `upstream_fork`).
2. Repository facts from `data/meta.json` (`available`, `archived`, `latest_tag`, `tag_count`,
   `default_branch`, `last_commit`, `created`, `stars`, `license`, `license_source`).
3. Static verification audit from `data/audit.json` (`audit`: tier, file counts, contract clauses,
   `partial_fns`, `proved_false_targets`, `unproved_modules`, `axioms`, `has_foreign_shims`,
   `has_rust_dialect`, and `audited_ref`, the tag or branch that was scanned). The tier comes from
   reading the source, not from running the prover; use `compat` for what the compiler accepted.
4. Automated build and proof-checking results from `data/compat.json` (`compat.linux`, with status
   in `proved`, `axioms`, `partial`, `code`, `proof-fail`, `fail`, `timeout`, `skip`). `partial` means
   the compiler accepted the proofs but the project excludes some targets or modules from them, listed
   in `proved_false_targets` and `unproved_modules`; `code` means it builds and nothing was proved;
   `proof-fail` means it builds and the proof build failed. `commit` is the commit that was built.
   `generated_build` is true when the project has no Bazel files and the index wrote standard ones to
   build it with. Such a build never yields `fail` or `proof-fail`, and yields `partial` when the crate
   that was checked is only a part of the project; `detail` then says how many files it has.

`toolchain` is the version of the package that Rattle came in, and `compiler` is the commit of
`anthropics/rattle` it was built from. Packages 0.1.0 and 0.2.0 have the same compiler, for example, so
compare `compiler` to learn whether two results are from different ones. When proofs that passed with an
earlier compiler fail with a new one, `cause` says whether Rattle (`compiler`) or the project's own
change (`commit`) broke them.

## Related endpoints on the site

- `/index.json`: full index
- `/search.json`: compact client-side search payload
- `/llms.txt` and `/llms-full.txt`: compact and full plain-text indexes for language models
- `/feed.xml` and `/releases.xml`: Atom feeds for newly listed projects and new tags
- `/checks.json`: how each entry's result changed over time. `entries.<id>.linux` is a list of rows,
  oldest first, with `status`, `stage`, `ref`, `commit`, `toolchain`, `compiler`, `first` and `last`
  (when that result was first and last seen), `runs` and `run_url`. A row is added when the status,
  commit, ref or compiler changes. Skipped checks are left out.
- `/status.json`: the latest result of every project, compact; see [statuses.md](statuses.md)
- `/checks.xml`: Atom feed of proofs that broke or started to pass, and `/e/<id>/checks.xml` for one
  checked project
- `/weekly/` and `/weekly.xml`: a digest of each week
- `/badge/<id>.svg`: per-entry SVG status badge

## MCP server

[mcp-server/](../mcp-server/README.md) lets an AI assistant search this data.
