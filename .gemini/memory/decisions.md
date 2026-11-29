# Decision log

Append-only. To change a decision, add a new entry with `Supersedes: D-00X` and set the old entry's status to `superseded`.
Status values: `accepted` | `provisional` (works for now, expected to be refined) | `superseded`.

Template:

## D-000: <one-line decision>
- **Status:** active/superseded
- **Decision:** what was done or what should be done going forward.
- **Why:** justification for the decision
- **Affected files:** what files need to be modified because of this decision?

## D-001: Dataset 3 is World of Code via python-woc
- **Status:** superseded (Superseded by: D-010)
- **Decision:** Rename `datasets/unknown3rdDataset(rename)/` to `datasets/WorldOfCode/`, replace the `#####################` placeholder in `GEMINI.md` with World of Code, and use `python-woc` (`woc`) for TheStack Churn and Age history lookups. Read project tokens/credentials (such as `HF_TOKEN` and future WoC credentials) from `.env` without committing secrets.
- **Why:** Confirmed by user (`Q-001`, `Q-002`); later superseded by `D-010` after WoC API key generation proved unavailable.
- **Affected files:** `GEMINI.md`, `datasets/WorldOfCode/intent.md`, `datasets/TheStack/intent.md`, `datasets/GitSkills/intent.md`, `README.md`, Phase 1/2A history scripts.

## D-002: N=5000 stratified sampling defaults and .env token handling
- **Status:** accepted
- **Decision:** Draw `N=5000` stratified samples per dataset using proportional allocation with a minimum floor of `30` per stratum. Stratify TheStack by `lang` (top-K languages + `other`, optionally × size tercile) via seeded shard/row-group sampling; sample GitSkills from unique-content representatives (non-null `content`) stratified by location class × history-availability flag (optionally × repo language/size tercile). Draw `sample_round=2` restricted to history-available rows if Sample 1 Churn/Age coverage is insufficient. Read `HF_TOKEN` from `.env`.
- **Why:** Confirmed by user (`Q-002`) and defined in `.gemini/skills/remote_dataset_mining/SKILL.md`; resolves missing strata in `GEMINI.md` and `N=~5,000-10,000` conflict in `datasets/GitSkills/intent.md`.
- **Affected files:** `GEMINI.md`, `datasets/GitSkills/intent.md`, `datasets/TheStack/intent.md`, Phase 1 sampling scripts.

## D-003: Source code Readability uses Cognitive Complexity (per GEMINI.md)
- **Status:** accepted
- **Decision:** Use SonarSource Cognitive Complexity for TheStack Readability, superseding the 0–1 composite formatting score previously drafted in `datasets/TheStack/intent.md`.
- **Why:** Confirmed by user (`Q-003`) to follow `GEMINI.md`.
- **Affected files:** `datasets/TheStack/intent.md`, Phase 2A readability scripts.

## D-004: Reduce TheStack Readability scope to languages with true Cognitive Complexity
- **Status:** accepted
- **Decision:** Compute Readability on TheStack only for languages with a true SonarSource cognitive complexity implementation (Tier A: Python via `complexipy`; Tier B: documented popular languages via `tree-sitter`), omitting unsupported languages (`NaN` + status) rather than mixing in cyclomatic complexity proxies.
- **Why:** Confirmed by user (`Q-004`) to maintain true cognitive complexity without diluting the metric with Tier C proxies.
- **Affected files:** `GEMINI.md`, `datasets/TheStack/intent.md`, `scripts/cognitive_complexity.py`, Phase 2A readability scripts.

## D-005: Expand GitSkills Readability lexicon as outlined in readability_scoring
- **Status:** accepted
- **Decision:** Use the expanded conditional + constraint lexicon (`CORE v1` plus the proposed extension: `whenever`, `else`, `depending on`, `provided that`, `in case of`, `must not`, `shall not`, `requires`, `don't`, `always`, `mandatory`, `prohibited`, `forbidden`) stored in `scripts/lexicons.py` with a version identifier, divided by `tiktoken` total token count.
- **Why:** Confirmed by user (`Q-005`) to cover `"etc."` in `GEMINI.md` consistently across all skill files.
- **Affected files:** `GEMINI.md`, `datasets/GitSkills/intent.md`, `scripts/lexicons.py`, Phase 2A readability scripts.

