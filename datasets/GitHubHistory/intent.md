# GitHub Blobless Clones (Source Code History) Intent

> *Supersedes `datasets/WorldOfCode/intent.md` per decision `D-010` after World of Code API key generation proved unavailable and Software Heritage Archive's anonymous REST API (`120 req/hr`, no path-filtered commit log) proved infeasible at scale.*

## Source
- **Target:** Public GitHub repositories identified by TheStack's canonical `max_stars_repo_name`, `max_stars_repo_head_hexsha`, and `max_stars_repo_path` fields.
- **Access:** Direct Git CLI (`git clone --filter=blob:none --no-checkout`) via `scripts/mine_thestack_history.py` (no API key required; per-repo results cached in gitignored `data/cache/thestack_history_cache.jsonl`).
- **Type:** Git VCS commit/tree metadata (Target metrics: **Churn**, **Age** for TheStack source code files).

## Metrics to Gather
- **Churn (Overarching Metric):**
  - **Concrete Metric:** All-time revision count per file in the canonical repository (`max_stars_repo_name`).
  - **Extraction Strategy:** Perform a blobless, no-checkout clone (`--filter=blob:none --no-checkout`) of each sampled repository once, run `git log --format=%H|%cI <max_stars_repo_head_hexsha> -- <max_stars_repo_path>` (falling back to `HEAD` filtered to `<= 2023-03-01` UTC if the recorded head commit is unavailable), and count commits prior to the snapshot date.
  - **Downstream Comparison:** Compared directly against GitSkills `commit_count` (same unit: revisions).
- **Age (Overarching Metric):**
  - **Concrete Metric:** Days since last revision (`age_days`) at the TheStack snapshot date (`2023-03-01` UTC).
  - **Extraction Strategy:** Compute `floor((snapshot_date - latest_commit_timestamp) / 86400s)`.
  - **Downstream Comparison:** Compared directly against GitSkills `last_commit_at` age (same unit: days).

## Constraints
- Always use `--filter=blob:none --no-checkout` so file contents (blobs) are never downloaded; clone into temporary directories and discard after reading commit history.
- Execute a ~50-row `--test` run before scaling to `N=5,000`.
- Emit `NaN` plus an explicit `history_status` code (`clone_failed`, `timeout`, `no_commits_before_snapshot`) for deleted, private, or oversized repositories; never impute missing histories.
