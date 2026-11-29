# CS440-Group13-Final-Project

MSR 2027 Mining Challenge (<https://2027.msrconf.org/track/msr-2027-mining-challenge>):
> *"Which established metrics, such as size, churn, age, clone coverage, and readability, have meaningful equivalents for skills, and how do their distributions compare with those of source code?"*

## 1. Project Overview
This project evaluates five software engineering metrics across **AI agent skills** ([GitSkills](https://huggingface.co/datasets/mvaccargiu/gitskills)) and **traditional source code** ([TheStack](https://huggingface.co/datasets/bigcode/the-stack), paired with **blobless GitHub clones** of each file's canonical repository for commit history) using `N=5000` stratified samples and remote streaming/querying (without downloading full datasets):

| Overarching Metric | Source Code (TheStack + Blobless GitHub Clones) | Agent Skills (GitSkills) |
|---|---|---|
| **Size** | Non-blank lines of code per file (`sloc_nonblank`) | Token count per skill file (`tiktoken` `cl100k_base`) |
| **Churn** | All-time revision count per file (via blobless GitHub clones) | Revision count (`commit_count`) |
| **Age** | Days since last revision at corpus snapshot (via blobless GitHub clones) | Days since last revision at collection snapshot (`last_commit_at`) |
| **Clone Coverage** | Near-duplicate code via Jaccard similarity (5-token shingles) | Near-duplicate text via Jaccard similarity (5-word shingles) |
| **Readability** | True cognitive complexity score (supported Tier A/B languages only) | Expanded conditional + constraint word density per token |

The pipeline compares empirical distributions via raw binned histograms (Figure 1), empirical cumulative distribution functions (ECDFs) with Two-sample Kolmogorov–Smirnov tests at `alpha = 0.05` and Holm adjustment (Figure 2), and min-max normalized overlap plots with Wasserstein distances (Figure 3, plus a `log1p` sensitivity variant in Figure 3b).

**Current Status:** Phases 0–2B are complete at `N=5,000` across all 5 metrics for both **GitSkills** (`N=5,000` Round 1 & Round 2, snapshot `2026-07-24`, `0` negative ages) and **TheStack** (`N=5,000` Round 1 Size & Clone Coverage; `4,472/5,000` Round 2 Churn & Age via blobless GitHub clones; `4,189/5,000` Round 3 Tier A/B Readability). See [docs/figure_explanations.md](docs/figure_explanations.md), [project-status.md](.gemini/memory/project-status.md), and [decisions.md](.gemini/memory/decisions.md).

## 2. Repository Structure
```text
.
├── GEMINI.md                           # Project specifications, metric definitions, and guard rails
├── README.md                           # Project overview, structure, usage, and results
├── requirements.txt                    # Python dependencies
├── data/
│   ├── samples/                        # Stratified N=5,000 Parquet samples, schemas, and manifests
│   ├── metrics/                        # Standardized per-file metric CSVs (Rounds 1-3) and manifests
│   └── test/                           # Two-stage ~50-100 row validation samples and summaries
├── datasets/
│   ├── GitSkills/intent.md             # Target metrics & sampling/extraction spec for GitSkills
│   ├── TheStack/intent.md              # Target metrics & sampling/extraction spec for TheStack
│   └── GitHubHistory/intent.md         # Target Churn/Age extraction spec via blobless GitHub clones
├── docs/
│   ├── churn_age_analysis.md           # Preliminary Churn & Age proof-of-concept report
│   └── figure_explanations.md          # Full explanation of Figures 1-3b, metrics, and parameters
├── figures/
│   ├── fig1_histograms.{png,pdf}           # Figure 1: Raw binned histograms, linear scale (10 panels)
│   ├── fig1b_histograms_log.{png,pdf}      # Figure 1b: Raw binned histograms, log/symlog scale (10 panels)
│   ├── fig2_ecdf_ks.{png,pdf}              # Figure 2: ECDFs & two-sample KS tests, linear scale (5 panels)
│   ├── fig2b_ecdf_ks_log.{png,pdf}         # Figure 2b: ECDFs & two-sample KS tests, log/symlog scale (5 panels)
│   ├── fig3_minmax_wasserstein.{png,pdf}   # Figure 3: Min-max overlap & Wasserstein distance
│   ├── fig3b_minmax_sensitivity.{png,pdf}  # Figure 3b: log1p + min-max sensitivity variant
│   └── captions.md                         # Auto-generated captions tied to comparison_stats.csv
├── results/
│   ├── comparison_stats.csv            # KS D, Holm p-values, bootstrap 95% CIs, Wasserstein, overlap
│   ├── comparison_stats_minmax_log1p.csv   # log1p + min-max sensitivity statistics
│   ├── history_coverage.csv            # Per-stratum Churn/Age coverage across corpora & rounds
│   └── clone_coverage_sensitivity.csv  # Clone Coverage sensitivity at tau in {0.7, 0.8, 0.9}, min_tokens {0, 50}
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
- `HF_TOKEN` (for gated `bigcode/the-stack` access) is read from `.env` (gitignored). Blobless GitHub clone history mining requires no API key.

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

# TheStack (requires HF_TOKEN in .env with gated access approved):
.venv/bin/python scripts/sample_thestack.py --test
.venv/bin/python scripts/sample_thestack.py --samples 5000 --seed 42 --sample-round 1
.venv/bin/python scripts/sample_thestack.py --tier-ab-only --sample-round 3 --seed 44 --samples 5000 --shards-per-stratum 3

# Phase 2A: Compute metrics (Rounds 1 & 3) and sensitivity tables
.venv/bin/python scripts/compute_metrics.py --corpus all
.venv/bin/python scripts/mine_thestack_history.py --test
.venv/bin/python scripts/mine_thestack_history.py --samples 5000 --workers 12

# Phase 2B: Statistical comparisons & Figures 1-3 (use --demo for watermarked synthetic check)
.venv/bin/python scripts/compare_metrics.py
.venv/bin/python scripts/plot_distributions.py
```

## 4. Results

### GitSkills (`mvaccargiu/gitskills`, `N=5,000` Stratified Samples)
- **Round 1 (`seed=42`, population `1,877,981` unique-content representatives, snapshot `2026-07-24`):**
  - **Size (`tiktoken` `cl100k_base` tokens):** mean `1,905.03`, median `1,336.5`, IQR `584.0–2,396.75`, range `2–30,646`.
  - **Readability (`EXTENDED_V1` lexicon density):** mean `0.00851`, median `0.00759`, IQR `0.00315–0.01229`, max `0.1000`.
  - **Clone Coverage (within-sample `k=5`, `tau=0.80`):** mean `max_jaccard = 0.06685`; `67/5,000` (`1.34%`) near-duplicates (`2.82%` at `tau=0.70`, `0.82%` at `tau=0.90`). Corpus-wide `exact_copies` across all `3,797,117` occurrences averaged `1.975` (median `1`, max `173`).
  - **History Coverage in Round 1:** `1,266/5,000` (`25.32%`) had `commit_count` and `last_commit_at`, motivating Round 2.
- **Round 2 (`seed=43`, population `458,137` history-available representatives, snapshot `2026-07-24`):**
  - **Churn (`commit_count`):** mean `2.129`, median `1.0`, IQR `1.0–2.0`, max `188`.
  - **Age (`age_days`):** mean `84.06`, median `77.0`, IQR `37.0–121.0`, range `0–1,813` (`0` negative ages after aligning snapshot date to `2026-07-24` per `D-013`).
- **Threats to Validity:** Within-sample Clone Coverage (`N=5,000`) underestimates corpus-wide near-duplication; GitSkills Round 2 conditions on history availability; TheStack Round 1 `other` stratum concentrated in one shuffled shard (`L-004`); `10.56%` of sampled TheStack repos were unavailable/timed out during blobless GitHub clone history mining (`D-010`); and `16.2%` (`811/5,000`) of Round 3 Tier A/B files (predominantly C/C++ preprocessor/macro files) failed strict `tree-sitter` parsing (`D-012`, `L-006`).

### TheStack (`bigcode/the-stack`, `N=5,000` Stratified Sample, Snapshot `2023-03-01`)
- **Sampling (`seed=42`, top-15 languages + `other`):** `5,000` files sampled via seeded shard & row-group selection (`99.84%` Git blob SHA-1 match to `hexsha`, `0%` missing `content`/`max_stars_repo_name`).
- **Size (`sloc_nonblank`):** `n = 5,000`, mean `275.21`, median `61.0` (IQR `20.0–154.0`), range `1–19,833`.
- **Clone Coverage (`k=5`, `tau=0.80`):** `n = 4,999` evaluated (`1` empty excluded), mean `max_jaccard = 0.13359`, median `0.04297`; `1.58%` (`79/4,999`) near-duplicates (`2.86%` at `tau=0.70`, `0.66%` at `tau=0.90`).
- **Readability (`sample_round=3`, `N=5,000` Tier A/B languages -> `4,189` parsed):** Stratified across `c`, `c++`, `go`, `java`, `javascript`, `python`, `typescript` (`3` shards/stratum, `99.88%` SHA-1 match; `811` parse errors omitted without proxy per `D-004`/`D-012`), mean `55.40`, median `2.0` (IQR `0.0–14.0`), max `9,375`; `cc_per_loc` median `0.0402`.
- **Churn & Age (`sample_round=2`, `N=5,000` target -> `4,472` ok via blobless GitHub clones):**
  - **Churn (`revisions`):** mean `8.453`, median `1.0` (IQR `1.0–4.0`), max `1,466`.
  - **Age (`days` at `2023-03-01`):** mean `1,291.65`, median `1,084.0` (IQR `677.5–1,713.25`), range `68–10,162` (`0` negative ages; `84.2%–95.6%` coverage across all 16 strata).

### Cross-Corpus Comparisons (`results/comparison_stats.csv`)
| Metric | `n_code` | `n_skills` | KS `D` | `p` (Holm) | Differs (`α=0.05`) | Wasserstein (min-max) | Overlap Coef |
|---|---:|---:|---:|---:|:---:|---:|---:|
| **Size** *(cross-unit)* | 5,000 | 5,000 | 0.7488 | `< 0.001` | Yes | 0.0483 | 0.3744 |
| **Churn** *(same unit)* | 4,472 | 5,000 | 0.1385 | `< 0.001` | Yes | 0.0028 *(raw: 6.32)* | 0.9534 |
| **Age** *(same unit)* | 4,472 | 5,000 | 0.9967 | `< 0.001` | Yes | 0.0750 *(raw: 1,207.6)* | 0.5172 |
| **Clone Coverage** *(same unit)* | 4,999 | 5,000 | 0.5326 | `< 0.001` | Yes | 0.0715 *(raw: 0.0702)* | 0.5151 |
| **Readability** *(cross-unit)* | 4,189 | 5,000 | 0.6083 | `< 0.001` | Yes | 0.0809 | 0.2238 |

See [docs/figure_explanations.md](docs/figure_explanations.md) for detailed interpretations of Figures 1–3b, chosen parameters, and `log1p` sensitivity statistics ([results/comparison_stats_minmax_log1p.csv](results/comparison_stats_minmax_log1p.csv)).

### Generated Figures
- **Figure 1 (Raw Binned Histograms, Linear):** [figures/fig1_histograms.png](figures/fig1_histograms.png) ([PDF](figures/fig1_histograms.pdf))
- **Figure 1b (Raw Binned Histograms, Log/Symlog):** [figures/fig1b_histograms_log.png](figures/fig1b_histograms_log.png) ([PDF](figures/fig1b_histograms_log.pdf))
- **Figure 2 (ECDFs & Two-Sample KS Tests, Linear):** [figures/fig2_ecdf_ks.png](figures/fig2_ecdf_ks.png) ([PDF](figures/fig2_ecdf_ks.pdf))
- **Figure 2b (ECDFs & Two-Sample KS Tests, Log/Symlog):** [figures/fig2b_ecdf_ks_log.png](figures/fig2b_ecdf_ks_log.png) ([PDF](figures/fig2b_ecdf_ks_log.pdf))
- **Figure 3 (Min-Max Normalized Overlap & Wasserstein Distance):** [figures/fig3_minmax_wasserstein.png](figures/fig3_minmax_wasserstein.png) ([PDF](figures/fig3_minmax_wasserstein.pdf))
- **Figure 3b (`log1p` + Min-Max Sensitivity):** [figures/fig3b_minmax_sensitivity.png](figures/fig3b_minmax_sensitivity.png) ([PDF](figures/fig3b_minmax_sensitivity.pdf))

### Preliminary Proof-of-Concept: Churn & Age (Single-Repo Prototype)
An initial proof-of-concept documented in [docs/churn_age_analysis.md](docs/churn_age_analysis.md) (reproducible via [.github/workflows/compare-history.yml](.github/workflows/compare-history.yml)) compared **20 `SKILL.md` files** from `anthropics/skills` against **17 Python files** (`src/*.py`) from `pallets/click` using snapshot date `2026-11-15T23:59:59Z` and a 365-day observation window:

- **Churn (revisions in 365-day window):** Agent skills averaged `3.600` revisions (median `2`, range `1–26`); source code averaged `11.353` revisions (median `6`, range `0–50`).
- **Age (days since last edit):** Agent skills averaged `203.258` days (median `300.225`, range `1.360–349.250`); source code averaged `99.824` days (median `9.690`, range `1.540–935.240`).
