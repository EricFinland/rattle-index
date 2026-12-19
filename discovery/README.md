# Discovery records

This folder tracks how candidate repositories are discovered and decided:

- `candidates.csv`: initial manual curation decisions from the first discovery pass (2026-12-19).
- `scouted.json`: state written by `scripts/scout.py` and `scripts/judge.py` during weekly runs.
- `raw/` (gitignored): intermediate dumps (`collected.json`, `signals.json`, `forks.json`,
  `review.txt`, `auto_excluded.json`) produced locally by `discover.py`, `verify.py` and `triage.py`.
