# Project status. The first non-heading line below is injected into EVERY prompt: keep it one line, <=200 chars.

# Phase 0: Set up the repository with all neeeded context and clarify initial questions

# Phase 1: Get stratified samples (N=5000) for both TheStack and GitSkill datasets for all five metrics (size, clone coverage, churn, age, and complexity), and getting additional stratified samples if needed for churn and age due to insufficient strata coverage or comprehensive metadata

# Phases 2A&B (may be completed in parallel as they may depend on one another for data formatting)
# Phase 2A: Create Python scripts to process stratified samples into 10 distributions, one for each metric for source code and one for each metric for GitSkills. 
# Phase 2B: Visualizations of the distributions should be made in terms of the raw metrics by file. These should be binned histograms to make the distribution apparent to the user. Then, comparisons should be made for the ECDFs of the 5 metrics between source code and GitSkillsand using Two-sample Kolmogorov–Smirnov test to compare overall shape and Wasserstein distance to compare distance between distributions.

# Phase 3: TBD

No phases have been completed yet. Next phase is Phase 0.

