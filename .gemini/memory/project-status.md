# Project status. The first non-heading line below is injected into EVERY prompt: keep it one line, <=200 chars.

# Phase 0: Set up the repository with all neeeded context and clarify initial questions

# Phase 1: Get stratified samples (N=5000) for both TheStack and GitSkill datasets for all five metrics (size, clone coverage, churn, age, and complexity), and getting additional stratified samples if needed for churn and age due to insufficient strata coverage or comprehensive metadata

# Phases 2A&B (may be completed in parallel as they may depend on one another for data formatting)
# Phase 2A: Create Python scripts to process stratified samples into 10 distributions, one for each metric for source code and one for each metric for GitSkills. 
# Phase 2B: Visualizations of the distributions should be made in terms of the raw metrics by file. These should be binned histograms to make the distribution apparent to the user. Then, comparisons should be made for the ECDFs of the 5 metrics between source code and GitSkillsand using Two-sample Kolmogorov–Smirnov test to compare overall shape and Wasserstein distance to compare distance between distributions.

# Phase 3: TBD

Phases 0-2B done at N=5000 (D-001..D-013): GitSkills (5,000, snapshot 2026-07-24) & TheStack (5,000 Size/Clone, 4,472 Churn/Age, 4,189 Readability); Figures 1-3b & stats ready.

## Current Snapshot
- **All Open Questions Resolved (`Q-001`–`Q-013`):** Decisions `D-001`–`D-013` logged in `.gemini/memory/decisions.md` (`D-001` WoC superseded by `D-010` blobless GitHub clones; `D-006` refined by `D-013` GitSkills snapshot `2026-07-24`).
- **Phase 1–2A Complete (`N=5,000`):**
  - **GitSkills:** Round 1 (`N=5,000`) & Round 2 (`N=5,000`, `100%` history, snapshot `2026-07-24`, `0` negative ages) computed (`data/metrics/skills_metrics.csv`, `data/metrics/skills_metrics_round2.csv`).
  - **TheStack:** Round 1 (`N=5,000`, `99.84%` SHA-1 match) for Size & Clone Coverage (`data/metrics/source_code_metrics.csv`), Round 2 (`N=5,000`, `4,472/5,000` = `89.44%` resolved via blobless GitHub clones, `datasets/GitHubHistory/intent.md`) for Churn & Age (`data/metrics/source_code_metrics_round2.csv`), and Round 3 (`N=5,000` Tier A/B languages, `4,189/5,000` = `83.8%` parsed) for Readability (`data/metrics/source_code_metrics_round3.csv`).
- **Phase 2B Complete:** `results/comparison_stats.csv` (`bootstrap=1000`, Holm adjustment), `results/comparison_stats_minmax_log1p.csv`, `figures/fig1_histograms.*` (10–20 nonzero buckets, no `"nonzero bins"` label), `figures/fig2_ecdf_ks.*`, `figures/fig3_minmax_wasserstein.*`, `figures/fig3b_minmax_sensitivity.*`, `figures/captions.md`, and `docs/figure_explanations.md`.
- **Ready for Phase 3:** Final paper/report synthesis & presentation.
