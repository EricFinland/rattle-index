# Adding or fixing an entry

The index lists projects written in or for [Rattle and AnTT](https://github.com/anthropics/rattle):
Rattle crates, AnTT proof libraries and formal models, FFI bindings, developer tools, toolchains,
editor support, standalone programs, compiler forks and learning resources. It links to projects;
it never hosts, mirrors or vendors their code.

## Add a project

Add one file, `entries/<id>.toml`, in a pull request. The id is the repository's owner and name,
lowercased, joined by `-`, with any other character turned into `-`: `github.com/boracomet/rattly`
becomes `boracomet-rattly`.

```toml
id = "boracomet-rattly"
name = "rattly"
ecosystem = "rattle"        # rattle | antt | both
kind = "crate"              # crate | proof-lib | binding | tool | editor | app | fork | learning-resource
category = "networking"     # one id from schema/categories.toml
tags = ["http", "web-framework", "router"]
repo = "https://github.com/boracomet/rattly"
description = "One or two sentences, in your own words, on what it does and what sets it apart."
platforms = ["linux"]       # what the author claims; [] if the README does not say

[build]                     # required for crate, binding and proof-lib
system = "bazel"            # bazel | antt | rattle-cli | none
module = "rattle_web"
targets = ["//:rattle_web"]

[native]
foreign_shims = false       # true if it uses Bazel compile_shims / C or Rust FFI
```

For a standalone AnTT project, `[build]` names its `antt-project.json` mount:

```toml
[build]
system = "antt"
mount = "perc"
native_extensions = ["nat"]
```

If the crate has no `MODULE.bazel` of its own and is built by copying it into an anthropics/rattle
checkout, add `in_tree` with the directory it goes to there and write `targets` as labels in that
workspace; see [schema/README.md](schema/README.md#builds-inside-an-anthropicsrattle-checkout).

`scripts/validate.py` checks `subdir`, `module` and `targets` against the repository itself and
names the labels it found when they do not match.

Every field is described in [schema/README.md](schema/README.md). Do not write tags, stars, dates,
license or verification audit counts in the entry file: bots fetch them into `data/meta.json` and
`data/audit.json`. Do not edit `README.md` or `index.json` either; `scripts/build.py` generates them.

### What gets in

- Any real project written in or for Rattle or AnTT, including small formalizations and examples,
  as long as it has real code or proofs to inspect.
- Not: empty or template repositories, automated mirrors, forks of `anthropics/rattle` with no
  commits of their own, and unrelated projects sharing the name (`conda/rattler`, `gjwgit/rattle`,
  `crytic/rattle`, `ndmitchell/rattle`, `vyfor/rattles`, Apache Ant, etc.).

### Descriptions

Write for someone choosing between alternatives. Do not paste the README or the GitHub description.
`scripts/validate.py` compares your text with the repository's GitHub description and rejects six
or more consecutive words in common.

## Local checks

Run them with Python 3.11 or newer:

```sh
python -m pip install -r requirements.txt
python scripts/validate.py
python scripts/build.py --site _site
```

## Fix or remove an entry

Edit or delete its file. If you are the author and want your project removed, open an issue or pull
request deleting the file. It will be removed, no questions asked.