## D-006: Per-corpus snapshot dates and all-time revision counts for Churn & Age
- **Status:** accepted (refined by D-013 for GitSkills snapshot `2026-07-24`; WoC convention superseded by D-010)
- **Decision:** Use each corpus's own freeze/collection date as its `--snapshot-date` (originally GitSkills `mining_runs` end date `2026-07-20`, shifted to `2026-07-24` in `D-013`; TheStack freeze/cutoff `2023-03-01`), measure all-time revision counts (no 365-day cap) to align with GitSkills `commit_count`, and use `max_stars_repo_*` as the canonical TheStack repository.
- **Why:** Confirmed by user (`Q-006`); avoids negative ages caused by differing corpus collection dates and keeps Churn definitions comparable.
- **Affected files:** `datasets/TheStack/intent.md`, `datasets/GitSkills/intent.md`, `datasets/GitHubHistory/intent.md`, Phase 2A history scripts.

## D-007: Non-blank LOC only for source code Size; tokens only for skills Size
- **Status:** accepted
- **Decision:** Measure source code Size strictly as **non-blank lines of code (`sloc_nonblank`)** and agent skills Size strictly as **token count (`tiktoken` `cl100k_base`)**. Do **not** compute or use token counts for source code, and do **not** compute or use lines of code for skills.
- **Why:** Explicitly directed by user (`Q-007`), overriding the secondary cross-unit size columns suggested in `size_and_tokenization/SKILL.md`.
- **Affected files:** `GEMINI.md`, `datasets/TheStack/intent.md`, `datasets/GitSkills/intent.md`, Phase 2A size and comparison scripts.

## D-008: Clone Coverage defaults and supplementary GitSkills exact-copy count
- **Status:** accepted
- **Decision:** Compute within-sample Clone Coverage via all-pairs MinHash (`k=5`, `tau=0.80`, `num_perm=256`, `seed=1`) with exact Jaccard recomputation for candidate pairs above `tau - 0.05`, plus sensitivity checks at `tau in {0.7, 0.8, 0.9}` and `--min-tokens 50`. Supplement GitSkills with a remote `GROUP BY` exact-copy count (`exact_copies`) since representatives exclude exact duplicates by construction.
- **Why:** Confirmed by user (`Q-008`) per `.gemini/skills/clone_coverage_jaccard/SKILL.md`.
- **Affected files:** `datasets/TheStack/intent.md`, `datasets/GitSkills/intent.md`, Phase 2A clone coverage scripts.

## D-009: Visualization scope follows GEMINI.md Visualization section (Figures 1–3)
- **Status:** accepted
- **Decision:** Implement the 3 authoritative figures from `GEMINI.md` (Visualization) in a new `scripts/plot_distributions.py` (10 raw binned histograms, 5 two-sample KS ECDF plots at `alpha = 0.05` with Holm adjustment, and 5 min-max normalized overlap plots with Wasserstein distance). Leave existing `scripts/compare_history.py` intact for the existing `compare-history.yml` workflow; treat violin/box plots as optional extras only if requested later.
- **Why:** Confirmed by user (`Q-009`), preserving teammate work per `GEMINI.md` policy while fulfilling the full challenge visualization spec.
- **Affected files:** `GEMINI.md`, Phase 2B comparison/visualization scripts.

## D-010: Blobless GitHub clones (`sample_round=2`, `N=5000`) for TheStack Churn & Age
- **Status:** accepted (Supersedes: D-001)
- **Decision:** Use `scripts/mine_thestack_history.py` with blobless GitHub clones (`git clone --filter=blob:none --no-checkout`) against `max_stars_repo_name` / `max_stars_repo_head_hexsha` / `max_stars_repo_path` at snapshot `2023-03-01` across all `N=5000` Round 1 TheStack files (`sample_round=2`, `seed=43`, cached in `data/cache/thestack_history_cache.jsonl`), achieving `4,472/5,000` (`89.44%`) resolved histories (`84.2%–95.6%` across all 16 strata). Replace `datasets/WorldOfCode/intent.md` with `datasets/GitHubHistory/intent.md`.
- **Why:** Approved by user (`Q-010`) because WoC API key generation was unavailable and the Software Heritage Archive anonymous REST API (`120 req/hr`, no path-filtered log) cannot practically resolve per-file history at scale.
- **Affected files:** `GEMINI.md`, `README.md`, `datasets/GitHubHistory/intent.md`, `datasets/TheStack/intent.md`, `datasets/GitSkills/intent.md`, `scripts/mine_thestack_history.py`, `scripts/compute_metrics.py`, `scripts/compare_metrics.py`, `results/history_coverage.csv`.

