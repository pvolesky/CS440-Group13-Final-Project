# Replication Package: Comparing Software Engineering Metrics Between Agent Skills and Source Code (MSR 2027 Mining Challenge)

This self-contained replication package contains all scripts, record identifiers, derived per-file metric tables, statistical outputs, reference figures, documentation, and unit tests needed to reproduce our empirical comparison of **AI Agent Skills** ([GitSkills](https://huggingface.co/datasets/mvaccargiu/gitskills)) against **Traditional Source Code** ([TheStack](https://huggingface.co/datasets/bigcode/the-stack), paired with blobless GitHub clones for file commit history) across five software engineering metrics: **Size**, **Churn**, **Age**, **Clone Coverage**, and **Readability**.

- **GitHub Repository:** <https://github.com/pvolesky/CS440-Group13-Final-Project>
- **Tested Environment:** Python `3.11.18` (Linux x86_64); see `requirements.txt` (unpinned) and `requirements-pinned.txt` (exact tested package versions).

---

## 1. Artifact Inventory & Release Checklist

| Guideline Item | Status | Location in This Package |
|---|---|---|
| **Data-selection / filtering scripts** | Included | `scripts/probe_schemas.py`, `scripts/sampling_utils.py`, `scripts/sample_gitskills.py`, `scripts/sample_thestack.py`, `scripts/mine_thestack_history.py`, plus exact sampling manifests (`data/manifests/*.json`) |
| **Identifiers for analyzed GitSkills (& TheStack) records** | Included | `data/identifiers/gitskills_round1_identifiers.csv` (`5,000` unique `file_sha`), `data/identifiers/gitskills_round2_identifiers.csv` (`5,000` unique `file_sha`), `data/identifiers/thestack_round1_identifiers.csv` (`5,000` unique `hexsha`), `data/identifiers/thestack_round3_identifiers.csv` (`5,000` unique `hexsha`) |
| **Derived variables** | Included | `data/metrics/skills_metrics.csv`, `data/metrics/skills_metrics_round2.csv`, `data/metrics/source_code_metrics.csv`, `data/metrics/source_code_metrics_round2.csv`, `data/metrics/source_code_metrics_round3.csv`, `data/metrics/metrics_manifest.json`, `data/metrics/source_code_history_round2_manifest.json` |
| **Metric derivation & deterministic lexicon/AST code** | Included | `scripts/metrics_core.py`, `scripts/compute_metrics.py`, `scripts/cognitive_complexity.py`, `scripts/lexicons.py` (`EXTENDED_V1`), `scripts/history_metrics.py` |
| **Statistical-analysis scripts & output tables** | Included | `scripts/compare_metrics.py`, `scripts/compare_history.py`, `results/comparison_stats.csv`, `results/comparison_stats_minmax_log1p.csv`, `results/clone_coverage_sensitivity.csv`, `results/history_coverage.csv` |
| **Figures & tables generation scripts + reference outputs** | Included | `scripts/plot_distributions.py`, `figures/fig{1,1b,2,2b,3,3b}_*.{png,pdf}`, `figures/captions.md`, `docs/figure_explanations.md` |
| **Validation data & evaluation / test scripts** | Included | `tests/test_sampling_utils.py`, `tests/test_metrics_core.py`, `tests/test_compare_and_plot.py`, `tests/test_history_metrics.py`, `tests/test_compare_history.py`, `tests/sample.txt`, plus cached `cl100k_base` BPE vocab (`data/cache/tiktoken/`) for airgapped offline test execution |
| **Manual coding codebook, labeled sample, final taxonomy** | N/A | This study is purely quantitative and deterministic; no manual qualitative coding or taxonomy construction was performed. |
| **LLM prompts, LLM model/version & parameters** | N/A | No LLM inference or autonomous agents were used in data collection, scoring, or analysis. All deterministic parser/tokenizer/statistical parameters are listed in Section 2. |

### Distribution & Privacy Compliance
To respect the distribution terms and privacy decisions of **GitSkills** (`mvaccargiu/gitskills`) and gated **TheStack** (`bigcode/the-stack`), this package **does not redistribute raw skill texts, raw source code files, repository owner/user names (`repo_full_name`), or raw file paths**. Instead, we release:
1. Content-addressable record identifiers (`file_sha` for GitSkills `dedup_primary = 1` representatives; Git blob `hexsha` for TheStack) together with sampling strata and weights (`data/identifiers/`), which map 1:1 to `data/metrics/*.csv`.
2. Derived per-file scalar metrics (`data/metrics/`), which allow full offline reproduction of all statistical comparisons, tables, and figures without downloading raw corpora.
3. Standalone remote-streaming scripts (`scripts/sample_gitskills.py`, `scripts/sample_thestack.py`, `scripts/mine_thestack_history.py`) and pinned dataset revision manifests (`data/manifests/`) for researchers who hold dataset access and wish to rebuild samples from scratch.

---

## 2. Pinned Datasets, Versions, and Deterministic Parameters

- **GitSkills:** `mvaccargiu/gitskills`, Hugging Face revision `ebab17454a7c236f8f26b183567f1a126f42e3f8` (July 2026 Parquet release); snapshot date `2026-07-24` UTC (`0` negative ages).
  - Round 1 (`seed=42`, `N=5,000`, floor `30`, 6 `location_class × has_history` strata over `1,877,981` eligible representatives): Size, Clone Coverage, Readability.
  - Round 2 (`seed=43`, `N=5,000`, floor `30`, 3 `location_class` strata over `458,137` history-available representatives): Churn, Age.
- **TheStack:** `bigcode/the-stack`, Hugging Face revision `153f6301d232928d7f90d09b37fceb4fadc2c950` (v1.1/v1.2 non-deduplicated); snapshot date `2023-03-01` UTC (`0` negative ages).
  - Round 1 (`seed=42`, `N=5,000`, floor `30`, top-15 languages + `other`): Size, Clone Coverage.
  - Round 2 (`seed=43`, `N=5,000` Round 1 files mined via `git clone --filter=blob:none --no-checkout`, `4,472` resolved / `89.44%`): Churn, Age.
  - Round 3 (`seed=44`, `N=5,000`, 3 shards/stratum across 7 Tier A/B Cognitive Complexity languages, `4,189` parsed / `83.8%`): Readability.
- **Deterministic Metric Parameters:**
  - **Size:** Non-blank SLOC (`sloc_nonblank`) for source code; `tiktoken==0.14.0` (`cl100k_base`, `disallowed_special=()`) token count for skills.
  - **Churn & Age:** All-time revision count and `floor((snapshot_date - last_commit_at) / 86400s)`.
  - **Clone Coverage:** `datasketch==2.0.0` MinHash (`k=5` shingles, `num_perm=256`, `seed=1`, `tau=0.80`) with exact Jaccard recomputation above `tau - 0.05`; sensitivity grid `tau ∈ {0.70, 0.80, 0.90}`, `min_tokens ∈ {0, 50}`.
  - **Readability:** SonarSource Cognitive Complexity via `complexipy==9.0.0` (Python) and `tree-sitter==0.27.0` (`c`, `c++`, `go`, `java`, `javascript`, `typescript`/TSX) for source code; frozen `EXTENDED_V1` conditional + constraint lexicon density per token (`scripts/lexicons.py`) for skills.
  - **Statistical Tests:** Two-sample Kolmogorov–Smirnov test (`alpha=0.05`, Holm-adjusted across 5 metrics), `bootstrap=1000` (`seed=42`), 50-bin shared density overlap coefficient, and Wasserstein distance (raw for same-unit metrics; raw min-max and `log1p` + min-max on `[0, 1]` for all 5 metrics).

---

## 3. Setup

Create a Python 3.11 virtual environment inside this replication package directory and install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate

# Recommended for exact reproduction (pinned versions tested on Python 3.11.18):
pip install -r requirements-pinned.txt

# Or unpinned dependencies if running on a newer Python / platform:
# pip install -r requirements.txt
```

---

## 4. Fast Offline Reproduction (No Network or Credentials Required)

All statistical tables, figures, captions, and unit tests can be reproduced offline in under 30 seconds directly from the released derived variables in `data/metrics/`.

### 4.1 Run the Validation & Unit Test Suite (29 tests)
```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

### 4.2 Reproduce Statistical Comparison Tables (`results/comparison_stats*.csv`)
```bash
python scripts/compare_metrics.py \
  --metrics-dir data/metrics \
  --out-dir results \
  --bootstrap 1000 \
  --seed 42
```

### 4.3 Reproduce All Figures (`fig1`–`fig3` Linear Base & `fig1b`–`fig3b` Log/Sensitivity) & Captions
```bash
python scripts/plot_distributions.py \
  --metrics-dir data/metrics \
  --stats results/comparison_stats.csv \
  --out-dir figures \
  --fig all \
  --formats png pdf \
  --dpi 300 \
  --seed 42
```

Generated figures in `figures/`:
- `fig1_histograms.{png,pdf}` (linear) and `fig1b_histograms_log.{png,pdf}` (full-range `log`/`symlog`)
- `fig2_ecdf_ks.{png,pdf}` (linear) and `fig2b_ecdf_ks_log.{png,pdf}` (full-range `log`/`symlog`)
- `fig3_minmax_wasserstein.{png,pdf}` (raw min-max) and `fig3b_minmax_sensitivity.{png,pdf}` (`log1p` + min-max)
- `captions.md` (auto-generated captions synchronized with `results/comparison_stats.csv`)

To verify plotting and comparison logic on synthetic data without touching `results/` or `figures/`:
```bash
python scripts/compare_metrics.py --demo --seed 42
python scripts/plot_distributions.py --demo --seed 42
```

---

## 5. Full End-to-End Reproduction from Raw Remote Datasets (Optional)

Rebuilding the raw `.parquet` samples from scratch requires network access, `git` on `PATH` (for blobless GitHub clones), and a Hugging Face read token (`HF_TOKEN`) with approved gated access to `bigcode/the-stack`. Place `HF_TOKEN=<your_token>` in a local `.env` file (never committed) or export it in your shell. Both samplers default `--revision` to the exact pinned Hugging Face commit SHAs (`ebab17454a7c236f8f26b183567f1a126f42e3f8` for GitSkills and `153f6301d232928d7f90d09b37fceb4fadc2c950` for TheStack), so re-running them recreates the exact study snapshots even if `main` updates later (pass `--revision main` to query the latest commit instead).

```bash
# 0. Probe remote dataset schemas & revisions
python scripts/probe_schemas.py

# 1. Two-stage validation (~100 rows), then N=5,000 stratified sampling
python scripts/sample_gitskills.py --test
python scripts/sample_gitskills.py --samples 5000 --seed 42 --sample-round 1 --workers 1
python scripts/sample_gitskills.py --samples 5000 --seed 43 --sample-round 2 --workers 1

python scripts/sample_thestack.py --test
python scripts/sample_thestack.py --samples 5000 --seed 42 --sample-round 1
python scripts/sample_thestack.py --tier-ab-only --sample-round 3 --seed 44 --samples 5000 --shards-per-stratum 3

# 2. Compute per-file metrics (Size, Clone Coverage, Readability, GitSkills History) & sensitivity tables
python scripts/compute_metrics.py --corpus all

# 3. Mine TheStack Churn & Age via blobless GitHub clones (snapshot 2023-03-01)
python scripts/mine_thestack_history.py --test
python scripts/mine_thestack_history.py --samples 5000 --workers 12

# 4. Run statistical comparisons & generate all figures (identical to Section 4)
python scripts/compare_metrics.py --metrics-dir data/metrics --out-dir results --bootstrap 1000 --seed 42
python scripts/plot_distributions.py --metrics-dir data/metrics --stats results/comparison_stats.csv --out-dir figures
```

*(Note: Upstream GitHub repository deletions or privatizations after our mining run may slightly alter the `89.44%` resolution rate in Step 3 if re-mined live; `data/metrics/source_code_metrics_round2.csv` preserves the exact snapshot analyzed in the paper.)*
