# CS440-Group13-Final-Project

MSR 2027 Mining Challenge (<https://2027.msrconf.org/track/msr-2027-mining-challenge>):
> *"Which established metrics, such as size, churn, age, clone coverage, and readability, have meaningful equivalents for skills, and how do their distributions compare with those of source code?"*

## 1. Project Overview
This project evaluates five software engineering metrics across **AI agent skills** ([GitSkills](https://huggingface.co/datasets/mvaccargiu/gitskills)) and **traditional source code** ([TheStack](https://huggingface.co/datasets/bigcode/the-stack), paired with [World of Code](https://worldofcode.org/) for commit history) using `N=5000` stratified samples and remote streaming/querying (without downloading full datasets):

| Overarching Metric | Source Code (TheStack + WoC) | Agent Skills (GitSkills) |
|---|---|---|
| **Size** | Non-blank lines of code per file (`sloc_nonblank`) | Token count per skill file (`tiktoken` `cl100k_base`) |
| **Churn** | All-time revision count per file (via World of Code) | Revision count (`commit_count`) |
| **Age** | Days since last revision at corpus snapshot (via World of Code) | Days since last revision at collection snapshot (`last_commit_at`) |
| **Clone Coverage** | Near-duplicate code via Jaccard similarity (5-token shingles) | Near-duplicate text via Jaccard similarity (5-word shingles) |
| **Readability** | True cognitive complexity score (supported Tier A/B languages only) | Expanded conditional + constraint word density per token |

The pipeline compares empirical distributions via raw binned histograms (Figure 1), empirical cumulative distribution functions (ECDFs) with Two-sample Kolmogorov–Smirnov tests at `alpha = 0.05` and Holm adjustment (Figure 2), and min-max normalized overlap plots with Wasserstein distances (Figure 3).

**Current Status:** Phases 0–2B are complete at `N=5,000` across all 5 metrics for both GitSkills (`N=5,000` Round 1 & Round 2) and TheStack (`N=5,000` Round 1; `4,472/5,000` resolved via blobless GitHub clones for Churn & Age). See [docs/figure_explanations.md](docs/figure_explanations.md), [project-status.md](.gemini/memory/project-status.md), and [decisions.md](.gemini/memory/decisions.md).

## 2. Repository Structure
```text
.
├── GEMINI.md                           # Project specifications, metric definitions, and guard rails
├── README.md                           # Project overview, structure, usage, and results
├── requirements.txt                    # Python dependencies
├── datasets/
│   ├── GitSkills/intent.md             # Target metrics & sampling/extraction spec for GitSkills
│   ├── TheStack/intent.md              # Target metrics & sampling/extraction spec for TheStack
│   └── WorldOfCode/intent.md           # Target Churn/Age extraction spec via World of Code
├── docs/
│   ├── churn_age_analysis.md           # Preliminary Churn & Age proof-of-concept report
│   └── figure_explanations.md          # Full explanation of Figures 1-3b, metrics, and parameters
├── scripts/
│   ├── probe_schemas.py                # Step 0 remote metadata/schema probe (GitSkills & TheStack)
│   ├── sampling_utils.py               # Proportional allocation (floor 30) & deterministic hash helpers
│   ├── sample_gitskills.py             # Phase 1 remote stratified sampler for GitSkills (Rounds 1 & 2)
│   ├── sample_thestack.py              # Phase 1 remote stratified sampler for TheStack
│   ├── mine_thestack_history.py        # Phase 1/2A Churn & Age miner for TheStack (blobless git clones)
│   ├── lexicons.py                     # Frozen, versioned GitSkills Readability lexicons (EXTENDED_V1)
│   ├── cognitive_complexity.py         # Tier A (complexipy) & Tier B (tree-sitter) cognitive complexity
│   ├── metrics_core.py                 # Size, Clone Coverage (MinHash + exact Jaccard), Readability, History
│   ├── compute_metrics.py              # Phase 2A CLI writing data/metrics/*.csv & sensitivity tables
│   ├── compare_metrics.py              # Phase 2B statistical comparisons (KS, Holm, Wasserstein, overlap)
│   ├── plot_distributions.py           # Phase 2B Figures 1-3 & captions generator (PNG + PDF)
│   ├── history_metrics.py              # CLI to compute git commit revision_count and days_since_last_edit
│   └── compare_history.py              # CLI to summarize CSV metrics and plot PoC comparison histograms
├── tests/
│   ├── sample.txt                      # Sample test fixture
│   ├── test_history_metrics.py         # Unit tests for scripts/history_metrics.py
│   ├── test_compare_history.py         # Unit tests for scripts/compare_history.py
│   ├── test_sampling_utils.py          # Unit tests for allocation, hash keys, git blob SHA-1
│   ├── test_metrics_core.py            # Unit tests for Size, Clone Coverage, Readability, History
│   └── test_compare_and_plot.py        # Unit tests for KS, Holm, Wasserstein, and figure generation
├── .github/workflows/                  # CI workflows for PoC history scripts
└── .gemini/
    ├── memory/                         # Persistent project status, decisions, open questions, lessons, references
    └── skills/                         # Phase 1 & Phase 2 implementation specifications
```

## 3. How to Run the Code

### Environment & Credentials
- Project tokens (`HF_TOKEN`, and future World of Code credentials `WOC_BASE_URL` / `WOC_API_KEY`) are read from `.env` (gitignored).

### Run Unit Tests
```bash
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
```

### Full GitSkills & TheStack Pipeline (Phase 1 -> Phase 2B)
```bash
# Step 0: Probe remote dataset schemas & mining_runs metadata
.venv/bin/python scripts/probe_schemas.py

# Phase 1: Test runs (~100 rows), then N=5000 stratified sampling
.venv/bin/python scripts/sample_gitskills.py --test
.venv/bin/python scripts/sample_gitskills.py --samples 5000 --seed 42 --sample-round 1 --workers 1
.venv/bin/python scripts/sample_gitskills.py --samples 5000 --seed 43 --sample-round 2 --workers 1

# Once bigcode/the-stack gated access is approved on Hugging Face:
.venv/bin/python scripts/sample_thestack.py --test
.venv/bin/python scripts/sample_thestack.py --samples 5000 --seed 42 --sample-round 1

# Phase 2A: Compute metrics and sensitivity tables
.venv/bin/python scripts/compute_metrics.py --corpus all
.venv/bin/python scripts/mine_thestack_history.py --test
.venv/bin/python scripts/mine_thestack_history.py --samples 5000 --workers 12

# Phase 2B: Statistical comparisons & Figures 1-3 (use --demo for watermarked synthetic check)
.venv/bin/python scripts/compare_metrics.py
.venv/bin/python scripts/plot_distributions.py
```

## 4. Results

### GitSkills (`mvaccargiu/gitskills`, `N=5,000` Stratified Samples)
- **Round 1 (`seed=42`, population `1,877,981` unique-content representatives, snapshot `2026-07-20`):**
  - **Size (`tiktoken` `cl100k_base` tokens):** mean `1,905.03`, median `1,336.5`, IQR `584.0–2,396.75`, range `2–30,646`.
  - **Readability (`EXTENDED_V1` lexicon density):** mean `0.00851`, median `0.00759`, IQR `0.00315–0.01229`, max `0.1000`.
  - **Clone Coverage (within-sample `k=5`, `tau=0.80`):** mean `max_jaccard = 0.06685`; `67/5,000` (`1.34%`) near-duplicates (`2.82%` at `tau=0.70`, `0.82%` at `tau=0.90`). Corpus-wide `exact_copies` across all `3,797,117` occurrences averaged `1.975` (median `1`, max `173`).
  - **History Coverage in Round 1:** `1,266/5,000` (`25.32%`) had `commit_count` and `last_commit_at`, motivating Round 2.
- **Round 2 (`seed=43`, population `458,137` history-available representatives, snapshot `2026-07-20`):**
  - **Churn (`commit_count`):** mean `2.129`, median `1.0`, IQR `1.0–2.0`, max `188`.
  - **Age (`age_days`):** mean `80.06`, median `73.0`, IQR `33.0–117.0`, max `1,809` (`43/5,000` rows had negative ages down to `-4` days because `last_commit_at` reaches `2026-07-23`; flagged via `age_negative`).
- **Threats to Validity:** Within-sample Clone Coverage (`N=5,000`) underestimates corpus-wide near-duplication; GitSkills Round 2 conditions on history availability; `bigcode/the-stack` cross-corpus comparisons are pending gated HF approval (`Q-011`) and `WOC_API_KEY` (`Q-010`).

### TheStack (`bigcode/the-stack`, `N=5,000` Stratified Sample, Snapshot `2023-03-01`)
- **Sampling (`seed=42`, top-15 languages + `other`):** `5,000` files sampled via seeded shard & row-group selection (`99.84%` Git blob SHA-1 match to `hexsha`, `0%` missing `content`/`max_stars_repo_name`).
- **Size (`sloc_nonblank`):** `n = 5,000`, mean `275.21`, median `61.0` (IQR `20.0–154.0`), range `1–19,833`.
- **Clone Coverage (`k=5`, `tau=0.80`):** `n = 4,999` evaluated (`1` empty excluded), mean `max_jaccard = 0.13359`, median `0.04297`; `1.58%` (`79/4,999`) near-duplicates (`2.86%` at `tau=0.70`, `0.66%` at `tau=0.90`).
- **Readability (SonarSource Cognitive Complexity, Tier A/B):** `n = 874` supported & parsed (`3,916` unsupported languages omitted without proxy per `D-004`; `210` parse errors), mean `72.29`, median `2.0` (IQR `0.0–16.0`), max `14,060`; `cc_per_loc` median `0.0389`.
- **Churn & Age (`sample_round=2`, `N=5,000` target -> `4,472` ok via blobless GitHub clones):**
  - **Churn (`revisions`):** mean `8.453`, median `1.0` (IQR `1.0–4.0`), max `1,466`.
  - **Age (`days` at `2023-03-01`):** mean `1,291.65`, median `1,084.0` (IQR `677.5–1,713.25`), range `68–10,162` (`0` negative ages; `84.2%–95.6%` coverage across all 16 strata).

### Cross-Corpus Comparisons (`results/comparison_stats.csv`)
| Metric | `n_code` | `n_skills` | KS `D` | `p` (Holm) | Differs (`α=0.05`) | Wasserstein (min-max) | Overlap Coef |
|---|---:|---:|---:|---:|:---:|---:|---:|
| **Size** *(cross-unit)* | 5,000 | 5,000 | 0.7488 | `< 0.001` | Yes | 0.0483 | 0.3744 |
| **Churn** *(same unit)* | 4,472 | 5,000 | 0.1385 | `< 0.001` | Yes | 0.0028 *(raw: 6.32)* | 0.9534 |
| **Age** *(same unit)* | 4,472 | 5,000 | 0.9972 | `< 0.001` | Yes | 0.0750 *(raw: 1,211.6)* | 0.5172 |
| **Clone Coverage** *(same unit)* | 4,999 | 5,000 | 0.5326 | `< 0.001` | Yes | 0.0715 *(raw: 0.0702)* | 0.5151 |
| **Readability** *(cross-unit)* | 874 | 5,000 | 0.6007 | `< 0.001` | Yes | 0.0811 | 0.2201 |

See [docs/figure_explanations.md](docs/figure_explanations.md) for detailed interpretations of Figures 1–3b, chosen parameters, and sensitivity analyses.

### Preliminary Proof-of-Concept: Churn & Age (Single-Repo Prototype)
An initial proof-of-concept documented in [docs/churn_age_analysis.md](docs/churn_age_analysis.md) (reproducible via [.github/workflows/compare-history.yml](.github/workflows/compare-history.yml)) compared **20 `SKILL.md` files** from `anthropics/skills` against **17 Python files** (`src/*.py`) from `pallets/click` using snapshot date `2026-11-15T23:59:59Z` and a 365-day observation window:

- **Churn (revisions in 365-day window):** Agent skills averaged `3.600` revisions (median `2`, range `1–26`); source code averaged `11.353` revisions (median `6`, range `0–50`).
- **Age (days since last edit):** Agent skills averaged `203.258` days (median `300.225`, range `1.360–349.250`); source code averaged `99.824` days (median `9.690`, range `1.540–935.240`).
