# GitSkills Dataset Intent

## Source
- **Link:** https://huggingface.co/datasets/mvaccargiu/gitskills (Parquet configs: `artifacts`, `artifact_siblings`, `repos`, `mining_runs`)
- **Type:** Skills (Natural Language / Markdown `SKILL.md`)
- **Sampling Strategy:** `N=5000` stratified sample from unique-content representatives (non-null `content`), stratified by location class × history-availability flag (optionally × repo language or size tercile), using proportional allocation (floor `30` per stratum) and deterministic seeded ranking. Draw `sample_round=2` restricted to rows with history metadata if Sample 1 Churn/Age coverage is insufficient.

## Metrics to Gather
- **Size (Overarching Metric):**
  - **Concrete Metric:** Token count per skill file
  - **Extraction Strategy:** Stream sampled skill representatives remotely and count tokens using `tiktoken` (`cl100k_base`, `disallowed_special=()`). Do **not** compute LOC for skills.
  - **Downstream Comparison:** Normalized via min-max scaling and compared against TheStack non-blank LOC, plus raw binned histograms.
- **Churn (Overarching Metric):**
  - **Concrete Metric:** Revision count per file
  - **Extraction Strategy:** Extract `commit_count` from GitSkills `artifacts` (leaving null-history rows as `NaN` without imputation and reporting per-stratum coverage).
  - **Downstream Comparison:** Direct comparison of distributions (raw histograms, KS ECDF, Wasserstein) against TheStack + blobless GitHub clone revision counts.
- **Age (Overarching Metric):**
  - **Concrete Metric:** Days since last revision
  - **Extraction Strategy:** Compute days between `last_commit_at` and GitSkills' collection snapshot date from `mining_runs` (July 2026).
  - **Downstream Comparison:** Direct comparison of distributions (raw histograms, KS ECDF, Wasserstein) against TheStack + blobless GitHub clone age.
- **Clone Coverage (Overarching Metric):**
  - **Concrete Metric:** Near-duplicate similarity (`max_jaccard`) and near-duplicate share (`is_near_dup`), plus supplementary `exact_copies` group count
  - **Extraction Strategy:** Compute lowercase 5-word shingles on sampled representatives, run all-pairs MinHash (`num_perm=256`, `seed=1`) with exact Jaccard recomputation above `tau - 0.05` (`tau=0.80`, sensitivity at `tau in {0.7, 0.8, 0.9}` and `--min-tokens 50`). Separately record corpus-wide exact copy counts (`GROUP BY` content hash / `entry_sha`) since representatives exclude exact duplicates by construction.
  - **Downstream Comparison:** Direct comparison of `max_jaccard` distributions against TheStack near-duplicate similarity.
- **Readability (Overarching Metric):**
  - **Concrete Metric:** Reading difficulty and structural complexity score (`(n_conditional + n_constraint) / total_token_count`)
  - **Extraction Strategy:** Use the frozen expanded lexicon (`CORE v1` + proposed extension in `scripts/lexicons.py`) with case-insensitive whole-word/phrase longest-match counting, divided by `tiktoken` `cl100k_base` token count.
  - **Downstream Comparison:** Min-max normalized shape comparison (ECDF, overlap, Wasserstein) against TheStack cognitive complexity.

## Constraints
- Never download the full dataset locally (`streaming=True` or remote DuckDB Parquet projection).
- Execute a test run of ~100 records first before scaling up to `N=5000`.
