# TheStack Dataset Intent

## Source
- **Link:** https://huggingface.co/datasets/bigcode/the-stack (non-deduplicated release; gated, authenticated via `HF_TOKEN` in `.env`)
- **Type:** Source code
- **Sampling Strategy:** `N=5000` stratified sample by `lang` (top-K languages + `other`, optionally × size tercile) using seeded shard and row-group selection with proportional allocation (floor `30` per stratum). Store identifying fields (`hexsha`, `max_stars_repo_*`, `lang`, `ext`).

## Metrics to Gather
- **Size (Overarching Metric):**
  - **Concrete Metric:** Non-blank lines of code per file (`sloc_nonblank`)
  - **Extraction Strategy:** Stream sampled files remotely and count non-blank lines of code per file (`[line for line in text.splitlines() if line.strip()]`). Do **not** compute token counts for source code.
  - **Downstream Comparison:** Normalized via min-max scaling and compared against GitSkills token counts (shape/ECDF/Wasserstein), plus raw binned histograms.
- **Churn (Overarching Metric):**
  - **Concrete Metric:** All-time revision count per file
  - **Extraction Strategy:** Mine commit history for `max_stars_repo_name` / `max_stars_repo_head_hexsha` / `max_stars_repo_path` via blobless GitHub clones (`datasets/GitHubHistory/intent.md`, `scripts/mine_thestack_history.py`, decision `D-010`).
  - **Downstream Comparison:** Direct comparison of distributions (raw histograms, KS ECDF, Wasserstein) against GitSkills `commit_count`.
- **Age (Overarching Metric):**
  - **Concrete Metric:** Days since last revision at TheStack snapshot date (`2023-03-01`)
  - **Extraction Strategy:** Compute days between the latest commit touching `max_stars_repo_path` (from blobless GitHub clones) and `2023-03-01`.
  - **Downstream Comparison:** Direct comparison of distributions (raw histograms, KS ECDF, Wasserstein) against GitSkills `last_commit_at` age.
- **Clone Coverage (Overarching Metric):**
  - **Concrete Metric:** Near-duplicate similarity (`max_jaccard`) and near-duplicate share (`is_near_dup`)
  - **Extraction Strategy:** Compute 5-token case-sensitive shingles over `content`, run all-pairs MinHash (`num_perm=256`, `seed=1`) with exact Jaccard recomputation above `tau - 0.05` (`tau=0.80`, plus sensitivity at `tau in {0.7, 0.8, 0.9}` and `--min-tokens 50`).
  - **Downstream Comparison:** Direct comparison of `max_jaccard` distributions against GitSkills text duplication.
- **Readability (Overarching Metric):**
  - **Concrete Metric:** Cognitive Complexity (SonarSource definition)
  - **Extraction Strategy:** Reduce language scope to languages with true cognitive complexity implementations (e.g., Python via `complexipy`, and documented Tier B languages via `tree-sitter`), omitting unsupported languages (`NaN` + status) rather than mixing in proxy metrics.
  - **Downstream Comparison:** Min-max normalized shape comparison (ECDF, overlap, Wasserstein) against GitSkills structural complexity density.

## Constraints
- Never download the full dataset locally (`streaming=True` / targeted shard reads only).
- Execute a test run of ~100 records first before scaling up to `N=5000`.
