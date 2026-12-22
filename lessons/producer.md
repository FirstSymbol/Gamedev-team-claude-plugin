# Lessons: producer
| ID | Date | Sev | Tags | Rule | Evidence | Hits | Harm |
|---|---|---|---|---|---|---|---|
| G-141 | 2026-11-11 | S3 | tooling,python,forecast | Run forecast and simulation scripts as standalone files by absolute path; never exec them via stdin or import siblings through sys.path[0], which python -I may point at the stdlib zip. | src: p:18488f2c32d61514:L-003; a Monte Carlo run failed on sys.path[0] under python -I | 1 | 0 |
| G-298 | 2026-11-18 | S3 | plan,status,evidence | Derive story state for a milestone plan from git merges and impl/review reports, not from status.md or a caller's list; both lag merges by a session or more. | src: p:18488f2c32d61514:L-237; the board and the caller listed merged stories as open and missed others | 1 | 0 |
