---
name: history_metrics
description: Compute Churn (revision count) and Age (days since last revision) for GitSkills skill files and for TheStack source files via World of Code (WoC). Use this skill whenever a task touches commit_count, last_commit_at, snapshot dates, revision counts, file history, WoC maps (b2c, c2fbb, c2ta, p2c, python-woc), pairing TheStack with World of Code, or the existing scripts/history_metrics.py and scripts/compare_history.py. Use it even if the user only says "churn", "age", "staleness", or "how old are these files".
---

# Churn and Age (Phases 1 and 2A)

## Read first: existing scripts
Teammates already wrote `scripts/history_metrics.py` and `scripts/compare_history.py`. **Read them before writing anything.** Reuse their logic and output format. Adding CLI flags, error handling, or logging is fine; changing the algorithm, column semantics, or output schema is a major change that must be explained to the user and approved first.

## Definitions

| | Source code (TheStack + WoC) | Agent skills (GitSkills) |
|---|---|---|
| **Churn** | number of revisions (commits that changed the file) | `commit_count` |
| **Age** | days from the file's last revision to the snapshot date | days from `last_commit_at` to the snapshot date |

Age is **staleness at the snapshot date**, not time since creation.

### Snapshot date
- Always pass `--snapshot-date YYYY-MM-DD` explicitly; never use "today".
- **GitSkills:** default to the end of the collection window in `mining_runs` (July 2026). Record it.
- **TheStack:** the release has its own freeze date (see the card changelog), and WoC has its own data cutoff per version. Record both.
- Open question for `questions.md`: use **one common snapshot date** for both corpora (simple, but WoC data may end before GitSkills' commits exist, giving negative ages) or **each corpus's own freeze date** (age = staleness when that dataset was built; recommended default). Log whichever the user chooses in `decisions.md`.
- Optional, self-consistent alternative for TheStack: `max_stars_repo_head_hexsha` is the repo head at collection time; its commit time (WoC `c2ta`) gives a per-repo snapshot, so `age = head_time - last_revision_time`.

## GitSkills (no external data needed)
```python
import pandas as pd
snap = pd.Timestamp(args.snapshot_date, tz="UTC")
ts = pd.to_datetime(df["last_commit_at"], utc=True, errors="coerce")
df["churn"] = pd.to_numeric(df["commit_count"], errors="coerce")
df["age_days"] = (snap - ts).dt.total_seconds() // 86400      # whole days
df["age_negative"] = df["age_days"] < 0                        # flag, never silently clip
```
Rules:
- History exists only for ~458k standard-location files plus a size-stratified sample of the rest. Rows with null `commit_count`/`last_commit_at` get `NaN` for both metrics and are **not** imputed. Report the coverage per stratum.
- `commit_count == 0` or negative ages indicate a data or snapshot problem: count them, log them, and surface them to the user.
- Confirm in the test run whether `commit_count` counts all commits touching the path or a capped/truncated history, and note it in `lessons-learned.md`.

## TheStack via World of Code

### 0. Confirm access first (likely Phase 0 blocker)
WoC is not a downloadable dataset. Two documented access routes exist:
- **Local:** `from woc.local import WocMapsLocal` - only works on a machine with the WoC data (the WoC servers, via SSH).
- **Remote:** `from woc.remote import WocMapsRemote; WocMapsRemote(base_url=..., api_key=...)` - needs an API key. The python-woc docs show `https://woc.osslab-pku.org/api` as an example endpoint; confirm the current URL with the user.

Install with `pip install python-woc`. Read `WOC_BASE_URL` and `WOC_API_KEY` from the environment; never commit keys. If neither route is available, **stop and log the blocker in `questions.md`** - do not fabricate history or fall back to a different data source silently.

### 1. Maps (names verified in python-woc; semantics must be verified in the test run)
Query with `woc.get_values(map_name, key)`; `woc.show_content("commit"|"tree"|"blob", sha)` returns object content. Relevant maps: `b2c` (blob to commits), `b2f` (blob to file names), `b2fa` / `b2tac` (blob to time, author, commit), `c2fbb` (commit to file, blob, parent blob), `c2ta` (commit to time, author), `c2f`, `f2c`, `p2c` / `P2c` (project to commits; lowercase `p` = project, uppercase `P` = deforked project), `c2p` / `c2P`. Timestamps are Unix epoch seconds (strings). Use `woc.count("blob")` or a known commit from the python-woc docs as a smoke test.

### 2. Join key
Join TheStack rows to WoC with the blob hash `hexsha` (verify `hexsha` equals the git blob SHA-1 in the Phase 1 test run; report the match rate). Use the **repo-specific** lineage (`max_stars_repo_name` + path), not blob-wide counts: the same blob can exist in thousands of unrelated projects.

### 3. Candidate algorithm for Churn and Age (verify each step on 20 files by hand, e.g. against `git log --follow` on a small repo you can clone blobless)
1. `project_commits = set(p2c(project_key))` (project key format is expected to be `<owner>_<repo>`; verify).
2. `introducing = [c for c in b2c(hexsha) if c in project_commits]` - commits in this project that created this exact blob version. Its latest commit time is the file's **last revision**, so `age = snapshot - that time`.
3. Walk lineage backwards: for each introducing commit, read `c2fbb(commit)` records `(file, new_blob, parent_blob)`, find the record whose `new_blob == hexsha`, then repeat from `parent_blob` until none remains. **Churn = number of links in the chain** (number of revisions along the file's history in this project).
4. If any step fails (project missing, empty lineage, ambiguous path, renamed file), emit `NaN` plus a `wo_status` reason code. Never impute.

### 4. Pitfalls
- `b2fa` returns the **first** occurrence of a blob (time, author, commit) across all of WoC. That is a creation-like date, often from a different project; do not use it as "last revision".
- `f2c` (path to commits) is huge for names like `README.md` or `index.js`; avoid unless intersected with project commits.
- Large projects make `p2c` expensive: batch by project, cache results to `data/cache/woc_<map>.parquet`, and add retry/backoff.
- Forks and deforked projects (`P`) can change counts: choose one convention, apply it uniformly, and log it.
- TheStack records only one repo per axis; log the canonical choice (`max_stars_repo_*`) in `decisions.md`.

## Output columns (Phase 2A contract)
`file_id, corpus, stratum, churn, age_days, history_source` (`gitskills_fields` | `woc`), `history_status` (`ok` | reason code), `age_negative`, `snapshot_date`.
Write coverage tables (`ok` share per stratum and overall) to `results/history_coverage.csv`; Sample-2 decisions in `remote_dataset_mining` depend on them.

## Tests (run in the two-stage test run)
- Synthetic: `commit_count=7`, `last_commit_at=2026-01-01`, snapshot `2026-07-01` gives `churn=7`, `age_days=181`.
- Null history gives `NaN`, not 0.
- A known small public repo with a hand-counted file history reproduces WoC churn exactly (or the discrepancy is documented).
- Re-running with the same seed and cache produces byte-identical CSV.

## Memory updates
`questions.md` (WoC access route, common vs per-corpus snapshot), `decisions.md` (snapshot dates, lineage algorithm, canonical repo, fork convention), `references.md` (WoC docs, python-woc version, WoC data version/cutoff), `lessons-learned.md` (map record formats, rate limits).
