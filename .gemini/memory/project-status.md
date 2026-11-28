# Project status. The first non-heading line below is injected into EVERY prompt: keep it one line, <=200 chars.

# Phase 0: Set up the repository with all neeeded context and clarify initial questions

# Phase 1: Get stratified samples (N=5000) for both TheStack and GitSkill datasets for all five metrics (size, clone coverage, churn, age, and complexity), and getting additional stratified samples if needed for churn and age due to insufficient strata coverage or comprehensive metadata

# Phases 2A&B (may be completed in parallel as they may depend on one another for data formatting)
# Phase 2A: Create Python scripts to process stratified samples into 10 distributions, one for each metric for source code and one for each metric for GitSkills. 
# Phase 2B: Visualizations of the distributions should be made in terms of the raw metrics by file. These should be binned histograms to make the distribution apparent to the user. Then, comparisons should be made for the ECDFs of the 5 metrics between source code and GitSkillsand using Two-sample Kolmogorov–Smirnov test to compare overall shape and Wasserstein distance to compare distance between distributions.

# Phase 3: TBD

Phases 0-2B complete at N=5000 across all 5 metrics for both GitSkills and TheStack (4,472/5,000 history resolved via blobless clones), with Figures 1-3b and docs/figure_explanations.md generated.

## Current Snapshot
- **All Open Questions Resolved (`Q-001`–`Q-011`):** Decisions `D-001`–`D-011` logged in `.gemini/memory/decisions.md`.
- **Phase 1–2A Complete (`N=5,000`):**
  - **GitSkills:** Round 1 (`N=5,000`) & Round 2 (`N=5,000`, `100%` history) computed (`data/metrics/skills_metrics.csv`, `data/metrics/skills_metrics_round2.csv`).
  - **TheStack:** Round 1 (`N=5,000`, `99.84%` SHA-1 match) for Size, Clone Coverage, Readability (`data/metrics/source_code_metrics.csv`), plus Round 2 (`N=5,000`, `4,472/5,000` = `89.44%` resolved via blobless GitHub clones) for Churn & Age (`data/metrics/source_code_metrics_round2.csv`).
- **Phase 2B Complete:** `results/comparison_stats.csv` (`bootstrap=1000`, Holm adjustment), `results/comparison_stats_minmax_log1p.csv`, `figures/fig1_histograms.*`, `figures/fig2_ecdf_ks.*`, `figures/fig3_minmax_wasserstein.*`, `figures/fig3b_minmax_sensitivity.*`, `figures/captions.md`, and `docs/figure_explanations.md`.
- **Ready for Phase 3:** Final paper/report synthesis & presentation.
