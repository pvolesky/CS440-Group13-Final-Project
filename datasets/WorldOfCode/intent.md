# World of Code (Dataset 3) Intent

## Source
- **Link:** https://worldofcode.org/
- **Access:** Remote API / server access via `python-woc` (`woc`), reading `WOC_BASE_URL` and `WOC_API_KEY` from `.env` (or SSH to a WoC server).
- **Type:** Git VCS history database (Target metrics: **Churn**, **Age** for TheStack source code files)

## Metrics to Gather
- **Churn (Overarching Metric):**
  - **Concrete Metric:** All-time revision count per file in the canonical repository (`max_stars_repo_name` from TheStack)
  - **Extraction Strategy:** Join TheStack sampled files to WoC via blob hash `hexsha` and canonical repo (`max_stars_repo_name`), map project commits (`p2c` / `P2c`), locate introducing commits (`b2c`), and walk parent-blob lineage via `c2fbb` to count revisions.
  - **Downstream Comparison:** Compared directly against GitSkills `commit_count` (same unit: revisions).
- **Age (Overarching Metric):**
  - **Concrete Metric:** Days since last revision (`age_days`) at TheStack/WoC freeze/cutoff snapshot date
  - **Extraction Strategy:** Compute from the latest introducing commit timestamp (`c2ta`) to the corpus snapshot date (avoiding negative ages from mismatched corpus cutoffs).
  - **Downstream Comparison:** Compared directly against GitSkills `last_commit_at` age (same unit: days).

## Constraints
- Never download the full World of Code database locally; query remotely via `python-woc` and cache only sampled lookups under `data/cache/`.
- Execute a ~20-100 file verification run against hand-verified/blobless-cloned Git history before scaling to `N=5000`.
- Keep all credentials (`WOC_BASE_URL`, `WOC_API_KEY`) in `.env`; never hardcode or commit secrets.
