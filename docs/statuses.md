# Use the proof-check results elsewhere

The index builds the projects it lists and has the Rattle compiler or AnTT check their proofs. Other
catalogs, editors and package tools may show the results. They are [CC0](../data/LICENSE), need no key,
and can be loaded from a web page of any origin.

## Look up a project

`https://safdafang.github.io/rattle-index/status.json` has the latest result of every project:

```json
{
  "version": 1,
  "generated_at": "2026-12-22T05:30:00Z",
  "entries": [
    {
      "id": "owner-project",
      "repo": "https://github.com/owner/project",
      "status": "proved",
      "commit": "0123456789abcdef0123456789abcdef01234567",
      "ref": "v1.2.0",
      "toolchain": "0.2.0",
      "compiler": "3237c1496bb7",
      "checked_at": "2026-12-21T04:40:12Z",
      "page": "https://safdafang.github.io/rattle-index/e/owner-project/",
      "badge": "https://safdafang.github.io/rattle-index/badge/owner-project.svg"
    }
  ]
}
```

Find your project by `repo`, ignoring case. Fields without a value are left out. Load the file at most once
an hour: it changes about once a day.

| `status` | What to tell people |
| --- | --- |
| `proved` | The compiler accepted the proofs |
| `axioms` | The compiler accepted the proofs, which rest on axioms the project declares |
| `partial` | The compiler accepted the proofs of a part of the project |
| `code` | It builds, and nothing was proved |
| `proof-fail` | It builds, and the compiler did not accept its proofs |
| `fail` | It does not build |
| `timeout`, `skip`, `untested` | There is no result: it took too long, the index does not build it, or it was not tried yet |

A result is about the commit in `commit`, not about what the project has become since. A proof shows only
what its specification says, so please don't turn `proved` into "secure" or "free of bugs".

## Show a badge

```md
[![Rattle Index](https://safdafang.github.io/rattle-index/badge/owner-project.svg)](https://safdafang.github.io/rattle-index/e/owner-project/)
```

Each project's page on the site has this snippet with its own id.

## Hear when your proofs break

- **By feed:** `https://safdafang.github.io/rattle-index/e/owner-project/checks.xml` has the changes of one
  project once it was checked, and [`checks.xml`](https://safdafang.github.io/rattle-index/checks.xml) those of all.
- **By GitHub notification:** add your account to your project's file in [`entries/`](../entries) with a pull
  request:

  ```toml
  notify = ["your-github-account"]
  ```

  Put the line above the first `[section]`. When a check finds that your proofs broke, an issue in this
  repository mentions you, with the commit, the log, and whether a new Rattle version or your own change
  did it. It closes itself when the proofs pass again. You can only sign up yourself.
- **By week:** the [digest](https://safdafang.github.io/rattle-index/weekly/) has its own
  [feed](https://safdafang.github.io/rattle-index/weekly.xml).

## New Rattle versions

The index looks for a new toolchain every day. When its compiler is new, every project is checked again, and
the [compatibility page](https://safdafang.github.io/rattle-index/compat/) shows what broke and what was
fixed. If a project changed at the same time, the commit that used to pass is tried with the new compiler, so
that Rattle isn't blamed for the project's own change, or the project for Rattle's.
