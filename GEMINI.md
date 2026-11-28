# MSR 2027 Mining Challenge

## Architecture & Project Approach
- **Research Question and Strategy:** Our research question from the MSR 2027 Mining Challenge is to explore which established metrics, such as size, churn, age, clone coverage, and readability, have meaningful equivalents for skills, and how do their distributions compare with those of source code? Our strategy will be to build scripts to process datasets for both source code and GitSkills to evaluate representative distributions for the five metrics mentioned and produce visualizations for those distributions and their comparisons.
- **Script-Driven Pipeline (No Autonomous Agents):** We do not use autonomous subagents. All data collection, metric computation, comparison, and visualization must be implemented as standalone, executable Python scripts in `scripts/`.
- **Gemini's Role:** Assist developers in building, refining, testing, and documenting modular Python scripts and files using the project skills. All code must be runnable via CLI on demand by team members or CI workflows.

## Persistent Memory
- **README.md:** Update the README.md with relevant overarching details about 1. project overview, 2. repository structure, 3. how to run the code, and 4. results. Fill in these fields as they are populated and progressed.
- **.gemini/memory/*:** Update the markdown files in .gemini/memory/ whenever a question is raised (open-questions.md), a question is answered or a decision is made (decisions.md), a lesson or persistent instruction is learned (lessons-learned.md), or an external reference is used to progress the project (references.md). Finally see project-status.md to understand the timeline for the project and the current status.

## Existing Scripts & Modification Policy
- **Prioritize and Reuse Existing Scripts:** Teammates have already authored foundational scripts in `scripts/` (e.g., `scripts/history_metrics.py`, `scripts/compare_history.py`). Gemini may leverage and integrate these existing scripts for producing final outputs.
- **Allowed Minor Enhancements:** Minor, backward-compatible improvements (such as adding CLI arguments, improving error handling, or minor formatting/output adjustments) are permitted if they benefit the overall pipeline.
- **Major Changes Require User Approval:** Any major structural overhaul, algorithmic rewrite, or breaking change to existing scripts must be explicitly explained and brought to the user's attention for approval before making changes.

## Datasets
- **Stratified Sampling:** Using the datasets listed below, we will get a N=5000 stratified sample for each dataset (2 stratified samples) that fairly represents each strata outlined below (TheStack: `lang`—top-K languages plus `other`, optionally × size tercile—via seeded shard/row-group selection; GitSkills: unique-content representatives stratified by location class × history-availability flag, optionally × repo language/size tercile; proportional allocation with floor `30`). Due to the required metadata for Churn and Age, an additional two stratified samples for source code and GitSkills is admissible if the first sample cannot cover those metrics properly.
- The stratified samples will provide a snapshot of the dataset history our research uses as a premise. This will allow for understandable and reproducible results. Don't download the full datasets, query and filter remotely to decide on the stratified sample and then download only the sampled rows and required fields for analysis. Make sure to keep identifying fields, such as a hash, if present.
1. **GitSkills:** https://huggingface.co/datasets/mvaccargiu/gitskills (Agent skills: Size [Tokens], Clone Coverage, Churn, Age, and Readability)
2. **TheStack:** https://huggingface.co/datasets/bigcode/the-stack (Source code: Size [Non-blank LOC], Clone Coverage, Churn*, Age*, and Readability)
3. **GitHub Blobless Clones (`git clone --filter=blob:none --no-checkout`):** Upstream GitHub repositories referenced by TheStack's canonical `max_stars_repo_*` fields (Source code: Churn* and Age*, superseding World of Code per `D-010`)
<br>*requires pairing TheStack metadata with upstream Git history


## Metric Specifications
1. **Size:**
   - **Source Code (TheStack):** Number of non-blank lines of code per file (SLOC). Do not compute token counts for source code.
   - **Agent Skills (GitSkills):** Token count per skill file using a standard tokenizer (`tiktoken` `cl100k_base`). Do not compute lines of code for skills.
2. **Churn:**
   - **Source Code (TheStack):** Revision count per file via blobless GitHub clones (`git log` at `max_stars_repo_head_hexsha` / snapshot date `2023-03-01`)
   - **Agent Skills (GitSkills):** Revision count per file using "commit_count" field
3. **Age:**
   - **Source Code (TheStack):** Days since last revision at snapshot date `2023-03-01` via blobless GitHub clones paired with TheStack
   - **Agent Skills (GitSkills):** Days since last revision using "last_commit_at" field
4. **Clone Coverage:** 
   - **Source Code (TheStack):** Code duplication using the Jaccard similarity of the dataset to find near-duplicates
   - **Agent Skills (GitSkills):** Text duplication using the Jaccard similarity of the dataset to find near-duplicates
5. **Readability:** 
   - **Source Code (TheStack):** Evaluate true cognitive complexity score (SonarSource definition), restricting scope to languages with true cognitive complexity support and omitting unsupported languages rather than using proxy scores.
   - **Agent Skills (GitSkills):** Evaluate reading difficulty/structural complexity score using the expanded conditional + constraint lexicon (`scripts/lexicons.py`: `if`, `unless`, `otherwise`, `when`, `depends on`, `whenever`, `else`, `depending on`, `provided that`, `in case of`; and `must`, `shall`, `required`, `do not`, `never`, `must not`, `shall not`, `requires`, `don't`, `always`, `mandatory`, `prohibited`, `forbidden`). Score is determined by taking the total count of conditional words plus constraint words and dividing by total token count.


## Visualization
1. Visualizations of the distributions should be made in terms of the raw metrics by file. These should be binned histograms to make the distribution apparent to the user. The x-axis should be bins of the concrete metrics outlined above while the y-axis is frequency. (First figure, 10 plots, one per metric for source code and one per metric for GitSkills)
2. Also, ECDFs plots should be created for all 10 distributions of the 5 metrics between source code and GitSkills with the source-code line and GitSkill line sharing a plot to illustrate the Two-sample Kolmogorov–Smirnov test and indicating the D-statistic and whether the distributions differ for a 95% confidence interval.  (Second figure, 5 plots, one per metric)
3. Furthermore, normalize the two distributions using min-max normalization and graph both distributions, shading the overlap and calculating and providing the Wasserstein metric to indicate the distance between the distributions. (Third figure, 5 plots, one per metric)

## Objectives
- Analyze which established software engineering metrics (Size, Churn, Age, Clone Coverage, Readability) have meaningful equivalents for agent skills, and compare their empirical distributions against source code.
- Build modular Python extraction scripts for each dataset to gather target variables into standardized tabular formats.
- Gather Size (Tokens for GitSkills, Non-blank LOC for TheStack), Clone Coverage, and Readability from GitSkills and TheStack using remote streaming.
- Gather Churn and Age from GitSkills and blobless GitHub clones of canonical TheStack repositories (`max_stars_repo_*`).
- Run statistical comparisons across representations representing the same overarching metric (Non-blank Lines of Code vs. Tokens for Size).
- Generate publication-quality distribution graphs matching the Visualization section (histograms, KS ECDFs, min-max normalized overlap plots; violin/box plots optional) comparing source code distributions to skill distributions.

## Guard Rails & Script Standards
- **Never Download Full Datasets:** Datasets are too large. Scripts must query, stream (`streaming=True`), or aggregate remotely. Only download stratified samples once narrowed and pruned.
- **Two-Stage Mining Workflow (Test Run First):** Always perform a small test run first (sampling ~100 records/lines of data) to verify streaming connectivity, schema alignment, metric calculations, and output formatting before scaling up to larger chunks for full analysis.
- **VCS Mining:** Use blobless (`--filter=blob:none`) or shallow clones for Git history mining.
- **CLI Interface:** All scripts in `scripts/` must be executable from the command line, accept arguments via `argparse` (e.g., `--output`, `--snapshot-date`, `--samples`, `--seed`), and output standardized CSV/JSON files.
- **Reference Skills:** When authoring scripts, Gemini must adhere to the instructions and guidelines in `.gemini/skills/`:
  - `.gemini/skills/remote_dataset_mining/SKILL.md`: For streaming and remote querying.
  - `.gemini/skills/metric_comparison/SKILL.md`: For metric normalization and statistical testing.
  - `.gemini/skills/distribution_visualization/SKILL.md`: For graph formatting and distribution plotting.