## D-011: Symmetric transformations & adaptive 10–20 nonzero bucket histogram binning in Figure 1
- **Status:** accepted (refined by D-014 for full-range log/symlog scaling across all 5 metrics)
- **Decision:** Keep the same x-axis transformation across both corpora in every Figure 1 row: full 40-bin log scaling for **both** Source Code Size (`non-blank LOC`) and Agent Skills Size (`tokens`), and linear `choose_histogram_bins` (`10–20` nonzero bins, zooming upper bounds to `[100, 99.5, 99, 98, 95, 90, 85, 80]` percentiles with excluded tail annotations and no `"nonzero bins"` label) for Churn, Age, Clone Coverage, and Readability. In Figure 2, use plain metric names as titles (`Size`, `Churn`, `Age`, `Clone Coverage`, `Readability`) and move unit/log-scale labels to the x-axis.
- **Why:** Requested by user so paired corpora in Figure 1 are compared on matching scales and Figure 2 titles/x-axes stay clean and descriptive; ECDFs (Figure 2) and KS/Wasserstein stats remain computed over full unclipped distributions.
- **Affected files:** `scripts/plot_distributions.py`, `figures/captions.md`, `docs/figure_explanations.md`.

## D-012: Dedicated Round 3 `N=5,000` Tier A/B Readability sample for TheStack
- **Status:** accepted
- **Decision:** Draw `sample_round=3` (`data/samples/thestack_sample_3.parquet`, `seed=44`, `3` shards/stratum) restricted to the 7 Tier A/B Cognitive Complexity languages in TheStack (`c`, `c++`, `go`, `java`, `javascript`, `python`, `typescript`, with `.tsx` dispatched to `tree-sitter-typescript`'s TSX grammar), scoring `4,189/5,000` (`83.8%`) files into `data/metrics/source_code_metrics_round3.csv` and routing `readability` through it in `compare_metrics.py` / `plot_distributions.py`.
- **Why:** Approved by user because Round 1's top-15 shards contained `55.1%` non-code formats (`JSON`, `HTML`, `CSV`, `Text`, `XML`, `Markdown`, `Jupyter Notebook`, `CSS`) plus `Julia`/`PHP`/`C#`, yielding only `874` scored source-code Readability files.
- **Affected files:** `scripts/sample_thestack.py`, `scripts/compute_metrics.py`, `scripts/compare_metrics.py`, `docs/figure_explanations.md`, `README.md`.

## D-013: Shift GitSkills snapshot date from `2026-07-20` to `2026-07-24`
- **Status:** accepted (refines D-006)
- **Decision:** Set `--skills-snapshot-date` default to `2026-07-24` UTC (the day after GitSkills' latest recorded `last_commit_at`, `2026-07-23T21:24:27Z`) instead of `2026-07-20` (`mining_runs` discovery end date).
- **Why:** Approved by user because GitSkills' commit-history enrichment ran 3 days past discovery; shifting the snapshot date preserves exact relative distances between all files while eliminating all 43 negative ages without clipping.
- **Affected files:** `scripts/sample_gitskills.py`, `scripts/compute_metrics.py`, `scripts/plot_distributions.py`, `docs/figure_explanations.md`, `README.md`.

## D-014: Emit paired linear base (`fig1`, `fig2`) and log/symlog (`fig1b`, `fig2b`) figures alongside `fig3`/`fig3b`
- **Status:** accepted (refines D-011)
- **Decision:** Generate paired linear and logarithmic variants for Figures 1 and 2 matching the `fig3` / `fig3b` convention: `fig1_histograms` (linear `choose_histogram_bins` across all 10 panels) and `fig2_ecdf_ks` (linear ECDFs across all 5 panels) are the non-log base figures, while `fig1b_histograms_log` and `fig2b_ecdf_ks_log` render the exact same underlying data on full-range logarithmic x-axes across all five metrics (`log` when strictly positive; `symlog` with `linthresh = 10**floor(log10(min_positive))` and a separate `x=0` bar + zero-count annotation in Figure 1b and non-overlapping decade ticks in Figure 2b).
- **Why:** Requested by user to provide consistent non-log base figures (`1`, `2`, `3`) and log/sensitivity counterparts (`1b`, `2b`, `3b`) without altering any underlying data or statistical tests.
- **Affected files:** `scripts/plot_distributions.py`, `tests/test_compare_and_plot.py`, `figures/fig1_histograms.{png,pdf}`, `figures/fig1b_histograms_log.{png,pdf}`, `figures/fig2_ecdf_ks.{png,pdf}`, `figures/fig2b_ecdf_ks_log.{png,pdf}`, `figures/captions.md`, `docs/figure_explanations.md`, `README.md`.
